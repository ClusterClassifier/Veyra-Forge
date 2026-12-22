"""Persistence archive (.fhr) and checkpoint schemas."""

from __future__ import annotations

from typing import Optional
from pydantic import BaseModel, Field


class ArchiveMetadataResponse(BaseModel):
    filename: str
    size_bytes: int
    created_wall_time_iso: str = ""
    archive_format_version: str = "1.0"
    simulation_id: str = ""
    run_id: str = ""
    committed_tick: int = 0
    sim_time_ms: int = 0
    master_seed: Optional[int] = None
    required_plugins: dict[str, str] = Field(default_factory=dict)
    checksum_valid: bool = True
    validation_errors: list[str] = Field(default_factory=list)


class SaveArchiveRequest(BaseModel):
    filename: str = Field(..., min_length=1, max_length=200)


class RestoreArchiveRequest(BaseModel):
    filename: str = Field(..., min_length=1, max_length=200)


class CheckpointResponse(BaseModel):
    filename: str
    size_bytes: int
    created_wall_time_iso: str
    tick: int = 0
    reason: str = ""


class CheckpointConfigRequest(BaseModel):
    interval_ticks: Optional[int] = Field(default=None, ge=1)
    max_retained_checkpoints: Optional[int] = Field(default=None, ge=1, le=100)
