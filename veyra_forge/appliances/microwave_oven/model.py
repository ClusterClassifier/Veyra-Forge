"""Microwave oven plugin with magnetron RF power, door interlock, cavity food heating, and timer."""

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



class MicrowaveOvenAppliance(BaseAppliance):
    PLUGIN_TYPE = "microwave_oven"
    MODEL_VERSION = "1.0.0"

    @classmethod
    def get_config_schema(cls) -> dict[str, dict[str, Any]]:
        return {
            "input_power_w": {"type": "float", "default": 1450.0, "min": 600.0, "max": 2500.0},
            "rf_efficiency": {"type": "float", "default": 0.65, "min": 0.4, "max": 0.85},
            "power_factor": {"type": "float", "default": 0.85, "min": 0.6, "max": 1.0},
            "load_thermal_mass_j_per_k": {"type": "float", "default": 1500.0, "min": 200.0},
        }

    @classmethod
    def get_actuator_definitions(cls) -> list[ActuatorSpec]:
        return [
            ActuatorSpec("power_level", ActuatorConfig(ActuatorType.CONTINUOUS_LEVEL, "fraction", min_value=0.0, max_value=1.0, initial_value=0.0)),
            ActuatorSpec("door_open", ActuatorConfig(ActuatorType.RELAY_SWITCH, "bool", allowed_states=[False, True], initial_value=False)),
        ]

    @classmethod
    def get_sensor_definitions(cls) -> list[SensorSpec]:
        return [
            SensorSpec("cavity_temp", "temperature", "cavity_temp_c", "°C", 5, SensorProfileConfig(resolution=0.1, noise_std_dev=0.1)),
            SensorSpec("door_interlock", "door_state", "door_open", "bool", 1, SensorProfileConfig()),
            SensorSpec("current", "current", "current_a", "A", 1, SensorProfileConfig(resolution=0.01, noise_std_dev=0.02)),
            SensorSpec("power", "power", "active_power_w", "W", 1, SensorProfileConfig(resolution=0.1, noise_std_dev=0.5)),
        ]

    def initialize_state(self, config: dict[str, Any]) -> None:
        self.internal_state = {"cavity_temp_c": 22.0, "door_open": False, "magnetron_active": False}

    def compute_electrical_load(self, active_faults: list[Any]) -> ElectricalLoadDemand:
        fault_load = _check_electrical_faults(self, active_faults)
        if fault_load is not None:
            return fault_load
        lvl_act = self.actuators.get("power_level")
        door_act = self.actuators.get("door_open")
        door_open = bool(door_act.state.current_value) if door_act else False
        level = float(lvl_act.state.current_value) if lvl_act else 0.0
        self.internal_state["door_open"] = door_open
        if door_open or level <= 1e-4:
            self.internal_state["magnetron_active"] = False
            return ElectricalLoadDemand(self.identity.uuid, self.terminal_node_uuid, self.phase_config, LoadModelType.OFF_OPEN)
        self.internal_state["magnetron_active"] = True
        p_in = float(self.operating_params["input_power_w"]) * level + 35.0
        return ElectricalLoadDemand(
            self.identity.uuid, self.terminal_node_uuid, self.phase_config,
            LoadModelType.CONSTANT_POWER, active_power_w=p_in, power_factor=float(self.operating_params["power_factor"]),
        )

    def step_physics(self, dt_seconds: float, electrical_cond: TerminalElectricalCondition, room_env: RoomEnvironmentReadView, active_faults: list[Any]) -> RoomThermalEffect:
        self.last_electrical_condition = electrical_cond
        self.last_room_temp_c = room_env.temperature_c
        t_cav = float(self.internal_state["cavity_temp_c"])
        eff = float(self.operating_params["rf_efficiency"])
        p_rf = electrical_cond.active_power_w * eff if electrical_cond.is_energized else 0.0
        q_waste = electrical_cond.active_power_w * (1.0 - eff) if electrical_cond.is_energized else 0.0
        q_cool = 6.0 * (t_cav - room_env.temperature_c)
        t_cav = max(room_env.temperature_c, min(110.0, t_cav + ((p_rf - q_cool) * dt_seconds) / float(self.operating_params["load_thermal_mass_j_per_k"])))
        self.internal_state["cavity_temp_c"] = round(t_cav, 2)
        return RoomThermalEffect(thermal_power_w=q_waste + q_cool * 0.5)
