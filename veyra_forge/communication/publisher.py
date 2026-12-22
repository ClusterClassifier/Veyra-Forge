"""Outbound MQTT message builder for committed telemetry, events, acks, and status."""

from __future__ import annotations

import json
from typing import Any

from veyra_forge.actuators.commands import CommandAcknowledgement
from veyra_forge.communication.messages import OutboundMQTTMessage, build_envelope
from veyra_forge.communication.topics import (
    build_ack_topic,
    build_events_topic,
    build_status_topic,
    build_telemetry_topic,
)
from veyra_forge.configuration.schemas import MQTTConfig
from veyra_forge.core.event_bus import SimulationEvent
from veyra_forge.core.interfaces import TickContext
from veyra_forge.sensors.measurement import SensorMeasurement


class MQTTPublisher:
    """Builds immutable versioned outbound MQTT messages on the Simulation Thread (Stage 15/16)."""

    def __init__(self, config: MQTTConfig, simulation_id: str) -> None:
        self.config = config
        self.simulation_id = simulation_id

    def prepare_telemetry_batch(
        self,
        measurements: list[SensorMeasurement],
        tick_ctx: TickContext,
    ) -> list[OutboundMQTTMessage]:
        out: list[OutboundMQTTMessage] = []
        for m in measurements:
            topic = build_telemetry_topic(self.simulation_id, m.object_id, m.sensor_id)
            env = build_envelope(
                simulation_id=self.simulation_id,
                object_id=m.object_id,
                object_uuid=m.object_uuid,
                tick=tick_ctx.tick,
                sim_time_ms=tick_ctx.sim_time_ms,
                payload=m.to_telemetry_dict(),
            )
            out.append(
                OutboundMQTTMessage(
                    topic=topic,
                    payload_json=json.dumps(env, default=str),
                    qos=self.config.qos_telemetry,
                    retain=False,
                    is_telemetry=True,
                )
            )
        return out

    def prepare_event_messages(
        self, events: list[SimulationEvent]
    ) -> list[OutboundMQTTMessage]:
        out: list[OutboundMQTTMessage] = []
        topic = build_events_topic(self.simulation_id)
        for ev in events:
            env = build_envelope(
                simulation_id=self.simulation_id,
                object_id=ev.target_id,
                object_uuid=ev.target_uuid,
                tick=ev.tick,
                sim_time_ms=ev.sim_time_ms,
                message_id=ev.event_id,
                payload=ev.to_dict(),
            )
            out.append(
                OutboundMQTTMessage(
                    topic=topic,
                    payload_json=json.dumps(env, default=str),
                    qos=self.config.qos_control,
                    retain=False,
                    is_telemetry=False,
                )
            )
        return out

    def prepare_ack_message(
        self, ack: CommandAcknowledgement
    ) -> OutboundMQTTMessage:
        topic = build_ack_topic(self.simulation_id, ack.command_id)
        env = build_envelope(
            simulation_id=self.simulation_id,
            object_id=ack.target_actuator_id,
            tick=ack.applied_tick,
            sim_time_ms=ack.sim_time_ms,
            payload=ack.to_dict(),
        )
        return OutboundMQTTMessage(
            topic=topic,
            payload_json=json.dumps(env, default=str),
            qos=self.config.qos_control,
            retain=False,
            is_telemetry=False,
        )

    def prepare_status_message(
        self,
        status_snapshot: dict[str, Any],
        object_id: str = "simulation",
        retain: bool = True,
    ) -> OutboundMQTTMessage:
        topic = build_status_topic(self.simulation_id, object_id)
        env = build_envelope(
            simulation_id=self.simulation_id,
            object_id=object_id,
            tick=status_snapshot.get("tick"),
            sim_time_ms=status_snapshot.get("sim_time_ms"),
            payload=status_snapshot,
        )
        return OutboundMQTTMessage(
            topic=topic,
            payload_json=json.dumps(env, default=str),
            qos=self.config.qos_control,
            retain=retain,
            is_telemetry=False,
        )
