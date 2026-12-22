"""Health, worker diagnostics, MQTT, queues, command history, and log schemas."""

from __future__ import annotations

from typing import Any, Optional
from pydantic import BaseModel, Field

from api.schemas.common import APIVersionInfo
from api.schemas.electrical import SolverDiagnosticsResponse


class HealthResponse(BaseModel):
    status: str = "ONLINE"
    simulation_state: str
    tick: int
    uptime_seconds: float
    versions: APIVersionInfo = Field(default_factory=APIVersionInfo)


class WorkerStatusResponse(BaseModel):
    name: str
    alive: bool
    status: str
    last_heartbeat_iso: Optional[str] = None
    error_count: int = 0
    details: dict[str, Any] = Field(default_factory=dict)


class MQTTDiagnosticsResponse(BaseModel):
    enabled: bool = False
    connected: bool = False
    broker_host: str = "localhost"
    broker_port: int = 1883
    reconnect_count: int = 0
    outbound_queue_depth: int = 0
    dropped_telemetry_count: int = 0
    subscribed_topics: list[str] = Field(default_factory=list)


class QueueMetricsResponse(BaseModel):
    inbound_control_depth: int = 0
    inbound_command_depth: int = 0
    inbound_infra_depth: int = 0
    outbound_mqtt_depth: int = 0
    outbound_persistence_depth: int = 0
    outbound_terminal_depth: int = 0
    ws_client_count: int = 0


class CommandHistoryEntry(BaseModel):
    request_id: str
    command_key: str
    status: str
    ok: bool
    tick: Optional[int] = None
    issued_wall_time_iso: str
    message: str
    error_category: Optional[str] = None


class LogEntryResponse(BaseModel):
    timestamp: str = ""
    level: str = "INFO"
    component: str = ""
    message: str = ""
    tick: Optional[int] = None
    raw: dict[str, Any] = Field(default_factory=dict)


class DiagnosticsOverviewResponse(BaseModel):
    workers: list[WorkerStatusResponse] = Field(default_factory=list)
    mqtt: MQTTDiagnosticsResponse = Field(default_factory=MQTTDiagnosticsResponse)
    queues: QueueMetricsResponse = Field(default_factory=QueueMetricsResponse)
    solver: SolverDiagnosticsResponse = Field(default_factory=SolverDiagnosticsResponse)
    last_error: Optional[dict[str, Any]] = None
    command_history: list[CommandHistoryEntry] = Field(default_factory=list)
    recent_logs: list[LogEntryResponse] = Field(default_factory=list)
