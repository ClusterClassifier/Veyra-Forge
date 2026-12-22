"""Verification tests for all 15 new appliance plugins and 7 hardware sensor families."""

from __future__ import annotations

import unittest
import uuid

from veyra_forge.actuators.base import BaseActuator
from veyra_forge.appliances.registry import AppliancePluginRegistry
from veyra_forge.core.interfaces import EntityIdentity, EntityType, TickContext, utc_now_iso
from veyra_forge.core.rng import DeterministicRNGStream
from veyra_forge.electrical.loads import TerminalElectricalCondition
from veyra_forge.infrastructure.nodes import PhaseAssignment
from veyra_forge.infrastructure.rooms import RoomEnvironmentReadView
from veyra_forge.sensors.hardware import (
    ACS712CurrentSensor,
    BH1750LightSensor,
    DHT22Sensor,
    LDRLightSensor,
    MQ2GasSensor,
    MQ135AirQualitySensor,
    MagneticReedSwitchSensor,
    SCT013CurrentSensor,
    SHT31Sensor,
    SHT40Sensor,
    ZMPT101BVoltageSensor,
    create_hardware_sensor,
)
from veyra_forge.sensors.measurement import MeasurementQuality

NEW_APPLIANCE_TYPES = [
    "electric_geyser",
    "electric_kettle",
    "washing_machine",
    "microwave_oven",
    "clothes_dryer",
    "dishwasher",
    "electric_oven",
    "vacuum_cleaner",
    "induction_cooktop",
    "hair_dryer",
    "electric_iron",
    "toaster_oven",
    "pool_pump",
    "electric_fireplace",
    "air_fryer",
]


def _make_identity(human_id: str, entity_type: EntityType, version: str = "1.0.0") -> EntityIdentity:
    return EntityIdentity(
        human_id=human_id,
        uuid=str(uuid.uuid5(uuid.NAMESPACE_DNS, f"{entity_type.value}:{human_id}")),
        entity_type=entity_type,
        model_version=version,
    )


