"""Hair dryer plugin with coupled blower fan + nichrome coil and airflow thermal fuse protection."""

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



class HairDryerAppliance(BaseAppliance):
    PLUGIN_TYPE = "hair_dryer"
    MODEL_VERSION = "1.0.0"

    @classmethod
    def get_config_schema(cls) -> dict[str, dict[str, Any]]:
        return {
            "heater_power_w": {"type": "float", "default": 1800.0, "min": 600.0, "max": 2400.0},
            "fan_power_w": {"type": "float", "default": 120.0, "min": 30.0, "max": 300.0},
            "nominal_voltage_v": {"type": "float", "default": 230.0, "min": 100.0, "max": 260.0},
            "cutoff_temp_c": {"type": "float", "default": 135.0, "min": 90.0, "max": 180.0},
        }

    @classmethod
    def get_actuator_definitions(cls) -> list[ActuatorSpec]:
        return [
            ActuatorSpec("fan_speed", ActuatorConfig(ActuatorType.MOTOR_SPEED, "fraction", min_value=0.0, max_value=1.0, initial_value=0.0)),
            ActuatorSpec("heat_level", ActuatorConfig(ActuatorType.HEATING_ELEMENT, "fraction", min_value=0.0, max_value=1.0, initial_value=0.0)),
        ]

    @classmethod
    def get_sensor_definitions(cls) -> list[SensorSpec]:
        return [
            SensorSpec("nozzle_temp", "temperature", "nozzle_temp_c", "°C", 5, SensorProfileConfig(resolution=0.1, noise_std_dev=0.2)),
            SensorSpec("current", "current", "current_a", "A", 1, SensorProfileConfig(resolution=0.01, noise_std_dev=0.02)),
            SensorSpec("power", "power", "active_power_w", "W", 1, SensorProfileConfig(resolution=0.1, noise_std_dev=0.3)),
        ]

    def initialize_state(self, config: dict[str, Any]) -> None:
        self.internal_state = {"nozzle_temp_c": 22.0, "thermal_cutoff": False}

    def compute_electrical_load(self, active_faults: list[Any]) -> ElectricalLoadDemand:
        fault_load = _check_electrical_faults(self, active_faults)
        if fault_load is not None:
            return fault_load
        fan = float(self.actuators["fan_speed"].state.current_value) if "fan_speed" in self.actuators else 0.0
        heat = float(self.actuators["heat_level"].state.current_value) if "heat_level" in self.actuators else 0.0
        if fan <= 1e-4:
            return ElectricalLoadDemand(self.identity.uuid, self.terminal_node_uuid, self.phase_config, LoadModelType.OFF_OPEN)
        p_h = 0.0 if self.internal_state["thermal_cutoff"] else float(self.operating_params["heater_power_w"]) * heat
        p = p_h + float(self.operating_params["fan_power_w"]) * fan
        return ElectricalLoadDemand(self.identity.uuid, self.terminal_node_uuid, self.phase_config, LoadModelType.CONSTANT_POWER, active_power_w=p, power_factor=0.98)

    def step_physics(self, dt_seconds: float, electrical_cond: TerminalElectricalCondition, room_env: RoomEnvironmentReadView, active_faults: list[Any]) -> RoomThermalEffect:
        self.last_electrical_condition = electrical_cond
        self.last_room_temp_c = room_env.temperature_c
        fan = float(self.actuators["fan_speed"].state.current_value) if "fan_speed" in self.actuators else 0.0
        t_n = float(self.internal_state["nozzle_temp_c"])
        p_in = electrical_cond.active_power_w if electrical_cond.is_energized else 0.0
        airflow_h = 5.0 + 28.0 * fan
        q_out = airflow_h * (t_n - room_env.temperature_c)
        t_n = max(room_env.temperature_c, min(180.0, t_n + ((p_in - q_out) * dt_seconds) / 250.0))
        cut = float(self.operating_params["cutoff_temp_c"])
        if t_n >= cut:
            self.internal_state["thermal_cutoff"] = True
        elif t_n <= cut - 20.0:
            self.internal_state["thermal_cutoff"] = False
        self.internal_state["nozzle_temp_c"] = round(t_n, 2)
        return RoomThermalEffect(thermal_power_w=q_out)
