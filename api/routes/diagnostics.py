"""Diagnostics overview, structured log tailing, and export bundle routes."""

from typing import Optional
from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse

from api.dependencies import get_diagnostics_service
from api.schemas.diagnostics import DiagnosticsOverviewResponse, LogEntryResponse

router = APIRouter(prefix="/api/v1/diagnostics", tags=["diagnostics"])


@router.get("", response_model=DiagnosticsOverviewResponse)
def get_diagnostics(diag=Depends(get_diagnostics_service)) -> DiagnosticsOverviewResponse:
    return diag.get_overview()


@router.get("/logs", response_model=list[LogEntryResponse])
def get_logs(
    limit: int = Query(default=100, ge=1, le=1000),
    level: Optional[str] = Query(default=None),
    component: Optional[str] = Query(default=None),
    diag=Depends(get_diagnostics_service),
) -> list[LogEntryResponse]:
    return diag.get_logs(limit=limit, level=level, component=component)


@router.get("/export")
def export_diagnostics(diag=Depends(get_diagnostics_service)):
    payload = {
        "health": diag.get_health().model_dump(),
        "diagnostics": diag.get_overview().model_dump(),
        "logs": [e.model_dump() for e in diag.get_logs(limit=200)],
    }
    return JSONResponse(
        content=payload,
        headers={"Content-Disposition": 'attachment; filename="veyra_forge_diagnostics.json"'},
    )
