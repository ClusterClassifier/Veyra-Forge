"""Single background task draining EventAdapter and fanning out to WebSocketManager."""

from __future__ import annotations

import asyncio
from collections import deque
from typing import Optional

from api.adapters.event_adapter import EventAdapter
from api.schemas.event import PublicSimulationEvent, RecentEventsResponse
from api.websocket.manager import WebSocketManager


class EventBroadcaster:
    def __init__(
        self,
        event_adapter: EventAdapter,
        ws_manager: WebSocketManager,
        replay_buffer_size: int = 1000,
    ) -> None:
        self._event_adapter = event_adapter
        self._ws_manager = ws_manager
        self._buffer: deque[PublicSimulationEvent] = deque(maxlen=replay_buffer_size)
        self._latest_sequence = 0
        self._task: Optional[asyncio.Task] = None
        self._running = False

    @property
    def latest_sequence(self) -> int:
        return self._latest_sequence

    def start(self) -> None:
        if self._task is None:
            self._running = True
            self._task = asyncio.create_task(self._run_loop())

    async def stop(self) -> None:
        self._running = False
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None

    async def _run_loop(self) -> None:
        while self._running:
            ev = await self._event_adapter.next_event(timeout_s=0.15)
            if ev is None:
                continue
            self._buffer.append(ev)
            if ev.sequence_number > self._latest_sequence:
                self._latest_sequence = ev.sequence_number
            self._ws_manager.broadcast_event(ev.model_dump())

    def get_recent_events(
        self,
        *,
        limit: int = 100,
        after_sequence: Optional[int] = None,
        category: Optional[str] = None,
    ) -> RecentEventsResponse:
        events = list(self._buffer)
        truncated = False
        if after_sequence is not None:
            if events and events[0].sequence_number > after_sequence + 1:
                truncated = True
            events = [e for e in events if e.sequence_number > after_sequence]
        if category:
            cat_up = category.upper()
            events = [e for e in events if e.category.upper() == cat_up]
        if len(events) > limit:
            events = events[-limit:]
            truncated = True
        return RecentEventsResponse(
            events=events,
            latest_sequence=self._latest_sequence,
            truncated=truncated,
        )
