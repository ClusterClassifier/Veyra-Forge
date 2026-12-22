"""Appliance plugin catalog, inspection, add/remove/move, and intervention routes."""

from typing import Optional
from fastapi import APIRouter, Depends, Query

from api.dependencies import (
    get_backend_adapter,
    get_infrastructure_service,
    get_request_id,
    get_state_service,
    require_lan_auth,
)
from api.exceptions import APIServiceError
from api.schemas.appliance import (
    ApplianceInterventionRequest,
    AppliancePluginInfo,
    ApplianceResponse,
    CreateApplianceRequest,
)
from api.schemas.common import CommandExecutionResponse
from api.schemas.infrastructure import MoveApplianceRequest

router = APIRouter(prefix="/api/v1/appliances", tags=["appliances"])


@router.get("/plugins", response_model=list[AppliancePluginInfo])
def list_plugins(backend=Depends(get_backend_adapter)) -> list[AppliancePluginInfo]:
    raw = backend.get_plugin_catalog()
    return [
        AppliancePluginInfo(
            plugin_type=str(p.get("type", "")),
            model_version=str(p.get("version", "1.0.0")),
            config_schema=dict(p.get("config_schema") or {}),
            default_actuators=list(p.get("actuators") or []),
            default_sensors=list(p.get("sensors") or []),
        )
        for p in raw
    ]


@router.get("", response_model=list[ApplianceResponse])
def list_appliances(
    room_id: Optional[str] = Query(default=None),
    circuit_id: Optional[str] = Query(default=None),
    state=Depends(get_state_service),
) -> list[ApplianceResponse]:
    return state.get_appliances(room_id=room_id, circuit_id=circuit_id)


@router.get("/{appliance_id}", response_model=ApplianceResponse)
def get_appliance(appliance_id: str, state=Depends(get_state_service)) -> ApplianceResponse:
    match = next((a for a in state.get_appliances() if a.id == appliance_id or a.uuid == appliance_id), None)
    if match is None:
        raise APIServiceError(f"Appliance '{appliance_id}' not found", status_code=404, error_code="NOT_FOUND")
    return match


@router.post("", response_model=CommandExecutionResponse, dependencies=[Depends(require_lan_auth)])
async def create_appliance(
    body: CreateApplianceRequest,
    infra=Depends(get_infrastructure_service),
    rid: str = Depends(get_request_id),
):
    return await infra.add_appliance(body, rid)


@router.delete("/{appliance_id}", response_model=CommandExecutionResponse, dependencies=[Depends(require_lan_auth)])
async def delete_appliance(
    appliance_id: str,
    cascade: bool = Query(default=True),
    infra=Depends(get_infrastructure_service),
    rid: str = Depends(get_request_id),
):
    return await infra.remove_entity(appliance_id, cascade=cascade, request_id=rid)


@router.post("/{appliance_id}/move", response_model=CommandExecutionResponse, dependencies=[Depends(require_lan_auth)])
async def move_appliance(
    appliance_id: str,
    body: MoveApplianceRequest,
    infra=Depends(get_infrastructure_service),
    rid: str = Depends(get_request_id),
):
    return await infra.move_appliance(appliance_id, body, rid)


@router.post("/{appliance_id}/intervene", response_model=CommandExecutionResponse, dependencies=[Depends(require_lan_auth)])
async def intervene_appliance(
    appliance_id: str,
    body: ApplianceInterventionRequest,
    infra=Depends(get_infrastructure_service),
    rid: str = Depends(get_request_id),
):
    return await infra.intervene_appliance(appliance_id, body, rid)
