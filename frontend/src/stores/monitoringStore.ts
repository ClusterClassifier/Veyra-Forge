import { create } from "zustand";
import { MAX_TELEMETRY_POINTS } from "@/app/config";

export interface TelemetryPoint {
  tick: number;
  simTimeMs: number;
  value: number;
}

interface MonitoringState {
  runId: string | null;
  series: Record<string, TelemetryPoint[]>;
  selectedScope: "simulation" | "supply" | "room" | "circuit" | "appliance";
  selectedTargetId: string;
  pausedScroll: boolean;
  recordPoints: (runId: string, entries: Array<{ key: string; point: TelemetryPoint }>, maxPoints?: number) => void;
  setScope: (scope: MonitoringState["selectedScope"], targetId: string) => void;
  setPausedScroll: (paused: boolean) => void;
  reset: () => void;
}

export const useMonitoringStore = create<MonitoringState>((set) => ({
  runId: null,
  series: {},
  selectedScope: "supply",
  selectedTargetId: "SUP-01",
  pausedScroll: false,
  recordPoints: (runId, entries, maxPoints = MAX_TELEMETRY_POINTS) =>
    set((s) => {
      const baseSeries = s.runId && s.runId !== runId ? {} : { ...s.series };
      for (const { key, point } of entries) {
        const existing = baseSeries[key] ?? [];
        if (existing.length && existing[existing.length - 1].tick === point.tick) continue;
        baseSeries[key] = [...existing, point].slice(-maxPoints);
      }
      return { runId, series: baseSeries };
    }),
  setScope: (selectedScope, selectedTargetId) => set({ selectedScope, selectedTargetId }),
  setPausedScroll: (pausedScroll) => set({ pausedScroll }),
  reset: () => set({ series: {}, runId: null }),
}));
