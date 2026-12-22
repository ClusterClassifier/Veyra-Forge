import { z } from "zod";

export const speedSchema = z.object({
  speed_multiplier: z.number().gt(0, "Speed must be > 0").lte(100, "Max speed is 100x"),
});

export const stepSchema = z.object({
  count: z.number().int().min(1).max(1000),
});

export const archiveFilenameSchema = z
  .string()
  .min(1, "Filename required")
  .max(200)
  .refine((v) => !v.includes("..") && !v.includes("/") && !v.includes("\\"), "Invalid filename characters");

export const faultCreateSchema = z.object({
  domain: z.enum(["supply", "circuit", "appliance", "sensor"]),
  fault_type: z.string().min(1),
  target_id: z.string().min(1),
  start_tick: z.number().int().min(0).optional(),
  duration_ticks: z.number().int().min(1).optional(),
  severity: z.number().min(0).max(1).default(1),
  parameters: z.record(z.unknown()).default({}),
});

export function safeParseJson(raw: string): { ok: true; value: Record<string, unknown> } | { ok: false; error: string } {
  if (!raw.trim()) return { ok: true, value: {} };
  try {
    const parsed = JSON.parse(raw);
    if (typeof parsed !== "object" || parsed === null || Array.isArray(parsed)) {
      return { ok: false, error: "Must be a JSON object" };
    }
    return { ok: true, value: parsed as Record<string, unknown> };
  } catch (err) {
    return { ok: false, error: err instanceof Error ? err.message : "Invalid JSON" };
  }
}
