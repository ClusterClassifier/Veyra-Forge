"""Simulation lifecycle and clock control service."""

from __future__ import annotations

from typing import Optional

from api.schemas.clock import ClockStateResponse
from api.schemas.common import CommandExecutionResponse
from api.services.command_service import CommandService
from api.services.state_service import StateService


class SimulationService:
    def __init__(self, command_service: CommandService, state_service: StateService) -> None:
        self._commands = command_service
        self._state = state_service

    async def start(self, request_id: Optional[str] = None) -> CommandExecutionResponse:
        return await self._commands.execute("start", {}, request_id)

    async def pause(self, request_id: Optional[str] = None) -> CommandExecutionResponse:
        return await self._commands.execute("pause", {}, request_id)

    async def resume(self, request_id: Optional[str] = None) -> CommandExecutionResponse:
        return await self._commands.execute("resume", {}, request_id)

    async def stop(self, request_id: Optional[str] = None) -> CommandExecutionResponse:
        return await self._commands.execute("stop", {}, request_id)

    async def step(self, count: int = 1, request_id: Optional[str] = None) -> CommandExecutionResponse:
        return await self._commands.execute("step", {"count": count}, request_id)

    async def set_speed(self, multiplier: float, request_id: Optional[str] = None) -> CommandExecutionResponse:
        return await self._commands.execute("speed.set", {"multiplier": multiplier}, request_id)

    async def set_tick_duration(self, tick_duration_ms: int, request_id: Optional[str] = None) -> CommandExecutionResponse:
        return await self._commands.execute("clock.set-tick", {"ms": tick_duration_ms}, request_id)

    def get_clock_state(self) -> ClockStateResponse:
        return self._state.get_clock()
