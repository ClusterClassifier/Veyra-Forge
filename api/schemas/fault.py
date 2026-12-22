"""Fault injection, catalog, and inspection schemas."""

from __future__ import annotations

from enum import Enum
from typing import Any, Optional
from pydantic import BaseModel, Field


class FaultDomainEnum(str, Enum):
    supply = "supply"
    circuit = "circuit"
    appliance = "appliance"
    sensor = "sensor"


class FaultStatusEnum(str, Enum):
    SCHEDULED = "SCHEDULED"
    ACTIVE = "ACTIVE"
    EXPIRED = "EXPIRED"
    CANCELLED = "CANCELLED"


class CreateFaultRequest(BaseModel):
    domain: FaultDomainEnum
    fault_type: str = Field(..., min_length=1)
    target_id: str = Field(..., min_length=1)
    start_tick: Optional[int] = Field(default=None, ge=0)
    duration_ticks: Optional[int] = Field(default=None, ge=1)
    severity: float = Field(default=1.0, ge=0.0, le=1.0)
    parameters: dict[str, Any] = Field(default_factory=dict)


class RemoveFaultRequest(BaseModel):
    reason: Optional[str] = None


class FaultResponse(BaseModel):
    fault_id: str
    uuid: str
    domain: str
    fault_type: str
    scope: str = ""
    target_id: str
    target_uuid: Optional[str] = None
    status: str
    start_tick: int = 0
    end_tick: Optional[int] = None
    severity: float = 1.0
    parameters: dict[str, Any] = Field(default_factory=dict)
    rng_stream_key: Optional[str] = None
    creation_event_id: Optional[str] = None
    activation_event_id: Optional[str] = None


class FaultTypeDescriptor(BaseModel):
    fault_type: str
    description: str
    parameters: dict[str, Any] = Field(default_factory=dict)


class FaultCatalogResponse(BaseModel):
    domains: dict[str, list[FaultTypeDescriptor]]
