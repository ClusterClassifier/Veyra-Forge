"""Top-level simulation identity, control requests, and FullSystemStateResponse."""

from __future__ import annotations

from typing import Optional
from pydantic import BaseModel, Field

from api.schemas.actuator import ActuatorResponse
from api.schemas.appliance import ApplianceResponse
from api.schemas.clock import ClockStateResponse
from api.schemas.common import SnapshotMeta
from api.schemas.diagnostics import DiagnosticsOverviewResponse
from api.schemas.electrical import ElectricalOverviewResponse
from api.schemas.fault import FaultResponse
from api.schemas.infrastructure import InfrastructureSummaryResponse
from api.schemas.sensor import SensorResponse


class SimulationIdentity(BaseModel):
    simulation_id: str
    run_id: str
    state: str
    master_seed: Optional[int] = None


class StepRequest(BaseModel):
    count: int = Field(default=1, ge=1, le=1000)


class SpeedChangeRequest(BaseModel):
    speed_multiplier: float = Field(..., gt=0.0, le=100.0)


class NewSimulationRequest(BaseModel):
    master_seed: Optional[int] = None
    config_profile: Optional[str] = None


class StateSummaryResponse(BaseModel):
    meta: SnapshotMeta
    simulation: SimulationIdentity
    clock: ClockStateResponse
    total_active_power_w: float = 0.0
    supply_voltage_v: float = 0.0
    room_count: int = 0
    circuit_count: int = 0
    appliance_count: int = 0
    active_fault_count: int = 0
    tripped_mcb_count: int = 0


class FullSystemStateResponse(BaseModel):
    meta: SnapshotMeta
    simulation: SimulationIdentity
    clock: ClockStateResponse
    infrastructure: InfrastructureSummaryResponse
    appliances: list[ApplianceResponse] = Field(default_factory=list)
    sensors: list[SensorResponse] = Field(default_factory=list)
    actuators: list[ActuatorResponse] = Field(default_factory=list)
    faults: list[FaultResponse] = Field(default_factory=list)
    electrical: ElectricalOverviewResponse
    diagnostics: DiagnosticsOverviewResponse
