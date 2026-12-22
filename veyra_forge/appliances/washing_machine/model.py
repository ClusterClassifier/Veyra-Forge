"""Washing machine plugin with multi-stage cycle (FILL/HEAT/WASH/RINSE/SPIN), drum motor, and water heater."""

from __future__ import annotations

from typing import Any

from veyra_forge.actuators.base import ActuatorConfig, ActuatorType
from veyra_forge.appliances.base import ActuatorSpec, BaseAppliance, SensorSpec
from veyra_forge.electrical.loads import ElectricalLoadDemand, LoadModelType, TerminalElectricalCondition
from veyra_forge.infrastructure.rooms import RoomEnvironmentReadView, RoomThermalEffect
from veyra_forge.sensors.profiles import SensorProfileConfig


def _check_electrical_faults(appliance, active_faults):
    for fctx in active_faults:
        if fctx.fault_type == "internal_short":
            r_short = max(0.01, float(fctx.parameters.get("fault_resistance_ohm", 0.25)))
            return ElectricalLoadDemand(
                appliance_uuid=appliance.identity.uuid,
                terminal_node_uuid=appliance.terminal_node_uuid,
                phase_config=appliance.phase_config,
                load_type=LoadModelType.ABNORMAL_SHORT,
                equivalent_resistance_ohm=r_short,
                power_factor=1.0,
            )
        if fctx.fault_type == "internal_open":
            return ElectricalLoadDemand(
                appliance_uuid=appliance.identity.uuid,
                terminal_node_uuid=appliance.terminal_node_uuid,
                phase_config=appliance.phase_config,
                load_type=LoadModelType.OFF_OPEN,
            )
    return None



