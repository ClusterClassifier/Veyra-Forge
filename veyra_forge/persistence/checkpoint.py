"""Atomic CheckpointManager and asynchronous PersistenceWorker thread."""

from __future__ import annotations

import logging
import queue
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

from veyra_forge.configuration.schemas import PersistenceConfig
from veyra_forge.core.interfaces import (
    ComponentHealth,
    ErrorCategory,
    HealthStatus,
    PersistenceError,
    utc_now_iso,
)
from veyra_forge.logs.logging_setup import log_event
from veyra_forge.persistence.archive import verify_fhr_archive
from veyra_forge.persistence.journal import EventJournal
from veyra_forge.persistence.snapshot import (
    ImmutableSnapshotBundle,
    write_snapshot_to_archive,
)

_logger = logging.getLogger("veyra_forge.persistence")


@dataclass(frozen=True)
class CheckpointMetadata:
    path: Path
    simulation_id: str
    tick: int
    sim_time_ms: int
    created_wall_time_iso: str
    reason: str = "scheduled"

    def to_dict(self) -> dict[str, Any]:
        return {
            "path": str(self.path),
            "filename": self.path.name,
            "simulation_id": self.simulation_id,
            "tick": self.tick,
            "sim_time_ms": self.sim_time_ms,
            "created_wall_time_iso": self.created_wall_time_iso,
            "reason": self.reason,
        }


class CheckpointManager:
    """Manages verified atomic checkpoints and bounded retention."""

    def __init__(
        self,
        checkpoint_dir: Path,
        max_retained: int = 5,
    ) -> None:
        self.checkpoint_dir = Path(checkpoint_dir)
        self.checkpoint_dir.mkdir(parents=True, exist_ok=True)
        self.max_retained = max(1, int(max_retained))
        self._lock = threading.Lock()

    def create_checkpoint(
        self,
        snapshot_bundle: ImmutableSnapshotBundle,
        journal: EventJournal,
        reason: str = "scheduled",
    ) -> CheckpointMetadata:
        sim_id = str(snapshot_bundle.manifest.get("simulation_id", "SIM"))
        tick = int(snapshot_bundle.manifest.get("committed_tick", 0))
        sim_time_ms = int(snapshot_bundle.manifest.get("sim_time_ms", 0))
        filename = f"checkpoint_{sim_id}_tick_{tick:08d}.fhr"
        target_path = self.checkpoint_dir / filename

        with self._lock:
            streams = journal.export_streams_text()
            write_snapshot_to_archive(snapshot_bundle, streams, target_path)
            manifest = verify_fhr_archive(target_path)
            self._prune_old_checkpoints(keep_path=target_path)

        return CheckpointMetadata(
            path=target_path,
            simulation_id=sim_id,
            tick=tick,
            sim_time_ms=sim_time_ms,
            created_wall_time_iso=str(manifest.get("created_wall_time_iso", utc_now_iso())),
            reason=reason,
        )

    def _prune_old_checkpoints(self, keep_path: Optional[Path] = None) -> None:
        valid = self.list_checkpoints()
        if len(valid) <= self.max_retained:
            return
        # valid is sorted newest-first by tick
        to_remove = valid[self.max_retained :]
        for meta in to_remove:
            if keep_path is not None and meta.path == keep_path:
                continue
            try:
                meta.path.unlink()
            except Exception:
                pass

    def list_checkpoints(self) -> list[CheckpointMetadata]:
        metas: list[CheckpointMetadata] = []
        for p in sorted(self.checkpoint_dir.glob("checkpoint_*.fhr")):
            try:
                manifest = verify_fhr_archive(p)
                metas.append(
                    CheckpointMetadata(
                        path=p,
                        simulation_id=str(manifest.get("simulation_id", "")),
                        tick=int(manifest.get("committed_tick", 0)),
                        sim_time_ms=int(manifest.get("sim_time_ms", 0)),
                        created_wall_time_iso=str(
                            manifest.get("created_wall_time_iso", "")
                        ),
                    )
                )
            except PersistenceError:
                continue
        metas.sort(key=lambda m: (m.tick, m.path.name), reverse=True)
        return metas

    def get_latest_valid_checkpoint(self) -> Optional[Path]:
        valid = self.list_checkpoints()
        return valid[0].path if valid else None

    def update_config(self, max_retained: Optional[int] = None) -> None:
        if max_retained is not None:
            self.max_retained = max(1, int(max_retained))


class PersistenceWorker:
    """Dedicated background thread draining journal batches, snapshots, and checkpoints."""

    def __init__(
        self,
        *,
        config: PersistenceConfig,
        outbound_queue: "queue.Queue[dict[str, Any]]",
        journal: EventJournal,
        checkpoint_manager: CheckpointManager,
    ) -> None:
        self.config = config
        self._queue = outbound_queue
        self.journal = journal
        self.checkpoint_manager = checkpoint_manager
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._error_count: int = 0
        self._jobs_completed: int = 0
        self._last_heartbeat: str = utc_now_iso()
        self._last_error: Optional[str] = None

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._run_loop, name="PersistenceThread", daemon=True
        )
        self._thread.start()

    def stop(self, timeout_s: float = 5.0) -> None:
        self._stop_event.set()
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=timeout_s)

    def _process_job(self, job: dict[str, Any]) -> None:
        jtype = job.get("type")
        done_event: Optional[threading.Event] = job.get("done_event")
        result_box: Optional[list[Any]] = job.get("result_box")
        try:
            if jtype == "journal_batch":
                self.journal.append_batch(job.get("events", []))
                res: Any = {"ok": True}
            elif jtype == "checkpoint":
                meta = self.checkpoint_manager.create_checkpoint(
                    job["snapshot"], self.journal, reason=job.get("reason", "scheduled")
                )
                res = {"ok": True, "checkpoint": meta.to_dict()}
            elif jtype == "save_archive":
                streams = self.journal.export_streams_text()
                out_path = write_snapshot_to_archive(
                    job["snapshot"], streams, Path(job["target_path"])
                )
                res = {"ok": True, "path": str(out_path)}
            else:
                res = {"ok": False, "error": f"Unknown persistence job '{jtype}'"}
            self._jobs_completed += 1
            if result_box is not None:
                result_box.append(res)
        except Exception as exc:
            self._error_count += 1
            self._last_error = str(exc)
            log_event(
                _logger,
                logging.ERROR,
                f"Persistence job '{jtype}' failed: {exc}",
                component_id="persistence_worker",
                error_category=ErrorCategory.PERSISTENCE.value,
            )
            if result_box is not None:
                result_box.append({"ok": False, "error": str(exc)})
        finally:
            if done_event is not None:
                done_event.set()

    def _run_loop(self) -> None:
        while not self._stop_event.is_set() or not self._queue.empty():
            self._last_heartbeat = utc_now_iso()
            try:
                job = self._queue.get(timeout=0.1)
            except queue.Empty:
                continue
            self._process_job(job)

    def get_health(self) -> ComponentHealth:
        status = HealthStatus.HEALTHY if self._error_count == 0 else HealthStatus.DEGRADED
        return ComponentHealth(
            component_name="persistence_worker",
            status=status,
            last_heartbeat_wall_time=self._last_heartbeat,
            queue_depth=self._queue.qsize(),
            error_count=self._error_count,
            details={
                "jobs_completed": self._jobs_completed,
                "last_error": self._last_error,
                "journal_last_seq": self.journal.get_last_sequence_number(),
            },
        )
