export interface SensorProfileResponse {
  min_range?: number | null;
  max_range?: number | null;
  resolution?: number | null;
  accuracy_error_pct: number;
  static_bias: number;
  drift_rate_per_hour: number;
  noise_std_dev: number;
  accumulated_drift: number;
}

export interface SensorMeasurementResponse {
  sensor_id: string;
  object_id: string;
  measurement_type: string;
  value?: number | null;
  unit: string;
  tick?: number | null;
  sim_time_ms?: number | null;
  quality: string;
  wall_time_iso?: string | null;
}

export interface SensorResponse {
  id: string;
  uuid: string;
  parent_id: string;
  measurement_type: string;
  unit: string;
  sampling_interval_ticks: number;
  enabled: boolean;
  profile: SensorProfileResponse;
  latest_measurement?: SensorMeasurementResponse | null;
  active_fault_ids: string[];
}

export interface TelemetryHistoryResponse {
  target_id: string;
  metric: string;
  unit: string;
  ticks: number[];
  sim_times_ms: number[];
  values: number[];
  quality: string[];
}
