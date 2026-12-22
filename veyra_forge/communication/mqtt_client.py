"""MQTT I/O Thread client adapter with reconnection backoff, bounded queues, and offline fallback."""

from __future__ import annotations

import logging
import os
import queue
import threading
import time
from typing import Any, Callable, Optional

from veyra_forge.communication.messages import OutboundMQTTMessage
from veyra_forge.communication.topics import get_subscription_topics
from veyra_forge.configuration.schemas import MQTTConfig
from veyra_forge.core.interfaces import (
    ComponentHealth,
    ErrorCategory,
    HealthStatus,
    utc_now_iso,
)
from veyra_forge.logs.logging_setup import log_event

try:
    import paho.mqtt.client as paho_mqtt  # type: ignore
except ImportError:
    paho_mqtt = None

_logger = logging.getLogger("veyra_forge.mqtt")


class MQTTClientAdapter:
    """Manages shared MQTT broker connectivity on a dedicated I/O thread."""

    def __init__(
        self,
        *,
        config: MQTTConfig,
        simulation_id: str,
        outbound_queue: "queue.Queue[OutboundMQTTMessage]",
        on_message_callback: Optional[Callable[[str, bytes, int, bool], None]] = None,
    ) -> None:
        self.config = config
        self.simulation_id = simulation_id
        self._outbound_queue = outbound_queue
        self._on_message_callback = on_message_callback

        self._stop_event = threading.Event()
        self._reconnect_event = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._client: Any = None

        self._connected: bool = False
        self._reconnect_count: int = 0
        self._inbound_count: int = 0
        self._outbound_count: int = 0
        self._dropped_count: int = 0
        self._error_count: int = 0
        self._last_heartbeat: str = utc_now_iso()
        self._offline_published: list[OutboundMQTTMessage] = []  # For offline/mock inspection

    @property
    def connected(self) -> bool:
        return self._connected

    def start(self) -> None:
        if not self.config.enabled:
            log_event(
                _logger,
                logging.INFO,
                "MQTT disabled in configuration; running in offline mode",
                component_id="mqtt_client",
            )
            return
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._run_loop, name="MQTTThread", daemon=True
        )
        self._thread.start()

    def stop(self, timeout_s: float = 3.0) -> None:
        self._stop_event.set()
        if self._client is not None:
            try:
                self._client.disconnect()
                self._client.loop_stop()
            except Exception:
                pass
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=timeout_s)
        self._connected = False

    def request_reconnect(self) -> None:
        self._reconnect_event.set()

    def simulate_inbound_message(
        self, topic: str, payload: bytes | str, qos: int = 1, retain: bool = False
    ) -> None:
        """Direct injection hook for local/mock testing without a live broker."""
        raw = payload.encode("utf-8") if isinstance(payload, str) else payload
        self._inbound_count += 1
        if self._on_message_callback is not None:
            self._on_message_callback(topic, raw, qos, retain)

    def _init_paho_client(self) -> Any:
        if paho_mqtt is None:
            return None
        client = paho_mqtt.Client(client_id=self.config.client_id, clean_session=False)
        if self.config.username_env:
            user = os.environ.get(self.config.username_env)
            pwd = (
                os.environ.get(self.config.password_env)
                if self.config.password_env
                else None
            )
            if user:
                client.username_pw_set(user, pwd)

        def _on_connect(_client: Any, _userdata: Any, _flags: Any, rc: int) -> None:
            if rc == 0:
                self._connected = True
                topics = get_subscription_topics(
                    self.simulation_id, self.config.qos_control
                )
                for topic, qos in topics:
                    _client.subscribe(topic, qos=qos)
                log_event(
                    _logger,
                    logging.INFO,
                    f"Connected to MQTT broker {self.config.broker_host}:{self.config.broker_port}",
                    component_id="mqtt_client",
                )
            else:
                self._connected = False
                self._error_count += 1

        def _on_disconnect(_client: Any, _userdata: Any, _rc: int) -> None:
            self._connected = False
            self._reconnect_count += 1

        def _on_message(_client: Any, _userdata: Any, msg: Any) -> None:
            self._inbound_count += 1
            if self._on_message_callback is not None:
                self._on_message_callback(
                    msg.topic, bytes(msg.payload), int(msg.qos), bool(msg.retain)
                )

        client.on_connect = _on_connect
        client.on_disconnect = _on_disconnect
        client.on_message = _on_message
        return client

    def _run_loop(self) -> None:
        backoff = self.config.reconnect_backoff_s
        while not self._stop_event.is_set():
            self._last_heartbeat = utc_now_iso()
            if paho_mqtt is not None:
                if self._client is None or self._reconnect_event.is_set():
                    self._reconnect_event.clear()
                    if self._client is not None:
                        try:
                            self._client.disconnect()
                            self._client.loop_stop()
                        except Exception:
                            pass
                    self._client = self._init_paho_client()
                    try:
                        self._client.connect(
                            self.config.broker_host, self.config.broker_port, keepalive=60
                        )
                        self._client.loop_start()
                        backoff = self.config.reconnect_backoff_s
                    except Exception as exc:
                        self._connected = False
                        self._error_count += 1
                        log_event(
                            _logger,
                            logging.WARNING,
                            f"MQTT broker connect failed (retrying in {backoff:.1f}s): {exc}",
                            component_id="mqtt_client",
                            error_category=ErrorCategory.MQTT_COMMUNICATION.value,
                        )
                        self._stop_event.wait(timeout=backoff)
                        backoff = min(30.0, backoff * 2.0)
                        continue

            self.drain_outbound_once(timeout_s=0.1)

    def drain_outbound_once(self, timeout_s: float = 0.05) -> int:
        sent = 0
        try:
            msg = self._outbound_queue.get(timeout=timeout_s)
        except queue.Empty:
            return 0
        if self._connected and self._client is not None:
            try:
                self._client.publish(
                    msg.topic,
                    payload=msg.payload_json,
                    qos=msg.qos,
                    retain=msg.retain,
                )
                self._outbound_count += 1
                sent += 1
            except Exception:
                self._error_count += 1
                self._dropped_count += 1
        else:
            # Offline/unconnected: record up to 200 recent messages for local diagnostics
            self._offline_published.append(msg)
            if len(self._offline_published) > 200:
                self._offline_published.pop(0)
            self._dropped_count += 1
        return sent

    def get_health(self) -> ComponentHealth:
        status = (
            HealthStatus.HEALTHY
            if (not self.config.enabled or self._connected)
            else HealthStatus.DEGRADED
        )
        return ComponentHealth(
            component_name="mqtt_client",
            status=status,
            last_heartbeat_wall_time=self._last_heartbeat,
            queue_depth=self._outbound_queue.qsize(),
            error_count=self._error_count,
            details={
                "enabled": self.config.enabled,
                "paho_installed": paho_mqtt is not None,
                "connected": self._connected,
                "broker": f"{self.config.broker_host}:{self.config.broker_port}",
                "client_id": self.config.client_id,
                "reconnect_count": self._reconnect_count,
                "inbound_count": self._inbound_count,
                "outbound_count": self._outbound_count,
                "dropped_count": self._dropped_count,
                "subscriptions": [
                    t for t, _ in get_subscription_topics(self.simulation_id, self.config.qos_control)
                ],
            },
        )
