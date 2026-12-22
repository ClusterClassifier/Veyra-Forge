"""Thread-safe EventBus with bounded queues, deduplication, and deterministic ordering."""

from __future__ import annotations

import copy
import queue
import threading
import uuid
from collections import OrderedDict
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Optional

from veyra_forge.core.interfaces import (
    SCHEMA_VERSION,
    ComponentHealth,
    HealthStatus,
    utc_now_iso,
)


class EventCategory(str, Enum):
    CLOCK_CONTROL = "CLOCK_CONTROL"
    SCHEDULER_CONTROL = "SCHEDULER_CONTROL"
    FAULT = "FAULT"
    PROTECTION_CONTROL = "PROTECTION_CONTROL"
    COMMAND = "COMMAND"
    MANUAL_INTERVENTION = "MANUAL_INTERVENTION"
    INFRASTRUCTURE_CHANGE = "INFRASTRUCTURE_CHANGE"
    PERSISTENCE_CONTROL = "PERSISTENCE_CONTROL"
    LIFECYCLE = "LIFECYCLE"


CATEGORY_PRIORITY: dict[EventCategory, int] = {
    EventCategory.CLOCK_CONTROL: 10,
    EventCategory.SCHEDULER_CONTROL: 15,
    EventCategory.PERSISTENCE_CONTROL: 20,
    EventCategory.FAULT: 30,
    EventCategory.PROTECTION_CONTROL: 40,
    EventCategory.COMMAND: 50,
    EventCategory.MANUAL_INTERVENTION: 60,
    EventCategory.INFRASTRUCTURE_CHANGE: 70,
    EventCategory.LIFECYCLE: 80,
}


