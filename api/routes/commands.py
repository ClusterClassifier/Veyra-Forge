"""Generic JSON command envelope, raw terminal line, and command history routes."""

from typing import Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field

from api.dependencies import get_command_service, get_request_id, require_lan_auth
from api.schemas.common import CommandEnvelopeRequest, CommandExecutionResponse
from api.schemas.diagnostics import CommandHistoryEntry

router = APIRouter(prefix="/api/v1/commands", tags=["commands"])


class RawCommandRequest(BaseModel):
    line: str = Field(..., min_length=1)
    request_id: Optional[str] = None


@router.post("", response_model=CommandExecutionResponse, dependencies=[Depends(require_lan_auth)])
async def submit_command(
    body: CommandEnvelopeRequest,
    cmd=Depends(get_command_service),
    rid: str = Depends(get_request_id),
) -> CommandExecutionResponse:
    return await cmd.execute(body.command, body.args, body.request_id or rid)


@router.post("/raw", response_model=CommandExecutionResponse, dependencies=[Depends(require_lan_auth)])
async def submit_raw_command(
    body: RawCommandRequest,
    cmd=Depends(get_command_service),
    rid: str = Depends(get_request_id),
) -> CommandExecutionResponse:
    return await cmd.execute_raw(body.line, body.request_id or rid)


@router.get("/history", response_model=list[CommandHistoryEntry])
def get_command_history(
    limit: int = Query(default=50, ge=1, le=500),
    cmd=Depends(get_command_service),
) -> list[CommandHistoryEntry]:
    return cmd.get_history(limit=limit)
