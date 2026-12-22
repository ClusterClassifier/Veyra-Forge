"""Fault catalog, inspection, injection, and removal routes."""

from typing import Optional
from fastapi import APIRouter, Depends, Query

from api.dependencies import get_fault_service, get_request_id, require_lan_auth
from api.exceptions import APIServiceError
from api.schemas.common import CommandExecutionResponse
from api.schemas.fault import (
    CreateFaultRequest,
    FaultCatalogResponse,
    FaultResponse,
    RemoveFaultRequest,
)

router = APIRouter(prefix="/api/v1/faults", tags=["faults"])


@router.get("/catalog", response_model=FaultCatalogResponse)
def get_fault_catalog(faults=Depends(get_fault_service)) -> FaultCatalogResponse:
    return faults.get_catalog()


@router.get("", response_model=list[FaultResponse])
def list_faults(
    status: Optional[str] = Query(default=None),
    domain: Optional[str] = Query(default=None),
    target_id: Optional[str] = Query(default=None),
    faults=Depends(get_fault_service),
) -> list[FaultResponse]:
    return faults.list_faults(status=status, domain=domain, target_id=target_id)


@router.get("/{fault_id}", response_model=FaultResponse)
def get_fault(fault_id: str, faults=Depends(get_fault_service)) -> FaultResponse:
    match = next((f for f in faults.list_faults() if f.fault_id == fault_id or f.uuid == fault_id), None)
    if match is None:
        raise APIServiceError(f"Fault '{fault_id}' not found", status_code=404, error_code="NOT_FOUND")
    return match


@router.post("", response_model=CommandExecutionResponse, dependencies=[Depends(require_lan_auth)])
async def create_fault(
    body: CreateFaultRequest,
    faults=Depends(get_fault_service),
    rid: str = Depends(get_request_id),
):
    return await faults.create_fault(body, rid)


@router.post("/{fault_id}/remove", response_model=CommandExecutionResponse, dependencies=[Depends(require_lan_auth)])
async def remove_fault(
    fault_id: str,
    body: Optional[RemoveFaultRequest] = None,
    faults=Depends(get_fault_service),
    rid: str = Depends(get_request_id),
):
    return await faults.remove_fault(fault_id, body, rid)
