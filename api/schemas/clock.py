"""Clock and scheduler schemas."""

from __future__ import annotations

from typing import Optional
from pydantic import BaseModel, Field


class ClockStateResponse(BaseModel):
    state: str
    tick: int
    sim_time_ms: int
    tick_duration_ms: int
    speed_multiplier: float
    min_speed: float = 0.05
    max_speed: float = 100.0
    missed_deadlines_count: int = 0
    last_tick_duration_real_ms: float = 0.0
    wall_time_iso: str = ""


class TickDurationUpdateRequest(BaseModel):
    tick_duration_ms: int = Field(..., ge=1, le=60000)


class SchedulerEntryResponse(BaseModel):
    component_id: str
    subsystem_type: str
    interval_ticks: int
    phase_offset_ticks: int = 0
    enabled: bool = True
    last_executed_tick: Optional[int] = None
