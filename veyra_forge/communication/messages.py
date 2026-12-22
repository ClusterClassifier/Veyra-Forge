"""Versioned MQTT JSON message envelopes and topic-to-payload validation."""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass
from typing import Any, Optional

from veyra_forge.communication.topics import ParsedTopic
from veyra_forge.core.interfaces import (
    SCHEMA_VERSION,
    ValidationResult,
    utc_now_iso,
)

SUPPORTED_SCHEMA_VERSIONS = {"1.0"}


@dataclass(frozen=True)
class OutboundMQTTMessage:
    topic: str
    payload_json: str
    qos: int = 0
    retain: bool = False
    is_telemetry: bool = False


def build_envelope(
    *,
    simulation_id: str,
    payload: dict[str, Any],
    object_id: Optional[str] = None,
    object_uuid: Optional[str] = None,
    tick: Optional[int] = None,
    sim_time_ms: Optional[int] = None,
    message_id: Optional[str] = None,
) -> dict[str, Any]:
    return {
        "schema_version": SCHEMA_VERSION,
        "simulation_id": simulation_id,
        "message_id": message_id or str(uuid.uuid4()),
        "object_id": object_id,
        "object_uuid": object_uuid,
        "tick": tick,
        "sim_time_ms": sim_time_ms,
        "wall_time_iso": utc_now_iso(),
        "payload": payload,
    }


def decode_and_validate_inbound(
    raw_bytes: bytes | str, parsed_topic: ParsedTopic
) -> tuple[Optional[dict[str, Any]], ValidationResult]:
    try:
        text = (
            raw_bytes.decode("utf-8") if isinstance(raw_bytes, bytes) else str(raw_bytes)
        )
        data = json.loads(text)
    except Exception as exc:
        return None, ValidationResult.fail([f"MALFORMED_JSON: {exc}"])

    if not isinstance(data, dict):
        return None, ValidationResult.fail(["MALFORMED_ENVELOPE: root must be JSON object"])

    errors: list[str] = []
    schema_ver = str(data.get("schema_version", ""))
    if schema_ver not in SUPPORTED_SCHEMA_VERSIONS:
        errors.append(f"UNSUPPORTED_SCHEMA_VERSION: '{schema_ver}'")

    sim_id = data.get("simulation_id")
    if sim_id != parsed_topic.simulation_id:
        errors.append(
            f"TOPIC_PAYLOAD_MISMATCH: simulation_id '{sim_id}' != '{parsed_topic.simulation_id}'"
        )

    if not data.get("message_id"):
        errors.append("MISSING_FIELD: 'message_id' is required")

    payload = data.get("payload")
    if not isinstance(payload, dict):
        errors.append("MISSING_FIELD: 'payload' must be a JSON object")
        return None, ValidationResult.fail(errors)

    if parsed_topic.route_type == "actuator_set":
        if payload.get("appliance_id") != parsed_topic.appliance_id:
            errors.append(
                f"TOPIC_PAYLOAD_MISMATCH: appliance_id '{payload.get('appliance_id')}' != '{parsed_topic.appliance_id}'"
            )
        if payload.get("actuator_id") != parsed_topic.actuator_id:
            errors.append(
                f"TOPIC_PAYLOAD_MISMATCH: actuator_id '{payload.get('actuator_id')}' != '{parsed_topic.actuator_id}'"
            )
        if not payload.get("command_id"):
            errors.append("MISSING_FIELD: 'payload.command_id' is required")
        if "requested_value" not in payload:
            errors.append("MISSING_FIELD: 'payload.requested_value' is required")

    if errors:
        return None, ValidationResult.fail(errors)
    return data, ValidationResult.ok()
