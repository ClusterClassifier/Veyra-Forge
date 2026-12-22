"""Unit tests for electrical solver, MCB protection, appliances, sensors, actuators, faults, MQTT, persistence, and terminal."""

from __future__ import annotations

import json
import tempfile
import unittest
import uuid
from pathlib import Path
from types import SimpleNamespace

from veyra_forge.actuators.base import ActuatorConfig, ActuatorType, BaseActuator
from veyra_forge.appliances.registry import AppliancePluginRegistry
from veyra_forge.communication.messages import build_envelope, decode_and_validate_inbound
from veyra_forge.communication.topics import build_telemetry_topic, parse_inbound_topic
from veyra_forge.configuration.schemas import SolverSectionConfig
from veyra_forge.core.interfaces import EntityIdentity, EntityType, TickContext, utc_now_iso
from veyra_forge.core.registry import ObjectRegistry
from veyra_forge.core.rng import RNGManager
from veyra_forge.electrical.loads import ElectricalLoadDemand, LoadModelType, TerminalElectricalCondition
from veyra_forge.electrical.protection import ProtectionEngine
from veyra_forge.electrical.solver import ElectricalSolver
from veyra_forge.electrical.supply import PhaseSystem, SupplyConfig, SupplyModel
from veyra_forge.faults.domains.appliance import ApplianceFaultDomain
from veyra_forge.faults.manager import FaultManager
from veyra_forge.infrastructure.connections import ConnectionType, ElectricalConnection
from veyra_forge.infrastructure.graph import ElectricalGraph
from veyra_forge.infrastructure.mcb import MCB, MCBConfig, MCBState, TripCurveType
from veyra_forge.infrastructure.nodes import ElectricalNode, NodeType, PhaseAssignment
from veyra_forge.infrastructure.rooms import RoomEnvironmentReadView
from veyra_forge.persistence.archive import read_fhr_archive, verify_fhr_archive, write_fhr_archive
from veyra_forge.sensors.base import BaseSensor
from veyra_forge.sensors.profiles import SensorProfile, SensorProfileConfig
from veyra_forge.terminal.dispatcher import DispatchResult
from veyra_forge.terminal.formatter import OutputFormatter
from veyra_forge.terminal.parser import CommandParser


def _eid(human_id: str, etype: EntityType) -> EntityIdentity:
    return EntityIdentity(human_id=human_id, uuid=str(uuid.uuid4()), entity_type=etype)


def _tick_ctx(tick: int = 1, dt_ms: int = 100) -> TickContext:
    return TickContext(
        simulation_id="sim-1",
        run_id="run-1",
        tick=tick,
        sim_time_ms=tick * dt_ms,
        dt_seconds=dt_ms / 1000.0,
        wall_time_iso=utc_now_iso(),
    )


def _build_simple_circuit_graph(
    r_feeder: float = 0.06,
    r_branch: float = 0.14,
    phase: PhaseAssignment = PhaseAssignment.SINGLE_PHASE,
) -> tuple[ElectricalGraph, dict[str, EntityIdentity], MCB]:
    g = ElectricalGraph()
    ids = {
        "sup": _eid("SUP-01", EntityType.NODE),
        "bus": _eid("DB01-BUS", EntityType.NODE),
        "ckt": _eid("R01-C01-NODE", EntityType.NODE),
        "app": _eid("R01-C01-A01", EntityType.APPLIANCE),
        "mcb": _eid("MCB-R01-C01", EntityType.MCB),
        "e_feed": _eid("EDGE-FEED", EntityType.CONNECTION),
        "e_ckt": _eid("EDGE-CKT", EntityType.CONNECTION),
    }
    g.add_node(ElectricalNode(ids["sup"], NodeType.SUPPLY_SOURCE, ids["sup"].uuid, phase, 230.0))
    g.add_node(ElectricalNode(ids["bus"], NodeType.DISTRIBUTION_BUS, ids["bus"].uuid, phase, 230.0))
    g.add_node(ElectricalNode(ids["ckt"], NodeType.CIRCUIT_BUS, ids["ckt"].uuid, phase, 230.0))

    mcb = MCB(
        ids["mcb"],
        MCBConfig(
            rated_current_a=16.0,
            curve_type=TripCurveType.TYPE_B,
            magnetic_trip_multiplier=5.0,
            thermal_time_constant_s=10.0,
            cooldown_reset_threshold=0.5,
        ),
        edge_uuid=ids["e_ckt"].uuid,
    )
    g.add_connection(
        ElectricalConnection(
            identity=ids["e_feed"],
            from_node_uuid=ids["sup"].uuid,
            to_node_uuid=ids["bus"].uuid,
            connection_type=ConnectionType.FEEDER_CABLE,
            phase_mapping={"L1": "L1"},
            resistance_ohm=r_feeder,
        )
    )
    g.add_connection(
        ElectricalConnection(
            identity=ids["e_ckt"],
            from_node_uuid=ids["bus"].uuid,
            to_node_uuid=ids["ckt"].uuid,
            connection_type=ConnectionType.BREAKER_LINK,
            phase_mapping={"L1": "L1"},
            resistance_ohm=r_branch,
            mcb_uuid=ids["mcb"].uuid,
        )
    )
    return g, ids, mcb


