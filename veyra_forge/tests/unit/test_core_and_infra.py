"""Unit tests for core (clock, scheduler, rng, registry), configuration, and infrastructure graph."""

from __future__ import annotations

import unittest
import uuid
from types import SimpleNamespace

from veyra_forge.configuration.loader import load_config
from veyra_forge.configuration.schemas import ClockConfig
from veyra_forge.core.clock import ClockState, MasterClock
from veyra_forge.core.interfaces import (
    EntityIdentity,
    EntityType,
    RegistryIdentityError,
    SchedulingTimingError,
    SubsystemType,
)
from veyra_forge.core.registry import ObjectRegistry
from veyra_forge.core.rng import RNGManager
from veyra_forge.core.scheduler import ScheduleEntry, TickScheduler
from veyra_forge.infrastructure.connections import ConnectionType, ElectricalConnection
from veyra_forge.infrastructure.graph import ElectricalGraph
from veyra_forge.infrastructure.mcb import MCB, MCBConfig, MCBState
from veyra_forge.infrastructure.nodes import ElectricalNode, NodeType, PhaseAssignment


def _eid(human_id: str, etype: EntityType) -> EntityIdentity:
    return EntityIdentity(human_id=human_id, uuid=str(uuid.uuid4()), entity_type=etype)


class TestMasterClock(unittest.TestCase):
    def test_tick_lifecycle_pause_resume_and_step(self) -> None:
        clock = MasterClock(ClockConfig(tick_duration_ms=100, speed_multiplier=1.0))
        self.assertEqual(clock.state, ClockState.STOPPED)
        self.assertEqual(clock.tick, 0)

        clock.start()
        self.assertEqual(clock.state, ClockState.RUNNING)

        ctx1 = clock.prepare_next_tick("sim-1", "run-1")
        self.assertEqual(ctx1.tick, 1)
        clock.commit_tick(ctx1.tick, 1.0)
        self.assertEqual(clock.tick, 1)
        self.assertEqual(clock.sim_time_ms, 100)

        with self.assertRaises(SchedulingTimingError):
            clock.reconfigure_tick_duration(200)

        clock.pause()
        self.assertEqual(clock.state, ClockState.PAUSED)

        clock.request_single_step()
        ctx2 = clock.prepare_next_tick("sim-1", "run-1")
        self.assertEqual(ctx2.tick, 2)
        clock.commit_tick(ctx2.tick, 1.0)
        self.assertEqual(clock.tick, 2)

        ctx3 = clock.prepare_next_tick("sim-1", "run-1")
        self.assertEqual(ctx3.tick, 3)
        clock.abort_candidate_tick()
        self.assertEqual(clock.tick, 2)

        clock.set_speed(2.0)
        self.assertEqual(clock.speed_multiplier, 2.0)
        clock.reconfigure_tick_duration(200)
        self.assertEqual(clock.tick_duration_ms, 200)

        snap = clock.serialize_state()
        clock2 = MasterClock(ClockConfig())
        clock2.restore_state(snap)
        self.assertEqual(clock2.tick, 2)
        self.assertEqual(clock2.tick_duration_ms, 200)
        self.assertEqual(clock2.speed_multiplier, 2.0)


class TestTickScheduler(unittest.TestCase):
    def test_intervals_offsets_tiebreak_and_boundary_updates(self) -> None:
        sched = TickScheduler()
        sched.register(ScheduleEntry(component_id="comp_b", subsystem_type=SubsystemType.SENSOR, interval_ticks=2, phase_offset_ticks=0, priority=10))
        sched.register(ScheduleEntry(component_id="comp_a", subsystem_type=SubsystemType.SENSOR, interval_ticks=2, phase_offset_ticks=0, priority=10))
        sched.register(ScheduleEntry(component_id="comp_hi", subsystem_type=SubsystemType.SENSOR, interval_ticks=1, phase_offset_ticks=0, priority=1))
        sched.register(ScheduleEntry(component_id="comp_off", subsystem_type=SubsystemType.SENSOR, interval_ticks=3, phase_offset_ticks=1, priority=5))

        due_t1 = sched.get_due_components(SubsystemType.SENSOR, 1)
        self.assertEqual(due_t1, ["comp_hi", "comp_off"])

        due_t2 = sched.get_due_components(SubsystemType.SENSOR, 2)
        self.assertEqual(due_t2, ["comp_hi", "comp_a", "comp_b"])

        sched.queue_interval_change("comp_a", interval_ticks=4)
        self.assertEqual(sched.get_entry("comp_a").interval_ticks, 2)
        sched.apply_pending_updates(tick=3)
        self.assertEqual(sched.get_entry("comp_a").interval_ticks, 4)


