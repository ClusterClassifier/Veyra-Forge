export interface AppliancePluginInfo {
  plugin_type: string;
  model_version: string;
  config_schema: Record<string, { type?: string; default?: unknown; min?: number; max?: number }>;
  default_actuators: string[];
  default_sensors: string[];
}

export interface ApplianceResponse {
  id: string;
  uuid: string;
  appliance_type: string;
  model_version: string;
  room_id?: string | null;
  circuit_id?: string | null;
  phase_config: string;
  is_energized: boolean;
  terminal_voltage_v: Record<string, number>;
  current_a: Record<string, number>;
  active_power_w: number;
  power_factor?: number | null;
  internal_state: Record<string, unknown>;
  operating_params: Record<string, unknown>;
  sensor_ids: string[];
  actuator_ids: string[];
  active_fault_ids: string[];
}
