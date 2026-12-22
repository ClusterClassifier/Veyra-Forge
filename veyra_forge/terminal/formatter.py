"""Dual-mode OutputFormatter supporting human-readable tables and NDJSON protocol."""

from __future__ import annotations

import json
from typing import Any

from veyra_forge.terminal.dispatcher import DispatchResult
from veyra_forge.terminal.parser import ParseError


def _format_table(rows: list[dict[str, Any]], columns: list[str]) -> str:
    if not rows:
        return "(none)"
    widths = {c: len(c) for c in columns}
    str_rows: list[dict[str, str]] = []
    for r in rows:
        sr: dict[str, str] = {}
        for c in columns:
            val = r.get(c, "")
            s = json.dumps(val, default=str) if isinstance(val, (dict, list)) else str(val)
            sr[c] = s
            widths[c] = max(widths[c], len(s))
        str_rows.append(sr)
    header = "  ".join(c.upper().ljust(widths[c]) for c in columns)
    sep = "  ".join("-" * widths[c] for c in columns)
    lines = [header, sep]
    for sr in str_rows:
        lines.append("  ".join(sr[c].ljust(widths[c]) for c in columns))
    return "\n".join(lines)


class OutputFormatter:
    """Formats DispatchResults, ParseErrors, and async events in 'human' or 'json' mode."""

    def __init__(self, mode: str = "human") -> None:
        self.mode = mode if mode in ("human", "json") else "human"

    def set_mode(self, mode: str) -> None:
        if mode in ("human", "json"):
            self.mode = mode

    def format_prompt(self, view: Any) -> str:
        if self.mode == "json":
            return ""
        state = view.simulation_state
        tick = view.clock["tick"]
        spd = view.clock["speed_multiplier"]
        return f"veyra[{state} t={tick} {spd}x]> "

    def format_parse_error(self, err: ParseError) -> str:
        if self.mode == "json":
            return json.dumps(
                {
                    "type": "response",
                    "request_id": err.request_id,
                    "ok": False,
                    "status": "ERROR",
                    "error_code": err.error_code,
                    "message": err.message,
                    "usage_hint": err.usage_hint,
                },
                default=str,
            )
        out = f"[ERROR] {err.message}"
        if err.usage_hint:
            out += f"\n  Usage: {err.usage_hint}"
        return out

    def format_result(self, res: DispatchResult) -> str:
        if self.mode == "json":
            return json.dumps(res.to_dict(), default=str)

        tag = "OK" if res.ok else res.status
        lines = [f"[{tag}] {res.message}"]
        d = res.data
        if not d:
            return lines[0]

        if res.command_key == "room.list" and "rooms" in d:
            lines.append(_format_table(d["rooms"], ["id", "name", "temperature_c", "ambient_temperature_c", "door_open", "net_thermal_power_w"]))
        elif res.command_key == "mcb.list" and "mcbs" in d:
            lines.append(_format_table(d["mcbs"], ["id", "rated_current_a", "curve", "state", "thermal_load_pct", "trip_count"]))
        elif res.command_key == "sensor.list" and "sensors" in d:
            lines.append(_format_table(d["sensors"], ["sensor_id", "parent_id", "measurement_type", "value", "unit", "quality", "last_sample_tick"]))
        elif res.command_key == "actuator.list" and "actuators" in d:
            lines.append(_format_table(d["actuators"], ["actuator_id", "appliance_id", "role_name", "current_value", "target_value", "is_stuck"]))
        elif res.command_key == "fault.list" and "faults" in d:
            lines.append(_format_table(d["faults"], ["fault_id", "domain", "fault_type", "target_id", "status", "start_tick", "end_tick"]))
        elif res.command_key == "sched.list" and "schedules" in d:
            lines.append(_format_table(d["schedules"], ["component_id", "subsystem_type", "interval_ticks", "enabled", "last_executed_tick"]))
        elif res.command_key == "appliance.plugins" and "plugins" in d:
            lines.append(_format_table(d["plugins"], ["type", "version", "actuators", "sensors"]))
        elif res.command_key == "appliance.list" and "appliances" in d:
            lines.append(_format_table(d["appliances"], ["id", "type", "phase", "internal_state"]))
        elif res.command_key == "help" and "commands" in d:
            lines.append(_format_table(d["commands"], ["category", "usage", "summary"]))
        elif res.command_key == "checkpoint.list" and "checkpoints" in d:
            lines.append(_format_table(d["checkpoints"], ["filename", "tick", "sim_time_ms", "created_wall_time_iso"]))
        else:
            lines.append(json.dumps(d, indent=2, default=str))
        return "\n".join(lines)

    def format_async_event(self, event_dict: dict[str, Any]) -> str:
        if self.mode == "json":
            return json.dumps({"type": "event", **event_dict}, default=str)
        ev_type = event_dict.get("event_type", "event")
        tick = event_dict.get("tick")
        target = event_dict.get("target_id") or ""
        return f"[EVENT t={tick}] {ev_type} {target} {json.dumps(event_dict.get('payload', {}), default=str)}"