class TestRNGManager(unittest.TestCase):
    def test_stream_isolation_and_snapshot_restore(self) -> None:
        rng1 = RNGManager(master_seed=12345)
        rng2 = RNGManager(master_seed=12345)

        s1_a = rng1.get_stream("sensor:A")
        s1_b = rng1.get_stream("sensor:B")
        s2_b = rng2.get_stream("sensor:B")

        for _ in range(50):
            s1_a.random()

        seq1 = [s1_b.random() for _ in range(10)]
        seq2 = [s2_b.random() for _ in range(10)]
        self.assertEqual(seq1, seq2)

        saved = rng1.serialize_state()
        expected_next = [s1_b.random() for _ in range(5)]

        rng_restored = RNGManager(master_seed=99999)
        rng_restored.restore_state(saved)
        actual_next = [rng_restored.get_stream("sensor:B").random() for _ in range(5)]
        self.assertEqual(expected_next, actual_next)


class TestObjectRegistry(unittest.TestCase):
    def test_id_format_non_reuse_relocation_and_integrity(self) -> None:
        reg = ObjectRegistry()
        r1_id = reg.allocate_id(EntityType.ROOM)
        self.assertEqual(r1_id.human_id, "R01")
        reg.register(SimpleNamespace(identity=r1_id), r1_id)

        r2_id = reg.allocate_id(EntityType.ROOM)
        self.assertEqual(r2_id.human_id, "R02")
        reg.register(SimpleNamespace(identity=r2_id), r2_id)

        c1_id = reg.allocate_id(EntityType.CIRCUIT, parent_uuid=r1_id.uuid)
        self.assertEqual(c1_id.human_id, "R01-C01")
        reg.register(SimpleNamespace(identity=c1_id, room_uuid=r1_id.uuid), c1_id)

        c2_id = reg.allocate_id(EntityType.CIRCUIT, parent_uuid=r2_id.uuid)
        self.assertEqual(c2_id.human_id, "R02-C01")
        reg.register(SimpleNamespace(identity=c2_id, room_uuid=r2_id.uuid), c2_id)

        a1_id = reg.allocate_id(EntityType.APPLIANCE, parent_uuid=c1_id.uuid)
        self.assertEqual(a1_id.human_id, "R01-C01-A01")
        a1_obj = SimpleNamespace(identity=a1_id)
        reg.register(a1_obj, a1_id)

        f1_id = reg.allocate_id(EntityType.FAULT)
        self.assertEqual(f1_id.human_id, "FLT-000001")

        orig_uuid = a1_id.uuid
        res = reg.relocate_appliance(orig_uuid, c2_id.uuid, str(uuid.uuid4()), tick=1)
        self.assertEqual(res.appliance_uuid, orig_uuid)
        self.assertEqual(res.old_human_id, "R01-C01-A01")
        self.assertEqual(res.new_human_id, "R02-C01-A01")
        self.assertIs(reg.get_by_uuid(orig_uuid), a1_obj)

        reg.remove(orig_uuid)
        next_c2_app_id = reg.allocate_id(EntityType.APPLIANCE, parent_uuid=c2_id.uuid)
        self.assertEqual(next_c2_app_id.human_id, "R02-C01-A02")

        bad_id = EntityIdentity(human_id="R01-C09", uuid=str(uuid.uuid4()), entity_type=EntityType.CIRCUIT, parent_uuid="non-existent-uuid")
        with self.assertRaises(RegistryIdentityError):
            reg.register(SimpleNamespace(identity=bad_id), bad_id)


