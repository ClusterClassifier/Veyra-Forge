export type FaultDomain = "supply" | "circuit" | "appliance" | "sensor";

export interface FaultResponse {
  fault_id: string;
  uuid: string;
  domain: FaultDomain | string;
  fault_type: string;
  scope: string;
  target_id: string;
  target_uuid?: string | null;
  status: "SCHEDULED" | "ACTIVE" | "EXPIRED" | "CANCELLED" | string;
  start_tick: number;
  end_tick?: number | null;
  severity: number;
  parameters: Record<string, unknown>;
  rng_stream_key?: string | null;
  creation_event_id?: string | null;
  activation_event_id?: string | null;
}

export interface FaultTypeDescriptor {
  fault_type: string;
  description: string;
  parameters: Record<string, { type?: string; default?: unknown; min?: number; max?: number }>;
}

export interface FaultCatalogResponse {
  domains: Record<FaultDomain, FaultTypeDescriptor[]>;
}
