"""Low-overhead lighting fixture reference appliance plugin."""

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


class LightingAppliance(BaseAppliance):
    PLUGIN_TYPE = "lighting"
    MODEL_VERSION = "1.0.0"

    @classmethod
    def get_config_schema(cls) -> dict[str, dict[str, Any]]:
        return {
            "rated_power_w": {"type": "float", "default": 15.0, "min": 1.0, "max": 2000.0},
            "nominal_voltage_v": {"type": "float", "default": 230.0, "min": 50.0, "max": 500.0},
            "power_factor": {"type": "float", "default": 0.95, "min": 0.5, "max": 1.0},
            "load_type": {"type": "str", "default": "CONSTANT_POWER"},
            "heat_fraction": {"type": "float", "default": 0.85, "min": 0.0, "max": 1.0},
            "max_illuminance_lux": {"type": "float", "default": 400.0, "min": 10.0},
        }

    @classmethod
    def get_actuator_definitions(cls) -> list[ActuatorSpec]:
        return [
            ActuatorSpec(
                role_name="switch_dimmer",
                config=ActuatorConfig(
                    actuator_type=ActuatorType.CONTINUOUS_LEVEL,
                    unit="fraction",
                    min_value=0.0,
                    max_value=1.0,
                    max_ramp_rate_per_sec=None,
                    initial_value=0.0,
                ),
            )
        ]

    @classmethod
    def get_sensor_definitions(cls) -> list[SensorSpec]:
        return [
            SensorSpec(
                role_name="power",
                measurement_type="power",
                measurement_key="active_power_w",
                unit="W",
                sampling_interval_ticks=1,
                profile_config=SensorProfileConfig(resolution=0.1),
            ),
            SensorSpec(
                role_name="current",
                measurement_type="current",
                measurement_key="current_a",
                unit="A",
                sampling_interval_ticks=1,
                profile_config=SensorProfileConfig(resolution=0.001),
            ),
            SensorSpec(
                role_name="illuminance",
                measurement_type="illuminance",
                measurement_key="illuminance_lux",
                unit="lux",
                sampling_interval_ticks=5,
                profile_config=SensorProfileConfig(resolution=1.0),
            ),
        ]

    def initialize_state(self, config: dict[str, Any]) -> None:
        self.internal_state = {
            "illuminance_lux": 0.0,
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

        act = self.actuators.get("switch_dimmer")
        brightness = float(act.state.current_value) if act is not None else 0.0
        if brightness <= 1e-6:
            return ElectricalLoadDemand(
                appliance_uuid=self.identity.uuid,
                terminal_node_uuid=self.terminal_node_uuid,
                phase_config=self.phase_config,
                load_type=LoadModelType.OFF_OPEN,
            )

        p_rated = float(self.operating_params["rated_power_w"])
        ltype_str = str(self.operating_params.get("load_type", "CONSTANT_POWER"))
        if ltype_str == "CONSTANT_IMPEDANCE":
            v_nom = float(self.operating_params["nominal_voltage_v"])
            r_eff = ((v_nom * v_nom) / p_rated) / max(1e-3, brightness)
            return ElectricalLoadDemand(
                appliance_uuid=self.identity.uuid,
                terminal_node_uuid=self.terminal_node_uuid,
                phase_config=self.phase_config,
                load_type=LoadModelType.CONSTANT_IMPEDANCE,
                active_power_w=p_rated * brightness,
                power_factor=1.0,
                equivalent_resistance_ohm=r_eff,
            )

        return ElectricalLoadDemand(
            appliance_uuid=self.identity.uuid,
            terminal_node_uuid=self.terminal_node_uuid,
            phase_config=self.phase_config,
            load_type=LoadModelType.CONSTANT_POWER,
            active_power_w=p_rated * brightness,
            power_factor=float(self.operating_params["power_factor"]),
            min_operating_voltage_v=80.0,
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

        if not electrical_cond.is_energized or electrical_cond.active_power_w <= 1e-6:
            self.internal_state["illuminance_lux"] = 0.0
            return RoomThermalEffect(thermal_power_w=0.0)

        p_rated = float(self.operating_params["rated_power_w"])
        ratio = min(1.5, electrical_cond.active_power_w / max(1e-3, p_rated))
        self.internal_state["illuminance_lux"] = (
            float(self.operating_params["max_illuminance_lux"]) * ratio * eff_mult
        )
        heat_w = electrical_cond.active_power_w * float(self.operating_params["heat_fraction"])
        return RoomThermalEffect(thermal_power_w=heat_w)