class TestElectricalGraph(unittest.TestCase):
    def test_valid_radial_phase_mismatch_and_mcb_isolation(self) -> None:
        graph = ElectricalGraph()
        sup_id = _eid("SUP-01", EntityType.NODE)
        bus_id = _eid("DB01-BUS", EntityType.NODE)
        ckt_id = _eid("R01-C01-NODE", EntityType.NODE)
        mcb_id = _eid("MCB-R01-C01", EntityType.MCB)

        sup_node = ElectricalNode(sup_id, NodeType.SUPPLY_SOURCE, sup_id.uuid, PhaseAssignment.SINGLE_PHASE, 230.0)
        bus_node = ElectricalNode(bus_id, NodeType.DISTRIBUTION_BUS, bus_id.uuid, PhaseAssignment.SINGLE_PHASE, 230.0)
        ckt_node = ElectricalNode(ckt_id, NodeType.CIRCUIT_BUS, ckt_id.uuid, PhaseAssignment.SINGLE_PHASE, 230.0)

        mcb = MCB(mcb_id, MCBConfig(rated_current_a=16.0))
        e1 = ElectricalConnection(
            identity=_eid("EDGE-1", EntityType.CONNECTION),
            from_node_uuid=sup_id.uuid,
            to_node_uuid=bus_id.uuid,
            connection_type=ConnectionType.FEEDER_CABLE,
            phase_mapping={"L1": "L1"},
            resistance_ohm=0.05,
        )
        e2 = ElectricalConnection(
            identity=_eid("EDGE-2", EntityType.CONNECTION),
            from_node_uuid=bus_id.uuid,
            to_node_uuid=ckt_id.uuid,
            connection_type=ConnectionType.BREAKER_LINK,
            phase_mapping={"L1": "L1"},
            resistance_ohm=0.15,
            mcb_uuid=mcb_id.uuid,
        )
        graph.add_node(sup_node)
        graph.add_node(bus_node)
        graph.add_node(ckt_node)
        graph.add_connection(e1)
        graph.add_connection(e2)

        vr = graph.validate_topology({mcb_id.uuid: mcb})
        self.assertTrue(vr.valid, vr.errors)

        view_closed = graph.build_solver_view({mcb_id.uuid: mcb}, {}, {"L1": True})
        self.assertIn(ckt_id.uuid, view_closed.reachable_nodes_by_phase["L1"])

        mcb.runtime_state.state = MCBState.MANUALLY_OPEN
        view_open = graph.build_solver_view({mcb_id.uuid: mcb}, {}, {"L1": True})
        self.assertNotIn(ckt_id.uuid, view_open.reachable_nodes_by_phase["L1"])

        bad_id = _eid("R01-C02-NODE", EntityType.NODE)
        bad_node = ElectricalNode(bad_id, NodeType.CIRCUIT_BUS, bad_id.uuid, PhaseAssignment.THREE_PHASE_L2, 230.0)
        bad_edge = ElectricalConnection(
            identity=_eid("EDGE-BAD", EntityType.CONNECTION),
            from_node_uuid=bus_id.uuid,
            to_node_uuid=bad_id.uuid,
            connection_type=ConnectionType.CIRCUIT_CABLE,
            phase_mapping={"L2": "L2"},
            resistance_ohm=0.15,
        )
        graph.add_node(bad_node)
        graph.add_connection(bad_edge)
        vr_bad = graph.validate_topology({mcb_id.uuid: mcb})
        self.assertFalse(vr_bad.valid)

    def test_defaults_configuration_loads_cleanly(self) -> None:
        cfg = load_config()
        self.assertEqual(cfg.clock.tick_duration_ms, 100)
        self.assertEqual(len(cfg.infrastructure["rooms"]), 1)
        self.assertEqual(len(cfg.appliances), 1)


if __name__ == "__main__":
    unittest.main()
