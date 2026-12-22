"""Dishwasher plugin with circulation pump, sump heater, door interlock, and wash/rinse/dry stages."""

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



class DishwasherAppliance(BaseAppliance):
    PLUGIN_TYPE = "dishwasher"
    MODEL_VERSION = "1.0.0"

    @classmethod
    def get_config_schema(cls) -> dict[str, dict[str, Any]]:
        return {
            "heater_power_w": {"type": "float", "default": 1800.0, "min": 800.0, "max": 2800.0},
            "pump_power_w": {"type": "float", "default": 120.0, "min": 40.0, "max": 400.0},
            "wash_temp_c": {"type": "float", "default": 60.0, "min": 40.0, "max": 75.0},
        }

    @classmethod
    def get_actuator_definitions(cls) -> list[ActuatorSpec]:
        return [
            ActuatorSpec("cycle_start", ActuatorConfig(ActuatorType.RELAY_SWITCH, "bool", allowed_states=[False, True], initial_value=False)),
            ActuatorSpec("door_closed", ActuatorConfig(ActuatorType.RELAY_SWITCH, "bool", allowed_states=[False, True], initial_value=True)),
        ]

    @classmethod
    def get_sensor_definitions(cls) -> list[SensorSpec]:
        return [
            SensorSpec("sump_temp", "temperature", "sump_temp_c", "°C", 10, SensorProfileConfig(resolution=0.1, noise_std_dev=0.1)),
            SensorSpec("current", "current", "current_a", "A", 1, SensorProfileConfig(resolution=0.01, noise_std_dev=0.02)),
            SensorSpec("power", "power", "active_power_w", "W", 1, SensorProfileConfig(resolution=0.1, noise_std_dev=0.3)),
        ]

    def initialize_state(self, config: dict[str, Any]) -> None:
        self.internal_state = {"stage": "IDLE", "stage_elapsed_s": 0.0, "sump_temp_c": 22.0}

    def compute_electrical_load(self, active_faults: list[Any]) -> ElectricalLoadDemand:
        fault_load = _check_electrical_faults(self, active_faults)
        if fault_load is not None:
            return fault_load
        sw = self.actuators.get("cycle_start")
        door = self.actuators.get("door_closed")
        if not (sw and bool(sw.state.current_value)) or not (door and bool(door.state.current_value)):
            return ElectricalLoadDemand(self.identity.uuid, self.terminal_node_uuid, self.phase_config, LoadModelType.OFF_OPEN)
        stage = self.internal_state["stage"]
        if stage in ("IDLE", "COMPLETE"):
            return ElectricalLoadDemand(self.identity.uuid, self.terminal_node_uuid, self.phase_config, LoadModelType.OFF_OPEN)
        p_pump = float(self.operating_params["pump_power_w"])
        p_heat = float(self.operating_params["heater_power_w"])
        if stage in ("MAIN_WASH", "DRY"):
            p, pf = p_heat + (p_pump if stage == "MAIN_WASH" else 0.0), 0.98
        else:
            p, pf = p_pump, 0.85
        return ElectricalLoadDemand(self.identity.uuid, self.terminal_node_uuid, self.phase_config, LoadModelType.CONSTANT_POWER, active_power_w=p, power_factor=pf)

    def step_physics(self, dt_seconds: float, electrical_cond: TerminalElectricalCondition, room_env: RoomEnvironmentReadView, active_faults: list[Any]) -> RoomThermalEffect:
        self.last_electrical_condition = electrical_cond
        self.last_room_temp_c = room_env.temperature_c
        sw = self.actuators.get("cycle_start")
        if not (sw and bool(sw.state.current_value)):
            self.internal_state["stage"] = "IDLE"
            self.internal_state["stage_elapsed_s"] = 0.0
            return RoomThermalEffect(thermal_power_w=0.0)
        if self.internal_state["stage"] == "IDLE":
            self.internal_state["stage"] = "PREWASH"
            self.internal_state["stage_elapsed_s"] = 0.0
        if not electrical_cond.is_energized:
            return RoomThermalEffect(thermal_power_w=0.0)

        stage = self.internal_state["stage"]
        elapsed = float(self.internal_state["stage_elapsed_s"]) + dt_seconds
        t_s = float(self.internal_state["sump_temp_c"])
        if stage == "PREWASH" and elapsed >= 180.0:
            stage, elapsed = "MAIN_WASH", 0.0
        elif stage == "MAIN_WASH":
            t_s = min(float(self.operating_params["wash_temp_c"]), t_s + 0.08 * dt_seconds)
            if elapsed >= 900.0:
                stage, elapsed = "RINSE", 0.0
        elif stage == "RINSE" and elapsed >= 300.0:
            stage, elapsed = "DRY", 0.0
        elif stage == "DRY" and elapsed >= 600.0:
            stage, elapsed = "COMPLETE", 0.0
        self.internal_state["stage"] = stage
        self.internal_state["stage_elapsed_s"] = round(elapsed, 2)
        self.internal_state["sump_temp_c"] = round(t_s, 2)
        return RoomThermalEffect(thermal_power_w=electrical_cond.active_power_w * 0.2)
