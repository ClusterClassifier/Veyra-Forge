"""Abstract BaseAppliance plugin contract enforcing strict component isolation."""

from __future__ import annotations

import copy
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Optional

from veyra_forge.actuators.base import ActuatorConfig, BaseActuator
from veyra_forge.core.interfaces import (
    SCHEMA_VERSION,
    ApplianceModelError,
    EntityIdentity,
)
from veyra_forge.core.rng import DeterministicRNGStream
from veyra_forge.electrical.loads import (
    ElectricalLoadDemand,
    TerminalElectricalCondition,
)
from veyra_forge.infrastructure.nodes import PhaseAssignment
from veyra_forge.infrastructure.rooms import RoomEnvironmentReadView, RoomThermalEffect
from veyra_forge.sensors.base import BaseSensor
from veyra_forge.sensors.profiles import SensorProfileConfig


@dataclass(frozen=True)
class ActuatorSpec:
    role_name: str
    config: ActuatorConfig


@dataclass(frozen=True)
class SensorSpec:
    role_name: str
    measurement_type: str
    measurement_key: str
    unit: str
    sampling_interval_ticks: int = 1
    profile_config: SensorProfileConfig = field(default_factory=SensorProfileConfig)


class BaseAppliance(ABC):
    """Abstract base class for all Veyra Forge appliance plugins."""

    PLUGIN_TYPE: str = ""
    MODEL_VERSION: str = "1.0.0"

    def __init__(
        self,
        *,
        identity: EntityIdentity,
        room_uuid: str,
        circuit_uuid: str,
        terminal_node_uuid: str,
        phase_config: PhaseAssignment,
        operating_params: dict[str, Any],
        rng_stream: Optional[DeterministicRNGStream] = None,
    ) -> None:
        self.identity = identity
        self.appliance_type = self.PLUGIN_TYPE
        self.room_uuid = room_uuid
        self.circuit_uuid = circuit_uuid
        self.terminal_node_uuid = terminal_node_uuid
        self.phase_config = phase_config
        self.operating_params: dict[str, Any] = copy.deepcopy(operating_params)
        self.internal_state: dict[str, Any] = {}
        self.actuators: dict[str, BaseActuator] = {}
        self.sensors: dict[str, BaseSensor] = {}
        self.rng_stream = rng_stream
        self.last_electrical_condition: Optional[TerminalElectricalCondition] = None
        self.last_room_temp_c: float = 22.0
        self.initialize_state(self.operating_params)

    @classmethod
    @abstractmethod
    def get_config_schema(cls) -> dict[str, dict[str, Any]]:
        """Declare required/optional operating parameters, types, defaults, and bounds."""

    @classmethod
    @abstractmethod
    def get_actuator_definitions(cls) -> list[ActuatorSpec]:
        """Declare attachment points and default actuator configs."""

    @classmethod
    @abstractmethod
    def get_sensor_definitions(cls) -> list[SensorSpec]:
        """Declare attachment points and default sensor configs."""

    @abstractmethod
    def initialize_state(self, config: dict[str, Any]) -> None:
        """Set deterministic initial internal physical state."""

    @abstractmethod
    def compute_electrical_load(
        self, active_faults: list[Any]
    ) -> ElectricalLoadDemand:
        """Compute current tick's standardized electrical load demand."""

    @abstractmethod
    def step_physics(
        self,
        dt_seconds: float,
        electrical_cond: TerminalElectricalCondition,
        room_env: RoomEnvironmentReadView,
        active_faults: list[Any],
    ) -> RoomThermalEffect:
        """Advance internal physical state and return thermal/moisture effect on parent room."""

    def read_measurable_value(self, measurement_key: str) -> Any:
        if measurement_key in ("supply_voltage", "terminal_voltage_v", "voltage"):
            if self.last_electrical_condition is None:
                return 0.0
            vals = list(self.last_electrical_condition.terminal_voltage_v.values())
            return vals[0] if vals else 0.0
        if measurement_key in ("current", "current_a"):
            if self.last_electrical_condition is None:
                return 0.0
            vals = list(self.last_electrical_condition.current_a.values())
            return max(vals) if vals else 0.0
        if measurement_key in ("power", "active_power_w"):
            if self.last_electrical_condition is None:
                return 0.0
            return self.last_electrical_condition.active_power_w
        if measurement_key in ("room_temp", "room_temp_c"):
            return self.last_room_temp_c
        if measurement_key in self.internal_state:
            return self.internal_state[measurement_key]
        raise KeyError(
            f"Unknown measurement key '{measurement_key}' on {self.identity.human_id}"
        )

    def apply_manual_intervention(self, param: str, value: Any) -> None:
        if param not in self.internal_state:
            raise ApplianceModelError(
                f"Unknown internal state parameter '{param}' on {self.identity.human_id}",
                component_id=self.identity.human_id,
            )
        cur = self.internal_state[param]
        if isinstance(cur, bool):
            if isinstance(value, str):
                self.internal_state[param] = value.lower() in ("true", "1", "yes", "open")
            else:
                self.internal_state[param] = bool(value)
        elif isinstance(cur, (int, float)):
            self.internal_state[param] = float(value)
        else:
            self.internal_state[param] = value

    def serialize_state(self) -> dict[str, Any]:
        return {
            "schema_version": SCHEMA_VERSION,
            "model_version": self.MODEL_VERSION,
            "appliance_type": self.PLUGIN_TYPE,
            "identity": self.identity.to_dict(),
            "room_uuid": self.room_uuid,
            "circuit_uuid": self.circuit_uuid,
            "terminal_node_uuid": self.terminal_node_uuid,
            "phase_config": self.phase_config.value,
            "operating_params": copy.deepcopy(self.operating_params),
            "internal_state": copy.deepcopy(self.internal_state),
            "last_room_temp_c": self.last_room_temp_c,
            "last_electrical_condition": (
                self.last_electrical_condition.to_dict()
                if self.last_electrical_condition is not None
                else None
            ),
        }

    def restore_state(self, state_dict: dict[str, Any]) -> None:
        saved_ver = state_dict.get("model_version")
        if saved_ver and saved_ver.split(".")[0] != self.MODEL_VERSION.split(".")[0]:
            raise ApplianceModelError(
                f"Incompatible model version for {self.PLUGIN_TYPE}: "
                f"archive={saved_ver}, runtime={self.MODEL_VERSION}",
                component_id=self.identity.human_id,
            )
        if "internal_state" in state_dict:
            self.internal_state = copy.deepcopy(state_dict["internal_state"])
        self.last_room_temp_c = float(state_dict.get("last_room_temp_c", 22.0))
