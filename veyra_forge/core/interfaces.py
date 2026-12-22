"""Shared contracts, immutable value objects, protocols, enums, and error taxonomy for Veyra Forge."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Optional, Protocol, runtime_checkable


SCHEMA_VERSION = "1.0"
SYSTEM_NAME = "Veyra Forge"
ARCHIVE_FORMAT_VERSION = "1.0"


def utc_now_iso() -> str:
    """Return current UTC timestamp in ISO-8601 format (diagnostic use only)."""
    return datetime.now(timezone.utc).isoformat()


class EntityType(str, Enum):
    SUPPLY = "SUPPLY"
    DISTRIBUTION_BOARD = "DISTRIBUTION_BOARD"
    ROOM = "ROOM"
    CIRCUIT = "CIRCUIT"
    NODE = "NODE"
    CONNECTION = "CONNECTION"
    MCB = "MCB"
    APPLIANCE = "APPLIANCE"
    SENSOR = "SENSOR"
    ACTUATOR = "ACTUATOR"
    FAULT = "FAULT"


class LifecycleState(str, Enum):
    REGISTERED = "REGISTERED"
    INITIALIZED = "INITIALIZED"
    ACTIVE = "ACTIVE"
    PAUSED = "PAUSED"
    DISABLED = "DISABLED"
    REMOVED = "REMOVED"
    ARCHIVED = "ARCHIVED"


class SimulationState(str, Enum):
    CREATED = "CREATED"
    READY = "READY"
    RUNNING = "RUNNING"
    PAUSED = "PAUSED"
    STEPPING = "STEPPING"
    RESTARTING = "RESTARTING"
    STOPPING = "STOPPING"
    STOPPED = "STOPPED"
    ERROR = "ERROR"


class SubsystemType(str, Enum):
    ELECTRICAL_SOLVER = "ELECTRICAL_SOLVER"
    APPLIANCE = "APPLIANCE"
    ACTUATOR = "ACTUATOR"
    SENSOR = "SENSOR"
    ROOM_ENV = "ROOM_ENV"
    PROTECTION = "PROTECTION"
    FAULT_SCHEDULER = "FAULT_SCHEDULER"
    MQTT_PUBLISH = "MQTT_PUBLISH"
    CHECKPOINT = "CHECKPOINT"


class HealthStatus(str, Enum):
    HEALTHY = "HEALTHY"
    DEGRADED = "DEGRADED"
    FAILED = "FAILED"


class ErrorCategory(str, Enum):
    CONFIGURATION = "CONFIGURATION"
    REGISTRY_IDENTITY = "REGISTRY_IDENTITY"
    GRAPH_VALIDATION = "GRAPH_VALIDATION"
    ELECTRICAL_SOLVER = "ELECTRICAL_SOLVER"
    APPLIANCE_MODEL = "APPLIANCE_MODEL"
    SENSOR_ACTUATOR = "SENSOR_ACTUATOR"
    FAULT_ENGINE = "FAULT_ENGINE"
    MQTT_COMMUNICATION = "MQTT_COMMUNICATION"
    PERSISTENCE = "PERSISTENCE"
    SCHEDULING_TIMING = "SCHEDULING_TIMING"


@dataclass(frozen=True)
class EntityIdentity:
    human_id: str
    uuid: str
    entity_type: EntityType
    parent_uuid: Optional[str] = None
    model_version: str = "1.0.0"

    def to_dict(self) -> dict[str, Any]:
        return {
            "human_id": self.human_id,
            "uuid": self.uuid,
            "entity_type": self.entity_type.value,
            "parent_uuid": self.parent_uuid,
            "model_version": self.model_version,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "EntityIdentity":
        return cls(
            human_id=str(data["human_id"]),
            uuid=str(data["uuid"]),
            entity_type=EntityType(data["entity_type"]),
            parent_uuid=data.get("parent_uuid"),
            model_version=str(data.get("model_version", "1.0.0")),
        )


@dataclass(frozen=True)
class ValidationResult:
    valid: bool
    errors: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()

    @classmethod
    def ok(cls, warnings: Optional[list[str]] = None) -> "ValidationResult":
        return cls(valid=True, errors=(), warnings=tuple(warnings or ()))

    @classmethod
    def fail(
        cls, errors: list[str], warnings: Optional[list[str]] = None
    ) -> "ValidationResult":
        return cls(valid=False, errors=tuple(errors), warnings=tuple(warnings or ()))

    def merge(self, other: "ValidationResult") -> "ValidationResult":
        return ValidationResult(
            valid=self.valid and other.valid,
            errors=self.errors + other.errors,
            warnings=self.warnings + other.warnings,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "valid": self.valid,
            "errors": list(self.errors),
            "warnings": list(self.warnings),
        }


@dataclass(frozen=True)
class ComponentHealth:
    component_name: str
    status: HealthStatus
    last_heartbeat_wall_time: str
    queue_depth: int = 0
    error_count: int = 0
    details: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "component_name": self.component_name,
            "status": self.status.value,
            "last_heartbeat_wall_time": self.last_heartbeat_wall_time,
            "queue_depth": self.queue_depth,
            "error_count": self.error_count,
            "details": dict(self.details),
        }


@dataclass(frozen=True)
class TickContext:
    simulation_id: str
    run_id: str
    tick: int
    sim_time_ms: int
    dt_seconds: float
    wall_time_iso: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "simulation_id": self.simulation_id,
            "run_id": self.run_id,
            "tick": self.tick,
            "sim_time_ms": self.sim_time_ms,
            "dt_seconds": self.dt_seconds,
            "wall_time_iso": self.wall_time_iso,
        }


@runtime_checkable
class Serializable(Protocol):
    def serialize_state(self) -> dict[str, Any]:
        ...

    def restore_state(self, state_dict: dict[str, Any]) -> None:
        ...


@runtime_checkable
class Schedulable(Protocol):
    component_id: str
    subsystem_type: SubsystemType

    def is_enabled(self) -> bool:
        ...


@runtime_checkable
class Validatable(Protocol):
    def validate(self) -> ValidationResult:
        ...


@runtime_checkable
class HealthReportable(Protocol):
    def get_health(self) -> ComponentHealth:
        ...


class VeyraForgeError(Exception):
    """Root structured exception for all Veyra Forge subsystems."""

    default_category: ErrorCategory = ErrorCategory.CONFIGURATION

    def __init__(
        self,
        message: str,
        *,
        error_category: Optional[ErrorCategory] = None,
        component_id: Optional[str] = None,
        tick: Optional[int] = None,
        sim_time_ms: Optional[int] = None,
        recoverable: bool = True,
        details: Optional[dict[str, Any]] = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.error_category = error_category or self.default_category
        self.component_id = component_id
        self.tick = tick
        self.sim_time_ms = sim_time_ms
        self.recoverable = recoverable
        self.details = dict(details or {})

    def to_dict(self) -> dict[str, Any]:
        return {
            "error_type": self.__class__.__name__,
            "error_category": self.error_category.value,
            "message": self.message,
            "component_id": self.component_id,
            "tick": self.tick,
            "sim_time_ms": self.sim_time_ms,
            "recoverable": self.recoverable,
            "details": dict(self.details),
        }


class ConfigurationError(VeyraForgeError):
    default_category = ErrorCategory.CONFIGURATION


class RegistryIdentityError(VeyraForgeError):
    default_category = ErrorCategory.REGISTRY_IDENTITY


class GraphValidationError(VeyraForgeError):
    default_category = ErrorCategory.GRAPH_VALIDATION


class ElectricalSolverError(VeyraForgeError):
    default_category = ErrorCategory.ELECTRICAL_SOLVER


class ApplianceModelError(VeyraForgeError):
    default_category = ErrorCategory.APPLIANCE_MODEL


class SensorActuatorError(VeyraForgeError):
    default_category = ErrorCategory.SENSOR_ACTUATOR


class FaultEngineError(VeyraForgeError):
    default_category = ErrorCategory.FAULT_ENGINE


class MQTTCommunicationError(VeyraForgeError):
    default_category = ErrorCategory.MQTT_COMMUNICATION


class PersistenceError(VeyraForgeError):
    default_category = ErrorCategory.PERSISTENCE


class SchedulingTimingError(VeyraForgeError):
    default_category = ErrorCategory.SCHEDULING_TIMING
