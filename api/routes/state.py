"""Atomic simulation state snapshot routes."""

from fastapi import APIRouter, Depends

from api.dependencies import get_state_service
from api.schemas.simulation import FullSystemStateResponse, StateSummaryResponse

router = APIRouter(prefix="/api/v1/state", tags=["state"])


@router.get("", response_model=FullSystemStateResponse)
def get_full_state(state=Depends(get_state_service)) -> FullSystemStateResponse:
    return state.get_full_state()


@router.get("/summary", response_model=StateSummaryResponse)
def get_state_summary(state=Depends(get_state_service)) -> StateSummaryResponse:
    return state.get_summary()
