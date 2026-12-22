"""Air fryer plugin with rapid convection fan, coiled element, basket interlock, and PID-like temperature control."""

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



class AirFryerAppliance(BaseAppliance):
    PLUGIN_TYPE = "air_fryer"
    MODEL_VERSION = "1.0.0"

    @classmethod
    def get_config_schema(cls) -> dict[str, dict[str, Any]]:
        return {
            "rated_power_w": {"type": "float", "default": 1700.0, "min": 800.0, "max": 2400.0},
            "fan_power_w": {"type": "float", "default": 45.0, "min": 15.0, "max": 120.0},
            "basket_thermal_mass_j_per_k": {"type": "float", "default": 1100.0, "min": 300.0},
        }

    @classmethod
    def get_actuator_definitions(cls) -> list[ActuatorSpec]:
        return [
            ActuatorSpec("cook_enable", ActuatorConfig(ActuatorType.RELAY_SWITCH, "bool", allowed_states=[False, True], initial_value=False)),
            ActuatorSpec("temp_setpoint", ActuatorConfig(ActuatorType.SETPOINT, "°C", min_value=80.0, max_value=210.0, initial_value=190.0)),
            ActuatorSpec("basket_closed", ActuatorConfig(ActuatorType.RELAY_SWITCH, "bool", allowed_states=[False, True], initial_value=True)),
        ]

    @classmethod
    def get_sensor_definitions(cls) -> list[SensorSpec]:
        return [
            SensorSpec("basket_temp", "temperature", "basket_temp_c", "°C", 5, SensorProfileConfig(resolution=0.2, noise_std_dev=0.15)),
            SensorSpec("current", "current", "current_a", "A", 1, SensorProfileConfig(resolution=0.01, noise_std_dev=0.02)),
            SensorSpec("power", "power", "active_power_w", "W", 1, SensorProfileConfig(resolution=0.1, noise_std_dev=0.3)),
        ]

    def initialize_state(self, config: dict[str, Any]) -> None:
        self.internal_state = {"basket_temp_c": 22.0, "element_on": False}

    def compute_electrical_load(self, active_faults: list[Any]) -> ElectricalLoadDemand:
        fault_load = _check_electrical_faults(self, active_faults)
        if fault_load is not None:
            return fault_load
        en = bool(self.actuators["cook_enable"].state.current_value) if "cook_enable" in self.actuators else False
        closed = bool(self.actuators["basket_closed"].state.current_value) if "basket_closed" in self.actuators else True
        if not en or not closed:
            return ElectricalLoadDemand(self.identity.uuid, self.terminal_node_uuid, self.phase_config, LoadModelType.OFF_OPEN)
        p = float(self.operating_params["fan_power_w"]) + (
            float(self.operating_params["rated_power_w"]) if self.internal_state["element_on"] else 0.0
        )
        return ElectricalLoadDemand(self.identity.uuid, self.terminal_node_uuid, self.phase_config, LoadModelType.CONSTANT_POWER, active_power_w=p, power_factor=0.98)

    def step_physics(self, dt_seconds: float, electrical_cond: TerminalElectricalCondition, room_env: RoomEnvironmentReadView, active_faults: list[Any]) -> RoomThermalEffect:
        self.last_electrical_condition = electrical_cond
        self.last_room_temp_c = room_env.temperature_c
        sp = float(self.actuators["temp_setpoint"].state.current_value) if "temp_setpoint" in self.actuators else 190.0
        t_b = float(self.internal_state["basket_temp_c"])
        if t_b <= sp - 3.0:
            self.internal_state["element_on"] = True
        elif t_b >= sp + 2.0:
            self.internal_state["element_on"] = False
        p_in = electrical_cond.active_power_w * 0.9 if electrical_cond.is_energized else 0.0
        q_loss = 6.5 * (t_b - room_env.temperature_c)
        t_b = max(room_env.temperature_c, min(230.0, t_b + ((p_in - q_loss) * dt_seconds) / float(self.operating_params["basket_thermal_mass_j_per_k"])))
        self.internal_state["basket_temp_c"] = round(t_b, 2)
        return RoomThermalEffect(thermal_power_w=q_loss)
