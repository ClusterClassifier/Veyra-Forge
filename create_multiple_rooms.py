"""Generate a non-destructive n-room (default 100) stress-test config and optionally start appliances in series.

Fixes the multiple-room single-phase voltage-collapse error by sizing the supply transformer,
feeder impedance, MCB rating, solver damping, and tick duration for a 100-room building,
and provides a --serial-start mode to energize appliances one-by-one against the live API.

Usage (from your Veyra-Forge root folder, with venv activated):
    1) Generate & verify the 100-room config:
       python create_multiple_rooms.py --verify

    2) Launch backend with that config:
       python api_server.py --host 127.0.0.1 --port 8000 --sim-config config/stress_rooms.json

    3) Start all appliances cleanly in series (room-by-room / appliance-by-appliance):
       python create_multiple_rooms.py --serial-start --delay 0.15
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.request
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from veyra_forge.appliances.registry import AppliancePluginRegistry


def build_default_params(plugin_cls) -> dict:
    """Extract default operating parameters from a plugin's config schema."""
    schema = plugin_cls.get_config_schema() or {}
    params = {}
    for key, spec in schema.items():
        if isinstance(spec, dict) and "default" in spec:
            params[key] = spec["default"]
    return params


def generate_config(
    *,
    num_rooms: int = 100,
    appliances_per_room: int = 3,
    tick_ms: int = 500,
    mcb_rating_a: float = 63.0,
    output_path: Path = Path("config/stress_100_rooms.json"),
    verify: bool = False,
) -> Path:
    defaults_path = ROOT / "veyra_forge" / "configuration" / "defaults.json"
    if not defaults_path.exists():
        raise FileNotFoundError(
            f"Could not find {defaults_path}. Run this script from your main Veyra-Forge folder."
        )

    config = json.loads(defaults_path.read_text(encoding="utf-8"))

    # Discover all built-in + installed appliance plugins
    registry = AppliancePluginRegistry()
    discovered = sorted(registry.discover_builtin_plugins())
    if not discovered:
        raise RuntimeError("No appliance plugins discovered.")

    # Scale supply impedance, solver, and tick rate for a 100-room building so the
    # electrical solver converges cleanly without voltage collapse or real-time lag.
    config["simulation"]["simulation_id"] = f"SIM-STRESS-{num_rooms}R"
    config["clock"]["tick_duration_ms"] = max(100, int(tick_ms))
    config["electrical_network"]["supply"]["max_supply_current_a"] = max(
        20000.0, float(num_rooms * 200)
    )
    config["electrical_network"]["supply"]["source_resistance_ohm"] = 0.0005
    config["electrical_network"]["solver"]["max_iterations"] = 100
    config["electrical_network"]["solver"]["damping_factor"] = 0.5

    config["infrastructure"]["distribution_boards"] = [
        {
            "id": "DB01",
            "name": "Main Stress-Test Distribution Board",
            "parent_board_id": None,
            "phase_config": "SINGLE_PHASE",
            "feeder_resistance_ohm": 0.0005,
            "feeder_reactance_ohm": 0.0,
        }
    ]

    rooms = []
    circuits = []
    env_models = {}
    appliances = []

    app_cursor = 0
    used_types = set()

    for r_idx in range(1, num_rooms + 1):
        room_id = f"R{r_idx:02d}" if num_rooms < 100 else f"R{r_idx:03d}"
        circuit_id = f"{room_id}-C01"

        rooms.append({"id": room_id, "name": f"Test Room {r_idx}"})
        circuits.append(
            {
                "id": circuit_id,
                "room_id": room_id,
                "distribution_board_id": "DB01",
                "phase_config": "SINGLE_PHASE",
                "cable_resistance_ohm": 0.08,
                "cable_reactance_ohm": 0.0,
                "mcb": {
                    "id": f"MCB-{circuit_id}",
                    "rated_current_a": float(mcb_rating_a),
                    "poles": 1,
                    "curve_type": "TYPE_C",
                    "magnetic_trip_multiplier": 8.0,
                    "thermal_time_constant_s": 120.0,
                    "thermal_trip_threshold": 1.0,
                    "cooldown_reset_threshold": 0.5,
                    "auto_reset_enabled": False,
                },
            }
        )
        env_models[room_id] = {
            "initial_temperature_c": round(20.0 + (r_idx % 7) * 0.8, 1),
            "initial_humidity_pct": round(40.0 + (r_idx % 5) * 5.0, 1),
            "ambient_temperature_c": 20.0,
            "thermal_capacity_j_per_k": 50000.0 + (r_idx % 4) * 5000.0,
            "thermal_conductance_w_per_k": 25.0 + (r_idx % 3) * 5.0,
            "base_internal_heat_gain_w": 0.0,
            "door_open_conductance_bonus_w_per_k": 40.0,
        }

        for a_idx in range(1, appliances_per_room + 1):
            ptype = discovered[app_cursor % len(discovered)]
            app_cursor += 1
            used_types.add(ptype)
            plugin_cls = registry.get_plugin_class(ptype)
            appliances.append(
                {
                    "id": f"{circuit_id}-A{a_idx:02d}",
                    "type": ptype,
                    "circuit_id": circuit_id,
                    "phase_config": "SINGLE_PHASE",
                    "params": build_default_params(plugin_cls),
                }
            )

    config["infrastructure"]["rooms"] = rooms
    config["infrastructure"]["circuits"] = circuits
    config["environmental_models"] = env_models
    config["appliances"] = appliances
    config["sensors"] = []
    config["actuators"] = []

    out_full = output_path if output_path.is_absolute() else (ROOT / output_path)
    out_full.parent.mkdir(parents=True, exist_ok=True)
    out_full.write_text(json.dumps(config, indent=2), encoding="utf-8")

    print(f"[OK] Wrote {out_full}")
    print(f"     Rooms      : {len(rooms)}")
    print(f"     Circuits   : {len(circuits)} (MCB {mcb_rating_a:.0f} A, tick {tick_ms} ms)")
    print(f"     Appliances : {len(appliances)} ({len(used_types)}/{len(discovered)} unique plugin types used)")
    print(f"     Plugin list: {', '.join(sorted(used_types))}")

    if verify:
        from veyra_forge.configuration.loader import load_config
        from veyra_forge.core.interfaces import EntityType
        from veyra_forge.core.orchestrator import build_world_from_config

        cfg = load_config(out_full)
        world = build_world_from_config(cfg, registry)
        counts = {
            t.value: len(world.registry.get_all_by_type(t))
            for t in (EntityType.ROOM, EntityType.CIRCUIT, EntityType.APPLIANCE, EntityType.SENSOR, EntityType.ACTUATOR)
        }
        print(
            f"[VERIFY OK] World built cleanly: "
            f"{counts['ROOM']} rooms, {counts['CIRCUIT']} circuits, "
            f"{counts['APPLIANCE']} appliances, {counts['SENSOR']} sensors, "
            f"{counts['ACTUATOR']} actuators"
        )

    return out_full


