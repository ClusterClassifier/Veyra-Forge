"""Shared Pydantic v2 base models for Veyra Forge API."""

from __future__ import annotations

from typing import Any, Optional
from pydantic import BaseModel, Field


class APIVersionInfo(BaseModel):
    api_version: str = "1.0.0"
    api_schema_version: str = "1.0.0"
    backend_version: str = "1.0.0"
    frontend_min_version: str = "1.0.0"


class CommandEnvelopeRequest(BaseModel):
    request_id: Optional[str] = None
    command: str = Field(..., min_length=1)
    args: dict[str, Any] = Field(default_factory=dict)


class CommandExecutionResponse(BaseModel):
    request_id: str
    ok: bool
    status: str
    command_key: str
    message: str
    tick: Optional[int] = None
    sim_time_ms: Optional[int] = None
    data: dict[str, Any] = Field(default_factory=dict)
    error_category: Optional[str] = None


class APIErrorResponse(BaseModel):
    request_id: Optional[str] = None
    error_category: str
    error_code: str
    message: str
    details: dict[str, Any] = Field(default_factory=dict)
    tick: Optional[int] = None
    sim_time_ms: Optional[int] = None


class SnapshotMeta(BaseModel):
    schema_version: str = "1.0.0"
    snapshot_tick: int
    snapshot_sim_time_ms: int
    server_wall_time_iso: str
