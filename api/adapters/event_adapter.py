"""Sole consumer of EventBus.outbound_terminal_queue in API mode."""

from __future__ import annotations

import asyncio
import logging
import queue
import uuid
from datetime import datetime, timezone
from typing import Optional

from api import API_SCHEMA_VERSION
from api.adapters.backend_adapter import BackendAdapter
from api.schemas.event import PublicSimulationEvent

_logger = logging.getLogger("veyra_forge.api.event_adapter")


class EventAdapter:
    """Drains outbound_terminal_queue without blocking ASGI and normalizes events."""

    def __init__(self, backend: BackendAdapter) -> None:
        self._backend = backend
        self._fallback_seq = 0

    def _normalize(self, raw_item: dict) -> Optional[PublicSimulationEvent]:
        if not isinstance(raw_item, dict):
            return None
        ev = raw_item.get("event", raw_item) if raw_item.get("type") == "event" else raw_item
        if not isinstance(ev, dict):
            return None

        self._fallback_seq += 1
        seq = ev.get("sequence_number")
        try:
            seq_num = int(seq) if seq is not None else self._fallback_seq
        except (TypeError, ValueError):
            seq_num = self._fallback_seq
        if seq_num > self._fallback_seq:
            self._fallback_seq = seq_num

        return PublicSimulationEvent(
            event_id=str(ev.get("event_id") or uuid.uuid4()),
            sequence_number=seq_num,
            category=str(ev.get("category") or "SYSTEM"),
            event_type=str(ev.get("event_type") or "unknown"),
            tick=int(ev.get("tick") or 0),
            sim_time_ms=int(ev.get("sim_time_ms") or 0),
            timestamp=str(ev.get("wall_time_iso") or datetime.now(timezone.utc).isoformat()),
            target_id=ev.get("target_id"),
            target_uuid=ev.get("target_uuid"),
            payload=ev.get("payload") if isinstance(ev.get("payload"), dict) else {},
            schema_version=str(ev.get("schema_version") or API_SCHEMA_VERSION),
        )

    async def next_event(self, timeout_s: float = 0.25) -> Optional[PublicSimulationEvent]:
        q = self._backend.get_outbound_event_queue()
        try:
            item = await asyncio.to_thread(q.get, True, timeout_s)
        except queue.Empty:
            return None
        try:
            return self._normalize(item)
        except Exception as exc:
            _logger.warning("Failed to normalize backend event: %s", exc)
            return None
