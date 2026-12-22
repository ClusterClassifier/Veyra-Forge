"""Variable-speed pool pump plugin with induction motor PF, cubic affinity law power, and hydraulic flow."""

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



class PoolPumpAppliance(BaseAppliance):
    PLUGIN_TYPE = "pool_pump"
    MODEL_VERSION = "1.0.0"

    @classmethod
    def get_config_schema(cls) -> dict[str, dict[str, Any]]:
        return {
            "rated_power_w": {"type": "float", "default": 1500.0, "min": 400.0, "max": 4500.0},
            "max_flow_lpm": {"type": "float", "default": 220.0, "min": 40.0, "max": 600.0},
            "power_factor": {"type": "float", "default": 0.82, "min": 0.65, "max": 0.98},
        }

    @classmethod
    def get_actuator_definitions(cls) -> list[ActuatorSpec]:
        return [
            ActuatorSpec("pump_speed", ActuatorConfig(ActuatorType.MOTOR_SPEED, "fraction", min_value=0.0, max_value=1.0, max_ramp_rate_per_sec=0.5, initial_value=0.0)),
        ]

    @classmethod
    def get_sensor_definitions(cls) -> list[SensorSpec]:
        return [
            SensorSpec("flow_rate", "flow", "flow_lpm", "L/min", 5, SensorProfileConfig(resolution=0.5, noise_std_dev=0.5)),
            SensorSpec("motor_temp", "temperature", "motor_temp_c", "°C", 10, SensorProfileConfig(resolution=0.1, noise_std_dev=0.1)),
            SensorSpec("current", "current", "current_a", "A", 1, SensorProfileConfig(resolution=0.01, noise_std_dev=0.02)),
            SensorSpec("power", "power", "active_power_w", "W", 1, SensorProfileConfig(resolution=0.1, noise_std_dev=0.4)),
        ]

    def initialize_state(self, config: dict[str, Any]) -> None:
        self.internal_state = {"flow_lpm": 0.0, "head_bar": 0.0, "motor_temp_c": 22.0}

    def compute_electrical_load(self, active_faults: list[Any]) -> ElectricalLoadDemand:
        fault_load = _check_electrical_faults(self, active_faults)
        if fault_load is not None:
            return fault_load
        spd = float(self.actuators["pump_speed"].state.current_value) if "pump_speed" in self.actuators else 0.0
        if spd <= 1e-4:
            return ElectricalLoadDemand(self.identity.uuid, self.terminal_node_uuid, self.phase_config, LoadModelType.OFF_OPEN)
        jam = 2.2 if any(f.fault_type == "mechanical_jam" for f in active_faults) else 1.0
        # Pump affinity law: P ~ speed^3
        p = float(self.operating_params["rated_power_w"]) * (0.1 + 0.9 * (spd ** 3)) * jam
        return ElectricalLoadDemand(
            self.identity.uuid, self.terminal_node_uuid, self.phase_config,
            LoadModelType.CONSTANT_POWER, active_power_w=p, power_factor=float(self.operating_params["power_factor"]),
        )

    def step_physics(self, dt_seconds: float, electrical_cond: TerminalElectricalCondition, room_env: RoomEnvironmentReadView, active_faults: list[Any]) -> RoomThermalEffect:
        self.last_electrical_condition = electrical_cond
        self.last_room_temp_c = room_env.temperature_c
        spd = float(self.actuators["pump_speed"].state.current_value) if "pump_speed" in self.actuators else 0.0
        jammed = any(f.fault_type == "mechanical_jam" for f in active_faults)
        active = electrical_cond.is_energized and spd > 1e-4 and not jammed
        self.internal_state["flow_lpm"] = round(float(self.operating_params["max_flow_lpm"]) * spd if active else 0.0, 2)
        self.internal_state["head_bar"] = round(1.8 * (spd ** 2) if active else 0.0, 3)

        t_m = float(self.internal_state["motor_temp_c"])
        p_loss = electrical_cond.active_power_w * 0.22 if electrical_cond.is_energized else 0.0
        q_cool = 12.0 * (t_m - room_env.temperature_c)
        t_m = max(room_env.temperature_c, min(115.0, t_m + ((p_loss - q_cool) * dt_seconds) / 3000.0))
        self.internal_state["motor_temp_c"] = round(t_m, 2)
        return RoomThermalEffect(thermal_power_w=q_cool)
