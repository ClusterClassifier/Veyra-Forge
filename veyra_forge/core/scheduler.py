"""Integer-tick deterministic scheduler derived from the single MasterClock."""

from __future__ import annotations

import copy
from dataclasses import dataclass
from typing import Any, Optional

from veyra_forge.core.interfaces import (
    SCHEMA_VERSION,
    SchedulingTimingError,
    SubsystemType,
)


@dataclass
class ScheduleEntry:
    component_id: str
    subsystem_type: SubsystemType
    interval_ticks: int = 1
    phase_offset_ticks: int = 0
    priority: int = 100
    enabled: bool = True
    last_executed_tick: Optional[int] = None

    def validate(self) -> None:
        if not self.component_id:
            raise SchedulingTimingError("ScheduleEntry component_id must be non-empty")
        if not isinstance(self.interval_ticks, int) or self.interval_ticks < 1:
            raise SchedulingTimingError(
                f"interval_ticks must be an integer >= 1 for {self.component_id}, got {self.interval_ticks!r}",
                component_id=self.component_id,
            )
        if (
            not isinstance(self.phase_offset_ticks, int)
            or not (0 <= self.phase_offset_ticks < self.interval_ticks)
        ):
            raise SchedulingTimingError(
                f"phase_offset_ticks must satisfy 0 <= phase < interval for {self.component_id}",
                component_id=self.component_id,
            )

    def to_dict(self) -> dict[str, Any]:
        return {
            "component_id": self.component_id,
            "subsystem_type": self.subsystem_type.value,
            "interval_ticks": self.interval_ticks,
            "phase_offset_ticks": self.phase_offset_ticks,
            "priority": self.priority,
            "enabled": self.enabled,
            "last_executed_tick": self.last_executed_tick,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ScheduleEntry":
        return cls(
            component_id=str(data["component_id"]),
            subsystem_type=SubsystemType(data["subsystem_type"]),
            interval_ticks=int(data["interval_ticks"]),
            phase_offset_ticks=int(data.get("phase_offset_ticks", 0)),
            priority=int(data.get("priority", 100)),
            enabled=bool(data.get("enabled", True)),
            last_executed_tick=data.get("last_executed_tick"),
        )


@dataclass(frozen=True)
class PendingScheduleUpdate:
    component_id: str
    new_interval_ticks: Optional[int] = None
    new_phase_offset: Optional[int] = None
    new_enabled: Optional[bool] = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "component_id": self.component_id,
            "new_interval_ticks": self.new_interval_ticks,
            "new_phase_offset": self.new_phase_offset,
            "new_enabled": self.new_enabled,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "PendingScheduleUpdate":
        return cls(
            component_id=str(data["component_id"]),
            new_interval_ticks=data.get("new_interval_ticks"),
            new_phase_offset=data.get("new_phase_offset"),
            new_enabled=data.get("new_enabled"),
        )


class TickScheduler:
    """Manages deterministic integer-tick schedules across all subsystems."""

    def __init__(self) -> None:
        self._entries: dict[str, ScheduleEntry] = {}
        self._pending_updates: list[PendingScheduleUpdate] = []

    def register(self, entry: ScheduleEntry) -> None:
        entry.validate()
        if entry.component_id in self._entries:
            raise SchedulingTimingError(
                f"ScheduleEntry already registered for '{entry.component_id}'",
                component_id=entry.component_id,
            )
        self._entries[entry.component_id] = entry

    def register_or_replace(self, entry: ScheduleEntry) -> None:
        entry.validate()
        self._entries[entry.component_id] = entry

    def unregister(self, component_id: str) -> None:
        self._entries.pop(component_id, None)

    def get_entry(self, component_id: str) -> Optional[ScheduleEntry]:
        return self._entries.get(component_id)

    def is_due(self, component_id: str, tick: int) -> bool:
        entry = self._entries.get(component_id)
        if entry is None or not entry.enabled:
            return False
        delta = tick - entry.phase_offset_ticks
        return delta >= 0 and (delta % entry.interval_ticks == 0)

    def get_due_components(self, subsystem_type: SubsystemType, tick: int) -> list[str]:
        due: list[ScheduleEntry] = []
        for entry in self._entries.values():
            if entry.subsystem_type != subsystem_type or not entry.enabled:
                continue
            delta = tick - entry.phase_offset_ticks
            if delta >= 0 and (delta % entry.interval_ticks == 0):
                due.append(entry)
        due.sort(key=lambda e: (e.priority, e.component_id))
        return [e.component_id for e in due]

    def mark_executed(self, component_id: str, tick: int) -> None:
        entry = self._entries.get(component_id)
        if entry is not None:
            entry.last_executed_tick = tick

    def queue_interval_change(
        self,
        component_id: str,
        interval_ticks: Optional[int] = None,
        phase_offset: Optional[int] = None,
        enabled: Optional[bool] = None,
    ) -> None:
        entry = self._entries.get(component_id)
        if entry is None:
            raise SchedulingTimingError(
                f"Unknown scheduled component '{component_id}'",
                component_id=component_id,
            )
        eff_interval = interval_ticks if interval_ticks is not None else entry.interval_ticks
        eff_phase = phase_offset if phase_offset is not None else entry.phase_offset_ticks
        if not isinstance(eff_interval, int) or eff_interval < 1:
            raise SchedulingTimingError(
                f"interval_ticks must be >= 1, got {eff_interval!r}",
                component_id=component_id,
            )
        if not isinstance(eff_phase, int) or not (0 <= eff_phase < eff_interval):
            eff_phase = eff_phase % eff_interval if isinstance(eff_phase, int) and eff_phase >= 0 else 0
        self._pending_updates.append(
            PendingScheduleUpdate(
                component_id=component_id,
                new_interval_ticks=interval_ticks,
                new_phase_offset=phase_offset if phase_offset is not None else (eff_phase if interval_ticks is not None else None),
                new_enabled=enabled,
            )
        )

    def apply_pending_updates(self, tick: int) -> list[dict[str, Any]]:
        applied: list[dict[str, Any]] = []
        pending = self._pending_updates
        self._pending_updates = []
        for upd in pending:
            entry = self._entries.get(upd.component_id)
            if entry is None:
                continue
            if upd.new_interval_ticks is not None:
                entry.interval_ticks = upd.new_interval_ticks
                if entry.phase_offset_ticks >= entry.interval_ticks:
                    entry.phase_offset_ticks = 0
            if upd.new_phase_offset is not None:
                entry.phase_offset_ticks = upd.new_phase_offset
            if upd.new_enabled is not None:
                entry.enabled = upd.new_enabled
            entry.validate()
            applied.append(
                {
                    "component_id": entry.component_id,
                    "tick": tick,
                    "interval_ticks": entry.interval_ticks,
                    "phase_offset_ticks": entry.phase_offset_ticks,
                    "enabled": entry.enabled,
                }
            )
        return applied

    def reconfigure_for_new_tick_duration(self, old_ms: int, new_ms: int) -> None:
        if old_ms <= 0 or new_ms <= 0 or old_ms == new_ms:
            return
        ratio = old_ms / new_ms
        for entry in self._entries.values():
            if entry.subsystem_type in (SubsystemType.CHECKPOINT, SubsystemType.MQTT_PUBLISH):
                scaled = max(1, int(round(entry.interval_ticks * ratio)))
                entry.interval_ticks = scaled
                if entry.phase_offset_ticks >= scaled:
                    entry.phase_offset_ticks = 0

    def list_schedules(self) -> list[dict[str, Any]]:
        return [
            e.to_dict()
            for e in sorted(
                self._entries.values(),
                key=lambda x: (x.subsystem_type.value, x.priority, x.component_id),
            )
        ]

    def serialize_state(self) -> dict[str, Any]:
        return {
            "schema_version": SCHEMA_VERSION,
            "entries": [
                self._entries[k].to_dict() for k in sorted(self._entries.keys())
            ],
            "pending_updates": [u.to_dict() for u in self._pending_updates],
        }

    def restore_state(self, state_dict: dict[str, Any]) -> None:
        self._entries.clear()
        for item in state_dict.get("entries", []):
            entry = ScheduleEntry.from_dict(item)
            entry.validate()
            self._entries[entry.component_id] = entry
        self._pending_updates = [
            PendingScheduleUpdate.from_dict(u)
            for u in state_dict.get("pending_updates", [])
        ]

    def clone_state(self) -> dict[str, Any]:
        return copy.deepcopy(self.serialize_state())
