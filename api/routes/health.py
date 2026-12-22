"""Health endpoint (always accessible without auth)."""

from fastapi import APIRouter, Depends

from api.dependencies import get_diagnostics_service
from api.schemas.diagnostics import HealthResponse

router = APIRouter(prefix="/api/v1/health", tags=["health"])


@router.get("", response_model=HealthResponse)
def get_health(diag=Depends(get_diagnostics_service)) -> HealthResponse:
    return diag.get_health()