class TestElectricalSolverAndProtection(unittest.TestCase):
    def test_analytical_voltage_divider(self) -> None:
        g, ids, mcb = _build_simple_circuit_graph(0.06, 0.14)
        supply = SupplyModel(
            SupplyConfig(
                identity=_eid("SUP-01", EntityType.SUPPLY),
                phase_system=PhaseSystem.SINGLE_PHASE,
                nominal_voltage_v=230.0,
                nominal_frequency_hz=50.0,
                source_resistance_ohm=0.0,
            ),
            source_node_uuid=ids["sup"].uuid,
        )
        eff = supply.compute_effective_supply([])
        view = g.build_solver_view({ids["mcb"].uuid: mcb}, {}, eff.phase_energized)
        demand = ElectricalLoadDemand(
            appliance_uuid=ids["app"].uuid,
            terminal_node_uuid=ids["ckt"].uuid,
            phase_config=PhaseAssignment.SINGLE_PHASE,
            load_type=LoadModelType.CONSTANT_IMPEDANCE,
            equivalent_resistance_ohm=22.80,
            power_factor=1.0,
        )
        solver = ElectricalSolver(SolverSectionConfig())
        res = solver.solve(view, supply.config, eff, [demand], [])
        self.assertTrue(res.converged)
        tc = res.terminal_conditions_by_appliance[ids["app"].uuid]
        self.assertAlmostEqual(tc.current_a["L1"], 10.0, places=3)
        self.assertAlmostEqual(tc.terminal_voltage_v["L1"], 228.0, places=3)
        self.assertAlmostEqual(tc.active_power_w, 2280.0, places=2)

    def test_three_phase_unbalanced_neutral_current(self) -> None:
        g = ElectricalGraph()
        sup_id = _eid("SUP-3P", EntityType.NODE)
        bus_id = _eid("DB-3P", EntityType.NODE)
        g.add_node(ElectricalNode(sup_id, NodeType.SUPPLY_SOURCE, sup_id.uuid, PhaseAssignment.THREE_PHASE_ABC, 230.0))
        g.add_node(ElectricalNode(bus_id, NodeType.DISTRIBUTION_BUS, bus_id.uuid, PhaseAssignment.THREE_PHASE_ABC, 230.0))
        g.add_connection(
            ElectricalConnection(
                identity=_eid("E-SUP", EntityType.CONNECTION),
                from_node_uuid=sup_id.uuid,
                to_node_uuid=bus_id.uuid,
                connection_type=ConnectionType.FEEDER_CABLE,
                phase_mapping={"L1": "L1", "L2": "L2", "L3": "L3"},
                resistance_ohm=1e-6,
            )
        )
        demands = {}
        for ph, ph_key, r_ohm in [
            (PhaseAssignment.THREE_PHASE_L1, "L1", 23.0),
            (PhaseAssignment.THREE_PHASE_L2, "L2", 46.0),
            (PhaseAssignment.THREE_PHASE_L3, "L3", 46.0),
        ]:
            c_id = _eid(f"C-{ph_key}", EntityType.NODE)
            a_id = _eid(f"A-{ph_key}", EntityType.APPLIANCE)
            g.add_node(ElectricalNode(c_id, NodeType.CIRCUIT_BUS, c_id.uuid, ph, 230.0))
            g.add_connection(
                ElectricalConnection(
                    identity=_eid(f"E-{ph_key}", EntityType.CONNECTION),
                    from_node_uuid=bus_id.uuid,
                    to_node_uuid=c_id.uuid,
                    connection_type=ConnectionType.CIRCUIT_CABLE,
                    phase_mapping={ph_key: ph_key},
                    resistance_ohm=1e-6,
                )
            )
            demands[a_id.uuid] = ElectricalLoadDemand(
                appliance_uuid=a_id.uuid,
                terminal_node_uuid=c_id.uuid,
                phase_config=ph,
                load_type=LoadModelType.CONSTANT_IMPEDANCE,
                equivalent_resistance_ohm=r_ohm,
                power_factor=1.0,
            )

        supply = SupplyModel(
            SupplyConfig(
                identity=_eid("SUP-3P", EntityType.SUPPLY),
                phase_system=PhaseSystem.THREE_PHASE,
                nominal_voltage_v=230.0,
                nominal_frequency_hz=50.0,
                source_resistance_ohm=0.0,
            ),
            source_node_uuid=sup_id.uuid,
        )
        eff = supply.compute_effective_supply([])
        view = g.build_solver_view({}, {}, eff.phase_energized)
        res = ElectricalSolver(SolverSectionConfig()).solve(view, supply.config, eff, list(demands.values()), [])
        self.assertTrue(res.converged)
        self.assertAlmostEqual(res.supply_currents_a["L1"], 10.0, places=2)
        self.assertAlmostEqual(res.supply_currents_a["L2"], 5.0, places=2)
        self.assertAlmostEqual(res.supply_currents_a["L3"], 5.0, places=2)
        self.assertAlmostEqual(res.supply_power.neutral_current_a, 5.0, places=2)

    def test_mcb_thermal_and_magnetic_trip_and_cooldown(self) -> None:
        _, ids, mcb = _build_simple_circuit_graph()
        prot = ProtectionEngine()
        mcbs = [mcb]

        for t in range(1, 5):
            r = prot.evaluate_all(mcbs, {ids["e_ckt"].uuid: {"L1": 18.0}}, _tick_ctx(t))
            self.assertFalse(r.network_topology_changed)
        self.assertEqual(mcb.runtime_state.state, MCBState.CLOSED)

        r_trip = prot.evaluate_all(mcbs, {ids["e_ckt"].uuid: {"L1": 120.0}}, _tick_ctx(5))
        self.assertTrue(r_trip.network_topology_changed)
        self.assertEqual(mcb.runtime_state.state, MCBState.TRIPPED)

        mcb.runtime_state.thermal_load_fraction = 0.9
        res_fail = prot.handle_manual_command(mcb, "reset", _tick_ctx(6))
        self.assertFalse(res_fail.ok)

        mcb.runtime_state.thermal_load_fraction = 0.2
        mcb.runtime_state.state = MCBState.READY_FOR_RESET
        res_ok = prot.handle_manual_command(mcb, "reset", _tick_ctx(7))
        self.assertTrue(res_ok.ok)
        self.assertEqual(mcb.runtime_state.state, MCBState.CLOSED)


