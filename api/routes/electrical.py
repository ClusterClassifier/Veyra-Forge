"""Electrical overview and historical time-series routes."""

from typing import Optional
from fastapi import APIRouter, Depends, Query

from api.dependencies import get_state_service
from api.schemas.electrical import ElectricalOverviewResponse
from api.schemas.sensor import TelemetryHistoryResponse

router = APIRouter(prefix="/api/v1/electrical", tags=["electrical"])


@router.get("", response_model=ElectricalOverviewResponse)
def get_electrical(state=Depends(get_state_service)) -> ElectricalOverviewResponse:
    return state.get_electrical()


@router.get("/history", response_model=TelemetryHistoryResponse)
def get_electrical_history(
    target_id: str = Query(default="SUP-01"),
    metric: str = Query(default="active_power_w"),
    from_tick: Optional[int] = Query(default=None),
    to_tick: Optional[int] = Query(default=None),
    max_points: int = Query(default=500, ge=1, le=5000),
    state=Depends(get_state_service),
) -> TelemetryHistoryResponse:
    return state.query_history(
        target_id=target_id,
        metric=metric,
        from_tick=from_tick,
        to_tick=to_tick,
        max_points=max_points,
    )
