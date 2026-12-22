"""Async-safe bridge to CommandParser (JSON envelope) and CommandDispatcher with rate limiting."""

from __future__ import annotations

import asyncio
import json
import time
import uuid
from collections import deque
from typing import Any, Optional

from api.adapters.backend_adapter import BackendAdapter
from api.exceptions import APIServiceError
from api.schemas.common import CommandExecutionResponse
from veyra_forge.terminal.parser import ParseError


class _TokenBucketRateLimiter:
    def __init__(self, max_per_sec: int) -> None:
        self._max_per_sec = max(1, max_per_sec)
        self._timestamps: deque[float] = deque()

    def allow(self) -> bool:
        now = time.monotonic()
        cutoff = now - 1.0
        while self._timestamps and self._timestamps[0] < cutoff:
            self._timestamps.popleft()
        if len(self._timestamps) >= self._max_per_sec:
            return False
        self._timestamps.append(now)
        return True


class CommandAdapter:
    """Routes API commands through existing CommandParser and CommandDispatcher without blocking ASGI."""

    def __init__(self, backend: BackendAdapter, rate_limit_per_sec: int = 20) -> None:
        self._backend = backend
        self._limiter = _TokenBucketRateLimiter(rate_limit_per_sec)

    async def execute(
        self,
        command_key: str,
        args: Optional[dict[str, Any]] = None,
        request_id: Optional[str] = None,
    ) -> CommandExecutionResponse:
        req_id = request_id or str(uuid.uuid4())
        if not self._limiter.allow():
            raise APIServiceError(
                "Command submission rate limit exceeded",
                status_code=429,
                error_category="RATE_LIMIT",
                error_code="QUEUE_FULL",
            )

        envelope = json.dumps(
            {
                "request_id": req_id,
                "command": command_key,
                "args": args or {},
            }
        )

        parser = self._backend.get_command_parser()
        dispatcher = self._backend.get_command_dispatcher()

        parsed = parser.parse(envelope)
        if parsed is None:
            return CommandExecutionResponse(
                request_id=req_id,
                ok=False,
                status="REJECTED",
                command_key=command_key,
                message="Empty command",
                error_category="PARSE_ERROR",
            )
        if isinstance(parsed, ParseError):
            return CommandExecutionResponse(
                request_id=parsed.request_id or req_id,
                ok=False,
                status="REJECTED",
                command_key=command_key,
                message=parsed.message,
                data={"usage_hint": parsed.usage_hint} if parsed.usage_hint else {},
                error_category=parsed.error_code,
            )

        result = await asyncio.to_thread(dispatcher.dispatch, parsed)
        return CommandExecutionResponse(
            request_id=result.request_id,
            ok=result.ok,
            status=result.status,
            command_key=result.command_key,
            message=result.message,
            tick=result.tick,
            sim_time_ms=result.sim_time_ms,
            data=result.data or {},
            error_category=result.error_category,
        )
    async def execute_raw(
        self,
        line: str,
        request_id: Optional[str] = None,
        *,
        restricted_commands: Optional[set[str]] = None,
    ) -> CommandExecutionResponse:
        req_id = request_id or str(uuid.uuid4())
        if not self._limiter.allow():
            raise APIServiceError(
                "Command submission rate limit exceeded",
                status_code=429,
                error_category="RATE_LIMIT",
                error_code="QUEUE_FULL",
            )

        parser = self._backend.get_command_parser()
        dispatcher = self._backend.get_command_dispatcher()

        parsed = parser.parse(line)
        if parsed is None:
            return CommandExecutionResponse(
                request_id=req_id,
                ok=False,
                status="REJECTED",
                command_key="",
                message="Empty command",
                error_category="PARSE_ERROR",
            )
        if isinstance(parsed, ParseError):
            return CommandExecutionResponse(
                request_id=parsed.request_id or req_id,
                ok=False,
                status="REJECTED",
                command_key="",
                message=parsed.message,
                data={"usage_hint": parsed.usage_hint} if parsed.usage_hint else {},
                error_category=parsed.error_code,
            )

        if restricted_commands and parsed.command_key in restricted_commands:
            raise APIServiceError(
                f"Command '{parsed.command_key}' is restricted via Web API",
                status_code=403,
                error_category="FORBIDDEN_COMMAND",
                error_code="COMMAND_RESTRICTED",
            )

        result = await asyncio.to_thread(dispatcher.dispatch, parsed)
        return CommandExecutionResponse(
            request_id=result.request_id,
            ok=result.ok,
            status=result.status,
            command_key=result.command_key,
            message=result.message,
            tick=result.tick,
            sim_time_ms=result.sim_time_ms,
            data=result.data or {},
            error_category=result.error_category,
        )

