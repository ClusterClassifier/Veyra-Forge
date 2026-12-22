"""Central command gatekeeper recording command history and delegating to CommandAdapter."""

from __future__ import annotations

import uuid
from collections import deque
from datetime import datetime, timezone
from typing import Any, Optional

from api.adapters.command_adapter import CommandAdapter
from api.exceptions import APIServiceError
from api.schemas.common import CommandExecutionResponse
from api.schemas.diagnostics import CommandHistoryEntry

RESTRICTED_COMMANDS = {"shutdown", "mode", "events.watch", "events.unwatch"}


class CommandService:
    def __init__(self, adapter: CommandAdapter, history_size: int = 200) -> None:
        self._adapter = adapter
        self._history: deque[CommandHistoryEntry] = deque(maxlen=history_size)

    async def execute(
        self,
        command_key: str,
        args: Optional[dict[str, Any]] = None,
        request_id: Optional[str] = None,
        *,
        allow_restricted: bool = False,
    ) -> CommandExecutionResponse:
        if not allow_restricted and command_key in RESTRICTED_COMMANDS:
            raise APIServiceError(
                f"Command '{command_key}' is restricted via Web API",
                status_code=403,
                error_category="FORBIDDEN_COMMAND",
                error_code="COMMAND_RESTRICTED",
            )

        req_id = request_id or str(uuid.uuid4())
        res = await self._adapter.execute(command_key=command_key, args=args, request_id=req_id)
        self._history.append(
            CommandHistoryEntry(
                request_id=res.request_id,
                command_key=res.command_key,
                status=res.status,
                ok=res.ok,
                tick=res.tick,
                issued_wall_time_iso=datetime.now(timezone.utc).isoformat(),
                message=res.message,
                error_category=res.error_category,
            )
        )
        return res
    async def execute_raw(
        self,
        line: str,
        request_id: Optional[str] = None,
        *,
        allow_restricted: bool = False,
    ) -> CommandExecutionResponse:
        req_id = request_id or str(uuid.uuid4())
        res = await self._adapter.execute_raw(
            line=line,
            request_id=req_id,
            restricted_commands=None if allow_restricted else RESTRICTED_COMMANDS,
        )
        self._history.append(
            CommandHistoryEntry(
                request_id=res.request_id,
                command_key=res.command_key,
                status=res.status,
                ok=res.ok,
                tick=res.tick,
                issued_wall_time_iso=datetime.now(timezone.utc).isoformat(),
                message=res.message,
                error_category=res.error_category,
            )
        )
        return res


    def get_history(self, limit: int = 50) -> list[CommandHistoryEntry]:
        items = list(self._history)
        return list(reversed(items[-max(1, limit) :]))
