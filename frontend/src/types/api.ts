export interface APIVersionInfo {
  api_version: string;
  api_schema_version: string;
  backend_version: string;
  frontend_min_version: string;
}

export interface SnapshotMeta {
  schema_version: string;
  snapshot_tick: number;
  snapshot_sim_time_ms: number;
  server_wall_time_iso: string;
}

export interface CommandEnvelopeRequest {
  request_id?: string;
  command: string;
  args: Record<string, unknown>;
}

export interface CommandExecutionResponse {
  request_id: string;
  ok: boolean;
  status: string;
  command_key: string;
  message: string;
  tick?: number | null;
  sim_time_ms?: number | null;
  data: Record<string, unknown>;
  error_category?: string | null;
}

export interface APIErrorResponse {
  request_id?: string | null;
  error_category: string;
  error_code: string;
  message: string;
  details: Record<string, unknown>;
  tick?: number | null;
  sim_time_ms?: number | null;
}

export interface HealthResponse {
  status: "ONLINE" | "DEGRADED" | "ERROR" | string;
  simulation_state: string;
  tick: number;
  uptime_seconds: number;
  versions: APIVersionInfo;
}

export type ConnectionStatus =
  | "CONNECTED"
  | "CONNECTING"
  | "DISCONNECTED"
  | "RECONNECTING"
  | "BACKEND_UNAVAILABLE";
