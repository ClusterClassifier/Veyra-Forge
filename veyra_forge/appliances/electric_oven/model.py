"""Electric oven / stove plugin with insulated cavity thermal mass, thermostat hysteresis, and door heat loss."""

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



class ElectricOvenAppliance(BaseAppliance):
    PLUGIN_TYPE = "electric_oven"
    MODEL_VERSION = "1.0.0"

    @classmethod
    def get_config_schema(cls) -> dict[str, dict[str, Any]]:
        return {
            "rated_power_w": {"type": "float", "default": 3200.0, "min": 1200.0, "max": 8000.0},
            "nominal_voltage_v": {"type": "float", "default": 230.0, "min": 110.0, "max": 480.0},
            "cavity_thermal_mass_j_per_k": {"type": "float", "default": 12000.0, "min": 2000.0},
            "insulation_ua_w_per_k": {"type": "float", "default": 2.8, "min": 0.5, "max": 15.0},
        }

    @classmethod
    def get_actuator_definitions(cls) -> list[ActuatorSpec]:
        return [
            ActuatorSpec("oven_enable", ActuatorConfig(ActuatorType.RELAY_SWITCH, "bool", allowed_states=[False, True], initial_value=False)),
            ActuatorSpec("temp_setpoint", ActuatorConfig(ActuatorType.SETPOINT, "°C", min_value=50.0, max_value=260.0, initial_value=180.0)),
            ActuatorSpec("door_open", ActuatorConfig(ActuatorType.RELAY_SWITCH, "bool", allowed_states=[False, True], initial_value=False)),
        ]

    @classmethod
    def get_sensor_definitions(cls) -> list[SensorSpec]:
        return [
            SensorSpec("cavity_temp", "temperature", "cavity_temp_c", "°C", 5, SensorProfileConfig(resolution=0.5, noise_std_dev=0.2)),
            SensorSpec("current", "current", "current_a", "A", 1, SensorProfileConfig(resolution=0.01, noise_std_dev=0.03)),
            SensorSpec("power", "power", "active_power_w", "W", 1, SensorProfileConfig(resolution=0.1, noise_std_dev=0.5)),
        ]

    def initialize_state(self, config: dict[str, Any]) -> None:
        self.internal_state = {"cavity_temp_c": 22.0, "element_on": False}

    def compute_electrical_load(self, active_faults: list[Any]) -> ElectricalLoadDemand:
        fault_load = _check_electrical_faults(self, active_faults)
        if fault_load is not None:
            return fault_load
        en = self.actuators.get("oven_enable")
        if not (en and bool(en.state.current_value)) or not self.internal_state["element_on"]:
            return ElectricalLoadDemand(self.identity.uuid, self.terminal_node_uuid, self.phase_config, LoadModelType.OFF_OPEN)
        v_nom = float(self.operating_params["nominal_voltage_v"])
        p_rated = float(self.operating_params["rated_power_w"])
        return ElectricalLoadDemand(
            self.identity.uuid, self.terminal_node_uuid, self.phase_config,
            LoadModelType.CONSTANT_IMPEDANCE, active_power_w=p_rated, power_factor=1.0,
            equivalent_resistance_ohm=(v_nom * v_nom) / p_rated,
        )

    def step_physics(self, dt_seconds: float, electrical_cond: TerminalElectricalCondition, room_env: RoomEnvironmentReadView, active_faults: list[Any]) -> RoomThermalEffect:
        self.last_electrical_condition = electrical_cond
        self.last_room_temp_c = room_env.temperature_c
        sp_act = self.actuators.get("temp_setpoint")
        door_act = self.actuators.get("door_open")
        sp = float(sp_act.state.current_value) if sp_act else 180.0
        door_open = bool(door_act.state.current_value) if door_act else False
        t_c = float(self.internal_state["cavity_temp_c"])

        if t_c <= sp - 5.0:
            self.internal_state["element_on"] = True
        elif t_c >= sp + 3.0:
            self.internal_state["element_on"] = False

        p_in = electrical_cond.active_power_w * 0.94 if electrical_cond.is_energized else 0.0
        ua = float(self.operating_params["insulation_ua_w_per_k"]) * (8.0 if door_open else 1.0)
        q_loss = ua * (t_c - room_env.temperature_c)
        t_c = max(room_env.temperature_c, min(300.0, t_c + ((p_in - q_loss) * dt_seconds) / float(self.operating_params["cavity_thermal_mass_j_per_k"])))
        self.internal_state["cavity_temp_c"] = round(t_c, 2)
        return RoomThermalEffect(thermal_power_w=q_loss)
