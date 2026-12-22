"""Inbound MQTT message subscriber, validator, and EventBus translator."""

from __future__ import annotations

import logging
from typing import Optional

from veyra_forge.communication.messages import decode_and_validate_inbound
from veyra_forge.communication.topics import parse_inbound_topic
from veyra_forge.core.event_bus import EventBus, EventCategory, SimulationEvent
from veyra_forge.core.interfaces import ErrorCategory, MQTTCommunicationError
from veyra_forge.logs.logging_setup import log_event

_logger = logging.getLogger("veyra_forge.mqtt.subscriber")


class MQTTSubscriber:
    """Validates raw inbound MQTT messages and enqueues typed SimulationEvents into EventBus."""

    def __init__(
        self,
        *,
        simulation_id: str,
        event_bus: EventBus,
        reject_retained_commands: bool = True,
    ) -> None:
        self.simulation_id = simulation_id
        self.event_bus = event_bus
        self.reject_retained_commands = reject_retained_commands
        self.invalid_message_count: int = 0
        self.accepted_message_count: int = 0

    def handle_raw_message(
        self, topic: str, raw_bytes: bytes, qos: int, retain: bool
    ) -> tuple[bool, Optional[str]]:
        if retain and self.reject_retained_commands:
            self.invalid_message_count += 1
            log_event(
                _logger,
                logging.WARNING,
                f"Ignoring retained inbound command on topic '{topic}'",
                component_id="mqtt_subscriber",
                error_category=ErrorCategory.MQTT_COMMUNICATION.value,
            )
            return False, "RETAINED_COMMAND_REJECTED"

        try:
            parsed_topic = parse_inbound_topic(topic, self.simulation_id)
        except MQTTCommunicationError as exc:
            self.invalid_message_count += 1
            log_event(
                _logger,
                logging.WARNING,
                str(exc),
                component_id="mqtt_subscriber",
                error_category=ErrorCategory.MQTT_COMMUNICATION.value,
            )
            return False, str(exc)

        envelope, val_res = decode_and_validate_inbound(raw_bytes, parsed_topic)
        if not val_res.valid or envelope is None:
            self.invalid_message_count += 1
            reason = "; ".join(val_res.errors)
            log_event(
                _logger,
                logging.WARNING,
                f"Rejected inbound MQTT message on '{topic}': {reason}",
                component_id="mqtt_subscriber",
                error_category=ErrorCategory.MQTT_COMMUNICATION.value,
            )
            return False, reason

        payload = envelope["payload"]
        msg_id = str(envelope["message_id"])
        apply_at = payload.get("apply_at_tick") or envelope.get("tick")

        if parsed_topic.route_type == "actuator_set":
            ev = SimulationEvent.create(
                event_id=msg_id,
                category=EventCategory.COMMAND,
                event_type="actuator.set",
                source="mqtt",
                simulation_id=self.simulation_id,
                target_id=parsed_topic.actuator_id,
                scheduled_tick=apply_at,
                payload={
                    "command_id": str(payload["command_id"]),
                    "appliance_id": parsed_topic.appliance_id,
                    "actuator_id": parsed_topic.actuator_id,
                    "requested_value": payload["requested_value"],
                    "unit": payload.get("unit"),
                },
                correlation_id=str(payload["command_id"]),
            )
        elif parsed_topic.route_type == "object_command":
            action = str(payload.get("action", ""))
            ev = SimulationEvent.create(
                event_id=msg_id,
                category=EventCategory.PROTECTION_CONTROL,
                event_type=f"mcb.{action}",
                source="mqtt",
                simulation_id=self.simulation_id,
                target_id=parsed_topic.object_id,
                scheduled_tick=apply_at,
                payload={"mcb_id": parsed_topic.object_id, "action": action},
                correlation_id=msg_id,
            )
        elif parsed_topic.route_type == "fault_create":
            ev = SimulationEvent.create(
                event_id=msg_id,
                category=EventCategory.FAULT,
                event_type="fault.create",
                source="mqtt",
                simulation_id=self.simulation_id,
                target_id=payload.get("target"),
                scheduled_tick=apply_at,
                payload=dict(payload),
                correlation_id=msg_id,
            )
        elif parsed_topic.route_type == "fault_remove":
            ev = SimulationEvent.create(
                event_id=msg_id,
                category=EventCategory.FAULT,
                event_type="fault.remove",
                source="mqtt",
                simulation_id=self.simulation_id,
                target_id=payload.get("fault_id"),
                scheduled_tick=apply_at,
                payload=dict(payload),
                correlation_id=msg_id,
            )
        elif parsed_topic.route_type == "clock_control":
            ev = SimulationEvent.create(
                event_id=msg_id,
                category=EventCategory.CLOCK_CONTROL,
                event_type=f"clock.{payload.get('action', '')}",
                source="mqtt",
                simulation_id=self.simulation_id,
                payload=dict(payload),
                correlation_id=msg_id,
            )
        elif parsed_topic.route_type == "infra_update":
            ev = SimulationEvent.create(
                event_id=msg_id,
                category=EventCategory.INFRASTRUCTURE_CHANGE,
                event_type=str(payload.get("operation", "infra.update")),
                source="mqtt",
                simulation_id=self.simulation_id,
                payload=dict(payload),
                correlation_id=msg_id,
            )
        else:
            self.invalid_message_count += 1
            return False, "UNSUPPORTED_ROUTE"

        ok, err = self.event_bus.submit_inbound(ev)
        if not ok:
            self.invalid_message_count += 1
            return False, err
        self.accepted_message_count += 1
        return True, None
