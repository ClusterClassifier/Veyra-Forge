"""Dual-mode CommandParser supporting human CLI syntax and structured JSON envelopes."""

from __future__ import annotations

import json
import os
import shlex
import uuid
from dataclasses import dataclass, field
from typing import Any, Optional, Union

from veyra_forge.terminal.commands import (
    COMMAND_CATALOG,
    ExecutionClass,
    get_command_spec,
)


@dataclass(frozen=True)
class ParsedCommand:
    request_id: str
    command_key: str
    execution_class: ExecutionClass
    args: dict[str, Any] = field(default_factory=dict)
    raw_input: str = ""


@dataclass(frozen=True)
class ParseError:
    request_id: str
    error_code: str
    message: str
    usage_hint: str = ""


def _coerce_scalar(val: str) -> Any:
    low = val.lower()
    if low == "true":
        return True
    if low == "false":
        return False
    try:
        if "." not in val and "e" not in low:
            return int(val)
        return float(val)
    except ValueError:
        return val


def _extract_flags(
    tokens: list[str],
) -> tuple[list[str], dict[str, Any], Optional[str]]:
    positional: list[str] = []
    flags: dict[str, Any] = {}
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        if tok.startswith("--"):
            key = tok[2:].replace("-", "_")
            if key in ("no_checkpoint", "cascade"):
                flags[key] = True
                i += 1
                continue
            if i + 1 >= len(tokens):
                return positional, flags, f"Missing value for flag '--{tok[2:]}'"
            raw_val = tokens[i + 1]
            if key in ("params", "profile", "config"):
                try:
                    flags[key] = json.loads(raw_val)
                except Exception as exc:
                    return positional, flags, f"Malformed JSON for --{tok[2:]}: {exc}"
            else:
                flags[key] = raw_val
            i += 2
        else:
            positional.append(tok)
            i += 1
    return positional, flags, None


