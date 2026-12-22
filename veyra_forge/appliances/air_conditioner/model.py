"""Air conditioner reference appliance plugin with compressor, fan, and independent sensors."""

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


class AirConditionerAppliance(BaseAppliance):
    PLUGIN_TYPE = "air_conditioner"
    MODEL_VERSION = "1.0.0"

    @classmethod
    def get_config_schema(cls) -> dict[str, dict[str, Any]]:
        return {
            "rated_cooling_capacity_w": {"type": "float", "default": 3500.0, "min": 500.0},
            "cop": {"type": "float", "default": 3.2, "min": 0.5, "max": 10.0},
            "power_factor": {"type": "float", "default": 0.90, "min": 0.5, "max": 1.0},
            "fan_power_w": {"type": "float", "default": 60.0, "min": 5.0},
            "min_operating_voltage_v": {"type": "float", "default": 185.0, "min": 50.0},
            "compressor_startup_surge_factor": {"type": "float", "default": 1.5, "min": 1.0},
            "evaporator_thermal_mass_j_per_k": {"type": "float", "default": 2500.0, "min": 100.0},
        }

    @classmethod
    def get_actuator_definitions(cls) -> list[ActuatorSpec]:
        return [
            ActuatorSpec(
                role_name="compressor",
                config=ActuatorConfig(
                    actuator_type=ActuatorType.COMPRESSOR,
                    unit="fraction",
                    min_value=0.0,
                    max_value=1.0,
                    max_ramp_rate_per_sec=0.5,
                    min_off_time_s=5.0,
                    initial_value=0.0,
                ),
            ),
            ActuatorSpec(
                role_name="fan_speed",
                config=ActuatorConfig(
                    actuator_type=ActuatorType.MOTOR_SPEED,
                    unit="fraction",
                    min_value=0.0,
                    max_value=1.0,
                    max_ramp_rate_per_sec=1.0,
                    initial_value=0.0,
                ),
            ),
            ActuatorSpec(
                role_name="setpoint_temp",
                config=ActuatorConfig(
                    actuator_type=ActuatorType.SETPOINT,
                    unit="°C",
                    min_value=16.0,
                    max_value=30.0,
                    initial_value=24.0,
                ),
            ),
        ]

    @classmethod
    def get_sensor_definitions(cls) -> list[SensorSpec]:
        return [
            SensorSpec(
                role_name="room_temp",
                measurement_type="temperature",
                measurement_key="room_temp",
                unit="°C",
                sampling_interval_ticks=10,
                profile_config=SensorProfileConfig(resolution=0.1, noise_std_dev=0.03),
            ),
            SensorSpec(
                role_name="internal_temp",
                measurement_type="temperature",
                measurement_key="evaporator_temp_c",
                unit="°C",
                sampling_interval_ticks=5,
                profile_config=SensorProfileConfig(resolution=0.1, noise_std_dev=0.05),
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
        ]

    def initialize_state(self, config: dict[str, Any]) -> None:
        self.internal_state = {
            "evaporator_temp_c": 22.0,
            "under_voltage_cutout": False,
        }

    def compute_electrical_load(
        self, active_faults: list[Any]
    ) -> ElectricalLoadDemand:
        jam_mult = 1.0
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
            if fctx.fault_type == "mechanical_jam":
                jam_mult = max(
                    1.0, float(fctx.parameters.get("locked_rotor_current_multiplier", 3.5))
                )

        comp = self.actuators.get("compressor")
        fan = self.actuators.get("fan_speed")
        comp_duty = float(comp.state.current_value) if comp is not None else 0.0
        fan_spd = float(fan.state.current_value) if fan is not None else 0.0

        p_comp = (
            (float(self.operating_params["rated_cooling_capacity_w"]) * comp_duty)
            / float(self.operating_params["cop"])
        ) * jam_mult
        p_fan = float(self.operating_params["fan_power_w"]) * fan_spd
        total_p = p_comp + p_fan

        if total_p <= 1e-6:
            return ElectricalLoadDemand(
                appliance_uuid=self.identity.uuid,
                terminal_node_uuid=self.terminal_node_uuid,
                phase_config=self.phase_config,
                load_type=LoadModelType.OFF_OPEN,
            )

        return ElectricalLoadDemand(
            appliance_uuid=self.identity.uuid,
            terminal_node_uuid=self.terminal_node_uuid,
            phase_config=self.phase_config,
            load_type=LoadModelType.CONSTANT_POWER,
            active_power_w=total_p,
            power_factor=float(self.operating_params["power_factor"]),
            min_operating_voltage_v=float(self.operating_params["min_operating_voltage_v"]),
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

        v_min = float(self.operating_params["min_operating_voltage_v"])
        v_term = (
            min(electrical_cond.terminal_voltage_v.values())
            if electrical_cond.terminal_voltage_v
            else 0.0
        )
        running_ok = electrical_cond.is_energized and v_term >= v_min
        self.internal_state["under_voltage_cutout"] = not running_ok

        eff_mult = 1.0
        jammed = False
        for fctx in active_faults:
            if fctx.fault_type == "efficiency_degradation":
                eff_mult *= float(fctx.parameters.get("efficiency_multiplier", 0.5))
            elif fctx.fault_type == "mechanical_jam":
                jammed = True

        comp = self.actuators.get("compressor")
        fan = self.actuators.get("fan_speed")
        comp_duty = float(comp.state.current_value) if comp is not None else 0.0
        fan_spd = max(0.2, float(fan.state.current_value)) if fan is not None else 0.5

        q_evap_cool = (
            float(self.operating_params["rated_cooling_capacity_w"])
            * comp_duty
            * eff_mult
            if (running_ok and not jammed and comp_duty > 1e-6)
            else 0.0
        )

        t_evap = float(self.internal_state["evaporator_temp_c"])
        c_evap = float(self.operating_params["evaporator_thermal_mass_j_per_k"])
        ua_coil = 180.0 * fan_spd
        q_from_room = ua_coil * (room_env.temperature_c - t_evap)
        d_evap = ((q_from_room - q_evap_cool) * dt_seconds) / c_evap
        t_evap = max(-10.0, min(60.0, t_evap + d_evap))
        self.internal_state["evaporator_temp_c"] = t_evap

        return RoomThermalEffect(thermal_power_w=-q_from_room)
