export interface RoomResponse {
  id: string;
  uuid: string;
  name: string;
  temperature_c: number;
  humidity_pct?: number | null;
  ambient_temperature_c: number;
  door_open: boolean;
  occupancy_heat_gain_w: number;
  last_net_thermal_power_w: number;
  circuit_ids: string[];
}

export interface DistributionBoardResponse {
  id: string;
  uuid: string;
  name: string;
  parent_board_id?: string | null;
  phase_config: string;
  circuit_ids: string[];
  sub_board_ids: string[];
  phase_currents_a: Record<string, number>;
  total_power_w: number;
}

export interface MCBResponse {
  id: string;
  uuid: string;
  circuit_id?: string | null;
  state: "CLOSED" | "TRIPPED" | "MANUALLY_OPEN" | "READY_FOR_RESET" | string;
  rated_current_a: number;
  poles: number;
  curve_type: string;
  thermal_load_fraction: number;
  last_trip_reason?: string | null;
  last_trip_tick?: number | null;
  trip_count: number;
  can_reset: boolean;
}

export interface CircuitResponse {
  id: string;
  uuid: string;
  room_id?: string | null;
  distribution_board_id?: string | null;
  mcb_id?: string | null;
  phase_config: string;
  appliance_ids: string[];
  current_a: Record<string, number>;
  active_power_w: number;
  is_energized: boolean;
}

export interface GraphNodeResponse {
  id: string;
  uuid: string;
  node_type: string;
  phase_config: string;
  is_energized: boolean;
  voltages_v: Record<string, number>;
  label: string;
}

export interface GraphEdgeResponse {
  id: string;
  uuid: string;
  source: string;
  target: string;
  connection_type: string;
  resistance_ohm: number;
  reactance_ohm: number;
  phase_mapping: Record<string, string>;
  is_closed: boolean;
  current_a: Record<string, number>;
  voltage_drop_v: Record<string, number>;
}

export interface InfrastructureSummaryResponse {
  rooms: RoomResponse[];
  distribution_boards: DistributionBoardResponse[];
  circuits: CircuitResponse[];
  mcbs: MCBResponse[];
  nodes: GraphNodeResponse[];
  edges: GraphEdgeResponse[];
  hierarchy: Record<string, unknown>;
}