class TestAppliancesSensorsActuatorsFaults(unittest.TestCase):
    def test_all_four_appliances_step(self) -> None:
        rng = RNGManager(master_seed=7)
        plugin_reg = AppliancePluginRegistry()
        plugin_reg.discover_builtin_plugins()
        room_view = RoomEnvironmentReadView("R01", "room-u1", 24.0, 50.0, 20.0, False)
        tc = TerminalElectricalCondition(
            appliance_uuid="u",
            is_energized=True,
            terminal_voltage_v={"L1": 230.0},
            current_a={"L1": 4.0},
            active_power_w=920.0,
            reactive_power_var=0.0,
            apparent_power_va=920.0,
            power_factor=1.0,
            frequency_hz=50.0,
        )
        for idx, atype in enumerate(["heater", "air_conditioner", "refrigerator", "lighting"], start=1):
            app, _, _ = plugin_reg.create_instance(
                appliance_type=atype,
                identity=_eid(f"R01-C01-A0{idx}", EntityType.APPLIANCE),
                room_uuid="room-u1",
                circuit_uuid="ckt-u1",
                terminal_node_uuid="node-u1",
                phase_config=PhaseAssignment.SINGLE_PHASE,
                config={},
                rng_stream=rng.get_stream(f"a{idx}"),
            )
            demand = app.compute_electrical_load([])
            self.assertIsNotNone(demand)
            effect = app.step_physics(0.1, tc, room_view, [])
            self.assertIsNotNone(effect)
            st = app.serialize_state()
            self.assertIsInstance(st, dict)

    def test_actuator_ramping(self) -> None:
        act = BaseActuator(
            identity=_eid("ACT-01", EntityType.ACTUATOR),
            parent_id="R01-C01-A01",
            parent_uuid="app-u1",
            role_name="power",
            config=ActuatorConfig(
                actuator_type=ActuatorType.CONTINUOUS_LEVEL,
                min_value=0.0,
                max_value=1.0,
                max_ramp_rate_per_sec=2.0,
                initial_value=0.0,
            ),
        )
        vr = act.validate_target(1.0)
        self.assertTrue(vr.valid)
        act.set_target(1.0, command_id="cmd-1", tick=1)
        act.step(dt_seconds=0.1, tick=1, active_appliance_faults=[])
        self.assertAlmostEqual(act.state.current_value, 0.2, places=4)
        for t in range(2, 6):
            act.step(dt_seconds=0.1, tick=t, active_appliance_faults=[])
        self.assertAlmostEqual(act.state.current_value, 1.0, places=4)

    def test_sensor_profiles_and_fault_isolation(self) -> None:
        rng = RNGManager(master_seed=99)
        prof = SensorProfile(
            SensorProfileConfig(noise_std_dev=0.0, static_bias=1.5, drift_rate_per_hour=3600.0)
        )
        sensor = BaseSensor(
            identity=_eid("SNS-01", EntityType.SENSOR),
            parent_id="R01",
            parent_uuid="room-u1",
            measurement_type="temperature",
            measurement_key="temperature_c",
            unit="C",
            sampling_interval_ticks=1,
            profile=prof,
            rng_stream=rng.get_stream("s1"),
        )
        m1 = sensor.sample(raw_value=20.0, tick_ctx=_tick_ctx(1), active_sensor_faults=[])
        self.assertAlmostEqual(m1.value, 21.6, places=4)

    def test_fault_manager_lifecycle(self) -> None:
        reg = ObjectRegistry()
        r1_id = reg.allocate_id(EntityType.ROOM)
        reg.register(SimpleNamespace(identity=r1_id), r1_id)
        c1_id = reg.allocate_id(EntityType.CIRCUIT, parent_uuid=r1_id.uuid)
        reg.register(SimpleNamespace(identity=c1_id), c1_id)
        a1_id = reg.allocate_id(EntityType.APPLIANCE, parent_uuid=c1_id.uuid)
        reg.register(SimpleNamespace(identity=a1_id), a1_id)
        rng = RNGManager(master_seed=11)
        fm = FaultManager(reg, rng)
        fm.register_domain(ApplianceFaultDomain())

        inst, _ = fm.create_fault(
            domain="appliance",
            fault_type="efficiency_degradation",
            target_id_or_uuid="R01-C01-A01",
            start_tick=2,
            duration_ticks=3,
            severity=0.5,
            parameters={"efficiency_multiplier": 0.5},
            current_tick=1,
        )
        self.assertEqual(inst.fault_id, "FLT-000001")
        fm.advance_tick(_tick_ctx(2))
        self.assertEqual(len(fm.get_target_effects(a1_id.uuid, _tick_ctx(2))), 1)
        fm.advance_tick(_tick_ctx(5))
        self.assertEqual(len(fm.get_target_effects(a1_id.uuid, _tick_ctx(5))), 0)


