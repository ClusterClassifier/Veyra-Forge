"""ActuatorCommand, CommandAcknowledgement, lifecycle statuses, and validation."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Optional

from veyra_forge.core.interfaces import SCHEMA_VERSION, ValidationResult, utc_now_iso


class CommandStatus(str, Enum):
    RECEIVED = "RECEIVED"
    ACCEPTED = "ACCEPTED"
    REJECTED = "REJECTED"
    SCHEDULED = "SCHEDULED"
    APPLIED = "APPLIED"
    FAILED = "FAILED"
    SUPERSEDED = "SUPERSEDED"


@dataclass(frozen=True)
class ActuatorCommand:
    command_id: str
    simulation_id: str
    target_appliance_id: str
    target_actuator_id: str
    requested_value: Any
    issued_by: str
    target_actuator_uuid: Optional[str] = None
    unit: Optional[str] = None
    issued_wall_time_iso: str = field(default_factory=utc_now_iso)
    apply_at_tick: Optional[int] = None
    schema_version: str = SCHEMA_VERSION

    @classmethod
    def create(
        cls,
        *,
        simulation_id: str,
        target_appliance_id: str,
        target_actuator_id: str,
        requested_value: Any,
        issued_by: str = "terminal",
        unit: Optional[str] = None,
        apply_at_tick: Optional[int] = None,
        command_id: Optional[str] = None,
    ) -> "ActuatorCommand":
        return cls(
            command_id=command_id or str(uuid.uuid4()),
            simulation_id=simulation_id,
            target_appliance_id=target_appliance_id,
            target_actuator_id=target_actuator_id,
            requested_value=requested_value,
            issued_by=issued_by,
            unit=unit,
            apply_at_tick=apply_at_tick,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "command_id": self.command_id,
            "simulation_id": self.simulation_id,
            "target_appliance_id": self.target_appliance_id,
            "target_actuator_id": self.target_actuator_id,
            "target_actuator_uuid": self.target_actuator_uuid,
            "requested_value": self.requested_value,
            "unit": self.unit,
            "issued_by": self.issued_by,
            "issued_wall_time_iso": self.issued_wall_time_iso,
            "apply_at_tick": self.apply_at_tick,
            "schema_version": self.schema_version,
        }


@dataclass(frozen=True)
class CommandAcknowledgement:
    command_id: str
    status: CommandStatus
    target_actuator_id: str
    reason: Optional[str] = None
    applied_tick: Optional[int] = None
    sim_time_ms: Optional[int] = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "command_id": self.command_id,
            "status": self.status.value,
            "target_actuator_id": self.target_actuator_id,
            "reason": self.reason,
            "applied_tick": self.applied_tick,
            "sim_time_ms": self.sim_time_ms,
        }


def validate_command(
    cmd: ActuatorCommand,
    actuator: Any,
    active_simulation_id: str,
    current_tick: int,
) -> ValidationResult:
    errors: list[str] = []
    if cmd.simulation_id != active_simulation_id:
        errors.append(
            f"simulation_id mismatch: got '{cmd.simulation_id}', expected '{active_simulation_id}'"
        )
    if actuator is None:
        return ValidationResult.fail([f"INVALID_TARGET: unknown actuator '{cmd.target_actuator_id}'"])
    if (
        cmd.target_appliance_id
        and actuator.parent_id != cmd.target_appliance_id
        and actuator.parent_uuid != cmd.target_appliance_id
    ):
        errors.append(
            f"INVALID_TARGET: actuator '{actuator.identity.human_id}' does not belong to '{cmd.target_appliance_id}'"
        )
    if cmd.apply_at_tick is not None and cmd.apply_at_tick < current_tick:
        errors.append(
            f"STALE_TICK: apply_at_tick {cmd.apply_at_tick} < current_tick {current_tick}"
        )
    val_res = actuator.validate_target(cmd.requested_value, cmd.unit)
    if not val_res.valid:
        errors.extend(val_res.errors)
    return ValidationResult.ok() if not errors else ValidationResult.fail(errors)
