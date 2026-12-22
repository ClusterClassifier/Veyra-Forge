"""Public simulation event and replay buffer schemas."""

from __future__ import annotations

from typing import Any, Literal, Optional
from pydantic import BaseModel, Field


class PublicSimulationEvent(BaseModel):
    type: Literal["simulation_event"] = "simulation_event"
    event_id: str
    sequence_number: int
    category: str
    event_type: str
    tick: int
    sim_time_ms: int
    timestamp: str
    target_id: Optional[str] = None
    target_uuid: Optional[str] = None
    payload: dict[str, Any] = Field(default_factory=dict)
    schema_version: str = "1.0.0"


class RecentEventsResponse(BaseModel):
    events: list[PublicSimulationEvent] = Field(default_factory=list)
    latest_sequence: int = 0
    truncated: bool = False
