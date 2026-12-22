"""Simulation lifecycle and clock control routes."""

from fastapi import APIRouter, Depends

from api.dependencies import get_request_id, get_simulation_service, require_lan_auth
from api.schemas.clock import ClockStateResponse, TickDurationUpdateRequest
from api.schemas.common import CommandExecutionResponse
from api.schemas.simulation import NewSimulationRequest, SpeedChangeRequest, StepRequest

router = APIRouter(prefix="/api/v1/simulation", tags=["simulation"])


@router.get("/clock", response_model=ClockStateResponse)
def get_clock(sim=Depends(get_simulation_service)) -> ClockStateResponse:
    return sim.get_clock_state()


@router.post("/start", response_model=CommandExecutionResponse, dependencies=[Depends(require_lan_auth)])
async def start_sim(sim=Depends(get_simulation_service), rid: str = Depends(get_request_id)):
    return await sim.start(rid)


@router.post("/pause", response_model=CommandExecutionResponse, dependencies=[Depends(require_lan_auth)])
async def pause_sim(sim=Depends(get_simulation_service), rid: str = Depends(get_request_id)):
    return await sim.pause(rid)


@router.post("/resume", response_model=CommandExecutionResponse, dependencies=[Depends(require_lan_auth)])
async def resume_sim(sim=Depends(get_simulation_service), rid: str = Depends(get_request_id)):
    return await sim.resume(rid)


@router.post("/stop", response_model=CommandExecutionResponse, dependencies=[Depends(require_lan_auth)])
async def stop_sim(sim=Depends(get_simulation_service), rid: str = Depends(get_request_id)):
    return await sim.stop(rid)


@router.post("/step", response_model=CommandExecutionResponse, dependencies=[Depends(require_lan_auth)])
async def step_sim(body: StepRequest, sim=Depends(get_simulation_service), rid: str = Depends(get_request_id)):
    return await sim.step(body.count, rid)


@router.post("/speed", response_model=CommandExecutionResponse, dependencies=[Depends(require_lan_auth)])
async def set_speed(body: SpeedChangeRequest, sim=Depends(get_simulation_service), rid: str = Depends(get_request_id)):
    return await sim.set_speed(body.speed_multiplier, rid)


@router.post("/clock/tick-duration", response_model=CommandExecutionResponse, dependencies=[Depends(require_lan_auth)])
async def set_tick_duration(
    body: TickDurationUpdateRequest,
    sim=Depends(get_simulation_service),
    rid: str = Depends(get_request_id),
):
    return await sim.set_tick_duration(body.tick_duration_ms, rid)


@router.post("/new", response_model=CommandExecutionResponse, dependencies=[Depends(require_lan_auth)])
async def new_sim(body: NewSimulationRequest, sim=Depends(get_simulation_service), rid: str = Depends(get_request_id)):
    # Stop active run cleanly so user can start fresh or reconfigure
    return await sim.stop(rid)
