"""Infrastructure, topology graph, and controlled-restart write schemas."""

from __future__ import annotations

from typing import Any, Optional
from pydantic import BaseModel, Field


class RoomResponse(BaseModel):
    id: str
    uuid: str
    name: str
    temperature_c: float
    humidity_pct: Optional[float] = None
    ambient_temperature_c: float
    door_open: bool = False
    occupancy_heat_gain_w: float = 0.0
    last_net_thermal_power_w: float = 0.0
    circuit_ids: list[str] = Field(default_factory=list)


class DistributionBoardResponse(BaseModel):
    id: str
    uuid: str
    name: str
    parent_board_id: Optional[str] = None
    phase_config: str
    circuit_ids: list[str] = Field(default_factory=list)
    sub_board_ids: list[str] = Field(default_factory=list)
    phase_currents_a: dict[str, float] = Field(default_factory=dict)
    total_power_w: float = 0.0


class MCBResponse(BaseModel):
    id: str
    uuid: str
    circuit_id: Optional[str] = None
    state: str
    rated_current_a: float
    poles: int = 1
    curve_type: str
    thermal_load_fraction: float = 0.0
    last_trip_reason: Optional[str] = None
    last_trip_tick: Optional[int] = None
    trip_count: int = 0
    can_reset: bool = False


class CircuitResponse(BaseModel):
    id: str
    uuid: str
    room_id: Optional[str] = None
    distribution_board_id: Optional[str] = None
    mcb_id: Optional[str] = None
    phase_config: str
    appliance_ids: list[str] = Field(default_factory=list)
    current_a: dict[str, float] = Field(default_factory=dict)
    active_power_w: float = 0.0
    is_energized: bool = False


class GraphNodeResponse(BaseModel):
    id: str
    uuid: str
    node_type: str
    phase_config: str
    is_energized: bool = False
    voltages_v: dict[str, float] = Field(default_factory=dict)
    label: str = ""


class GraphEdgeResponse(BaseModel):
    id: str
    uuid: str
    source: str
    target: str
    connection_type: str = "CIRCUIT_CABLE"
    resistance_ohm: float = 0.0
    reactance_ohm: float = 0.0
    phase_mapping: dict[str, str] = Field(default_factory=dict)
    is_closed: bool = True
    current_a: dict[str, float] = Field(default_factory=dict)
    voltage_drop_v: dict[str, float] = Field(default_factory=dict)


class InfrastructureSummaryResponse(BaseModel):
    rooms: list[RoomResponse] = Field(default_factory=list)
    distribution_boards: list[DistributionBoardResponse] = Field(default_factory=list)
    circuits: list[CircuitResponse] = Field(default_factory=list)
    mcbs: list[MCBResponse] = Field(default_factory=list)
    nodes: list[GraphNodeResponse] = Field(default_factory=list)
    edges: list[GraphEdgeResponse] = Field(default_factory=list)
    hierarchy: dict[str, Any] = Field(default_factory=dict)


class CreateRoomRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    temperature_c: float = 22.0
    ambient_temperature_c: float = 20.0


class CreateDistributionBoardRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    phase: str = Field(default="1p", pattern="^(1p|3p|SINGLE_PHASE|THREE_PHASE_ABC)$")
    parent_board_id: Optional[str] = None


class CreateCircuitRequest(BaseModel):
    room_id: str = Field(..., min_length=1)
    distribution_board_id: str = Field(..., min_length=1)
    phase: str = Field(default="1p")
    mcb_rating_a: float = Field(default=16.0, gt=0)
    curve_type: str = Field(default="B", pattern="^(B|C|D|TYPE_B|TYPE_C|TYPE_D)$")


class RemoveObjectRequest(BaseModel):
    cascade: bool = False


class MoveApplianceRequest(BaseModel):
    target_circuit_id: str = Field(..., min_length=1)


class RoomInterventionRequest(BaseModel):
    param: str = Field(..., min_length=1)
    value: Any
    apply_at_tick: Optional[int] = None
