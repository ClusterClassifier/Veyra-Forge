"""Actuator inspection and control schemas."""

from __future__ import annotations

from typing import Any, Optional
from pydantic import BaseModel, Field


class ActuatorResponse(BaseModel):
    id: str
    uuid: str
    appliance_id: str
    role_name: str = ""
    actuator_type: str
    unit: str = ""
    target_value: Any = None
    current_value: Any = None
    min_value: Optional[float] = None
    max_value: Optional[float] = None
    allowed_states: Optional[list[Any]] = None
    max_ramp_rate_per_sec: Optional[float] = None
    actuation_delay_ticks: int = 0
    is_stuck: bool = False
    last_command_id: Optional[str] = None
    last_updated_tick: int = 0


class SetActuatorRequest(BaseModel):
    requested_value: Any
    unit: Optional[str] = None
    apply_at_tick: Optional[int] = None
    request_id: Optional[str] = None


class CreateActuatorRequest(BaseModel):
    appliance_id: str = Field(..., min_length=1)
    actuator_type: str = Field(..., min_length=1)
    config: dict[str, Any] = Field(default_factory=dict)
