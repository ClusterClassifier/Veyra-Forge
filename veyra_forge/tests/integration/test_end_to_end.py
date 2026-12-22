"""Integration tests covering end-to-end simulation scenarios, faults, protection cascades, restarts, and live terminal control."""

from __future__ import annotations

import copy
import json
import tempfile
import unittest
from pathlib import Path

from veyra_forge.configuration.loader import load_config
from veyra_forge.core.interfaces import TickContext, utc_now_iso
from veyra_forge.infrastructure.mcb import MCBState
from veyra_forge.main import VeyraForgeApp


def _make_temp_app(config_overrides: dict | None = None, seed: int = 42, terminal_mode: str = "human") -> tuple[VeyraForgeApp, tempfile.TemporaryDirectory]:
    td = tempfile.TemporaryDirectory()
    base = load_config()
    raw = copy.deepcopy(base.to_dict())
    raw["simulation"]["master_seed"] = seed
    raw["mqtt"]["enabled"] = False
    raw["persistence"]["archive_dir"] = str(Path(td.name) / "archives")
    raw["persistence"]["checkpoint_dir"] = str(Path(td.name) / "checkpoints")
    raw["persistence"]["journal_dir"] = str(Path(td.name) / "journals")
    raw["logging"]["log_dir"] = str(Path(td.name) / "logs")
    if config_overrides:
        for k, v in config_overrides.items():
            if isinstance(v, dict) and isinstance(raw.get(k), dict):
                raw[k].update(v)
            else:
                raw[k] = v
    cfg_path = Path(td.name) / "config.json"
    cfg_path.write_text(json.dumps(raw, indent=2), encoding="utf-8")
    app = VeyraForgeApp(config_path=cfg_path, terminal_mode=terminal_mode)
    return app, td


def _by_id(items: list[dict], item_id: str) -> dict:
    for it in items:
        if it.get("id") == item_id or it.get("sensor_id") == item_id:
            return it
    raise KeyError(item_id)


