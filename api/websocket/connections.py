"""Isolated per-client WebSocket connection wrapper with bounded send queue."""

from __future__ import annotations

import asyncio
import uuid
from typing import Any, Optional
from fastapi import WebSocket

from api.websocket.protocol import make_warning


class ClientConnection:
    """Wraps one WebSocket with a bounded non-blocking queue and dedicated writer task."""

    def __init__(self, websocket: WebSocket, max_queue_size: int = 256) -> None:
        self.client_id = str(uuid.uuid4())
        self.websocket = websocket
        self.queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=max_queue_size)
        self.categories: Optional[set[str]] = None
        self.dropped_count = 0
        self._writer_task: Optional[asyncio.Task] = None
        self._closed = False

    def set_filter(self, categories: Optional[list[str]]) -> None:
        if not categories:
            self.categories = None
        else:
            self.categories = {c.upper() for c in categories}

    def matches(self, event_dict: dict[str, Any]) -> bool:
        if not self.categories:
            return True
        cat = str(event_dict.get("category", "")).upper()
        return cat in self.categories

    def start_writer(self) -> None:
        if self._writer_task is None:
            self._writer_task = asyncio.create_task(self._writer_loop())

    async def _writer_loop(self) -> None:
        try:
            while not self._closed:
                msg = await self.queue.get()
                await self.websocket.send_json(msg)
        except Exception:
            self._closed = True

    def enqueue_nonblocking(self, message: dict[str, Any]) -> bool:
        if self._closed:
            return False
        try:
            self.queue.put_nowait(message)
            return True
        except asyncio.QueueFull:
            # Drop oldest item to isolate slow client without stalling broadcaster
            try:
                self.queue.get_nowait()
            except asyncio.QueueEmpty:
                pass
            self.dropped_count += 1
            try:
                self.queue.put_nowait(
                    make_warning(
                        "SLOW_CLIENT_DROPPED",
                        f"Dropped {self.dropped_count} event(s); re-sync via GET /api/v1/state",
                    )
                )
            except asyncio.QueueFull:
                pass
            return False

    async def close(self, code: int = 1000) -> None:
        self._closed = True
        if self._writer_task is not None:
            self._writer_task.cancel()
            try:
                await self._writer_task
            except (asyncio.CancelledError, Exception):
                pass
        try:
            await self.websocket.close(code=code)
        except Exception:
            pass
