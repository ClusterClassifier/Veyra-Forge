"""Failure recovery, tick rollback, archive corruption, and checkpoint retention tests."""

from __future__ import annotations

import copy
import json
import tempfile
import unittest
import zipfile
from pathlib import Path

from veyra_forge.configuration.loader import load_config
from veyra_forge.core.interfaces import ElectricalSolverError, PersistenceError, SimulationState
from veyra_forge.main import VeyraForgeApp
from veyra_forge.persistence.checkpoint import CheckpointManager
from veyra_forge.persistence.restore import stage_restore_from_archive
from veyra_forge.persistence.snapshot import capture_immutable_snapshot, write_snapshot_to_archive


def _build_app(tmp_dir: Path) -> VeyraForgeApp:
    tmp_dir.mkdir(parents=True, exist_ok=True)
    raw = copy.deepcopy(load_config().to_dict())
    raw["mqtt"]["enabled"] = False
    raw["persistence"]["archive_dir"] = str(tmp_dir / "archives")
    raw["persistence"]["checkpoint_dir"] = str(tmp_dir / "checkpoints")
    raw["persistence"]["journal_dir"] = str(tmp_dir / "journals")
    raw["logging"]["log_dir"] = str(tmp_dir / "logs")
    cfg_path = tmp_dir / "config.json"
    cfg_path.write_text(json.dumps(raw, indent=2), encoding="utf-8")
    return VeyraForgeApp(config_path=cfg_path)


class TestFailureRecovery(unittest.TestCase):
    def test_solver_failure_rolls_back_tick_and_emits_zero_mqtt(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            app = _build_app(Path(td))
            try:
                orch = app.orchestrator
                orch.clock.start()
                for _ in range(5):
                    orch.step_sync()
                self.assertEqual(orch.clock.tick, 5)
                pre_temp = next(r for r in orch.get_read_view().rooms if r["id"] == "R01")["temperature_c"]

                while not orch.event_bus.outbound_mqtt_queue.empty():
                    orch.event_bus.outbound_mqtt_queue.get_nowait()

                def _boom(*args, **kwargs):
                    raise ElectricalSolverError("Injected non-convergence failure")

                orch.solver.solve = _boom  # type: ignore[method-assign]
                ok = orch.step_sync()
                self.assertFalse(ok)
                self.assertEqual(orch.clock.tick, 5)
                self.assertEqual(orch.simulation_state, SimulationState.ERROR)
                self.assertEqual(orch.event_bus.outbound_mqtt_queue.qsize(), 0)
                post_temp = next(r for r in orch.get_read_view().rooms if r["id"] == "R01")["temperature_c"]
                self.assertAlmostEqual(post_temp, pre_temp, places=9)
            finally:
                app.shutdown()

    def test_corrupted_fhr_archive_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            app = _build_app(Path(td))
            try:
                orch = app.orchestrator
                orch.clock.start()
                orch.step_sync()
                archive_path = Path(td) / "valid.fhr"
                snap = capture_immutable_snapshot(orch)
                write_snapshot_to_archive(snap, app.journal.export_streams_text(), archive_path)

                corrupt_path = Path(td) / "corrupt.fhr"
                with zipfile.ZipFile(archive_path, "r") as zin, zipfile.ZipFile(corrupt_path, "w") as zout:
                    for item in zin.infolist():
                        data = zin.read(item.filename)
                        if item.filename == "state/clock.json":
                            data = data + b" "
                        zout.writestr(item, data)

                with self.assertRaises(PersistenceError):
                    stage_restore_from_archive(corrupt_path, app.plugin_registry)
            finally:
                app.shutdown()

    def test_missing_plugin_rejected_on_restore(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            app = _build_app(Path(td))
            try:
                orch = app.orchestrator
                orch.clock.start()
                orch.step_sync()
                archive_path = Path(td) / "missing_plugin.fhr"
                snap = capture_immutable_snapshot(orch)
                snap.versions["required_plugins"] = {"nonexistent_toaster": "9.9.9"}
                write_snapshot_to_archive(snap, app.journal.export_streams_text(), archive_path)

                with self.assertRaises(PersistenceError):
                    stage_restore_from_archive(archive_path, app.plugin_registry)
            finally:
                app.shutdown()

    def test_checkpoint_retention_limit(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            app = _build_app(Path(td))
            try:
                cm = CheckpointManager(Path(td) / "ckpt", max_retained=3)
                orch = app.orchestrator
                orch.clock.start()
                for _ in range(5):
                    orch.step_sync()
                    snap = capture_immutable_snapshot(orch)
                    cm.create_checkpoint(snap, app.journal, reason="test")
                retained = cm.list_checkpoints()
                self.assertEqual(len(retained), 3)
                self.assertEqual(retained[0].tick, 5)
            finally:
                app.shutdown()


if __name__ == "__main__":
    unittest.main()
