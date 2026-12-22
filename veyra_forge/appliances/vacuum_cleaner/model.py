"""Vacuum cleaner plugin with universal motor, variable suction speed, startup surge, and thermal cutoff."""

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



class VacuumCleanerAppliance(BaseAppliance):
    PLUGIN_TYPE = "vacuum_cleaner"
    MODEL_VERSION = "1.0.0"

    @classmethod
    def get_config_schema(cls) -> dict[str, dict[str, Any]]:
        return {
            "rated_power_w": {"type": "float", "default": 1400.0, "min": 300.0, "max": 2400.0},
            "power_factor": {"type": "float", "default": 0.92, "min": 0.7, "max": 1.0},
            "max_motor_temp_c": {"type": "float", "default": 105.0, "min": 70.0, "max": 140.0},
        }

    @classmethod
    def get_actuator_definitions(cls) -> list[ActuatorSpec]:
        return [
            ActuatorSpec("suction_speed", ActuatorConfig(ActuatorType.MOTOR_SPEED, "fraction", min_value=0.0, max_value=1.0, max_ramp_rate_per_sec=2.0, initial_value=0.0)),
        ]

    @classmethod
    def get_sensor_definitions(cls) -> list[SensorSpec]:
        return [
            SensorSpec("motor_temp", "temperature", "motor_temp_c", "°C", 5, SensorProfileConfig(resolution=0.1, noise_std_dev=0.1)),
            SensorSpec("current", "current", "current_a", "A", 1, SensorProfileConfig(resolution=0.01, noise_std_dev=0.02)),
            SensorSpec("power", "power", "active_power_w", "W", 1, SensorProfileConfig(resolution=0.1, noise_std_dev=0.4)),
        ]

    def initialize_state(self, config: dict[str, Any]) -> None:
        self.internal_state = {"motor_temp_c": 22.0, "thermal_cutoff": False, "startup_ticks_remaining": 0}

    def compute_electrical_load(self, active_faults: list[Any]) -> ElectricalLoadDemand:
        fault_load = _check_electrical_faults(self, active_faults)
        if fault_load is not None:
            return fault_load
        act = self.actuators.get("suction_speed")
        spd = float(act.state.current_value) if act else 0.0
        if spd <= 1e-4 or self.internal_state["thermal_cutoff"]:
            return ElectricalLoadDemand(self.identity.uuid, self.terminal_node_uuid, self.phase_config, LoadModelType.OFF_OPEN)
        jam = 1.7 if any(f.fault_type == "mechanical_jam" for f in active_faults) else 1.0
        surge = 1.4 if int(self.internal_state["startup_ticks_remaining"]) > 0 else 1.0
        p = float(self.operating_params["rated_power_w"]) * (0.25 + 0.75 * (spd ** 1.5)) * jam * surge
        return ElectricalLoadDemand(
            self.identity.uuid, self.terminal_node_uuid, self.phase_config,
            LoadModelType.CONSTANT_POWER, active_power_w=p, power_factor=float(self.operating_params["power_factor"]),
        )

    def step_physics(self, dt_seconds: float, electrical_cond: TerminalElectricalCondition, room_env: RoomEnvironmentReadView, active_faults: list[Any]) -> RoomThermalEffect:
        self.last_electrical_condition = electrical_cond
        self.last_room_temp_c = room_env.temperature_c
        act = self.actuators.get("suction_speed")
        spd = float(act.state.current_value) if act else 0.0
        if spd > 0.05 and int(self.internal_state["startup_ticks_remaining"]) == 0 and float(self.internal_state["motor_temp_c"]) < 25.0:
            self.internal_state["startup_ticks_remaining"] = 2
        elif int(self.internal_state["startup_ticks_remaining"]) > 0:
            self.internal_state["startup_ticks_remaining"] = int(self.internal_state["startup_ticks_remaining"]) - 1

        t_m = float(self.internal_state["motor_temp_c"])
        p_in = electrical_cond.active_power_w if electrical_cond.is_energized else 0.0
        q_cool = (12.0 + 18.0 * spd) * (t_m - room_env.temperature_c)
        t_m = max(room_env.temperature_c, min(140.0, t_m + ((p_in * 0.35 - q_cool) * dt_seconds) / 1500.0))
        max_t = float(self.operating_params["max_motor_temp_c"])
        if t_m >= max_t:
            self.internal_state["thermal_cutoff"] = True
        elif t_m <= max_t - 15.0:
            self.internal_state["thermal_cutoff"] = False
        self.internal_state["motor_temp_c"] = round(t_m, 2)
        return RoomThermalEffect(thermal_power_w=p_in * 0.85)
