import type { SnapshotMeta } from "./api";
import type { CircuitResponse, DistributionBoardResponse } from "./infrastructure";

export interface SupplyStatusResponse {
  id: string;
  phase_system: string;
  nominal_voltage_v: number;
  nominal_frequency_hz: number;
  frequency_hz: number;
  phase_voltages_v: Record<string, number>;
  phase_currents_a: Record<string, number>;
  phase_energized: Record<string, boolean>;
  total_active_power_w: number;
  total_reactive_power_var: number;
  total_apparent_power_va: number;
  power_factor?: number | null;
  active_supply_fault_ids: string[];
}

export interface EdgeVoltageDrop {
  edge_id: string;
  source: string;
  target: string;
  resistance_ohm: number;
  current_a: Record<string, number>;
  voltage_drop_v: Record<string, number>;
}

export interface SolverDiagnosticsResponse {
  converged: boolean;
  iterations_used: number;
  recalculations_used: number;
  max_residual_v: number;
  last_solve_duration_ms: number;
  last_error?: string | null;
}

export interface ElectricalOverviewResponse {
  meta: SnapshotMeta;
  supply: SupplyStatusResponse;
  distribution_boards: DistributionBoardResponse[];
  circuits: CircuitResponse[];
  voltage_drops: EdgeVoltageDrop[];
  solver: SolverDiagnosticsResponse;
}
