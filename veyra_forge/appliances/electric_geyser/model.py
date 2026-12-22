"""Electric storage water heater / geyser plugin with tank thermal mass, standby loss, and water draw."""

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



class ElectricGeyserAppliance(BaseAppliance):
    PLUGIN_TYPE = "electric_geyser"
    MODEL_VERSION = "1.0.0"

    @classmethod
    def get_config_schema(cls) -> dict[str, dict[str, Any]]:
        return {
            "rated_power_w": {"type": "float", "default": 2000.0, "min": 500.0, "max": 6000.0},
            "nominal_voltage_v": {"type": "float", "default": 230.0, "min": 100.0, "max": 480.0},
            "tank_volume_l": {"type": "float", "default": 25.0, "min": 3.0, "max": 300.0},
            "inlet_water_temp_c": {"type": "float", "default": 18.0, "min": 2.0, "max": 40.0},
            "standby_ua_w_per_k": {"type": "float", "default": 1.4, "min": 0.2, "max": 10.0},
            "hysteresis_c": {"type": "float", "default": 4.0, "min": 1.0, "max": 15.0},
            "safety_cutoff_c": {"type": "float", "default": 85.0, "min": 60.0, "max": 98.0},
        }

    @classmethod
    def get_actuator_definitions(cls) -> list[ActuatorSpec]:
        return [
            ActuatorSpec("power_switch", ActuatorConfig(ActuatorType.RELAY_SWITCH, "bool", allowed_states=[False, True], initial_value=False)),
            ActuatorSpec("thermostat_setpoint", ActuatorConfig(ActuatorType.SETPOINT, "°C", min_value=35.0, max_value=75.0, initial_value=55.0)),
            ActuatorSpec("hot_water_draw", ActuatorConfig(ActuatorType.VALVE, "L/min", min_value=0.0, max_value=15.0, initial_value=0.0)),
        ]

    @classmethod
    def get_sensor_definitions(cls) -> list[SensorSpec]:
        return [
            SensorSpec("water_temp", "temperature", "water_temp_c", "°C", 10, SensorProfileConfig(resolution=0.1, noise_std_dev=0.05)),
            SensorSpec("current", "current", "current_a", "A", 1, SensorProfileConfig(resolution=0.01, noise_std_dev=0.02)),
            SensorSpec("power", "power", "active_power_w", "W", 1, SensorProfileConfig(resolution=0.1, noise_std_dev=0.2)),
        ]

    def initialize_state(self, config: dict[str, Any]) -> None:
        self.internal_state = {
            "water_temp_c": float(config.get("inlet_water_temp_c", 18.0)),
            "element_energized": False,
            "safety_cutoff_tripped": False,
        }

    def compute_electrical_load(self, active_faults: list[Any]) -> ElectricalLoadDemand:
        fault_load = _check_electrical_faults(self, active_faults)
        if fault_load is not None:
            return fault_load

        pwr = self.actuators.get("power_switch")
        on = bool(pwr.state.current_value) if pwr else False
        if not on or not self.internal_state["element_energized"] or self.internal_state["safety_cutoff_tripped"]:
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

        sp_act = self.actuators.get("thermostat_setpoint")
        draw_act = self.actuators.get("hot_water_draw")
        setpoint = float(sp_act.state.current_value) if sp_act else 55.0
        draw_lpm = float(draw_act.state.current_value) if draw_act else 0.0
        hyst = float(self.operating_params["hysteresis_c"])
        t_water = float(self.internal_state["water_temp_c"])

        if t_water >= float(self.operating_params["safety_cutoff_c"]):
            self.internal_state["safety_cutoff_tripped"] = True
            self.internal_state["element_energized"] = False
        elif t_water <= setpoint - hyst:
            self.internal_state["element_energized"] = True
        elif t_water >= setpoint:
            self.internal_state["element_energized"] = False

        mass_kg = float(self.operating_params["tank_volume_l"])
        c_tank = mass_kg * 4186.0
        p_heat = electrical_cond.active_power_w * 0.96 if electrical_cond.is_energized else 0.0
        q_standby = float(self.operating_params["standby_ua_w_per_k"]) * (t_water - room_env.temperature_c)
        q_draw = (draw_lpm / 60.0) * 4186.0 * max(0.0, t_water - float(self.operating_params["inlet_water_temp_c"]))

        t_water = max(5.0, min(100.0, t_water + ((p_heat - q_standby - q_draw) * dt_seconds) / c_tank))
        self.internal_state["water_temp_c"] = round(t_water, 3)
        return RoomThermalEffect(thermal_power_w=q_standby)