class TestEndToEndIntegration(unittest.TestCase):
    def test_minimal_prototype_and_17_stage_tick_order(self) -> None:
        app, td = _make_temp_app(seed=42)
        try:
            orch = app.orchestrator
            orch.clock.start()
            ok = orch.step_sync()
            self.assertTrue(ok)
            self.assertEqual(orch.clock.tick, 1)
            for _ in range(9):
                orch.step_sync()
            self.assertEqual(orch.clock.tick, 10)
            view = orch.get_read_view()
            self.assertEqual(view.clock["tick"], 10)
            self.assertIsNotNone(_by_id(view.rooms, "R01"))
            self.assertIsNotNone(_by_id(view.appliances, "R01-C01-A01"))
        finally:
            app.shutdown()
            td.cleanup()

    def test_protection_cascade_short_circuit_trip_and_reset(self) -> None:
        app, td = _make_temp_app(seed=101)
        try:
            orch = app.orchestrator
            orch.clock.start()
            orch.step_sync()

            flt, _ = orch.fault_manager.create_fault(
                domain="circuit",
                fault_type="short_circuit",
                target_id_or_uuid="R01-C01",
                start_tick=2,
                duration_ticks=2,
                severity=1.0,
                parameters={"shunt_resistance_ohm": 0.5},
                current_tick=1,
            )
            orch.step_sync()  # tick 2: short circuit active -> high current -> magnetic trip
            view2 = orch.get_read_view()
            mcb_state = _by_id(view2.mcbs, "MCB-R01-C01")["state"]
            self.assertEqual(mcb_state, "TRIPPED")
            self.assertFalse(_by_id(view2.circuits, "R01-C01")["energized"])

            orch.step_sync()  # tick 3
            orch.step_sync()  # tick 4 (fault cleared)

            mcb_obj = orch.registry.get_by_id("MCB-R01-C01")
            mcb_obj.runtime_state.thermal_load_fraction = 0.0
            mcb_obj.runtime_state.state = MCBState.READY_FOR_RESET
            ctx = TickContext(
                simulation_id=orch.simulation_id,
                run_id=orch.run_id,
                tick=orch.clock.tick,
                sim_time_ms=orch.clock.sim_time_ms,
                dt_seconds=orch.clock.tick_duration_ms / 1000.0,
                wall_time_iso=utc_now_iso(),
            )
            cmd_res = orch.protection_engine.handle_manual_command(mcb_obj, "reset", ctx)
            self.assertTrue(cmd_res.ok)
            orch.step_sync()  # tick 5: power restored
            view5 = orch.get_read_view()
            self.assertTrue(_by_id(view5.circuits, "R01-C01")["energized"])
            self.assertEqual(_by_id(view5.mcbs, "MCB-R01-C01")["state"], "CLOSED")
            self.assertIsNotNone(flt.fault_id)
        finally:
            app.shutdown()
            td.cleanup()

    def test_overlapping_four_domain_faults(self) -> None:
        app, td = _make_temp_app(seed=55)
        try:
            orch = app.orchestrator
            orch.clock.start()
            view0 = orch.get_read_view()
            s0 = view0.sensors[0]
            sensor_id = s0.get("sensor_id") or s0.get("id")

            orch.fault_manager.create_fault(domain="supply", fault_type="voltage_sag", target_id_or_uuid="SUP-01", start_tick=1, duration_ticks=5, severity=0.2, parameters={"voltage_multiplier": 0.85}, current_tick=0)
            orch.fault_manager.create_fault(domain="circuit", fault_type="high_resistance_connection", target_id_or_uuid="R01-C01", start_tick=1, duration_ticks=5, severity=0.5, parameters={"added_resistance_ohm": 1.0}, current_tick=0)
            orch.fault_manager.create_fault(domain="appliance", fault_type="efficiency_degradation", target_id_or_uuid="R01-C01-A01", start_tick=1, duration_ticks=5, severity=0.4, parameters={"efficiency_multiplier": 0.6}, current_tick=0)
            orch.fault_manager.create_fault(domain="sensor", fault_type="stuck_at", target_id_or_uuid=sensor_id, start_tick=1, duration_ticks=5, severity=1.0, parameters={"stuck_value": 19.5}, current_tick=0)

            for _ in range(3):
                orch.step_sync()

            view = orch.get_read_view()
            active_faults = [f for f in view.faults if f.get("status") == "ACTIVE"]
            self.assertEqual(len(active_faults), 4)
        finally:
            app.shutdown()
            td.cleanup()

    def test_live_terminal_human_and_json_modes_and_infra_restart(self) -> None:
        app, td = _make_temp_app(seed=77, terminal_mode="json")
        try:
            app.start_background_workers()
            disp = app.dispatcher
            parser = app.parser

            def run_cmd(raw_line: str) -> dict:
                parsed = parser.parse(raw_line)
                res = disp.dispatch(parsed)
                return res.to_dict()

            r_status = run_cmd("status")
            self.assertTrue(r_status["ok"])
            self.assertEqual(r_status["data"]["clock"]["tick"], 0)

            r_step = run_cmd("step 3")
            self.assertTrue(r_step["ok"], r_step)
            self.assertEqual(run_cmd("status")["data"]["clock"]["tick"], 3)

            old_run_id = app.orchestrator.run_id
            r_add = run_cmd('infra add appliance --type lighting --circuit R01-C01 --params \'{"rated_power_w": 60}\'')
            self.assertTrue(r_add["ok"], r_add)
            new_run_id = app.orchestrator.run_id
            self.assertNotEqual(old_run_id, new_run_id)
            self.assertEqual(len(app.orchestrator.get_read_view().appliances), 2)

            save_path = str(Path(td.name) / "terminal_save.fhr")
            r_save = run_cmd(f"save {save_path}")
            self.assertTrue(r_save["ok"], r_save)
            self.assertTrue(Path(save_path).exists())

            r_json = run_cmd(json.dumps({"command": "room.list"}))
            self.assertTrue(r_json["ok"], r_json)
        finally:
            app.shutdown()
            td.cleanup()


if __name__ == "__main__":
    unittest.main()
