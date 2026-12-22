export interface ActuatorResponse {
  id: string;
  uuid: string;
  appliance_id: string;
  role_name: string;
  actuator_type: string;
  unit: string;
  target_value: unknown;
  current_value: unknown;
  min_value?: number | null;
  max_value?: number | null;
  allowed_states?: unknown[] | null;
  max_ramp_rate_per_sec?: number | null;
  actuation_delay_ticks: number;
  is_stuck: boolean;
  last_command_id?: string | null;
  last_updated_tick: number;
}
