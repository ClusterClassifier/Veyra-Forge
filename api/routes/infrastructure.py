"""Infrastructure topology, room/DB/circuit CRUD, and MCB control routes."""

from fastapi import APIRouter, Depends, Query

from api.dependencies import get_infrastructure_service, get_request_id, require_lan_auth
from api.schemas.common import CommandExecutionResponse
from api.schemas.infrastructure import (
    CreateCircuitRequest,
    CreateDistributionBoardRequest,
    CreateRoomRequest,
    InfrastructureSummaryResponse,
    RoomInterventionRequest,
)

router = APIRouter(tags=["infrastructure"])


@router.get("/api/v1/infrastructure", response_model=InfrastructureSummaryResponse)
def get_infrastructure(infra=Depends(get_infrastructure_service)) -> InfrastructureSummaryResponse:
    return infra.get_infrastructure()


@router.post("/api/v1/infrastructure/validate", response_model=CommandExecutionResponse)
async def validate_infrastructure(infra=Depends(get_infrastructure_service), rid: str = Depends(get_request_id)):
    return await infra.validate(rid)


@router.post("/api/v1/infrastructure/rooms", response_model=CommandExecutionResponse, dependencies=[Depends(require_lan_auth)])
async def add_room(body: CreateRoomRequest, infra=Depends(get_infrastructure_service), rid: str = Depends(get_request_id)):
    return await infra.add_room(body, rid)


@router.delete("/api/v1/infrastructure/rooms/{room_id}", response_model=CommandExecutionResponse, dependencies=[Depends(require_lan_auth)])
async def delete_room(
    room_id: str,
    cascade: bool = Query(default=False),
    infra=Depends(get_infrastructure_service),
    rid: str = Depends(get_request_id),
):
    return await infra.remove_entity(room_id, cascade=cascade, request_id=rid)


@router.post("/api/v1/infrastructure/rooms/{room_id}/intervene", response_model=CommandExecutionResponse, dependencies=[Depends(require_lan_auth)])
async def intervene_room(
    room_id: str,
    body: RoomInterventionRequest,
    infra=Depends(get_infrastructure_service),
    rid: str = Depends(get_request_id),
):
    return await infra.intervene_room(room_id, body, rid)


@router.post("/api/v1/infrastructure/distribution-boards", response_model=CommandExecutionResponse, dependencies=[Depends(require_lan_auth)])
async def add_db(body: CreateDistributionBoardRequest, infra=Depends(get_infrastructure_service), rid: str = Depends(get_request_id)):
    return await infra.add_db(body, rid)


@router.delete("/api/v1/infrastructure/distribution-boards/{db_id}", response_model=CommandExecutionResponse, dependencies=[Depends(require_lan_auth)])
async def delete_db(
    db_id: str,
    cascade: bool = Query(default=False),
    infra=Depends(get_infrastructure_service),
    rid: str = Depends(get_request_id),
):
    return await infra.remove_entity(db_id, cascade=cascade, request_id=rid)


@router.post("/api/v1/infrastructure/circuits", response_model=CommandExecutionResponse, dependencies=[Depends(require_lan_auth)])
async def add_circuit(body: CreateCircuitRequest, infra=Depends(get_infrastructure_service), rid: str = Depends(get_request_id)):
    return await infra.add_circuit(body, rid)


@router.delete("/api/v1/infrastructure/circuits/{circuit_id}", response_model=CommandExecutionResponse, dependencies=[Depends(require_lan_auth)])
async def delete_circuit(
    circuit_id: str,
    cascade: bool = Query(default=False),
    infra=Depends(get_infrastructure_service),
    rid: str = Depends(get_request_id),
):
    return await infra.remove_entity(circuit_id, cascade=cascade, request_id=rid)


@router.post("/api/v1/infrastructure/mcbs/{mcb_id}/open", response_model=CommandExecutionResponse, dependencies=[Depends(require_lan_auth)])
@router.post("/api/v1/mcbs/{mcb_id}/open", response_model=CommandExecutionResponse, dependencies=[Depends(require_lan_auth)], include_in_schema=False)
async def open_mcb(mcb_id: str, infra=Depends(get_infrastructure_service), rid: str = Depends(get_request_id)):
    return await infra.mcb_action(mcb_id, "open", rid)


@router.post("/api/v1/infrastructure/mcbs/{mcb_id}/close", response_model=CommandExecutionResponse, dependencies=[Depends(require_lan_auth)])
@router.post("/api/v1/mcbs/{mcb_id}/close", response_model=CommandExecutionResponse, dependencies=[Depends(require_lan_auth)], include_in_schema=False)
async def close_mcb(mcb_id: str, infra=Depends(get_infrastructure_service), rid: str = Depends(get_request_id)):
    return await infra.mcb_action(mcb_id, "close", rid)


@router.post("/api/v1/infrastructure/mcbs/{mcb_id}/reset", response_model=CommandExecutionResponse, dependencies=[Depends(require_lan_auth)])
@router.post("/api/v1/mcbs/{mcb_id}/reset", response_model=CommandExecutionResponse, dependencies=[Depends(require_lan_auth)], include_in_schema=False)
async def reset_mcb(mcb_id: str, infra=Depends(get_infrastructure_service), rid: str = Depends(get_request_id)):
    return await infra.mcb_action(mcb_id, "reset", rid)
