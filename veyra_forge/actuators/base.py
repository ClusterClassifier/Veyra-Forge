"""BaseActuator with gradual physical response dynamics, ramp limits, delays, and lockouts."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Optional

from veyra_forge.core.interfaces import (
    SCHEMA_VERSION,
    EntityIdentity,
    ValidationResult,
)


class ActuatorType(str, Enum):
    RELAY_SWITCH = "RELAY_SWITCH"
    CONTINUOUS_LEVEL = "CONTINUOUS_LEVEL"
    MOTOR_SPEED = "MOTOR_SPEED"
    COMPRESSOR = "COMPRESSOR"
    HEATING_ELEMENT = "HEATING_ELEMENT"
    VALVE = "VALVE"
    SETPOINT = "SETPOINT"


@dataclass(frozen=True)
class ActuatorConfig:
    actuator_type: ActuatorType
    unit: str = ""
    min_value: Optional[float] = 0.0
    max_value: Optional[float] = 1.0
    allowed_states: Optional[tuple[str, ...]] = None
    max_ramp_rate_per_sec: Optional[float] = None
    actuation_delay_ticks: int = 0
    min_off_time_s: Optional[float] = None
    update_interval_ticks: int = 1
    initial_value: Any = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "actuator_type": self.actuator_type.value,
            "unit": self.unit,
            "min_value": self.min_value,
            "max_value": self.max_value,
            "allowed_states": list(self.allowed_states) if self.allowed_states else None,
            "max_ramp_rate_per_sec": self.max_ramp_rate_per_sec,
            "actuation_delay_ticks": self.actuation_delay_ticks,
            "min_off_time_s": self.min_off_time_s,
            "update_interval_ticks": self.update_interval_ticks,
            "initial_value": self.initial_value,
        }


@dataclass
class ActuatorRuntimeState:
    target_value: Any = 0.0
    current_value: Any = 0.0
    pending_transition_ticks: int = 0
    time_since_last_off_s: float = 9999.0
    is_stuck: bool = False
    last_command_id: Optional[str] = None
    last_updated_tick: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "target_value": self.target_value,
            "current_value": self.current_value,
            "pending_transition_ticks": self.pending_transition_ticks,
            "time_since_last_off_s": self.time_since_last_off_s,
            "is_stuck": self.is_stuck,
            "last_command_id": self.last_command_id,
            "last_updated_tick": self.last_updated_tick,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ActuatorRuntimeState":
        return cls(
            target_value=data.get("target_value", 0.0),
            current_value=data.get("current_value", 0.0),
            pending_transition_ticks=int(data.get("pending_transition_ticks", 0)),
            time_since_last_off_s=float(data.get("time_since_last_off_s", 9999.0)),
            is_stuck=bool(data.get("is_stuck", False)),
            last_command_id=data.get("last_command_id"),
            last_updated_tick=int(data.get("last_updated_tick", 0)),
        )


class BaseActuator:
    """Controllable appliance element whose physical state evolves gradually over time."""

    def __init__(
        self,
        *,
        identity: EntityIdentity,
        parent_id: str,
        parent_uuid: str,
        role_name: str,
        config: ActuatorConfig,
    ) -> None:
        self.identity = identity
        self.parent_id = parent_id
        self.parent_uuid = parent_uuid
        self.role_name = role_name
        self.config = config
        self.state = ActuatorRuntimeState(
            target_value=config.initial_value,
            current_value=config.initial_value,
            pending_transition_ticks=0,
            time_since_last_off_s=9999.0,
            is_stuck=False,
            last_command_id=None,
            last_updated_tick=0,
        )

    def _coerce_value(self, value: Any) -> Any:
        if self.config.allowed_states is not None:
            return str(value)
        if self.config.actuator_type == ActuatorType.RELAY_SWITCH and isinstance(
            value, str
        ):
            low = value.strip().lower()
            if low in ("on", "true", "1", "open"):
                return 1.0
            if low in ("off", "false", "0", "closed"):
                return 0.0
        if isinstance(value, bool):
            return 1.0 if value else 0.0
        return float(value)

    def validate_target(self, value: Any, unit: Optional[str] = None) -> ValidationResult:
        if unit and self.config.unit and unit != self.config.unit:
            return ValidationResult.fail(
                [f"INVALID_VALUE: unit mismatch '{unit}' != '{self.config.unit}'"]
            )
        if self.config.allowed_states is not None:
            sval = str(value)
            if sval not in self.config.allowed_states:
                return ValidationResult.fail(
                    [
                        f"INVALID_VALUE: '{sval}' not in allowed states {list(self.config.allowed_states)}"
                    ]
                )
            return ValidationResult.ok()

        try:
            num = float(self._coerce_value(value))
        except (TypeError, ValueError):
            return ValidationResult.fail(
                [f"INVALID_VALUE: expected numeric target, got {value!r}"]
            )

        if self.config.min_value is not None and num < self.config.min_value:
            return ValidationResult.fail(
                [
                    f"OUT_OF_RANGE: {num} < min_value {self.config.min_value} on {self.identity.human_id}"
                ]
            )
        if self.config.max_value is not None and num > self.config.max_value:
            return ValidationResult.fail(
                [
                    f"OUT_OF_RANGE: {num} > max_value {self.config.max_value} on {self.identity.human_id}"
                ]
            )
        return ValidationResult.ok()

    def set_target(self, value: Any, command_id: str, tick: int) -> None:
        coerced = self._coerce_value(value)
        if coerced != self.state.target_value:
            self.state.target_value = coerced
            if self.config.actuation_delay_ticks > 0:
                self.state.pending_transition_ticks = self.config.actuation_delay_ticks
        self.state.last_command_id = command_id
        self.state.last_updated_tick = tick

    def force_state_override(self, value: Any, tick: int) -> None:
        """Immediate physical override used strictly by logged MANUAL_INTERVENTION."""
        coerced = self._coerce_value(value)
        self.state.target_value = coerced
        self.state.current_value = coerced
        self.state.pending_transition_ticks = 0
        self.state.last_updated_tick = tick

    def step(
        self,
        dt_seconds: float,
        tick: int,
        active_appliance_faults: list[Any],
        is_energized: bool = True,
    ) -> bool:
        """Advance physical actuator state toward target. Returns True if current_value changed."""
        prev_val = self.state.current_value

        # Check stuck_actuator fault
        stuck_fault = None
        for fctx in active_appliance_faults:
            if fctx.fault_type == "stuck_actuator":
                role_or_id = fctx.parameters.get("actuator_role") or fctx.parameters.get(
                    "actuator_id"
                )
                if role_or_id is None or role_or_id in (
                    self.role_name,
                    self.identity.human_id,
                    self.identity.uuid,
                ):
                    stuck_fault = fctx
                    break

        if stuck_fault is not None:
            self.state.is_stuck = True
            if "stuck_value" in stuck_fault.parameters and stuck_fault.parameters["stuck_value"] is not None:
                self.state.current_value = self._coerce_value(
                    stuck_fault.parameters["stuck_value"]
                )
            self.state.last_updated_tick = tick
            return self.state.current_value != prev_val
        self.state.is_stuck = False

        # Track off-time for minimum off-cycle lockout (e.g., compressor)
        is_currently_off = (
            isinstance(self.state.current_value, (int, float))
            and float(self.state.current_value) <= 1e-6
        )
        if is_currently_off:
            self.state.time_since_last_off_s += dt_seconds

        # Delay countdown
        if self.state.pending_transition_ticks > 0:
            self.state.pending_transition_ticks -= 1
            if self.state.pending_transition_ticks > 0:
                self.state.last_updated_tick = tick
                return False

        # Discrete state actuators
        if self.config.allowed_states is not None:
            self.state.current_value = self.state.target_value
            self.state.last_updated_tick = tick
            return self.state.current_value != prev_val

        curr = float(self.state.current_value)
        tgt = float(self.state.target_value)

        # Enforce min_off_time lockout when starting from 0
        if (
            self.config.min_off_time_s is not None
            and curr <= 1e-6
            and tgt > 1e-6
            and self.state.time_since_last_off_s < self.config.min_off_time_s
        ):
            self.state.last_updated_tick = tick
            return False

        if abs(tgt - curr) <= 1e-9:
            self.state.current_value = tgt
        elif self.config.max_ramp_rate_per_sec is None:
            self.state.current_value = tgt
        else:
            max_step = self.config.max_ramp_rate_per_sec * dt_seconds
            delta = tgt - curr
            if abs(delta) <= max_step:
                self.state.current_value = tgt
            else:
                self.state.current_value = curr + (max_step if delta > 0 else -max_step)

        # Reset off timer if now running; reset to 0 if just turned off
        new_val = float(self.state.current_value)
        if curr > 1e-6 and new_val <= 1e-6:
            self.state.time_since_last_off_s = 0.0

        self.state.last_updated_tick = tick
        return self.state.current_value != prev_val

    def serialize_state(self) -> dict[str, Any]:
        return {
            "schema_version": SCHEMA_VERSION,
            "identity": self.identity.to_dict(),
            "parent_id": self.parent_id,
            "parent_uuid": self.parent_uuid,
            "role_name": self.role_name,
            "config": self.config.to_dict(),
            "state": self.state.to_dict(),
        }

    def restore_state(self, state_dict: dict[str, Any]) -> None:
        if "state" in state_dict:
            self.state = ActuatorRuntimeState.from_dict(state_dict["state"])
