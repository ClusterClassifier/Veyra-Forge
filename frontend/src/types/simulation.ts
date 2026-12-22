import type { ActuatorResponse } from "./actuator";
import type { SnapshotMeta } from "./api";
import type { ApplianceResponse } from "./appliance";
import type { ElectricalOverviewResponse, SolverDiagnosticsResponse } from "./electrical";
import type { FaultResponse } from "./fault";
import type { InfrastructureSummaryResponse } from "./infrastructure";
import type { SensorResponse } from "./sensor";

export interface SimulationIdentity {
  simulation_id: string;
  run_id: string;
  state: string;
  master_seed?: number | null;
}

export interface ClockStateResponse {
  state: string;
  tick: number;
  sim_time_ms: number;
  tick_duration_ms: number;
  speed_multiplier: number;
  min_speed: number;
  max_speed: number;
  missed_deadlines_count: number;
  last_tick_duration_real_ms: number;
  wall_time_iso: string;
}

export interface WorkerStatusResponse {
  name: string;
  alive: boolean;
  status: string;
  last_heartbeat_iso?: string | null;
  error_count: number;
  details: Record<string, unknown>;
}

export interface MQTTDiagnosticsResponse {
  enabled: boolean;
  connected: boolean;
  broker_host: string;
  broker_port: number;
  reconnect_count: number;
  outbound_queue_depth: number;
  dropped_telemetry_count: number;
  subscribed_topics: string[];
}

export interface QueueMetricsResponse {
  inbound_control_depth: number;
  inbound_command_depth: number;
  inbound_infra_depth: number;
  outbound_mqtt_depth: number;
  outbound_persistence_depth: number;
  outbound_terminal_depth: number;
  ws_client_count: number;
}

export interface CommandHistoryEntry {
  request_id: string;
  command_key: string;
  status: string;
  ok: boolean;
  tick?: number | null;
  issued_wall_time_iso: string;
  message: string;
  error_category?: string | null;
}

export interface LogEntryResponse {
  timestamp: string;
  level: string;
  component: string;
  message: string;
  tick?: number | null;
  raw: Record<string, unknown>;
}

export interface DiagnosticsOverviewResponse {
  workers: WorkerStatusResponse[];
  mqtt: MQTTDiagnosticsResponse;
  queues: QueueMetricsResponse;
  solver: SolverDiagnosticsResponse;
  last_error?: Record<string, unknown> | null;
  command_history: CommandHistoryEntry[];
  recent_logs: LogEntryResponse[];
}

export interface ArchiveMetadataResponse {
  filename: string;
  size_bytes: number;
  created_wall_time_iso: string;
  archive_format_version: string;
  simulation_id: string;
  run_id: string;
  committed_tick: number;
  sim_time_ms: number;
  master_seed?: number | null;
  required_plugins: Record<string, string>;
  checksum_valid: boolean;
  validation_errors: string[];
}

export interface CheckpointResponse {
  filename: string;
  size_bytes: number;
  created_wall_time_iso: string;
  tick: number;
  reason: string;
}

export interface FullSystemStateResponse {
  meta: SnapshotMeta;
  simulation: SimulationIdentity;
  clock: ClockStateResponse;
  infrastructure: InfrastructureSummaryResponse;
  appliances: ApplianceResponse[];
  sensors: SensorResponse[];
  actuators: ActuatorResponse[];
  faults: FaultResponse[];
  electrical: ElectricalOverviewResponse;
  diagnostics: DiagnosticsOverviewResponse;
}
