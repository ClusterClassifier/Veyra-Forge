"""Deterministic replay and save/restore equivalence tests."""

from __future__ import annotations

import copy
import json
import re
import tempfile
import unittest
from pathlib import Path

from veyra_forge.configuration.loader import load_config
from veyra_forge.main import VeyraForgeApp
from veyra_forge.persistence.restore import stage_restore_from_archive
from veyra_forge.persistence.snapshot import capture_immutable_snapshot, write_snapshot_to_archive

UUID_RE = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
EPHEMERAL_KEYS = {"run_id", "wall_time_iso"}


def _strip_ephemeral_fields(obj: object) -> object:
    """Normalize random UUIDs, run_id, and wall_time_iso so two independent runs are compared bit-for-bit on physics/telemetry."""
    if isinstance(obj, dict):
        items = []
        for k, v in obj.items():
            if k in EPHEMERAL_KEYS:
                continue
            nk = "<UUID>" if isinstance(k, str) and UUID_RE.fullmatch(k) else k
            items.append((nk, _strip_ephemeral_fields(v)))
        if any(k == "<UUID>" for k, _ in items):
            return sorted(items, key=lambda kv: json.dumps(kv[1], sort_keys=True))
        return {k: v for k, v in items}
    if isinstance(obj, list):
        return [_strip_ephemeral_fields(x) for x in obj]
    if isinstance(obj, str) and UUID_RE.fullmatch(obj):
        return "<UUID>"
    return obj


def _build_app(tmp_dir: Path, seed: int = 2026) -> VeyraForgeApp:
    tmp_dir.mkdir(parents=True, exist_ok=True)
    raw = copy.deepcopy(load_config().to_dict())
    raw["simulation"]["master_seed"] = seed
    raw["mqtt"]["enabled"] = False
    raw["persistence"]["archive_dir"] = str(tmp_dir / "archives")
    raw["persistence"]["checkpoint_dir"] = str(tmp_dir / "checkpoints")
    raw["persistence"]["journal_dir"] = str(tmp_dir / "journals")
    raw["logging"]["log_dir"] = str(tmp_dir / "logs")
    cfg_path = tmp_dir / "config.json"
    cfg_path.write_text(json.dumps(raw, indent=2), encoding="utf-8")
    return VeyraForgeApp(config_path=cfg_path)


class TestDeterministicReplay(unittest.TestCase):
    def test_two_identical_runs_match_bit_for_bit(self) -> None:
        with tempfile.TemporaryDirectory() as td1, tempfile.TemporaryDirectory() as td2:
            app_a = _build_app(Path(td1), seed=2026)
            app_b = _build_app(Path(td2), seed=2026)
            try:
                for app in (app_a, app_b):
                    app.orchestrator.clock.start()
                    app.orchestrator.fault_manager.create_fault(
                        domain="supply",
                        fault_type="voltage_sag",
                        target_id_or_uuid="SUP-01",
                        start_tick=10,
                        duration_ticks=15,
                        severity=0.1,
                        parameters={"voltage_multiplier": 0.92},
                        current_tick=0,
                    )
                    for _ in range(100):
                        app.orchestrator.step_sync()

                snap_a = capture_immutable_snapshot(app_a.orchestrator)
                snap_b = capture_immutable_snapshot(app_b.orchestrator)

                self.assertEqual(snap_a.state_sections["clock"]["tick"], 100)
                for sec in ("environmental_states", "appliance_states", "sensor_states", "electrical_state"):
                    self.assertEqual(
                        _strip_ephemeral_fields(snap_a.state_sections[sec]),
                        _strip_ephemeral_fields(snap_b.state_sections[sec]),
                    )
            finally:
                app_a.shutdown()
                app_b.shutdown()

    def test_save_at_tick_50_restore_and_run_to_100_matches_uninterrupted(self) -> None:
        with tempfile.TemporaryDirectory() as td_full, tempfile.TemporaryDirectory() as td_split:
            app_full = _build_app(Path(td_full), seed=31415)
            app_part = _build_app(Path(td_split), seed=31415)
            try:
                app_full.orchestrator.clock.start()
                for _ in range(100):
                    app_full.orchestrator.step_sync()
                full_snap = capture_immutable_snapshot(app_full.orchestrator)

                app_part.orchestrator.clock.start()
                for _ in range(50):
                    app_part.orchestrator.step_sync()

                archive_path = Path(td_split) / "mid_run.fhr"
                mid_snap = capture_immutable_snapshot(app_part.orchestrator)
                write_snapshot_to_archive(mid_snap, app_part.journal.export_streams_text(), archive_path)
                app_part.shutdown()

                app_resumed = _build_app(Path(td_split) / "resumed", seed=99999)
                try:
                    staged = stage_restore_from_archive(archive_path, app_resumed.plugin_registry)
                    app_resumed.orchestrator._apply_staged_world(staged)
                    self.assertEqual(app_resumed.orchestrator.clock.tick, 50)
                    app_resumed.orchestrator.clock.start()
                    for _ in range(50):
                        app_resumed.orchestrator.step_sync()
                    resumed_snap = capture_immutable_snapshot(app_resumed.orchestrator)

                    self.assertEqual(resumed_snap.state_sections["clock"]["tick"], 100)
                    for sec in ("environmental_states", "appliance_states", "sensor_states"):
                        self.assertEqual(
                            _strip_ephemeral_fields(resumed_snap.state_sections[sec]),
                            _strip_ephemeral_fields(full_snap.state_sections[sec]),
                        )
                finally:
                    app_resumed.shutdown()
            finally:
                app_full.shutdown()


if __name__ == "__main__":
    unittest.main()
