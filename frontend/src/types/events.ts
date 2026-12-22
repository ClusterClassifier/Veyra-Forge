export interface PublicSimulationEvent {
  type: "simulation_event";
  event_id: string;
  sequence_number: number;
  category: string;
  event_type: string;
  tick: number;
  sim_time_ms: number;
  timestamp: string;
  target_id?: string | null;
  target_uuid?: string | null;
  payload: Record<string, unknown>;
  schema_version: string;
}

export interface RecentEventsResponse {
  events: PublicSimulationEvent[];
  latest_sequence: number;
  truncated: boolean;
}