class WashingMachineAppliance(BaseAppliance):
    PLUGIN_TYPE = "washing_machine"
    MODEL_VERSION = "1.0.0"

    @classmethod
    def get_config_schema(cls) -> dict[str, dict[str, Any]]:
        return {
            "heater_power_w": {"type": "float", "default": 1800.0, "min": 500.0, "max": 3000.0},
            "motor_wash_power_w": {"type": "float", "default": 280.0, "min": 80.0, "max": 800.0},
            "motor_spin_power_w": {"type": "float", "default": 550.0, "min": 150.0, "max": 1200.0},
            "target_wash_temp_c": {"type": "float", "default": 40.0, "min": 20.0, "max": 90.0},
            "max_spin_rpm": {"type": "float", "default": 1200.0, "min": 400.0, "max": 1800.0},
        }

    @classmethod
    def get_actuator_definitions(cls) -> list[ActuatorSpec]:
        return [
            ActuatorSpec("cycle_start", ActuatorConfig(ActuatorType.RELAY_SWITCH, "bool", allowed_states=[False, True], initial_value=False)),
            ActuatorSpec("wash_temp_setpoint", ActuatorConfig(ActuatorType.SETPOINT, "°C", min_value=20.0, max_value=90.0, initial_value=40.0)),
            ActuatorSpec("door_latch", ActuatorConfig(ActuatorType.RELAY_SWITCH, "bool", allowed_states=[False, True], initial_value=True)),
        ]

    @classmethod
    def get_sensor_definitions(cls) -> list[SensorSpec]:
        return [
            SensorSpec("water_temp", "temperature", "water_temp_c", "°C", 10, SensorProfileConfig(resolution=0.1, noise_std_dev=0.1)),
            SensorSpec("drum_rpm", "speed", "drum_rpm", "rpm", 5, SensorProfileConfig(resolution=1.0, noise_std_dev=2.0)),
            SensorSpec("current", "current", "current_a", "A", 1, SensorProfileConfig(resolution=0.01, noise_std_dev=0.03)),
            SensorSpec("power", "power", "active_power_w", "W", 1, SensorProfileConfig(resolution=0.1, noise_std_dev=0.5)),
        ]

    def initialize_state(self, config: dict[str, Any]) -> None:
        self.internal_state = {
            "stage": "IDLE",
            "stage_elapsed_s": 0.0,
            "water_temp_c": 20.0,
            "drum_rpm": 0.0,
        }

    def compute_electrical_load(self, active_faults: list[Any]) -> ElectricalLoadDemand:
        fault_load = _check_electrical_faults(self, active_faults)
        if fault_load is not None:
            return fault_load

        start_sw = self.actuators.get("cycle_start")
        latch = self.actuators.get("door_latch")
        if not (start_sw and bool(start_sw.state.current_value)) or not (latch and bool(latch.state.current_value)):
            return ElectricalLoadDemand(self.identity.uuid, self.terminal_node_uuid, self.phase_config, LoadModelType.OFF_OPEN)

        stage = self.internal_state["stage"]
        if stage in ("IDLE", "COMPLETE"):
            return ElectricalLoadDemand(self.identity.uuid, self.terminal_node_uuid, self.phase_config, LoadModelType.OFF_OPEN)

        jam_mult = 2.0 if any(f.fault_type == "mechanical_jam" for f in active_faults) else 1.0
        if stage == "FILL":
            p, pf = 25.0, 0.90
        elif stage == "HEAT":
            p, pf = float(self.operating_params["heater_power_w"]) + 120.0, 0.98
        elif stage == "WASH":
            p, pf = float(self.operating_params["motor_wash_power_w"]) * jam_mult, 0.82
        elif stage == "RINSE":
            p, pf = float(self.operating_params["motor_wash_power_w"]) * 0.85 * jam_mult, 0.82
        else:  # SPIN
            p, pf = float(self.operating_params["motor_spin_power_w"]) * jam_mult, 0.80

        return ElectricalLoadDemand(
            self.identity.uuid, self.terminal_node_uuid, self.phase_config,
            LoadModelType.CONSTANT_POWER, active_power_w=p, power_factor=pf,
        )

    def step_physics(self, dt_seconds: float, electrical_cond: TerminalElectricalCondition, room_env: RoomEnvironmentReadView, active_faults: list[Any]) -> RoomThermalEffect:
        self.last_electrical_condition = electrical_cond
        self.last_room_temp_c = room_env.temperature_c

        start_sw = self.actuators.get("cycle_start")
        sp_act = self.actuators.get("wash_temp_setpoint")
        target_t = float(sp_act.state.current_value) if sp_act else float(self.operating_params["target_wash_temp_c"])

        if not (start_sw and bool(start_sw.state.current_value)):
            self.internal_state["stage"] = "IDLE"
            self.internal_state["stage_elapsed_s"] = 0.0
            self.internal_state["drum_rpm"] = 0.0
            return RoomThermalEffect(thermal_power_w=0.0)

        if self.internal_state["stage"] == "IDLE":
            self.internal_state["stage"] = "FILL"
            self.internal_state["stage_elapsed_s"] = 0.0

        if not electrical_cond.is_energized:
            self.internal_state["drum_rpm"] = max(0.0, float(self.internal_state["drum_rpm"]) - 200.0 * dt_seconds)
            return RoomThermalEffect(thermal_power_w=0.0)

        stage = self.internal_state["stage"]
        elapsed = float(self.internal_state["stage_elapsed_s"]) + dt_seconds
        t_w = float(self.internal_state["water_temp_c"])

        if stage == "FILL":
            self.internal_state["drum_rpm"] = 0.0
            if elapsed >= 60.0:
                stage, elapsed = "HEAT", 0.0
        elif stage == "HEAT":
            self.internal_state["drum_rpm"] = 35.0
            t_w += (float(self.operating_params["heater_power_w"]) * 0.9 * dt_seconds) / (15.0 * 4186.0)
            if t_w >= target_t:
                stage, elapsed = "WASH", 0.0
        elif stage == "WASH":
            self.internal_state["drum_rpm"] = 50.0
            if elapsed >= 900.0:
                stage, elapsed = "RINSE", 0.0
        elif stage == "RINSE":
            self.internal_state["drum_rpm"] = 60.0
            t_w = max(20.0, t_w - 0.05 * dt_seconds)
            if elapsed >= 300.0:
                stage, elapsed = "SPIN", 0.0
        elif stage == "SPIN":
            self.internal_state["drum_rpm"] = float(self.operating_params["max_spin_rpm"])
            if elapsed >= 300.0:
                stage, elapsed = "COMPLETE", 0.0
                self.internal_state["drum_rpm"] = 0.0

        self.internal_state["stage"] = stage
        self.internal_state["stage_elapsed_s"] = round(elapsed, 2)
        self.internal_state["water_temp_c"] = round(t_w, 2)
        return RoomThermalEffect(thermal_power_w=electrical_cond.active_power_w * 0.15)
