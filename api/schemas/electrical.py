"""Electrical supply, cable drop, and solver diagnostic schemas."""

from __future__ import annotations

from typing import Optional
from pydantic import BaseModel, Field

from api.schemas.common import SnapshotMeta
from api.schemas.infrastructure import CircuitResponse, DistributionBoardResponse


class SupplyStatusResponse(BaseModel):
    id: str
    phase_system: str
    nominal_voltage_v: float
    nominal_frequency_hz: float = 50.0
    frequency_hz: float = 50.0
    phase_voltages_v: dict[str, float] = Field(default_factory=dict)
    phase_currents_a: dict[str, float] = Field(default_factory=dict)
    phase_energized: dict[str, bool] = Field(default_factory=dict)
    total_active_power_w: float = 0.0
    total_reactive_power_var: float = 0.0
    total_apparent_power_va: float = 0.0
    power_factor: Optional[float] = None
    active_supply_fault_ids: list[str] = Field(default_factory=list)


class EdgeVoltageDrop(BaseModel):
    edge_id: str
    source: str
    target: str
    resistance_ohm: float = 0.0
    current_a: dict[str, float] = Field(default_factory=dict)
    voltage_drop_v: dict[str, float] = Field(default_factory=dict)


class SolverDiagnosticsResponse(BaseModel):
    converged: bool = True
    iterations_used: int = 0
    recalculations_used: int = 0
    max_residual_v: float = 0.0
    last_solve_duration_ms: float = 0.0
    last_error: Optional[str] = None


class ElectricalOverviewResponse(BaseModel):
    meta: SnapshotMeta
    supply: SupplyStatusResponse
    distribution_boards: list[DistributionBoardResponse] = Field(default_factory=list)
    circuits: list[CircuitResponse] = Field(default_factory=list)
    voltage_drops: list[EdgeVoltageDrop] = Field(default_factory=list)
    solver: SolverDiagnosticsResponse = Field(default_factory=SolverDiagnosticsResponse)