def _api_request(url: str, method: str = "GET", payload: dict | None = None, timeout: float = 15.0) -> dict:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"Content-Type": "application/json"} if data is not None else {}
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _pick_actuator_value(act: dict, turn_on: bool):
    allowed = act.get("allowed_states")
    if allowed:
        return allowed[-1] if turn_on else allowed[0]
    if not turn_on:
        return act.get("min_value") if act.get("min_value") is not None else 0.0
    if act.get("actuator_type") == "RELAY_SWITCH":
        return 1.0
    if act.get("max_value") is not None:
        return act["max_value"]
    return 1.0


def serial_start_appliances(
    *,
    base_url: str = "http://127.0.0.1:8000",
    delay_s: float = 0.15,
    reset_first: bool = True,
) -> int:
    """Turn appliances ON cleanly one-by-one in series via the live FastAPI server."""
    api = f"{base_url.rstrip('/')}/api/v1"

    try:
        actuators = _api_request(f"{api}/actuators")
    except Exception as exc:
        print(f"[ERROR] Could not connect to {api}/actuators: {exc}", file=sys.stderr)
        print("Make sure api_server.py is running first.", file=sys.stderr)
        return 1

    # Group non-SETPOINT actuators by appliance_id so each appliance starts cleanly as a unit
    by_appliance: dict[str, list[dict]] = defaultdict(list)
    skipped_setpoints = 0
    for act in actuators:
        if act.get("actuator_type") == "SETPOINT":
            skipped_setpoints += 1
            continue
        by_appliance[act["appliance_id"]].append(act)

    appliance_ids = sorted(by_appliance.keys())
    total_apps = len(appliance_ids)
    print(f"Found {total_apps} appliances ({len(actuators) - skipped_setpoints} controllable actuators, {skipped_setpoints} setpoints skipped).")

    if reset_first:
        print("Step 1/3: Setting all appliances OFF before staged startup...")
        for app_id in appliance_ids:
            for act in by_appliance[app_id]:
                try:
                    _api_request(
                        f"{api}/actuators/{act['id']}/set",
                        method="POST",
                        payload={"requested_value": _pick_actuator_value(act, turn_on=False)},
                    )
                except Exception:
                    pass
        time.sleep(0.5)

    print("Step 2/3: Ensuring simulation is running...")
    try:
        _api_request(f"{api}/simulation/start", method="POST", payload={})
    except urllib.error.HTTPError:
        # Already running or paused; try resume
        try:
            _api_request(f"{api}/simulation/resume", method="POST", payload={})
        except Exception:
            pass

    print(f"Step 3/3: Energizing {total_apps} appliances in series (delay={delay_s:.2f}s each)...")
    started = 0
    failed = 0

    for idx, app_id in enumerate(appliance_ids, start=1):
        app_ok = True
        for act in by_appliance[app_id]:
            val = _pick_actuator_value(act, turn_on=True)
            try:
                _api_request(
                    f"{api}/actuators/{act['id']}/set",
                    method="POST",
                    payload={"requested_value": val},
                )
            except Exception as exc:
                app_ok = False
                failed += 1
                print(f"  [WARN] {app_id} / {act['id']} failed: {exc}")
        if app_ok:
            started += 1

        if idx % 10 == 0 or idx == total_apps:
            print(f"  Progress: {idx}/{total_apps} appliances energized (ok={started}, actuator_errors={failed})")

        # Respect API rate limit (20 req/s) and give solver/UI breathing room
        if delay_s > 0:
            time.sleep(delay_s)

    print(f"[DONE] Serial startup complete: {started}/{total_apps} appliances started cleanly.")
    return 0 if failed == 0 else 1


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Generate a 100-room Veyra Forge config and/or start appliances cleanly in series."
    )
    parser.add_argument("--rooms", type=int, default=100, help="Number of rooms (default: 100)")
    parser.add_argument("--appliances-per-room", type=int, default=3, help="Appliances per room (default: 3)")
    parser.add_argument("--tick-ms", type=int, default=500, help="Tick duration in ms (default: 500 for smooth 100-room runs)")
    parser.add_argument("--mcb-rating", type=float, default=63.0, help="Per-circuit MCB rating in amps (default: 63)")
    parser.add_argument("--output", type=Path, default=Path("config/stress_rooms.json"))
    parser.add_argument("--verify", action="store_true", help="Build the world in memory to verify validity")
    parser.add_argument("--serial-start", action="store_true", help="Connect to live API and start appliances one-by-one in series")
    parser.add_argument("--url", default="http://127.0.0.1:8000", help="Backend URL for --serial-start")
    parser.add_argument("--delay", type=float, default=0.15, help="Delay in seconds between appliances in --serial-start (default: 0.15)")
    parser.add_argument("--no-reset", action="store_true", help="Skip turning appliances OFF before --serial-start")
    args = parser.parse_args()

    if args.serial_start:
        return serial_start_appliances(
            base_url=args.url,
            delay_s=args.delay,
            reset_first=not args.no_reset,
        )

    if args.rooms < 1 or args.appliances_per_room < 3:
        parser.error("--rooms must be >= 1 and --appliances-per-room must be >= 3")

    generate_config(
        num_rooms=args.rooms,
        appliances_per_room=args.appliances_per_room,
        tick_ms=args.tick_ms,
        mcb_rating_a=args.mcb_rating,
        output_path=args.output,
        verify=args.verify,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
