"""Actuator inspection, creation, and command routes."""

from typing import Optional
from fastapi import APIRouter, Depends, Query

from api.dependencies import (
    get_infrastructure_service,
    get_request_id,
    get_state_service,
    require_lan_auth,
)
from api.exceptions import APIServiceError
from api.schemas.actuator import ActuatorResponse, CreateActuatorRequest, SetActuatorRequest
from api.schemas.common import CommandExecutionResponse

router = APIRouter(prefix="/api/v1/actuators", tags=["actuators"])


@router.get("", response_model=list[ActuatorResponse])
def list_actuators(
    appliance_id: Optional[str] = Query(default=None),
    state=Depends(get_state_service),
) -> list[ActuatorResponse]:
    return state.get_actuators(appliance_id=appliance_id)


@router.get("/{actuator_id}", response_model=ActuatorResponse)
def get_actuator(actuator_id: str, state=Depends(get_state_service)) -> ActuatorResponse:
    match = next((x for x in state.get_actuators() if x.id == actuator_id or x.uuid == actuator_id), None)
    if match is None:
        raise APIServiceError(f"Actuator '{actuator_id}' not found", status_code=404, error_code="NOT_FOUND")
    return match


@router.post("/{actuator_id}/set", response_model=CommandExecutionResponse, dependencies=[Depends(require_lan_auth)])
async def set_actuator(
    actuator_id: str,
    body: SetActuatorRequest,
    infra=Depends(get_infrastructure_service),
    rid: str = Depends(get_request_id),
):
    return await infra.set_actuator(actuator_id, body, rid)


@router.post("", response_model=CommandExecutionResponse, dependencies=[Depends(require_lan_auth)])
async def create_actuator(
    body: CreateActuatorRequest,
    infra=Depends(get_infrastructure_service),
    rid: str = Depends(get_request_id),
):
    return await infra.add_actuator(body, rid)
