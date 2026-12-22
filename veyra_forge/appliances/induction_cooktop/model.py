"""Induction cooktop plugin with inverter power levels, ferromagnetic pan detection, and rapid cookware heating."""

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



class InductionCooktopAppliance(BaseAppliance):
    PLUGIN_TYPE = "induction_cooktop"
    MODEL_VERSION = "1.0.0"

    @classmethod
    def get_config_schema(cls) -> dict[str, dict[str, Any]]:
        return {
            "rated_power_w": {"type": "float", "default": 2100.0, "min": 1000.0, "max": 7200.0},
            "inverter_efficiency": {"type": "float", "default": 0.88, "min": 0.7, "max": 0.95},
            "power_factor": {"type": "float", "default": 0.96, "min": 0.8, "max": 1.0},
            "pan_thermal_mass_j_per_k": {"type": "float", "default": 900.0, "min": 200.0},
        }

    @classmethod
    def get_actuator_definitions(cls) -> list[ActuatorSpec]:
        return [
            ActuatorSpec("power_level", ActuatorConfig(ActuatorType.CONTINUOUS_LEVEL, "fraction", min_value=0.0, max_value=1.0, initial_value=0.0)),
            ActuatorSpec("pan_present", ActuatorConfig(ActuatorType.RELAY_SWITCH, "bool", allowed_states=[False, True], initial_value=True)),
        ]

    @classmethod
    def get_sensor_definitions(cls) -> list[SensorSpec]:
        return [
            SensorSpec("pan_temp", "temperature", "pan_temp_c", "°C", 5, SensorProfileConfig(resolution=0.1, noise_std_dev=0.1)),
            SensorSpec("current", "current", "current_a", "A", 1, SensorProfileConfig(resolution=0.01, noise_std_dev=0.02)),
            SensorSpec("power", "power", "active_power_w", "W", 1, SensorProfileConfig(resolution=0.1, noise_std_dev=0.4)),
        ]

    def initialize_state(self, config: dict[str, Any]) -> None:
        self.internal_state = {"pan_temp_c": 22.0, "igbt_temp_c": 24.0}

    def compute_electrical_load(self, active_faults: list[Any]) -> ElectricalLoadDemand:
        fault_load = _check_electrical_faults(self, active_faults)
        if fault_load is not None:
            return fault_load
        lvl = float(self.actuators["power_level"].state.current_value) if "power_level" in self.actuators else 0.0
        pan = bool(self.actuators["pan_present"].state.current_value) if "pan_present" in self.actuators else False
        if lvl <= 1e-4 or not pan:
            return ElectricalLoadDemand(self.identity.uuid, self.terminal_node_uuid, self.phase_config, LoadModelType.OFF_OPEN)
        p = float(self.operating_params["rated_power_w"]) * lvl
        return ElectricalLoadDemand(
            self.identity.uuid, self.terminal_node_uuid, self.phase_config,
            LoadModelType.CONSTANT_POWER, active_power_w=p, power_factor=float(self.operating_params["power_factor"]),
        )

    def step_physics(self, dt_seconds: float, electrical_cond: TerminalElectricalCondition, room_env: RoomEnvironmentReadView, active_faults: list[Any]) -> RoomThermalEffect:
        self.last_electrical_condition = electrical_cond
        self.last_room_temp_c = room_env.temperature_c
        t_p = float(self.internal_state["pan_temp_c"])
        eff = float(self.operating_params["inverter_efficiency"])
        p_in = electrical_cond.active_power_w if electrical_cond.is_energized else 0.0
        q_loss = 8.0 * (t_p - room_env.temperature_c)
        t_p = max(room_env.temperature_c, min(280.0, t_p + ((p_in * eff - q_loss) * dt_seconds) / float(self.operating_params["pan_thermal_mass_j_per_k"])))
        self.internal_state["pan_temp_c"] = round(t_p, 2)
        self.internal_state["igbt_temp_c"] = round(room_env.temperature_c + (p_in * (1.0 - eff)) / 10.0, 2)
        return RoomThermalEffect(thermal_power_w=q_loss + p_in * (1.0 - eff))
