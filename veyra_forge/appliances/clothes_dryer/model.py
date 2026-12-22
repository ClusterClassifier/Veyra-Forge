"""Electric clothes dryer plugin with resistive heater bank, drum motor, and laundry moisture evaporation."""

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



class ClothesDryerAppliance(BaseAppliance):
    PLUGIN_TYPE = "clothes_dryer"
    MODEL_VERSION = "1.0.0"

    @classmethod
    def get_config_schema(cls) -> dict[str, dict[str, Any]]:
        return {
            "heater_power_w": {"type": "float", "default": 2400.0, "min": 1000.0, "max": 5500.0},
            "motor_power_w": {"type": "float", "default": 250.0, "min": 100.0, "max": 600.0},
            "exhaust_temp_limit_c": {"type": "float", "default": 75.0, "min": 50.0, "max": 95.0},
        }

    @classmethod
    def get_actuator_definitions(cls) -> list[ActuatorSpec]:
        return [
            ActuatorSpec("heat_level", ActuatorConfig(ActuatorType.HEATING_ELEMENT, "fraction", min_value=0.0, max_value=1.0, initial_value=0.0)),
            ActuatorSpec("drum_motor", ActuatorConfig(ActuatorType.RELAY_SWITCH, "bool", allowed_states=[False, True], initial_value=False)),
        ]

    @classmethod
    def get_sensor_definitions(cls) -> list[SensorSpec]:
        return [
            SensorSpec("exhaust_temp", "temperature", "exhaust_temp_c", "°C", 10, SensorProfileConfig(resolution=0.1, noise_std_dev=0.15)),
            SensorSpec("laundry_moisture", "humidity", "laundry_moisture_pct", "%", 10, SensorProfileConfig(resolution=0.1, noise_std_dev=0.2)),
            SensorSpec("current", "current", "current_a", "A", 1, SensorProfileConfig(resolution=0.01, noise_std_dev=0.03)),
            SensorSpec("power", "power", "active_power_w", "W", 1, SensorProfileConfig(resolution=0.1, noise_std_dev=0.5)),
        ]

    def initialize_state(self, config: dict[str, Any]) -> None:
        self.internal_state = {"exhaust_temp_c": 22.0, "laundry_moisture_pct": 65.0, "thermal_cutoff": False}

    def compute_electrical_load(self, active_faults: list[Any]) -> ElectricalLoadDemand:
        fault_load = _check_electrical_faults(self, active_faults)
        if fault_load is not None:
            return fault_load
        m_act = self.actuators.get("drum_motor")
        h_act = self.actuators.get("heat_level")
        motor_on = bool(m_act.state.current_value) if m_act else False
        heat_lvl = float(h_act.state.current_value) if h_act else 0.0
        if not motor_on:
            return ElectricalLoadDemand(self.identity.uuid, self.terminal_node_uuid, self.phase_config, LoadModelType.OFF_OPEN)
        p_heat = 0.0 if self.internal_state["thermal_cutoff"] else float(self.operating_params["heater_power_w"]) * heat_lvl
        p_tot = p_heat + float(self.operating_params["motor_power_w"])
        pf = 0.98 if p_heat > 100.0 else 0.82
        return ElectricalLoadDemand(
            self.identity.uuid, self.terminal_node_uuid, self.phase_config,
            LoadModelType.CONSTANT_POWER, active_power_w=p_tot, power_factor=pf,
        )

    def step_physics(self, dt_seconds: float, electrical_cond: TerminalElectricalCondition, room_env: RoomEnvironmentReadView, active_faults: list[Any]) -> RoomThermalEffect:
        self.last_electrical_condition = electrical_cond
        self.last_room_temp_c = room_env.temperature_c
        t_ex = float(self.internal_state["exhaust_temp_c"])
        moist = float(self.internal_state["laundry_moisture_pct"])
        p_in = electrical_cond.active_power_w if electrical_cond.is_energized else 0.0
        q_loss = 35.0 * (t_ex - room_env.temperature_c)
        t_ex = max(room_env.temperature_c, min(110.0, t_ex + ((p_in * 0.75 - q_loss) * dt_seconds) / 4500.0))
        if p_in > 500.0 and moist > 0.0:
            moist = max(0.0, moist - (p_in / 2400.0) * 0.03 * dt_seconds)
        limit = float(self.operating_params["exhaust_temp_limit_c"])
        if t_ex >= limit:
            self.internal_state["thermal_cutoff"] = True
        elif t_ex <= limit - 8.0:
            self.internal_state["thermal_cutoff"] = False
        self.internal_state["exhaust_temp_c"] = round(t_ex, 2)
        self.internal_state["laundry_moisture_pct"] = round(moist, 2)
        return RoomThermalEffect(thermal_power_w=q_loss * 0.35)
