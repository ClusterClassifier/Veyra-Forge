"""Append-only JSONL EventJournal across the five canonical event streams."""

from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any, Optional

from veyra_forge.core.event_bus import EventCategory, SimulationEvent
from veyra_forge.core.interfaces import SCHEMA_VERSION

STREAM_FILES: dict[str, str] = {
    "commands": "commands.jsonl",
    "faults": "faults.jsonl",
    "interventions": "interventions.jsonl",
    "infrastructure_events": "infrastructure_events.jsonl",
    "simulation_events": "simulation_events.jsonl",
}


def _stream_for_category(category: EventCategory) -> str:
    if category == EventCategory.COMMAND:
        return "commands"
    if category == EventCategory.FAULT:
        return "faults"
    if category == EventCategory.MANUAL_INTERVENTION:
        return "interventions"
    if category == EventCategory.INFRASTRUCTURE_CHANGE:
        return "infrastructure_events"
    return "simulation_events"


class EventJournal:
    """Thread-safe append-only JSONL event journal owned by the Persistence Worker."""

    def __init__(self, journal_dir: Path, max_bytes: int = 50 * 1024 * 1024) -> None:
        self.journal_dir = Path(journal_dir)
        self.journal_dir.mkdir(parents=True, exist_ok=True)
        self.max_bytes = max(1024 * 64, int(max_bytes))
        self._lock = threading.Lock()
        self._last_sequence_number: int = 0
        for filename in STREAM_FILES.values():
            p = self.journal_dir / filename
            if not p.exists():
                p.touch()

    def _to_journal_record(self, ev: SimulationEvent) -> dict[str, Any]:
        return {
            "event_id": ev.event_id,
            "sequence_number": ev.sequence_number,
            "event_type": ev.event_type,
            "category": ev.category.value,
            "source": ev.source,
            "simulation_id": ev.simulation_id,
            "run_id": ev.run_id,
            "tick": ev.tick,
            "sim_time_ms": ev.sim_time_ms,
            "object_ids": [ev.target_id] if ev.target_id else [],
            "object_uuids": [ev.target_uuid] if ev.target_uuid else [],
            "payload": ev.payload,
            "schema_version": SCHEMA_VERSION,
        }

    def append_batch(self, events: list[SimulationEvent]) -> int:
        if not events:
            return 0
        written = 0
        with self._lock:
            grouped: dict[str, list[str]] = {}
            for ev in events:
                stream = _stream_for_category(ev.category)
                rec = self._to_journal_record(ev)
                grouped.setdefault(stream, []).append(json.dumps(rec, default=str))
                if ev.sequence_number > self._last_sequence_number:
                    self._last_sequence_number = ev.sequence_number
                written += 1

            for stream, lines in grouped.items():
                path = self.journal_dir / STREAM_FILES[stream]
                with open(path, "a", encoding="utf-8") as f:
                    f.write("\n".join(lines) + "\n")
                    f.flush()
        return written

    def get_last_sequence_number(self) -> int:
        with self._lock:
            return self._last_sequence_number

    def export_streams_text(self) -> dict[str, str]:
        out: dict[str, str] = {}
        with self._lock:
            for stream_key, filename in STREAM_FILES.items():
                path = self.journal_dir / filename
                out[stream_key] = path.read_text(encoding="utf-8") if path.exists() else ""
        return out

    def read_events_after(self, sequence_number: int) -> list[dict[str, Any]]:
        collected: list[dict[str, Any]] = []
        with self._lock:
            for filename in STREAM_FILES.values():
                path = self.journal_dir / filename
                if not path.exists():
                    continue
                for line in path.read_text(encoding="utf-8").splitlines():
                    if not line.strip():
                        continue
                    try:
                        rec = json.loads(line)
                    except Exception:
                        continue
                    if int(rec.get("sequence_number", 0)) > sequence_number:
                        collected.append(rec)
        collected.sort(key=lambda r: (int(r.get("sequence_number", 0)), str(r.get("event_id", ""))))
        return collected

    def tail(
        self, limit: int = 20, category: Optional[str] = None
    ) -> list[dict[str, Any]]:
        cat_map = {
            "commands": "commands",
            "faults": "faults",
            "interventions": "interventions",
            "infrastructure": "infrastructure_events",
            "infrastructure_events": "infrastructure_events",
            "simulation": "simulation_events",
            "simulation_events": "simulation_events",
        }
        streams = (
            [cat_map[category.lower()]]
            if category and category.lower() in cat_map
            else list(STREAM_FILES.keys())
        )
        rows: list[dict[str, Any]] = []
        with self._lock:
            for s in streams:
                path = self.journal_dir / STREAM_FILES[s]
                if not path.exists():
                    continue
                for line in path.read_text(encoding="utf-8").splitlines():
                    if line.strip():
                        try:
                            rows.append(json.loads(line))
                        except Exception:
                            pass
        rows.sort(key=lambda r: (int(r.get("sequence_number", 0)), str(r.get("event_id", ""))))
        return rows[-max(1, limit) :]

    def rotate_and_compact(self, checkpointed_sequence: int) -> None:
        with self._lock:
            for filename in STREAM_FILES.values():
                path = self.journal_dir / filename
                if not path.exists() or path.stat().st_size <= self.max_bytes:
                    continue
                kept: list[str] = []
                for line in path.read_text(encoding="utf-8").splitlines():
                    if not line.strip():
                        continue
                    try:
                        rec = json.loads(line)
                        if int(rec.get("sequence_number", 0)) > checkpointed_sequence:
                            kept.append(line)
                    except Exception:
                        continue
                tmp = path.with_suffix(".jsonl.tmp")
                tmp.write_text(("\n".join(kept) + "\n") if kept else "", encoding="utf-8")
                tmp.replace(path)
