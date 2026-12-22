"""Refrigerator reference appliance plugin with independent insulated compartment thermal model."""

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


class RefrigeratorAppliance(BaseAppliance):
    PLUGIN_TYPE = "refrigerator"
    MODEL_VERSION = "1.0.0"

    @classmethod
    def get_config_schema(cls) -> dict[str, dict[str, Any]]:
        return {
            "initial_compartment_temp_c": {"type": "float", "default": 4.0, "min": -25.0, "max": 35.0},
            "compartment_thermal_mass_j_per_k": {"type": "float", "default": 18000.0, "min": 500.0},
            "insulation_conductance_w_per_k": {"type": "float", "default": 2.0, "min": 0.1},
            "door_open_conductance_w_per_k": {"type": "float", "default": 35.0, "min": 1.0},
            "compressor_power_w": {"type": "float", "default": 150.0, "min": 20.0},
            "cop": {"type": "float", "default": 2.5, "min": 0.5, "max": 8.0},
            "power_factor": {"type": "float", "default": 0.85, "min": 0.5, "max": 1.0},
            "min_operating_voltage_v": {"type": "float", "default": 180.0, "min": 50.0},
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
                    max_ramp_rate_per_sec=1.0,
                    min_off_time_s=3.0,
                    initial_value=0.0,
                ),
            ),
            ActuatorSpec(
                role_name="door_actuator",
                config=ActuatorConfig(
                    actuator_type=ActuatorType.RELAY_SWITCH,
                    unit="state",
                    allowed_states=("CLOSED", "OPEN"),
                    initial_value="CLOSED",
                ),
            ),
        ]

    @classmethod
    def get_sensor_definitions(cls) -> list[SensorSpec]:
        return [
            SensorSpec(
                role_name="compartment_temp",
                measurement_type="temperature",
                measurement_key="compartment_temp_c",
                unit="°C",
                sampling_interval_ticks=10,
                profile_config=SensorProfileConfig(resolution=0.1, noise_std_dev=0.02),
            ),
            SensorSpec(
                role_name="door_state",
                measurement_type="door_state",
                measurement_key="door_state",
                unit="state",
                sampling_interval_ticks=1,
                profile_config=SensorProfileConfig(),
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
            "compartment_temp_c": float(config.get("initial_compartment_temp_c", 4.0)),
            "door_state": "CLOSED",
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
                    1.0, float(fctx.parameters.get("locked_rotor_current_multiplier", 3.0))
                )

        comp = self.actuators.get("compressor")
        duty = float(comp.state.current_value) if comp is not None else 0.0
        if duty <= 1e-6:
            return ElectricalLoadDemand(
                appliance_uuid=self.identity.uuid,
                terminal_node_uuid=self.terminal_node_uuid,
                phase_config=self.phase_config,
                load_type=LoadModelType.OFF_OPEN,
            )

        p_comp = float(self.operating_params["compressor_power_w"]) * duty * jam_mult
        return ElectricalLoadDemand(
            appliance_uuid=self.identity.uuid,
            terminal_node_uuid=self.terminal_node_uuid,
            phase_config=self.phase_config,
            load_type=LoadModelType.CONSTANT_POWER,
            active_power_w=p_comp,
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

        door_act = self.actuators.get("door_actuator")
        if door_act is not None:
            self.internal_state["door_state"] = str(door_act.state.current_value)
        door_open = str(self.internal_state.get("door_state", "CLOSED")).upper() == "OPEN"

        eff_mult = 1.0
        cond_mult = 1.0
        jammed = False
        for fctx in active_faults:
            if fctx.fault_type == "efficiency_degradation":
                eff_mult *= float(fctx.parameters.get("efficiency_multiplier", 0.6))
            elif fctx.fault_type == "insulation_leak":
                cond_mult *= float(fctx.parameters.get("conductance_multiplier", 2.5))
            elif fctx.fault_type == "mechanical_jam":
                jammed = True

        u_base = (
            float(self.operating_params["door_open_conductance_w_per_k"])
            if door_open
            else float(self.operating_params["insulation_conductance_w_per_k"])
        )
        u_eff = u_base * cond_mult
        t_comp = float(self.internal_state["compartment_temp_c"])
        q_leak = u_eff * (room_env.temperature_c - t_comp)

        p_elec = electrical_cond.active_power_w if electrical_cond.is_energized else 0.0
        q_cool = (
            p_elec * float(self.operating_params["cop"]) * eff_mult
            if (electrical_cond.is_energized and not jammed and p_elec > 0.0)
            else 0.0
        )

        c_comp = float(self.operating_params["compartment_thermal_mass_j_per_k"])
        d_temp = ((q_leak - q_cool) * dt_seconds) / c_comp
        self.internal_state["compartment_temp_c"] = max(-30.0, min(60.0, t_comp + d_temp))

        # Net heat rejected into parent room: condenser heat minus heat leaked into compartment
        q_room_net = (q_cool + p_elec) - q_leak
        return RoomThermalEffect(thermal_power_w=q_room_net)