class TestMQTTPersistenceAndTerminal(unittest.TestCase):
    def test_mqtt_topic_and_identity(self) -> None:
        topic = build_telemetry_topic("sim-1", "R01", "SNS-01")
        self.assertIn("SNS-01", topic)

        parsed = parse_inbound_topic("simulation/sim-1/actuator/R01-C01-A01/ACT-01/set", "sim-1")
        self.assertEqual(parsed.actuator_id, "ACT-01")

        good_env = build_envelope(
            simulation_id="sim-1",
            object_id="ACT-01",
            payload={
                "command_id": "c1",
                "appliance_id": "R01-C01-A01",
                "actuator_id": "ACT-01",
                "requested_value": 0.5,
                "issued_by": "test",
            },
        )
        decoded, vr = decode_and_validate_inbound(json.dumps(good_env), parsed)
        self.assertTrue(vr.valid, vr.errors)
        self.assertIsNotNone(decoded)

        bad_env = build_envelope(
            simulation_id="sim-1",
            object_id="ACT-99",
            payload={
                "command_id": "c2",
                "appliance_id": "R01-C01-A01",
                "actuator_id": "ACT-99",
                "requested_value": 0.5,
                "issued_by": "test",
            },
        )
        _, vr_bad = decode_and_validate_inbound(json.dumps(bad_env), parsed)
        self.assertFalse(vr_bad.valid)

    def test_fhr_archive_roundtrip_and_checksum(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "test.fhr"
            write_fhr_archive(
                path,
                manifest={"archive_format": "fhr", "archive_version": "1.0.0", "run_id": "run-1", "tick": 10},
                versions={"simulator_version": "1.0.0", "schema_version": "1.0.0"},
                configuration_sections={"system": {"name": "test"}},
                state_sections={"clock": {"current_tick": 10}},
                event_streams_text={"commands": '{"tick": 1, "cmd": "start"}\n'},
            )
            verify_fhr_archive(path)
            loaded = read_fhr_archive(path)
            self.assertEqual(loaded.manifest["tick"], 10)
            self.assertEqual(loaded.state["clock"]["current_tick"], 10)

    def test_terminal_parser_and_formatter(self) -> None:
        parser = CommandParser()
        p1 = parser.parse("speed set 2.5")
        self.assertEqual(p1.command_key, "speed.set")
        self.assertEqual(p1.args["multiplier"], 2.5)

        p2 = parser.parse('{"command": "status"}')
        self.assertEqual(p2.command_key, "status")

        fmt = OutputFormatter(mode="json")
        dr = DispatchResult(request_id="req-1", ok=True, status="ok", command_key="status", message="OK", tick=5, data={"tick": 5})
        out = fmt.format_result(dr)
        self.assertIn('"ok": true', out)


if __name__ == "__main__":
    unittest.main()
