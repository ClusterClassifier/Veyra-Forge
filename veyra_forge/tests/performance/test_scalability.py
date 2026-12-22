"""Performance and scalability benchmark tests."""

from __future__ import annotations

import copy
import json
import statistics
import tempfile
import time
import unittest
from pathlib import Path

from veyra_forge.configuration.loader import load_config
from veyra_forge.main import VeyraForgeApp


def _build_scaled_config(tmp_dir: Path, num_rooms: int, appliances_per_room: int) -> Path:
    tmp_dir.mkdir(parents=True, exist_ok=True)
    raw = copy.deepcopy(load_config().to_dict())
    raw["mqtt"]["enabled"] = False
    raw["persistence"]["archive_dir"] = str(tmp_dir / "archives")
    raw["persistence"]["checkpoint_dir"] = str(tmp_dir / "checkpoints")
    raw["persistence"]["journal_dir"] = str(tmp_dir / "journals")
    raw["logging"]["log_dir"] = str(tmp_dir / "logs")
    raw["electrical_network"]["supply"]["phase_system"] = "THREE_PHASE"
    raw["infrastructure"]["distribution_boards"][0]["phase_config"] = "THREE_PHASE_ABC"

    phases = ["THREE_PHASE_L1", "THREE_PHASE_L2", "THREE_PHASE_L3"]
    types = ["heater", "air_conditioner", "refrigerator", "lighting"]
    rooms = []
    circuits = []
    env_models = {}
    appliances = []

    for r_idx in range(1, num_rooms + 1):
        rid = f"R{r_idx:02d}"
        cid = f"{rid}-C01"
        mid = f"MCB-{cid}"
        ph = phases[(r_idx - 1) % 3]
        rooms.append({"room_id": rid, "name": f"Room {r_idx}"})
        env_models[rid] = {
            "initial_temperature_c": 22.0,
            "ambient_temperature_c": 20.0,
            "thermal_capacity_j_per_k": 50000.0,
            "thermal_conductance_w_per_k": 25.0,
        }
        circuits.append({
            "circuit_id": cid,
            "room_id": rid,
            "distribution_board_id": "DB01",
            "phase_config": ph,
            "cable_resistance_ohm": 0.15,
            "mcb": {
                "mcb_id": mid,
                "rated_current_a": 63.0,
                "curve_type": "TYPE_C",
            },
        })
        for a_idx in range(1, appliances_per_room + 1):
            aid = f"{cid}-A{a_idx:02d}"
            atype = types[(a_idx - 1) % len(types)]
            appliances.append({
                "appliance_id": aid,
                "type": atype,
                "room_id": rid,
                "circuit_id": cid,
                "phase_config": ph,
                "operating_params": {"rated_power_w": 300.0},
            })

    raw["infrastructure"]["rooms"] = rooms
    raw["infrastructure"]["circuits"] = circuits
    raw["environmental_models"] = env_models
    raw["appliances"] = appliances
    raw["sensors"] = []
    raw["actuators"] = []
    cfg_path = tmp_dir / "config.json"
    cfg_path.write_text(json.dumps(raw, indent=2), encoding="utf-8")
    return cfg_path


class TestScalabilityBenchmarks(unittest.TestCase):
    def test_single_room_and_multi_room_tick_latency(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            cfg1 = _build_scaled_config(Path(td) / "t1", num_rooms=1, appliances_per_room=4)
            app1 = VeyraForgeApp(config_path=cfg1)
            try:
                app1.orchestrator.clock.start()
                times_ms = []
                for _ in range(30):
                    t0 = time.perf_counter()
                    app1.orchestrator.step_sync()
                    times_ms.append((time.perf_counter() - t0) * 1000.0)
                mean_ms = statistics.mean(times_ms)
                self.assertLess(mean_ms, 50.0, f"Tier 1 mean tick too slow: {mean_ms:.2f} ms")
            finally:
                app1.shutdown()

            cfg2 = _build_scaled_config(Path(td) / "t2", num_rooms=10, appliances_per_room=4)
            app2 = VeyraForgeApp(config_path=cfg2)
            try:
                app2.orchestrator.clock.start()
                times_ms = []
                for _ in range(20):
                    t0 = time.perf_counter()
                    app2.orchestrator.step_sync()
                    times_ms.append((time.perf_counter() - t0) * 1000.0)
                mean_ms = statistics.mean(times_ms)
                self.assertLess(mean_ms, 100.0, f"Tier 2 mean tick too slow: {mean_ms:.2f} ms")
            finally:
                app2.shutdown()


if __name__ == "__main__":
    unittest.main()
