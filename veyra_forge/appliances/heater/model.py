"""Electric resistive space heater reference appliance plugin."""

from __future__ import annotations

from typing import Any

from veyra_forge.actuators.base import ActuatorConfig, ActuatorType
from veyra_forge.appliances.base import ActuatorSpec, BaseAppliance, SensorSpec
from veyra_forge.electrical.loads import (
    ElectricalLoadDemand,
    LoadModelType,
    TerminalElectricalCondition,
)
from veyra_forge.infrastructure.rooms import RoomEnvironmentReadView, RoomThermalEffect
from veyra_forge.sensors.profiles import SensorProfileConfig


class HeaterAppliance(BaseAppliance):
    PLUGIN_TYPE = "heater"
    MODEL_VERSION = "1.0.0"

    @classmethod
    def get_config_schema(cls) -> dict[str, dict[str, Any]]:
        return {
            "rated_power_w": {"type": "float", "default": 2000.0, "min": 50.0, "max": 20000.0},
            "nominal_voltage_v": {"type": "float", "default": 230.0, "min": 50.0, "max": 500.0},
            "thermal_efficiency": {"type": "float", "default": 0.98, "min": 0.1, "max": 1.0},
            "element_thermal_mass_j_per_k": {"type": "float", "default": 1200.0, "min": 50.0},
            "element_heat_transfer_w_per_k": {"type": "float", "default": 25.0, "min": 1.0},
            "max_element_temp_c": {"type": "float", "default": 120.0, "min": 40.0, "max": 400.0},
        }

    @classmethod
    def get_actuator_definitions(cls) -> list[ActuatorSpec]:
        return [
            ActuatorSpec(
                role_name="heating_element",
                config=ActuatorConfig(
                    actuator_type=ActuatorType.HEATING_ELEMENT,
                    unit="fraction",
                    min_value=0.0,
                    max_value=1.0,
                    max_ramp_rate_per_sec=1.0,
                    actuation_delay_ticks=0,
                    initial_value=0.0,
                ),
            )
        ]

    @classmethod
    def get_sensor_definitions(cls) -> list[SensorSpec]:
        return [
            SensorSpec(
                role_name="element_temp",
                measurement_type="temperature",
                measurement_key="element_temp_c",
                unit="°C",
                sampling_interval_ticks=10,
                profile_config=SensorProfileConfig(resolution=0.1, noise_std_dev=0.05),
            ),
            SensorSpec(
                role_name="room_temp",
                measurement_type="temperature",
                measurement_key="room_temp",
                unit="°C",
                sampling_interval_ticks=10,
                profile_config=SensorProfileConfig(resolution=0.1, noise_std_dev=0.02),
            ),
            SensorSpec(
                role_name="supply_voltage",
                measurement_type="voltage",
                measurement_key="supply_voltage",
                unit="V",
                sampling_interval_ticks=1,
                profile_config=SensorProfileConfig(resolution=0.01, noise_std_dev=0.05),
            ),
            SensorSpec(
                role_name="current",
                measurement_type="current",
                measurement_key="current_a",
                unit="A",
                sampling_interval_ticks=1,
                profile_config=SensorProfileConfig(resolution=0.01, noise_std_dev=0.01),
            ),
            SensorSpec(
                role_name="power",
                measurement_type="power",
                measurement_key="active_power_w",
                unit="W",
                sampling_interval_ticks=1,
                profile_config=SensorProfileConfig(resolution=0.1, noise_std_dev=0.2),
            ),
        ]

    def initialize_state(self, config: dict[str, Any]) -> None:
        self.internal_state = {
            "element_temp_c": 22.0,
            "thermal_cutoff_active": False,
        }

    def compute_electrical_load(
        self, active_faults: list[Any]
    ) -> ElectricalLoadDemand:
        for fctx in active_faults:
            if fctx.fault_type == "internal_short":
                r_short = max(0.01, float(fctx.parameters.get("fault_resistance_ohm", 0.2)))
                return ElectricalLoadDemand(
                    appliance_uuid=self.identity.uuid,
                    terminal_node_uuid=self.terminal_node_uuid,
                    phase_config=self.phase_config,
                    load_type=LoadModelType.ABNORMAL_SHORT,
                    equivalent_resistance_ohm=r_short,
                    power_factor=1.0,
                )
            if fctx.fault_type == "internal_open":
                return ElectricalLoadDemand(
                    appliance_uuid=self.identity.uuid,
                    terminal_node_uuid=self.terminal_node_uuid,
                    phase_config=self.phase_config,
                    load_type=LoadModelType.OFF_OPEN,
                )

        act = self.actuators.get("heating_element")
        level = float(act.state.current_value) if act is not None else 0.0
        if level <= 1e-6 or self.internal_state.get("thermal_cutoff_active", False):
            return ElectricalLoadDemand(
                appliance_uuid=self.identity.uuid,
                terminal_node_uuid=self.terminal_node_uuid,
                phase_config=self.phase_config,
                load_type=LoadModelType.OFF_OPEN,
            )

        v_nom = float(self.operating_params["nominal_voltage_v"])
        p_rated = float(self.operating_params["rated_power_w"])
        r_base = (v_nom * v_nom) / p_rated
        r_eff = r_base / max(1e-3, level)
        return ElectricalLoadDemand(
            appliance_uuid=self.identity.uuid,
            terminal_node_uuid=self.terminal_node_uuid,
            phase_config=self.phase_config,
            load_type=LoadModelType.CONSTANT_IMPEDANCE,
            active_power_w=p_rated * level,
            power_factor=1.0,
            equivalent_resistance_ohm=r_eff,
        )

    def step_physics(
        self,
        dt_seconds: float,
        electrical_cond: TerminalElectricalCondition,
        room_env: RoomEnvironmentReadView,
        active_faults: list[Any],
    ) -> RoomThermalEffect:
        self.last_electrical_condition = electrical_cond
        self.last_room_temp_c = room_env.temperature_c

        eff_mult = 1.0
        for fctx in active_faults:
            if fctx.fault_type == "efficiency_degradation":
                eff_mult *= float(fctx.parameters.get("efficiency_multiplier", 0.7))

        p_in = (
            electrical_cond.active_power_w
            * float(self.operating_params["thermal_efficiency"])
            * eff_mult
            if electrical_cond.is_energized
            else 0.0
        )

        t_el = float(self.internal_state["element_temp_c"])
        h = float(self.operating_params["element_heat_transfer_w_per_k"])
        c_el = float(self.operating_params["element_thermal_mass_j_per_k"])
        max_t = float(self.operating_params["max_element_temp_c"])

        q_to_room = h * (t_el - room_env.temperature_c)
        d_temp = ((p_in - q_to_room) * dt_seconds) / c_el
        t_el = max(-50.0, min(max_t + 50.0, t_el + d_temp))
        self.internal_state["element_temp_c"] = t_el

        # Safety thermal cutoff with 10°C hysteresis
        if t_el >= max_t:
            self.internal_state["thermal_cutoff_active"] = True
        elif t_el <= max_t - 10.0:
            self.internal_state["thermal_cutoff_active"] = False

        return RoomThermalEffect(thermal_power_w=q_to_room)
