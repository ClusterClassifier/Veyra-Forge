import { API_BASE_URL } from "@/app/config";
import { useUIStore } from "@/stores/uiStore";
import type {
  APIErrorResponse,
  AppliancePluginInfo,
  ArchiveMetadataResponse,
  CheckpointResponse,
  CommandExecutionResponse,
  CommandHistoryEntry,
  DiagnosticsOverviewResponse,
  FaultCatalogResponse,
  FullSystemStateResponse,
  HealthResponse,
  LogEntryResponse,
  RecentEventsResponse,
  TelemetryHistoryResponse,
} from "@/types";

export class ApiClientError extends Error {
  status: number;
  errorCategory: string;
  errorCode: string;
  requestId?: string | null;
  details: Record<string, unknown>;

  constructor(status: number, body: Partial<APIErrorResponse>, fallbackMsg: string) {
    super(body.message || fallbackMsg);
    this.name = "ApiClientError";
    this.status = status;
    this.errorCategory = body.error_category || "HTTP_ERROR";
    this.errorCode = body.error_code || `HTTP_${status}`;
    this.requestId = body.request_id;
    this.details = body.details || {};
  }
}

async function request<T>(path: string, init: RequestInit = {}, timeoutMs = 15000): Promise<T> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  const token = useUIStore.getState().lanToken;
  const reqId = crypto.randomUUID ? crypto.randomUUID() : String(Date.now());

  const headers = new Headers(init.headers || {});
  headers.set("X-Request-ID", reqId);
  if (token) headers.set("Authorization", `Bearer ${token}`);
  if (!(init.body instanceof FormData) && init.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  try {
    const res = await fetch(`${API_BASE_URL}${path}`, {
      ...init,
      headers,
      signal: controller.signal,
    });
    if (!res.ok) {
      let body: Partial<APIErrorResponse> = {};
      try {
        body = await res.json();
      } catch {
        // non-JSON error body
      }
      throw new ApiClientError(res.status, body, `Request failed with HTTP ${res.status}`);
    }
    return (await res.json()) as T;
  } finally {
    clearTimeout(timer);
  }
}

