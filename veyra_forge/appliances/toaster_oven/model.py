"""Toaster / toaster oven plugin with radiant quartz/nichrome elements and browning countdown timer."""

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



class ToasterOvenAppliance(BaseAppliance):
    PLUGIN_TYPE = "toaster_oven"
    MODEL_VERSION = "1.0.0"

    @classmethod
    def get_config_schema(cls) -> dict[str, dict[str, Any]]:
        return {
            "rated_power_w": {"type": "float", "default": 1200.0, "min": 600.0, "max": 2200.0},
            "nominal_voltage_v": {"type": "float", "default": 230.0, "min": 100.0, "max": 260.0},
            "toast_duration_s": {"type": "float", "default": 120.0, "min": 20.0, "max": 600.0},
        }

    @classmethod
    def get_actuator_definitions(cls) -> list[ActuatorSpec]:
        return [
            ActuatorSpec("carriage_engage", ActuatorConfig(ActuatorType.RELAY_SWITCH, "bool", allowed_states=[False, True], initial_value=False)),
        ]

    @classmethod
    def get_sensor_definitions(cls) -> list[SensorSpec]:
        return [
            SensorSpec("chamber_temp", "temperature", "chamber_temp_c", "°C", 5, SensorProfileConfig(resolution=0.5, noise_std_dev=0.2)),
            SensorSpec("current", "current", "current_a", "A", 1, SensorProfileConfig(resolution=0.01, noise_std_dev=0.02)),
            SensorSpec("power", "power", "active_power_w", "W", 1, SensorProfileConfig(resolution=0.1, noise_std_dev=0.3)),
        ]

    def initialize_state(self, config: dict[str, Any]) -> None:
        self.internal_state = {"chamber_temp_c": 22.0, "remaining_s": 0.0, "popped_up": False}

    def compute_electrical_load(self, active_faults: list[Any]) -> ElectricalLoadDemand:
        fault_load = _check_electrical_faults(self, active_faults)
        if fault_load is not None:
            return fault_load
        sw = self.actuators.get("carriage_engage")
        if not (sw and bool(sw.state.current_value)) or self.internal_state["popped_up"]:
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
        sw = self.actuators.get("carriage_engage")
        engaged = bool(sw.state.current_value) if sw else False
        if not engaged:
            self.internal_state["popped_up"] = False
            self.internal_state["remaining_s"] = 0.0
        elif not self.internal_state["popped_up"] and float(self.internal_state["remaining_s"]) <= 0.0:
            self.internal_state["remaining_s"] = float(self.operating_params["toast_duration_s"])

        if engaged and electrical_cond.is_energized and float(self.internal_state["remaining_s"]) > 0.0:
            rem = max(0.0, float(self.internal_state["remaining_s"]) - dt_seconds)
            self.internal_state["remaining_s"] = round(rem, 2)
            if rem <= 0.0:
                self.internal_state["popped_up"] = True

        t_c = float(self.internal_state["chamber_temp_c"])
        p_in = electrical_cond.active_power_w if electrical_cond.is_energized else 0.0
        q_loss = 5.5 * (t_c - room_env.temperature_c)
        t_c = max(room_env.temperature_c, min(260.0, t_c + ((p_in - q_loss) * dt_seconds) / 500.0))
        self.internal_state["chamber_temp_c"] = round(t_c, 2)
        return RoomThermalEffect(thermal_power_w=q_loss)
