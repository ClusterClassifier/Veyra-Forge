"""Miniature Circuit Breaker (MCB) infrastructure entity and state machine."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Optional

from veyra_forge.core.interfaces import SCHEMA_VERSION, EntityIdentity


class MCBState(str, Enum):
    CLOSED = "CLOSED"
    TRIPPED = "TRIPPED"
    MANUALLY_OPEN = "MANUALLY_OPEN"
    READY_FOR_RESET = "READY_FOR_RESET"


class TripCurveType(str, Enum):
    TYPE_B = "TYPE_B"
    TYPE_C = "TYPE_C"
    TYPE_D = "TYPE_D"
    CUSTOM = "CUSTOM"


DEFAULT_MAGNETIC_MULTIPLIER: dict[TripCurveType, float] = {
    TripCurveType.TYPE_B: 5.0,
    TripCurveType.TYPE_C: 10.0,
    TripCurveType.TYPE_D: 15.0,
    TripCurveType.CUSTOM: 5.0,
}


@dataclass(frozen=True)
class MCBConfig:
    rated_current_a: float = 16.0
    poles: int = 1
    curve_type: TripCurveType = TripCurveType.TYPE_B
    magnetic_trip_multiplier: float = 5.0
    thermal_time_constant_s: float = 120.0
    thermal_trip_threshold: float = 1.0
    cooldown_reset_threshold: float = 0.5
    auto_reset_enabled: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "rated_current_a": self.rated_current_a,
            "poles": self.poles,
            "curve_type": self.curve_type.value,
            "magnetic_trip_multiplier": self.magnetic_trip_multiplier,
            "thermal_time_constant_s": self.thermal_time_constant_s,
            "thermal_trip_threshold": self.thermal_trip_threshold,
            "cooldown_reset_threshold": self.cooldown_reset_threshold,
            "auto_reset_enabled": self.auto_reset_enabled,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "MCBConfig":
        curve = TripCurveType(data.get("curve_type", "TYPE_B"))
        return cls(
            rated_current_a=float(data.get("rated_current_a", 16.0)),
            poles=int(data.get("poles", 1)),
            curve_type=curve,
            magnetic_trip_multiplier=float(
                data.get(
                    "magnetic_trip_multiplier", DEFAULT_MAGNETIC_MULTIPLIER[curve]
                )
            ),
            thermal_time_constant_s=float(data.get("thermal_time_constant_s", 120.0)),
            thermal_trip_threshold=float(data.get("thermal_trip_threshold", 1.0)),
            cooldown_reset_threshold=float(data.get("cooldown_reset_threshold", 0.5)),
            auto_reset_enabled=bool(data.get("auto_reset_enabled", False)),
        )


@dataclass
class MCBRuntimeState:
    state: MCBState = MCBState.CLOSED
    thermal_load_fraction: float = 0.0
    last_trip_reason: Optional[str] = None
    last_trip_tick: Optional[int] = None
    trip_count: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "state": self.state.value,
            "thermal_load_fraction": self.thermal_load_fraction,
            "last_trip_reason": self.last_trip_reason,
            "last_trip_tick": self.last_trip_tick,
            "trip_count": self.trip_count,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "MCBRuntimeState":
        return cls(
            state=MCBState(data.get("state", "CLOSED")),
            thermal_load_fraction=float(data.get("thermal_load_fraction", 0.0)),
            last_trip_reason=data.get("last_trip_reason"),
            last_trip_tick=data.get("last_trip_tick"),
            trip_count=int(data.get("trip_count", 0)),
        )


@dataclass
class MCB:
    identity: EntityIdentity
    config: MCBConfig
    circuit_uuid: Optional[str] = None
    edge_uuid: Optional[str] = None
    runtime_state: MCBRuntimeState = field(default_factory=MCBRuntimeState)

    def is_conducting(self) -> bool:
        return self.runtime_state.state == MCBState.CLOSED

    def can_reset(self) -> bool:
        return (
            self.runtime_state.state in (MCBState.TRIPPED, MCBState.READY_FOR_RESET)
            and self.runtime_state.thermal_load_fraction
            <= self.config.cooldown_reset_threshold
        )

    def trip(self, reason: str, tick: int) -> bool:
        if self.runtime_state.state != MCBState.CLOSED:
            return False
        self.runtime_state.state = MCBState.TRIPPED
        self.runtime_state.last_trip_reason = reason
        self.runtime_state.last_trip_tick = tick
        self.runtime_state.trip_count += 1
        return True

    def manual_open(self, tick: int) -> tuple[bool, str]:
        if self.runtime_state.state == MCBState.MANUALLY_OPEN:
            return True, "Already manually open"
        if self.runtime_state.state == MCBState.TRIPPED:
            return False, "MCB is TRIPPED; reset required instead of open"
        self.runtime_state.state = MCBState.MANUALLY_OPEN
        return True, f"MCB {self.identity.human_id} opened at tick {tick}"

    def manual_close(self, tick: int) -> tuple[bool, str]:
        if self.runtime_state.state == MCBState.CLOSED:
            return True, "Already closed"
        if self.runtime_state.state in (MCBState.TRIPPED, MCBState.READY_FOR_RESET):
            return (
                False,
                f"MCB {self.identity.human_id} is {self.runtime_state.state.value}; must reset before closing",
            )
        self.runtime_state.state = MCBState.CLOSED
        return True, f"MCB {self.identity.human_id} closed at tick {tick}"

    def reset(self, tick: int) -> tuple[bool, str]:
        if self.runtime_state.state not in (MCBState.TRIPPED, MCBState.READY_FOR_RESET):
            return (
                False,
                f"MCB {self.identity.human_id} is {self.runtime_state.state.value}; reset only applies to TRIPPED MCBs",
            )
        if self.runtime_state.thermal_load_fraction > self.config.cooldown_reset_threshold:
            return (
                False,
                f"MCB {self.identity.human_id} thermal load {self.runtime_state.thermal_load_fraction:.2f} "
                f"exceeds cooldown threshold {self.config.cooldown_reset_threshold:.2f}",
            )
        self.runtime_state.state = MCBState.CLOSED
        return True, f"MCB {self.identity.human_id} reset and closed at tick {tick}"

    def serialize_state(self) -> dict[str, Any]:
        return {
            "schema_version": SCHEMA_VERSION,
            "identity": self.identity.to_dict(),
            "circuit_uuid": self.circuit_uuid,
            "edge_uuid": self.edge_uuid,
            "config": self.config.to_dict(),
            "runtime_state": self.runtime_state.to_dict(),
        }

    def restore_state(self, state_dict: dict[str, Any]) -> None:
        if "runtime_state" in state_dict:
            self.runtime_state = MCBRuntimeState.from_dict(state_dict["runtime_state"])
