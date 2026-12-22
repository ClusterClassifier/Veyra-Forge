"""Canonical MQTT topic builder, wildcard subscriptions, and strict inbound topic parser."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from veyra_forge.core.interfaces import MQTTCommunicationError


@dataclass(frozen=True)
class ParsedTopic:
    simulation_id: str
    route_type: str  # "actuator_set", "object_command", "fault_create", "fault_remove", "clock_control", "infra_update"
    object_id: Optional[str] = None
    appliance_id: Optional[str] = None
    actuator_id: Optional[str] = None


def get_subscription_topics(
    simulation_id: str, qos_control: int = 1
) -> list[tuple[str, int]]:
    base = f"simulation/{simulation_id}"
    return [
        (f"{base}/command/+", qos_control),
        (f"{base}/actuator/+/+/set", qos_control),
        (f"{base}/fault/create", qos_control),
        (f"{base}/fault/remove", qos_control),
        (f"{base}/clock/control", qos_control),
        (f"{base}/infrastructure/update", qos_control),
    ]


def parse_inbound_topic(topic: str, expected_simulation_id: str) -> ParsedTopic:
    parts = topic.strip("/").split("/")
    if len(parts) < 4 or parts[0] != "simulation":
        raise MQTTCommunicationError(
            f"Malformed MQTT topic '{topic}'", component_id="mqtt_topics"
        )
    sim_id = parts[1]
    if sim_id != expected_simulation_id:
        raise MQTTCommunicationError(
            f"Topic simulation_id '{sim_id}' does not match active '{expected_simulation_id}'",
            component_id="mqtt_topics",
        )

    channel = parts[2]
    if channel == "actuator" and len(parts) == 6 and parts[5] == "set":
        return ParsedTopic(
            simulation_id=sim_id,
            route_type="actuator_set",
            appliance_id=parts[3],
            actuator_id=parts[4],
            object_id=parts[3],
        )
    if channel == "command" and len(parts) == 4:
        return ParsedTopic(
            simulation_id=sim_id,
            route_type="object_command",
            object_id=parts[3],
        )
    if channel == "fault" and len(parts) == 4 and parts[3] in ("create", "remove"):
        return ParsedTopic(
            simulation_id=sim_id,
            route_type=f"fault_{parts[3]}",
        )
    if channel == "clock" and len(parts) == 4 and parts[3] == "control":
        return ParsedTopic(simulation_id=sim_id, route_type="clock_control")
    if channel == "infrastructure" and len(parts) == 4 and parts[3] == "update":
        return ParsedTopic(simulation_id=sim_id, route_type="infra_update")

    raise MQTTCommunicationError(
        f"Unrecognized or invalid inbound MQTT topic '{topic}'",
        component_id="mqtt_topics",
    )


def build_telemetry_topic(
    simulation_id: str, object_id: str, sensor_id: str
) -> str:
    return f"simulation/{simulation_id}/telemetry/{object_id}/{sensor_id}"


def build_status_topic(simulation_id: str, object_id: str = "simulation") -> str:
    return f"simulation/{simulation_id}/status/{object_id}"


def build_events_topic(simulation_id: str) -> str:
    return f"simulation/{simulation_id}/events"


def build_ack_topic(simulation_id: str, command_id: str) -> str:
    return f"simulation/{simulation_id}/ack/{command_id}"