export const apiClient = {
  fetchHealth: () => request<HealthResponse>("/health"),
  fetchState: () => request<FullSystemStateResponse>("/state"),
  fetchPlugins: () => request<AppliancePluginInfo[]>("/appliances/plugins"),
  fetchFaultCatalog: () => request<FaultCatalogResponse>("/faults/catalog"),
  fetchDiagnostics: () => request<DiagnosticsOverviewResponse>("/diagnostics"),
  fetchLogs: (params?: { limit?: number; level?: string; component?: string }) => {
    const q = new URLSearchParams();
    if (params?.limit) q.set("limit", String(params.limit));
    if (params?.level) q.set("level", params.level);
    if (params?.component) q.set("component", params.component);
    return request<LogEntryResponse[]>(`/diagnostics/logs?${q.toString()}`);
  },
  fetchCommandHistory: (limit = 50) => request<CommandHistoryEntry[]>(`/commands/history?limit=${limit}`),
  fetchRecentEvents: (afterSequence?: number, limit = 200) => {
    const q = new URLSearchParams({ limit: String(limit) });
    if (afterSequence !== undefined) q.set("after_sequence", String(afterSequence));
    return request<RecentEventsResponse>(`/events/recent?${q.toString()}`);
  },
  fetchElectricalHistory: (targetId: string, metric: string, maxPoints = 500) =>
    request<TelemetryHistoryResponse>(
      `/electrical/history?target_id=${encodeURIComponent(targetId)}&metric=${encodeURIComponent(metric)}&max_points=${maxPoints}`
    ),
  fetchSensorHistory: (sensorId: string, maxPoints = 500) =>
    request<TelemetryHistoryResponse>(`/sensors/${encodeURIComponent(sensorId)}/history?max_points=${maxPoints}`),

  // Simulation controls
  startSim: () => request<CommandExecutionResponse>("/simulation/start", { method: "POST" }),
  pauseSim: () => request<CommandExecutionResponse>("/simulation/pause", { method: "POST" }),
  resumeSim: () => request<CommandExecutionResponse>("/simulation/resume", { method: "POST" }),
  stopSim: () => request<CommandExecutionResponse>("/simulation/stop", { method: "POST" }),
  stepSim: (count = 1) =>
    request<CommandExecutionResponse>("/simulation/step", { method: "POST", body: JSON.stringify({ count }) }),
  setSpeed: (speed_multiplier: number) =>
    request<CommandExecutionResponse>("/simulation/speed", {
      method: "POST",
      body: JSON.stringify({ speed_multiplier }),
    }),
  setTickDuration: (tick_duration_ms: number) =>
    request<CommandExecutionResponse>("/simulation/clock/tick-duration", {
      method: "POST",
      body: JSON.stringify({ tick_duration_ms }),
    }),

  // Generic command
  submitCommand: (command: string, args: Record<string, unknown> = {}) =>
    request<CommandExecutionResponse>("/commands", {
      method: "POST",
      body: JSON.stringify({ command, args }),
    }),
  submitRawCommand: (line: string) =>
    request<CommandExecutionResponse>("/commands/raw", {
      method: "POST",
      body: JSON.stringify({ line }),
    }),

  // Infrastructure & MCB
  validateInfrastructure: () => request<CommandExecutionResponse>("/infrastructure/validate", { method: "POST" }),
  addRoom: (body: { name: string; temperature_c: number; ambient_temperature_c: number }) =>
    request<CommandExecutionResponse>("/infrastructure/rooms", { method: "POST", body: JSON.stringify(body) }),
  addDb: (body: { name: string; phase: string; parent_board_id?: string }) =>
    request<CommandExecutionResponse>("/infrastructure/distribution-boards", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  addCircuit: (body: {
    room_id: string;
    distribution_board_id: string;
    phase: string;
    mcb_rating_a: number;
    curve_type: string;
  }) => request<CommandExecutionResponse>("/infrastructure/circuits", { method: "POST", body: JSON.stringify(body) }),
  interveneRoom: (roomId: string, param: string, value: unknown) =>
    request<CommandExecutionResponse>(`/infrastructure/rooms/${encodeURIComponent(roomId)}/intervene`, {
      method: "POST",
      body: JSON.stringify({ param, value }),
    }),
  mcbAction: (mcbId: string, action: "open" | "close" | "reset") =>
    request<CommandExecutionResponse>(`/infrastructure/mcbs/${encodeURIComponent(mcbId)}/${action}`, {
      method: "POST",
    }),

  // Appliances & Actuators
  createAppliance: (body: { appliance_type: string; circuit_id: string; params: Record<string, unknown> }) =>
    request<CommandExecutionResponse>("/appliances", { method: "POST", body: JSON.stringify(body) }),
  deleteAppliance: (id: string) =>
    request<CommandExecutionResponse>(`/appliances/${encodeURIComponent(id)}`, { method: "DELETE" }),
  moveAppliance: (id: string, target_circuit_id: string) =>
    request<CommandExecutionResponse>(`/appliances/${encodeURIComponent(id)}/move`, {
      method: "POST",
      body: JSON.stringify({ target_circuit_id }),
    }),
  setActuator: (id: string, requested_value: unknown, apply_at_tick?: number) =>
    request<CommandExecutionResponse>(`/actuators/${encodeURIComponent(id)}/set`, {
      method: "POST",
      body: JSON.stringify({ requested_value, apply_at_tick }),
    }),

  // Faults
  createFault: (body: {
    domain: string;
    fault_type: string;
    target_id: string;
    start_tick?: number;
    duration_ticks?: number;
    severity: number;
    parameters: Record<string, unknown>;
  }) => request<CommandExecutionResponse>("/faults", { method: "POST", body: JSON.stringify(body) }),
  removeFault: (faultId: string, reason?: string) =>
    request<CommandExecutionResponse>(`/faults/${encodeURIComponent(faultId)}/remove`, {
      method: "POST",
      body: JSON.stringify({ reason }),
    }),

  // Persistence
  listArchives: () => request<ArchiveMetadataResponse[]>("/persistence/archives"),
  listCheckpoints: () => request<CheckpointResponse[]>("/persistence/checkpoints"),
  saveArchive: (filename: string) =>
    request<CommandExecutionResponse>("/persistence/save", { method: "POST", body: JSON.stringify({ filename }) }),
  restoreArchive: (filename: string) =>
    request<CommandExecutionResponse>("/persistence/restore", { method: "POST", body: JSON.stringify({ filename }) }),
  checkpointNow: () => request<CommandExecutionResponse>("/persistence/checkpoints/now", { method: "POST" }),
  uploadArchive: (file: File) => {
    const fd = new FormData();
    fd.append("file", file);
    return request<ArchiveMetadataResponse>("/persistence/upload", { method: "POST", body: fd });
  },
  getDownloadArchiveUrl: (filename: string) => `${API_BASE_URL}/persistence/download/${encodeURIComponent(filename)}`,
};