@dataclass(frozen=True)
class SimulationEvent:
    event_id: str
    sequence_number: int
    category: EventCategory
    event_type: str
    source: str
    simulation_id: str
    run_id: str
    target_id: Optional[str] = None
    target_uuid: Optional[str] = None
    scheduled_tick: Optional[int] = None
    created_wall_time_iso: str = field(default_factory=utc_now_iso)
    payload: dict[str, Any] = field(default_factory=dict)
    schema_version: str = SCHEMA_VERSION
    correlation_id: Optional[str] = None
    tick: Optional[int] = None
    sim_time_ms: Optional[int] = None

    @classmethod
    def create(
        cls,
        *,
        category: EventCategory,
        event_type: str,
        source: str,
        simulation_id: str,
        run_id: str = "",
        target_id: Optional[str] = None,
        target_uuid: Optional[str] = None,
        scheduled_tick: Optional[int] = None,
        payload: Optional[dict[str, Any]] = None,
        correlation_id: Optional[str] = None,
        event_id: Optional[str] = None,
        sequence_number: int = 0,
        tick: Optional[int] = None,
        sim_time_ms: Optional[int] = None,
    ) -> "SimulationEvent":
        return cls(
            event_id=event_id or str(uuid.uuid4()),
            sequence_number=sequence_number,
            category=category,
            event_type=event_type,
            source=source,
            simulation_id=simulation_id,
            run_id=run_id,
            target_id=target_id,
            target_uuid=target_uuid,
            scheduled_tick=scheduled_tick,
            created_wall_time_iso=utc_now_iso(),
            payload=copy.deepcopy(payload or {}),
            schema_version=SCHEMA_VERSION,
            correlation_id=correlation_id,
            tick=tick,
            sim_time_ms=sim_time_ms,
        )

    def with_sequence(
        self, sequence_number: int, tick: Optional[int] = None, sim_time_ms: Optional[int] = None
    ) -> "SimulationEvent":
        return SimulationEvent(
            event_id=self.event_id,
            sequence_number=sequence_number,
            category=self.category,
            event_type=self.event_type,
            source=self.source,
            simulation_id=self.simulation_id,
            run_id=self.run_id,
            target_id=self.target_id,
            target_uuid=self.target_uuid,
            scheduled_tick=self.scheduled_tick,
            created_wall_time_iso=self.created_wall_time_iso,
            payload=copy.deepcopy(self.payload),
            schema_version=self.schema_version,
            correlation_id=self.correlation_id,
            tick=tick if tick is not None else self.tick,
            sim_time_ms=sim_time_ms if sim_time_ms is not None else self.sim_time_ms,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "event_id": self.event_id,
            "sequence_number": self.sequence_number,
            "category": self.category.value,
            "event_type": self.event_type,
            "source": self.source,
            "simulation_id": self.simulation_id,
            "run_id": self.run_id,
            "target_id": self.target_id,
            "target_uuid": self.target_uuid,
            "scheduled_tick": self.scheduled_tick,
            "created_wall_time_iso": self.created_wall_time_iso,
            "payload": copy.deepcopy(self.payload),
            "schema_version": self.schema_version,
            "correlation_id": self.correlation_id,
            "tick": self.tick,
            "sim_time_ms": self.sim_time_ms,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "SimulationEvent":
        return cls(
            event_id=str(data["event_id"]),
            sequence_number=int(data.get("sequence_number", 0)),
            category=EventCategory(data["category"]),
            event_type=str(data["event_type"]),
            source=str(data.get("source", "unknown")),
            simulation_id=str(data.get("simulation_id", "")),
            run_id=str(data.get("run_id", "")),
            target_id=data.get("target_id"),
            target_uuid=data.get("target_uuid"),
            scheduled_tick=data.get("scheduled_tick"),
            created_wall_time_iso=str(data.get("created_wall_time_iso", utc_now_iso())),
            payload=copy.deepcopy(data.get("payload", {})),
            schema_version=str(data.get("schema_version", SCHEMA_VERSION)),
            correlation_id=data.get("correlation_id"),
            tick=data.get("tick"),
            sim_time_ms=data.get("sim_time_ms"),
        )


class EventBus:
    """Bounded thread-safe event bus with deduplication and deterministic tick staging."""

    def __init__(
        self, max_queue_size: int = 1000, dedup_window_size: int = 10000
    ) -> None:
        self._max_queue_size = max(10, int(max_queue_size))
        self._dedup_window_size = max(100, int(dedup_window_size))

        self.inbound_control_queue: queue.Queue[SimulationEvent] = queue.Queue(
            maxsize=self._max_queue_size
        )
        self.inbound_command_queue: queue.Queue[SimulationEvent] = queue.Queue(
            maxsize=self._max_queue_size
        )
        self.inbound_infra_queue: queue.Queue[SimulationEvent] = queue.Queue(
            maxsize=self._max_queue_size
        )
        self.outbound_mqtt_queue: queue.Queue[Any] = queue.Queue(
            maxsize=self._max_queue_size
        )
        self.outbound_persistence_queue: queue.Queue[Any] = queue.Queue(
            maxsize=self._max_queue_size
        )
        self.outbound_terminal_queue: queue.Queue[dict[str, Any]] = queue.Queue(
            maxsize=self._max_queue_size
        )

        # Correlation waiters for synchronous terminal acks
        self._ack_lock = threading.Lock()
        self._ack_waiters: dict[str, tuple[threading.Event, list[dict[str, Any]]]] = {}

        # Owned by Simulation Thread
        self._next_sequence_number: int = 1
        self._pending_events_by_tick: dict[int, list[SimulationEvent]] = {}
        self._seen_ids: OrderedDict[str, int] = OrderedDict()
        self._dropped_mqtt_telemetry: int = 0
        self._rejected_queue_full: int = 0

    def next_sequence_number(self) -> int:
        seq = self._next_sequence_number
        self._next_sequence_number += 1
        return seq

    @property
    def last_sequence_number(self) -> int:
        return self._next_sequence_number - 1

    def submit_inbound(self, event: SimulationEvent) -> tuple[bool, Optional[str]]:
        """Non-blocking thread-safe enqueue into the appropriate inbound queue."""
        if event.category in (
            EventCategory.CLOCK_CONTROL,
            EventCategory.SCHEDULER_CONTROL,
            EventCategory.PERSISTENCE_CONTROL,
        ):
            target_q = self.inbound_control_queue
        elif event.category == EventCategory.INFRASTRUCTURE_CHANGE:
            target_q = self.inbound_infra_queue
        else:
            target_q = self.inbound_command_queue

        try:
            target_q.put_nowait(event)
            return True, None
        except queue.Full:
            self._rejected_queue_full += 1
            return False, "QUEUE_FULL"

    def register_ack_waiter(self, correlation_id: str) -> threading.Event:
        ev = threading.Event()
        with self._ack_lock:
            self._ack_waiters[correlation_id] = (ev, [])
        return ev

    def wait_for_ack(
        self, correlation_id: str, timeout_s: float = 5.0
    ) -> Optional[dict[str, Any]]:
        with self._ack_lock:
            entry = self._ack_waiters.get(correlation_id)
        if entry is None:
            return None
        ev, bucket = entry
        ev.wait(timeout=timeout_s)
        with self._ack_lock:
            self._ack_waiters.pop(correlation_id, None)
        return bucket[0] if bucket else None

    def publish_terminal_ack(
        self, correlation_id: Optional[str], ack_payload: dict[str, Any]
    ) -> None:
        if correlation_id:
            with self._ack_lock:
                entry = self._ack_waiters.get(correlation_id)
                if entry is not None:
                    ev, bucket = entry
                    bucket.append(ack_payload)
                    ev.set()
        try:
            self.outbound_terminal_queue.put_nowait(
                {"type": "ack", "correlation_id": correlation_id, "data": ack_payload}
            )
        except queue.Full:
            pass

    def publish_terminal_event(self, event: SimulationEvent) -> None:
        try:
            self.outbound_terminal_queue.put_nowait(
                {"type": "event", "event": event.to_dict()}
            )
        except queue.Full:
            try:
                self.outbound_terminal_queue.get_nowait()
                self.outbound_terminal_queue.put_nowait(
                    {"type": "event", "event": event.to_dict()}
                )
            except queue.Empty:
                pass

    def publish_mqtt_message(self, msg: Any, is_telemetry: bool = False) -> bool:
        try:
            self.outbound_mqtt_queue.put_nowait(msg)
            return True
        except queue.Full:
            if is_telemetry:
                try:
                    self.outbound_mqtt_queue.get_nowait()
                    self._dropped_mqtt_telemetry += 1
                    self.outbound_mqtt_queue.put_nowait(msg)
                    return True
                except queue.Empty:
                    return False
            return False

    def publish_persistence_job(self, job: Any) -> bool:
        try:
            self.outbound_persistence_queue.put_nowait(job)
            return True
        except queue.Full:
            return False

    def _record_dedup_id(self, dedup_key: str, tick: int) -> bool:
        """Returns True if duplicate, False if newly recorded."""
        if dedup_key in self._seen_ids:
            return True
        self._seen_ids[dedup_key] = tick
        while len(self._seen_ids) > self._dedup_window_size:
            self._seen_ids.popitem(last=False)
        return False

    def drain_control_queue(self) -> list[SimulationEvent]:
        """Drain immediate clock/persistence/scheduler control events."""
        out: list[SimulationEvent] = []
        while True:
            try:
                out.append(self.inbound_control_queue.get_nowait())
            except queue.Empty:
                break
        return out

    def drain_infra_queue(self) -> list[SimulationEvent]:
        out: list[SimulationEvent] = []
        while True:
            try:
                out.append(self.inbound_infra_queue.get_nowait())
            except queue.Empty:
                break
        return out

    def collect_due_events(
        self, current_tick: int, last_committed_tick: int
    ) -> tuple[list[SimulationEvent], list[tuple[SimulationEvent, str]]]:
        """Drain inbound command queue, filter stale/duplicates, return sorted due events."""
        rejected: list[tuple[SimulationEvent, str]] = []

        while True:
            try:
                raw_ev = self.inbound_command_queue.get_nowait()
            except queue.Empty:
                break

            dedup_key = str(raw_ev.payload.get("command_id") or raw_ev.event_id)
            if self._record_dedup_id(dedup_key, current_tick):
                rejected.append((raw_ev, "DUPLICATE_ID"))
                continue

            if raw_ev.scheduled_tick is not None and raw_ev.scheduled_tick < last_committed_tick:
                rejected.append((raw_ev, "STALE_TICK"))
                continue

            target_tick = (
                raw_ev.scheduled_tick
                if raw_ev.scheduled_tick is not None and raw_ev.scheduled_tick >= current_tick
                else current_tick
            )
            sequenced = raw_ev.with_sequence(self.next_sequence_number())
            self._pending_events_by_tick.setdefault(target_tick, []).append(sequenced)

        due_events: list[SimulationEvent] = []
        for t in sorted(list(self._pending_events_by_tick.keys())):
            if t <= current_tick:
                due_events.extend(self._pending_events_by_tick.pop(t))

        due_events.sort(
            key=lambda e: (
                CATEGORY_PRIORITY.get(e.category, 99),
                e.sequence_number,
                e.event_id,
            )
        )
        return due_events, rejected

    def get_health(self) -> ComponentHealth:
        return ComponentHealth(
            component_name="event_bus",
            status=HealthStatus.HEALTHY,
            last_heartbeat_wall_time=utc_now_iso(),
            queue_depth=(
                self.inbound_control_queue.qsize()
                + self.inbound_command_queue.qsize()
                + self.inbound_infra_queue.qsize()
            ),
            error_count=self._rejected_queue_full,
            details={
                "inbound_control": self.inbound_control_queue.qsize(),
                "inbound_command": self.inbound_command_queue.qsize(),
                "inbound_infra": self.inbound_infra_queue.qsize(),
                "outbound_mqtt": self.outbound_mqtt_queue.qsize(),
                "outbound_persistence": self.outbound_persistence_queue.qsize(),
                "outbound_terminal": self.outbound_terminal_queue.qsize(),
                "dropped_mqtt_telemetry": self._dropped_mqtt_telemetry,
                "pending_future_ticks": len(self._pending_events_by_tick),
            },
        )

    def serialize_state(self) -> dict[str, Any]:
        return {
            "schema_version": SCHEMA_VERSION,
            "next_sequence_number": self._next_sequence_number,
            "pending_events_by_tick": {
                str(t): [e.to_dict() for e in evs]
                for t, evs in sorted(self._pending_events_by_tick.items())
            },
            "seen_ids": [[k, v] for k, v in self._seen_ids.items()],
        }

    def restore_state(self, state_dict: dict[str, Any]) -> None:
        self._next_sequence_number = int(state_dict.get("next_sequence_number", 1))
        self._pending_events_by_tick.clear()
        for t_str, ev_list in state_dict.get("pending_events_by_tick", {}).items():
            self._pending_events_by_tick[int(t_str)] = [
                SimulationEvent.from_dict(e) for e in ev_list
            ]
        self._seen_ids.clear()
        for pair in state_dict.get("seen_ids", []):
            self._seen_ids[str(pair[0])] = int(pair[1])
