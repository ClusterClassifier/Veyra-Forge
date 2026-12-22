"""Sole boundary wrapper around VeyraForgeApp."""

from __future__ import annotations

import queue
import time
from pathlib import Path
from typing import Any

from api import API_SCHEMA_VERSION, API_VERSION
from veyra_forge.core.orchestrator import ReadOnlySystemView
from veyra_forge.main import VeyraForgeApp
from veyra_forge.terminal.dispatcher import CommandDispatcher
from veyra_forge.terminal.parser import CommandParser


class BackendAdapter:
    """Exposes strictly controlled read-only handles and command/event boundaries."""

    def __init__(self, app: VeyraForgeApp) -> None:
        self._app = app
        self._started_monotonic = time.monotonic()

    def get_read_view(self) -> ReadOnlySystemView:
        return self._app.orchestrator.get_read_view()

    def get_command_parser(self) -> CommandParser:
        return self._app.parser

    def get_command_dispatcher(self) -> CommandDispatcher:
        return self._app.dispatcher

    def get_outbound_event_queue(self) -> queue.Queue:
        return self._app.orchestrator.event_bus.outbound_terminal_queue

    def get_uptime_seconds(self) -> float:
        return round(time.monotonic() - self._started_monotonic, 2)

    def get_log_dir(self) -> Path:
        return Path(self._app.config.logging.log_dir)

    def get_checkpoint_dir(self) -> Path:
        return Path(self._app.config.persistence.checkpoint_dir)

    def get_archive_dir(self) -> Path:
        return Path(self._app.config.persistence.archive_dir)

    def get_plugin_catalog(self) -> list[dict[str, Any]]:
        return self._app.plugin_registry.list_plugins()

    def get_versions(self) -> dict[str, str]:
        return {
            "api_version": API_VERSION,
            "api_schema_version": API_SCHEMA_VERSION,
            "backend_version": "1.0.0",
            "frontend_min_version": "1.0.0",
        }

    def get_worker_health(self) -> dict[str, Any]:
        orch = self._app.orchestrator
        eb = orch.event_bus
        mqtt = self._app.mqtt_client
        pw = self._app.persistence_worker

        orch_thread = getattr(orch, "_thread", None)
        pw_thread = getattr(pw, "_thread", None)
        mqtt_health = mqtt.get_health().to_dict() if mqtt else {"enabled": False, "connected": False}

        return {
            "workers": [
                {
                    "name": "simulation_orchestrator",
                    "alive": bool(orch_thread and orch_thread.is_alive()),
                    "status": orch.get_read_view().simulation_state,
                    "error_count": 1 if orch.get_read_view().last_error else 0,
                    "details": {
                        "tick": orch.clock.tick,
                        "sim_time_ms": orch.clock.sim_time_ms,
                    },
                },
                {
                    "name": "persistence_worker",
                    "alive": bool(pw_thread and pw_thread.is_alive()),
                    "status": "RUNNING" if (pw_thread and pw_thread.is_alive()) else "STOPPED",
                    "error_count": 0,
                    "details": {"queue_depth": eb.outbound_persistence_queue.qsize()},
                },
                {
                    "name": "mqtt_client",
                    "alive": bool(getattr(mqtt, "_running", False)),
                    "status": "CONNECTED" if mqtt_health.get("connected") else ("DISABLED" if not self._app.config.mqtt.enabled else "DISCONNECTED"),
                    "error_count": int(mqtt_health.get("reconnect_count", 0)),
                    "details": mqtt_health,
                },
            ],
            "mqtt": {
                "enabled": bool(self._app.config.mqtt.enabled),
                "connected": bool(mqtt_health.get("connected", False)),
                "broker_host": self._app.config.mqtt.broker_host,
                "broker_port": self._app.config.mqtt.broker_port,
                "reconnect_count": int(mqtt_health.get("reconnect_count", 0)),
                "outbound_queue_depth": eb.outbound_mqtt_queue.qsize(),
                "dropped_telemetry_count": int(getattr(eb, "_dropped_mqtt_telemetry", 0)),
                "subscribed_topics": list(mqtt_health.get("subscribed_topics", [])),
            },
            "queues": {
                "inbound_control_depth": eb.inbound_control_queue.qsize(),
                "inbound_command_depth": eb.inbound_command_queue.qsize(),
                "inbound_infra_depth": eb.inbound_infra_queue.qsize(),
                "outbound_mqtt_depth": eb.outbound_mqtt_queue.qsize(),
                "outbound_persistence_depth": eb.outbound_persistence_queue.qsize(),
                "outbound_terminal_depth": eb.outbound_terminal_queue.qsize(),
            },
        }
