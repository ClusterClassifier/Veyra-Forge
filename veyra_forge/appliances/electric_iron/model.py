"""Electric steam iron plugin with soleplate thermal mass, thermostat hysteresis, and steam burst."""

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



class ElectricIronAppliance(BaseAppliance):
    PLUGIN_TYPE = "electric_iron"
    MODEL_VERSION = "1.0.0"

    @classmethod
    def get_config_schema(cls) -> dict[str, dict[str, Any]]:
        return {
            "rated_power_w": {"type": "float", "default": 1800.0, "min": 800.0, "max": 3000.0},
            "nominal_voltage_v": {"type": "float", "default": 230.0, "min": 100.0, "max": 260.0},
            "soleplate_thermal_mass_j_per_k": {"type": "float", "default": 650.0, "min": 200.0},
        }

    @classmethod
    def get_actuator_definitions(cls) -> list[ActuatorSpec]:
        return [
            ActuatorSpec("power_switch", ActuatorConfig(ActuatorType.RELAY_SWITCH, "bool", allowed_states=[False, True], initial_value=False)),
            ActuatorSpec("temp_dial", ActuatorConfig(ActuatorType.SETPOINT, "°C", min_value=110.0, max_value=210.0, initial_value=180.0)),
            ActuatorSpec("steam_valve", ActuatorConfig(ActuatorType.VALVE, "fraction", min_value=0.0, max_value=1.0, initial_value=0.0)),
        ]

    @classmethod
    def get_sensor_definitions(cls) -> list[SensorSpec]:
        return [
            SensorSpec("soleplate_temp", "temperature", "soleplate_temp_c", "°C", 5, SensorProfileConfig(resolution=0.2, noise_std_dev=0.1)),
            SensorSpec("current", "current", "current_a", "A", 1, SensorProfileConfig(resolution=0.01, noise_std_dev=0.02)),
            SensorSpec("power", "power", "active_power_w", "W", 1, SensorProfileConfig(resolution=0.1, noise_std_dev=0.3)),
        ]

    def initialize_state(self, config: dict[str, Any]) -> None:
        self.internal_state = {"soleplate_temp_c": 22.0, "thermostat_closed": False}

    def compute_electrical_load(self, active_faults: list[Any]) -> ElectricalLoadDemand:
        fault_load = _check_electrical_faults(self, active_faults)
        if fault_load is not None:
            return fault_load
        sw = self.actuators.get("power_switch")
        if not (sw and bool(sw.state.current_value)) or not self.internal_state["thermostat_closed"]:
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
        dial = float(self.actuators["temp_dial"].state.current_value) if "temp_dial" in self.actuators else 180.0
        steam = float(self.actuators["steam_valve"].state.current_value) if "steam_valve" in self.actuators else 0.0
        t_s = float(self.internal_state["soleplate_temp_c"])

        if t_s <= dial - 4.0:
            self.internal_state["thermostat_closed"] = True
        elif t_s >= dial + 4.0:
            self.internal_state["thermostat_closed"] = False

        p_in = electrical_cond.active_power_w if electrical_cond.is_energized else 0.0
        q_steam = 350.0 * steam if t_s > 110.0 else 0.0
        q_loss = 3.5 * (t_s - room_env.temperature_c)
        t_s = max(room_env.temperature_c, min(240.0, t_s + ((p_in - q_loss - q_steam) * dt_seconds) / float(self.operating_params["soleplate_thermal_mass_j_per_k"])))
        self.internal_state["soleplate_temp_c"] = round(t_s, 2)
        return RoomThermalEffect(thermal_power_w=q_loss + q_steam * 0.5)
