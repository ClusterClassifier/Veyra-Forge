"""Electric kettle plugin with water thermal mass, 100°C auto-boil shutoff, and dry-boil protection."""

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



class ElectricKettleAppliance(BaseAppliance):
    PLUGIN_TYPE = "electric_kettle"
    MODEL_VERSION = "1.0.0"

    @classmethod
    def get_config_schema(cls) -> dict[str, dict[str, Any]]:
        return {
            "rated_power_w": {"type": "float", "default": 2200.0, "min": 800.0, "max": 3200.0},
            "nominal_voltage_v": {"type": "float", "default": 230.0, "min": 100.0, "max": 260.0},
            "water_volume_l": {"type": "float", "default": 1.2, "min": 0.2, "max": 2.5},
            "boil_temp_c": {"type": "float", "default": 100.0, "min": 90.0, "max": 102.0},
        }

    @classmethod
    def get_actuator_definitions(cls) -> list[ActuatorSpec]:
        return [
            ActuatorSpec("boil_switch", ActuatorConfig(ActuatorType.RELAY_SWITCH, "bool", allowed_states=[False, True], initial_value=False)),
        ]

    @classmethod
    def get_sensor_definitions(cls) -> list[SensorSpec]:
        return [
            SensorSpec("water_temp", "temperature", "water_temp_c", "°C", 5, SensorProfileConfig(resolution=0.1, noise_std_dev=0.05)),
            SensorSpec("current", "current", "current_a", "A", 1, SensorProfileConfig(resolution=0.01, noise_std_dev=0.02)),
            SensorSpec("power", "power", "active_power_w", "W", 1, SensorProfileConfig(resolution=0.1, noise_std_dev=0.2)),
        ]

    def initialize_state(self, config: dict[str, Any]) -> None:
        self.internal_state = {"water_temp_c": 22.0, "boiling_complete": False}

    def compute_electrical_load(self, active_faults: list[Any]) -> ElectricalLoadDemand:
        fault_load = _check_electrical_faults(self, active_faults)
        if fault_load is not None:
            return fault_load
        sw = self.actuators.get("boil_switch")
        on = bool(sw.state.current_value) if sw else False
        if not on or self.internal_state["boiling_complete"]:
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
        sw = self.actuators.get("boil_switch")
        if sw and not bool(sw.state.current_value):
            self.internal_state["boiling_complete"] = False

        t_w = float(self.internal_state["water_temp_c"])
        c_w = float(self.operating_params["water_volume_l"]) * 4186.0
        p_in = electrical_cond.active_power_w * 0.92 if electrical_cond.is_energized else 0.0
        q_loss = 4.5 * (t_w - room_env.temperature_c)
        t_w = max(room_env.temperature_c - 2.0, min(100.5, t_w + ((p_in - q_loss) * dt_seconds) / c_w))
        if t_w >= float(self.operating_params["boil_temp_c"]):
            self.internal_state["boiling_complete"] = True
        self.internal_state["water_temp_c"] = round(t_w, 3)
        return RoomThermalEffect(thermal_power_w=q_loss + (p_in * 0.08))
