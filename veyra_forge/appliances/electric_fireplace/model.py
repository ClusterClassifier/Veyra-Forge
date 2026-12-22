"""Electric fireplace / ceramic space heater plugin with LED flame mode, 2-stage heat, and thermostat."""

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



class ElectricFireplaceAppliance(BaseAppliance):
    PLUGIN_TYPE = "electric_fireplace"
    MODEL_VERSION = "1.0.0"

    @classmethod
    def get_config_schema(cls) -> dict[str, dict[str, Any]]:
        return {
            "low_heat_w": {"type": "float", "default": 750.0, "min": 300.0, "max": 1500.0},
            "high_heat_w": {"type": "float", "default": 1500.0, "min": 600.0, "max": 3000.0},
            "flame_led_w": {"type": "float", "default": 18.0, "min": 5.0, "max": 60.0},
        }

    @classmethod
    def get_actuator_definitions(cls) -> list[ActuatorSpec]:
        return [
            ActuatorSpec("flame_effect", ActuatorConfig(ActuatorType.RELAY_SWITCH, "bool", allowed_states=[False, True], initial_value=False)),
            ActuatorSpec("heat_stage", ActuatorConfig(ActuatorType.CONTINUOUS_LEVEL, "stage", min_value=0.0, max_value=2.0, initial_value=0.0)),
            ActuatorSpec("thermostat", ActuatorConfig(ActuatorType.SETPOINT, "°C", min_value=15.0, max_value=32.0, initial_value=23.0)),
        ]

    @classmethod
    def get_sensor_definitions(cls) -> list[SensorSpec]:
        return [
            SensorSpec("room_temp", "temperature", "room_temp", "°C", 10, SensorProfileConfig(resolution=0.1, noise_std_dev=0.05)),
            SensorSpec("current", "current", "current_a", "A", 1, SensorProfileConfig(resolution=0.01, noise_std_dev=0.02)),
            SensorSpec("power", "power", "active_power_w", "W", 1, SensorProfileConfig(resolution=0.1, noise_std_dev=0.2)),
        ]

    def initialize_state(self, config: dict[str, Any]) -> None:
        self.internal_state = {"heating_active": False, "tip_over_tripped": False}

    def compute_electrical_load(self, active_faults: list[Any]) -> ElectricalLoadDemand:
        fault_load = _check_electrical_faults(self, active_faults)
        if fault_load is not None:
            return fault_load
        if self.internal_state["tip_over_tripped"]:
            return ElectricalLoadDemand(self.identity.uuid, self.terminal_node_uuid, self.phase_config, LoadModelType.OFF_OPEN)
        flame = bool(self.actuators["flame_effect"].state.current_value) if "flame_effect" in self.actuators else False
        stage = float(self.actuators["heat_stage"].state.current_value) if "heat_stage" in self.actuators else 0.0
        p = float(self.operating_params["flame_led_w"]) if flame else 0.0
        if self.internal_state["heating_active"] and stage >= 0.5:
            p += float(self.operating_params["high_heat_w"]) if stage >= 1.5 else float(self.operating_params["low_heat_w"])
        if p <= 1e-4:
            return ElectricalLoadDemand(self.identity.uuid, self.terminal_node_uuid, self.phase_config, LoadModelType.OFF_OPEN)
        return ElectricalLoadDemand(self.identity.uuid, self.terminal_node_uuid, self.phase_config, LoadModelType.CONSTANT_POWER, active_power_w=p, power_factor=0.99)

    def step_physics(self, dt_seconds: float, electrical_cond: TerminalElectricalCondition, room_env: RoomEnvironmentReadView, active_faults: list[Any]) -> RoomThermalEffect:
        self.last_electrical_condition = electrical_cond
        self.last_room_temp_c = room_env.temperature_c
        sp = float(self.actuators["thermostat"].state.current_value) if "thermostat" in self.actuators else 23.0
        if room_env.temperature_c <= sp - 0.5:
            self.internal_state["heating_active"] = True
        elif room_env.temperature_c >= sp + 0.5:
            self.internal_state["heating_active"] = False
        return RoomThermalEffect(thermal_power_w=electrical_cond.active_power_w * 0.97 if electrical_cond.is_energized else 0.0)
