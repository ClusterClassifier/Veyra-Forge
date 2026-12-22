"""Sensor inspection, creation, and time-series history routes."""

from typing import Optional
from fastapi import APIRouter, Depends, Query

from api.dependencies import (
    get_infrastructure_service,
    get_request_id,
    get_state_service,
    require_lan_auth,
)
from api.exceptions import APIServiceError
from api.schemas.common import CommandExecutionResponse
from api.schemas.sensor import CreateSensorRequest, SensorResponse, TelemetryHistoryResponse

router = APIRouter(prefix="/api/v1/sensors", tags=["sensors"])


@router.get("", response_model=list[SensorResponse])
def list_sensors(
    parent_id: Optional[str] = Query(default=None),
    measurement_type: Optional[str] = Query(default=None),
    state=Depends(get_state_service),
) -> list[SensorResponse]:
    return state.get_sensors(parent_id=parent_id, measurement_type=measurement_type)


@router.get("/{sensor_id}", response_model=SensorResponse)
def get_sensor(sensor_id: str, state=Depends(get_state_service)) -> SensorResponse:
    match = next((s for s in state.get_sensors() if s.id == sensor_id or s.uuid == sensor_id), None)
    if match is None:
        raise APIServiceError(f"Sensor '{sensor_id}' not found", status_code=404, error_code="NOT_FOUND")
    return match


@router.post("", response_model=CommandExecutionResponse, dependencies=[Depends(require_lan_auth)])
async def create_sensor(
    body: CreateSensorRequest,
    infra=Depends(get_infrastructure_service),
    rid: str = Depends(get_request_id),
):
    return await infra.add_sensor(body, rid)


@router.get("/{sensor_id}/history", response_model=TelemetryHistoryResponse)
def get_sensor_history(
    sensor_id: str,
    from_tick: Optional[int] = Query(default=None),
    to_tick: Optional[int] = Query(default=None),
    max_points: int = Query(default=500, ge=1, le=5000),
    state=Depends(get_state_service),
) -> TelemetryHistoryResponse:
    sensor = get_sensor(sensor_id, state)
    return state.query_history(
        target_id=sensor.id,
        metric=sensor.measurement_type,
        from_tick=from_tick,
        to_tick=to_tick,
        max_points=max_points,
    )