class TestNewPluginsAndHardwareSensors(unittest.TestCase):
    def test_all_15_appliances_auto_discovered_and_step_cleanly(self):
        reg = AppliancePluginRegistry()
        discovered = reg.discover_builtin_plugins()
        for ptype in NEW_APPLIANCE_TYPES:
            self.assertIn(ptype, discovered, f"Missing auto-discovered plugin: {ptype}")

            ident = _make_identity(f"R01-C01-{ptype[:3].upper()}", EntityType.APPLIANCE, "1.0.0")
            app, act_specs, sens_specs = reg.create_instance(
                appliance_type=ptype,
                identity=ident,
                room_uuid="room-1",
                circuit_uuid="circ-1",
                terminal_node_uuid="node-1",
                phase_config=PhaseAssignment.SINGLE_PHASE,
                config={},
            )
            self.assertGreaterEqual(len(act_specs), 1)
            self.assertGreaterEqual(len(sens_specs), 2)

            # Attach actuators and turn primary ones ON
            for idx, aspec in enumerate(act_specs, start=1):
                aid = _make_identity(f"{ident.human_id}-X{idx:02d}", EntityType.ACTUATOR, "1.0.0")
                act = BaseActuator(
                    identity=aid,
                    parent_id=ident.human_id,
                    parent_uuid=ident.uuid,
                    role_name=aspec.role_name,
                    config=aspec.config,
                )
                if aspec.config.allowed_states:
                    act.state.current_value = aspec.config.allowed_states[-1]
                elif aspec.config.max_value is not None:
                    act.state.current_value = aspec.config.max_value
                app.actuators[aspec.role_name] = act

            room_env = RoomEnvironmentReadView(
                room_id="R01",
                room_uuid="room-1",
                temperature_c=22.0,
                humidity_pct=50.0,
                ambient_temperature_c=20.0,
                door_open=False,
            )

            # Step 5 ticks
            for _ in range(5):
                load = app.compute_electrical_load([])
                cond = TerminalElectricalCondition(
                    appliance_uuid=ident.uuid,
                    is_energized=True,
                    terminal_voltage_v={"L1": 230.0},
                    current_a={"L1": load.active_power_w / 230.0},
                    active_power_w=load.active_power_w,
                    reactive_power_var=0.0,
                    apparent_power_va=load.active_power_w,
                    power_factor=load.power_factor,
                    frequency_hz=50.0,
                )
                eff = app.step_physics(1.0, cond, room_env, [])
                self.assertIsNotNone(eff)

            # Serialize / restore roundtrip
            snap = app.serialize_state()
            app.restore_state(snap)

    def test_all_7_hardware_sensor_families(self):
        rng = DeterministicRNGStream("test.hw.sensors", 42)
        ctx = TickContext(
            simulation_id="SIM-1",
            run_id="RUN-1",
            tick=1,
            sim_time_ms=100,
            dt_seconds=1.0,
            wall_time_iso=utc_now_iso(),
        )
        def _id(name: str):
            return _make_identity(name, EntityType.SENSOR, "1.0.0")

        ct = SCT013CurrentSensor(identity=_id("S-CT"), parent_id="R01-C01", parent_uuid="u1", rng_stream=rng)
        m_ct = ct.sample(12.5, ctx, [])
        self.assertGreater(m_ct.value, 10.0)
        self.assertGreater(ct.last_burden_voltage_v, 0.0)

        hall = ACS712CurrentSensor(identity=_id("S-HALL"), parent_id="R01-C01", parent_uuid="u1", variant="30A", rng_stream=rng)
        m_h = hall.sample(10.0, ctx, [])
        self.assertGreater(hall.last_output_voltage_v, 2.5)
        self.assertIsNotNone(m_h.value)

        zmpt = ZMPT101BVoltageSensor(identity=_id("S-V"), parent_id="SUP-01", parent_uuid="u1", rng_stream=rng)
        m_v = zmpt.sample(230.0, ctx, [])
        self.assertAlmostEqual(m_v.value, 230.0, delta=5.0)

        for cls in (DHT22Sensor, SHT31Sensor, SHT40Sensor):
            s = cls(identity=_id(f"S-{cls.__name__}"), parent_id="R01", parent_uuid="u1", rng_stream=rng)
            self.assertIsNotNone(s.sample(24.0, ctx, []).value)

        bh = BH1750LightSensor(identity=_id("S-BH"), parent_id="R01", parent_uuid="u1", rng_stream=rng)
        self.assertGreater(bh.sample(350.0, ctx, []).value, 300.0)
        ldr = LDRLightSensor(identity=_id("S-LDR"), parent_id="R01", parent_uuid="u1", rng_stream=rng)
        ldr.sample(350.0, ctx, [])
        self.assertGreater(ldr.last_divider_voltage_v, 0.0)

        reed = MagneticReedSwitchSensor(identity=_id("S-REED"), parent_id="R01", parent_uuid="u1", rng_stream=rng)
        m_r = reed.sample(True, ctx, [])
        self.assertTrue(m_r.value)
        self.assertTrue(reed.last_gpio_high)

        mq2 = create_hardware_sensor("mq2", identity=_id("S-MQ2"), parent_id="R01", parent_uuid="u1", rng_stream=rng, warmup_seconds=20.0)
        m_cold = mq2.sample(50.0, ctx, [])
        self.assertEqual(m_cold.quality, MeasurementQuality.DEGRADED)
        # Warm up past 20s
        for _ in range(3):
            m_warm = mq2.sample(50.0, ctx, [])
        self.assertTrue(mq2.is_warmed_up)
        self.assertEqual(m_warm.quality, MeasurementQuality.GOOD)

        mq135 = MQ135AirQualitySensor(identity=_id("S-MQ135"), parent_id="R01", parent_uuid="u1", rng_stream=rng)
        self.assertIsNotNone(mq135.sample(420.0, ctx, []).value)


if __name__ == "__main__":
    unittest.main()
