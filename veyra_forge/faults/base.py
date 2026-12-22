"""Canonical FaultInstance model, lifecycle enums, and BaseFaultDomain contract."""

from __future__ import annotations

import copy
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Optional

from veyra_forge.core.interfaces import (
    SCHEMA_VERSION,
    TickContext,
    ValidationResult,
)
from veyra_forge.core.rng import DeterministicRNGStream


class FaultStatus(str, Enum):
    SCHEDULED = "SCHEDULED"
    ACTIVE = "ACTIVE"
    EXPIRED = "EXPIRED"
    CANCELLED = "CANCELLED"


class FaultScope(str, Enum):
    SUPPLY = "SUPPLY"
    CIRCUIT = "CIRCUIT"
    EDGE = "EDGE"
    NODE = "NODE"
    APPLIANCE = "APPLIANCE"
    SENSOR = "SENSOR"


@dataclass(frozen=True)
class FaultEffectContext:
    """Structured effect descriptor supplied by FaultManager to domain models."""

    fault_id: str
    fault_uuid: str
    domain: str
    fault_type: str
    scope: FaultScope
    target_id: str
    target_uuid: str
    severity: float
    parameters: dict[str, Any] = field(default_factory=dict)


@dataclass
class FaultInstance:
    fault_id: str
    uuid: str
    domain: str
    fault_type: str
    scope: FaultScope
    target_id: str
    target_uuid: str
    start_tick: int
    end_tick: Optional[int]
    duration_ticks: Optional[int]
    severity: float
    parameters: dict[str, Any]
    rng_stream_key: str
    status: FaultStatus = FaultStatus.SCHEDULED
    creation_event_id: str = ""
    activation_event_id: Optional[str] = None
    activated_sim_time_ms: Optional[int] = None

    def serialize_state(self) -> dict[str, Any]:
        return {
            "schema_version": SCHEMA_VERSION,
            "fault_id": self.fault_id,
            "uuid": self.uuid,
            "domain": self.domain,
            "fault_type": self.fault_type,
            "scope": self.scope.value,
            "target_id": self.target_id,
            "target_uuid": self.target_uuid,
            "start_tick": self.start_tick,
            "end_tick": self.end_tick,
            "duration_ticks": self.duration_ticks,
            "severity": self.severity,
            "parameters": copy.deepcopy(self.parameters),
            "rng_stream_key": self.rng_stream_key,
            "status": self.status.value,
            "creation_event_id": self.creation_event_id,
            "activation_event_id": self.activation_event_id,
            "activated_sim_time_ms": self.activated_sim_time_ms,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "FaultInstance":
        return cls(
            fault_id=str(data["fault_id"]),
            uuid=str(data["uuid"]),
            domain=str(data["domain"]),
            fault_type=str(data["fault_type"]),
            scope=FaultScope(data["scope"]),
            target_id=str(data["target_id"]),
            target_uuid=str(data["target_uuid"]),
            start_tick=int(data["start_tick"]),
            end_tick=data.get("end_tick"),
            duration_ticks=data.get("duration_ticks"),
            severity=float(data.get("severity", 1.0)),
            parameters=copy.deepcopy(data.get("parameters", {})),
            rng_stream_key=str(data["rng_stream_key"]),
            status=FaultStatus(data["status"]),
            creation_event_id=str(data.get("creation_event_id", "")),
            activation_event_id=data.get("activation_event_id"),
            activated_sim_time_ms=data.get("activated_sim_time_ms"),
        )


class BaseFaultDomain(ABC):
    """Abstract contract for each independent fault domain."""

    DOMAIN_NAME: str = ""
    SUPPORTED_FAULT_TYPES: set[str] = set()

    @abstractmethod
    def validate_fault_spec(
        self,
        fault_type: str,
        target_entity: Any,
        parameters: dict[str, Any],
        severity: float,
    ) -> ValidationResult:
        """Validate target compatibility, fault_type, severity, and parameters."""

    @abstractmethod
    def resolve_scope(self, target_entity: Any) -> FaultScope:
        """Map target entity to its canonical FaultScope."""

    @abstractmethod
    def build_effect_context(
        self,
        fault: FaultInstance,
        tick_ctx: TickContext,
        rng_stream: DeterministicRNGStream,
    ) -> FaultEffectContext:
        """Produce structured effect parameters for downstream physics/measurement models."""
