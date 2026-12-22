import { create } from "zustand";
import { DEFAULT_POLL_INTERVAL_MS, LAN_AUTH_TOKEN_STORAGE_KEY, MAX_TELEMETRY_POINTS } from "@/app/config";

interface UIState {
  sidebarCollapsed: boolean;
  pollIntervalMs: number;
  maxTelemetryPoints: number;
  lanToken: string;
  compactTables: boolean;
  toggleSidebar: () => void;
  setPollIntervalMs: (ms: number) => void;
  setMaxTelemetryPoints: (n: number) => void;
  setLanToken: (token: string) => void;
  setCompactTables: (compact: boolean) => void;
}

const initialToken =
  typeof window !== "undefined" ? window.localStorage.getItem(LAN_AUTH_TOKEN_STORAGE_KEY) || "" : "";

export const useUIStore = create<UIState>((set) => ({
  sidebarCollapsed: false,
  pollIntervalMs: DEFAULT_POLL_INTERVAL_MS,
  maxTelemetryPoints: MAX_TELEMETRY_POINTS,
  lanToken: initialToken,
  compactTables: false,
  toggleSidebar: () => set((s) => ({ sidebarCollapsed: !s.sidebarCollapsed })),
  setPollIntervalMs: (ms) => set({ pollIntervalMs: Math.max(250, Math.min(5000, ms)) }),
  setMaxTelemetryPoints: (n) => set({ maxTelemetryPoints: Math.max(100, Math.min(3600, n)) }),
  setLanToken: (token) => {
    if (typeof window !== "undefined") {
      if (token) window.localStorage.setItem(LAN_AUTH_TOKEN_STORAGE_KEY, token);
      else window.localStorage.removeItem(LAN_AUTH_TOKEN_STORAGE_KEY);
    }
    set({ lanToken: token });
  },
  setCompactTables: (compactTables) => set({ compactTables }),
}));
