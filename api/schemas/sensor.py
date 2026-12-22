"""Sensor inspection and time-series telemetry history schemas."""

from __future__ import annotations

from typing import Any, Optional
from pydantic import BaseModel, Field


class SensorProfileResponse(BaseModel):
    min_range: Optional[float] = None
    max_range: Optional[float] = None
    resolution: Optional[float] = None
    accuracy_error_pct: float = 0.0
    static_bias: float = 0.0
    drift_rate_per_hour: float = 0.0
    noise_std_dev: float = 0.0
    accumulated_drift: float = 0.0


class SensorMeasurementResponse(BaseModel):
    sensor_id: str
    object_id: str
    measurement_type: str
    value: Optional[float] = None
    unit: str = ""
    tick: Optional[int] = None
    sim_time_ms: Optional[int] = None
    quality: str = "UNAVAILABLE"
    wall_time_iso: Optional[str] = None


class SensorResponse(BaseModel):
    id: str
    uuid: str
    parent_id: str
    measurement_type: str
    unit: str = ""
    sampling_interval_ticks: int = 1
    enabled: bool = True
    profile: SensorProfileResponse = Field(default_factory=SensorProfileResponse)
    latest_measurement: Optional[SensorMeasurementResponse] = None
    active_fault_ids: list[str] = Field(default_factory=list)


class CreateSensorRequest(BaseModel):
    parent_id: str = Field(..., min_length=1)
    measurement_type: str = Field(..., min_length=1)
    sampling_interval_ticks: int = Field(default=5, ge=1)
    profile: dict[str, Any] = Field(default_factory=dict)


class TelemetryHistoryPoint(BaseModel):
    tick: int
    sim_time_ms: int
    value: float
    quality: str = "GOOD"


class TelemetryHistoryResponse(BaseModel):
    target_id: str
    metric: str
    unit: str = ""
    ticks: list[int] = Field(default_factory=list)
    sim_times_ms: list[int] = Field(default_factory=list)
    values: list[float] = Field(default_factory=list)
    quality: list[str] = Field(default_factory=list)
