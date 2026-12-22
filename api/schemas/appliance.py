"""Appliance plugin and instance schemas."""

from __future__ import annotations

from typing import Any, Optional
from pydantic import BaseModel, Field


class AppliancePluginInfo(BaseModel):
    plugin_type: str
    model_version: str
    config_schema: dict[str, Any] = Field(default_factory=dict)
    default_actuators: list[str] = Field(default_factory=list)
    default_sensors: list[str] = Field(default_factory=list)


class ApplianceResponse(BaseModel):
    id: str
    uuid: str
    appliance_type: str
    model_version: str
    room_id: Optional[str] = None
    circuit_id: Optional[str] = None
    phase_config: str
    is_energized: bool = False
    terminal_voltage_v: dict[str, float] = Field(default_factory=dict)
    current_a: dict[str, float] = Field(default_factory=dict)
    active_power_w: float = 0.0
    power_factor: Optional[float] = None
    internal_state: dict[str, Any] = Field(default_factory=dict)
    operating_params: dict[str, Any] = Field(default_factory=dict)
    sensor_ids: list[str] = Field(default_factory=list)
    actuator_ids: list[str] = Field(default_factory=list)
    active_fault_ids: list[str] = Field(default_factory=list)


class CreateApplianceRequest(BaseModel):
    appliance_type: str = Field(..., min_length=1)
    circuit_id: str = Field(..., min_length=1)
    params: dict[str, Any] = Field(default_factory=dict)


class ApplianceInterventionRequest(BaseModel):
    param: str = Field(..., min_length=1)
    value: Any
    apply_at_tick: Optional[int] = None