class CommandParser:
    """Stateless parser converting CLI text or JSON envelopes into canonical ParsedCommand."""

    ALIASES = {"q": "shutdown", "exit": "shutdown", "quit": "shutdown", "?": "help"}

    def parse(self, line: str) -> Union[ParsedCommand, ParseError, None]:
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            return None

        if stripped.startswith("{"):
            return self._parse_json_envelope(stripped)
        return self._parse_cli(stripped)

    def _parse_json_envelope(self, raw: str) -> Union[ParsedCommand, ParseError]:
        req_id = str(uuid.uuid4())
        try:
            obj = json.loads(raw)
        except Exception as exc:
            return ParseError(req_id, "MALFORMED_JSON", f"Invalid JSON command: {exc}")
        if not isinstance(obj, dict):
            return ParseError(req_id, "MALFORMED_JSON", "JSON command must be an object")

        req_id = str(obj.get("request_id") or req_id)
        cmd_key = str(obj.get("command", "")).strip()
        cmd_key = self.ALIASES.get(cmd_key, cmd_key)
        spec = get_command_spec(cmd_key)
        if spec is None:
            return ParseError(
                req_id,
                "UNKNOWN_COMMAND",
                f"Unknown command '{cmd_key}'",
                usage_hint="Type 'help' to list available commands.",
            )
        args = obj.get("args", {})
        if not isinstance(args, dict):
            return ParseError(req_id, "INVALID_ARGS", "'args' must be a JSON object", spec.usage)
        return ParsedCommand(
            request_id=req_id,
            command_key=spec.key,
            execution_class=spec.execution_class,
            args=dict(args),
            raw_input=raw,
        )

    def _parse_cli(self, raw: str) -> Union[ParsedCommand, ParseError]:
        req_id = str(uuid.uuid4())
        try:
            is_posix = os.name != "nt"
            tokens = shlex.split(raw, comments=True, posix=is_posix)
            if not is_posix:
                cleaned: list[str] = []
                for tok in tokens:
                    if len(tok) >= 2 and tok[0] == tok[-1] and tok[0] in ("'", '"'):
                        tok = tok[1:-1]
                    cleaned.append(tok)
                tokens = cleaned
        except ValueError as exc:

            return ParseError(req_id, "TOKENIZE_ERROR", f"Invalid syntax: {exc}")
        if not tokens:
            return ParseError(req_id, "EMPTY", "Empty command")

        head = self.ALIASES.get(tokens[0].lower(), tokens[0].lower())
        tokens[0] = head

        # Match longest command key (3 tokens e.g. 'infra add room', 2 tokens e.g. 'fault create', 1 token)
        cmd_key: Optional[str] = None
        rest: list[str] = []

        if len(tokens) >= 3 and tokens[0] == "infra" and tokens[1] == "add":
            cand3 = f"infra.add_{tokens[2].lower()}"
            if cand3 in COMMAND_CATALOG:
                cmd_key = cand3
                rest = tokens[3:]

        if cmd_key is None and len(tokens) >= 2:
            cand2 = f"{tokens[0]}.{tokens[1].lower()}"
            if cand2 in COMMAND_CATALOG:
                cmd_key = cand2
                rest = tokens[2:]

        if cmd_key is None and tokens[0] in COMMAND_CATALOG:
            cmd_key = tokens[0]
            rest = tokens[1:]

        if cmd_key is None:
            return ParseError(
                req_id,
                "UNKNOWN_COMMAND",
                f"Unknown command: '{' '.join(tokens[:2])}'",
                usage_hint="Type 'help' to see available commands.",
            )

        spec = COMMAND_CATALOG[cmd_key]
        pos, flags, flag_err = _extract_flags(rest)
        if flag_err:
            return ParseError(req_id, "FLAG_ERROR", flag_err, spec.usage)

        args: dict[str, Any] = dict(flags)
        err = self._bind_positional_args(cmd_key, pos, args)
        if err:
            return ParseError(req_id, "INVALID_ARGS", err, spec.usage)

        return ParsedCommand(
            request_id=req_id,
            command_key=spec.key,
            execution_class=spec.execution_class,
            args=args,
            raw_input=raw,
        )

    def _bind_positional_args(
        self, key: str, pos: list[str], args: dict[str, Any]
    ) -> Optional[str]:
        try:
            if key == "step":
                args["count"] = int(pos[0]) if pos else 1
            elif key == "speed.set":
                if len(pos) < 1:
                    return "Missing <multiplier>"
                args["multiplier"] = float(pos[0])
            elif key in ("speed.up", "speed.down"):
                args["factor"] = float(pos[0]) if pos else 2.0
            elif key == "clock.set-tick":
                if len(pos) < 1:
                    return "Missing <ms>"
                args["ms"] = int(pos[0])
            elif key == "sched.set":
                if len(pos) < 2:
                    return "Requires <component_id> <interval_ticks>"
                args["component_id"] = pos[0]
                args["interval_ticks"] = int(pos[1])
                if "phase" in args:
                    args["phase"] = int(args["phase"])
            elif key in ("sched.enable", "sched.disable"):
                if len(pos) < 1:
                    return "Missing <component_id>"
                args["component_id"] = pos[0]
            elif key == "infra.list":
                args["filter"] = pos[0].lower() if pos else None
            elif key in ("infra.show", "infra.remove"):
                if len(pos) < 1:
                    return "Missing <id_or_uuid>"
                args["target"] = pos[0]
            elif key == "infra.move":
                if len(pos) < 1:
                    return "Missing <appliance_id>"
                args["appliance_id"] = pos[0]
                if "circuit" not in args:
                    return "Missing --circuit <new_circuit_id>"
            elif key in ("elec.circuit", "elec.node", "elec.edge"):
                if len(pos) < 1:
                    return "Missing target ID"
                args["target"] = pos[0]
            elif key in ("mcb.open", "mcb.close", "mcb.reset"):
                if len(pos) < 1:
                    return "Missing <mcb_id>"
                args["mcb_id"] = pos[0]
            elif key in ("appliance.inspect", "sensor.read", "room.inspect", "fault.show"):
                if len(pos) < 1:
                    return "Missing target ID"
                args["target"] = pos[0]
            elif key == "actuator.set":
                if len(pos) < 3:
                    return "Requires <appliance_id> <actuator_id> <value>"
                args["appliance_id"] = pos[0]
                args["actuator_id"] = pos[1]
                args["requested_value"] = _coerce_scalar(pos[2])
                if "at_tick" in args:
                    args["at_tick"] = int(args["at_tick"])
            elif key in ("intervene.room", "intervene.appliance"):
                if len(pos) < 3:
                    return "Requires <target_id> <param> <value>"
                args["target_id"] = pos[0]
                args["param"] = pos[1]
                args["value"] = _coerce_scalar(pos[2])
                if "at_tick" in args:
                    args["at_tick"] = int(args["at_tick"])
            elif key == "intervene.actuator":
                if len(pos) < 3:
                    return "Requires <appliance_id> <actuator_id> <value>"
                args["appliance_id"] = pos[0]
                args["actuator_id"] = pos[1]
                args["value"] = _coerce_scalar(pos[2])
                if "at_tick" in args:
                    args["at_tick"] = int(args["at_tick"])
            elif key == "intervene.supply":
                if len(pos) < 2:
                    return "Requires <param> <value>"
                args["param"] = pos[0]
                args["value"] = _coerce_scalar(pos[1])
                if "at_tick" in args:
                    args["at_tick"] = int(args["at_tick"])
            elif key == "fault.create":
                if len(pos) < 2:
                    return "Requires <domain> <fault_type> --target <id>"
                args["domain"] = pos[0].lower()
                args["fault_type"] = pos[1]
                if "target" not in args:
                    return "Missing --target <id_or_uuid>"
                if "start_tick" in args:
                    args["start_tick"] = int(args["start_tick"])
                if "duration" in args:
                    args["duration"] = int(args["duration"])
                if "severity" in args:
                    args["severity"] = float(args["severity"])
            elif key == "fault.remove":
                if len(pos) < 1:
                    return "Missing <fault_id>"
                args["fault_id"] = pos[0]
            elif key in ("save", "restore"):
                if len(pos) < 1:
                    return "Missing <path.fhr>"
                args["path"] = pos[0]
            elif key == "replay.verify":
                if len(pos) < 1:
                    return "Missing <path.fhr>"
                args["path"] = pos[0]
                if "until_tick" in args:
                    args["until_tick"] = int(args["until_tick"])
            elif key == "checkpoint.config":
                if "interval_ticks" in args:
                    args["interval_ticks"] = int(args["interval_ticks"])
                if "max_retained" in args:
                    args["max_retained"] = int(args["max_retained"])
            elif key in ("journal.tail", "logs.tail"):
                args["count"] = int(pos[0]) if pos else 20
            elif key == "logs.level":
                if len(pos) < 1:
                    return "Missing <DEBUG|INFO|WARNING|ERROR>"
                args["level"] = pos[0].upper()
            elif key == "mode":
                if len(pos) < 1 or pos[0].lower() not in ("human", "json"):
                    return "Requires 'human' or 'json'"
                args["mode"] = pos[0].lower()
            elif key == "help":
                args["topic"] = " ".join(pos) if pos else None
        except (ValueError, TypeError) as exc:
            return f"Invalid argument type: {exc}"
        return None
