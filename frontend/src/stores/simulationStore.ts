import { create } from "zustand";
import type { ConnectionStatus } from "@/types";

export interface ToastNotice {
  id: string;
  tone: "info" | "success" | "warning" | "error";
  title: string;
  message: string;
}

export interface PendingCommandTracker {
  requestId: string;
  commandKey: string;
  status: "PENDING" | "APPLIED" | "SCHEDULED" | "REJECTED" | "ERROR";
  message?: string;
}

interface SimulationClientState {
  connectionStatus: ConnectionStatus;
  lastAppliedTick: number | null;
  lastRunId: string | null;
  pendingCommands: Record<string, PendingCommandTracker>;
  toasts: ToastNotice[];
  setConnectionStatus: (status: ConnectionStatus) => void;
  shouldApplySnapshot: (tick: number, runId: string) => boolean;
  markSnapshotApplied: (tick: number, runId: string) => void;
  trackCommand: (cmd: PendingCommandTracker) => void;
  pushToast: (toast: Omit<ToastNotice, "id">) => void;
  dismissToast: (id: string) => void;
}

export const useSimulationStore = create<SimulationClientState>((set, get) => ({
  connectionStatus: "CONNECTING",
  lastAppliedTick: null,
  lastRunId: null,
  pendingCommands: {},
  toasts: [],
  setConnectionStatus: (connectionStatus) => set({ connectionStatus }),
  shouldApplySnapshot: (tick, runId) => {
    const { lastAppliedTick, lastRunId } = get();
    if (lastRunId !== null && runId !== lastRunId) return true;
    if (lastAppliedTick === null) return true;
    return tick >= lastAppliedTick;
  },
  markSnapshotApplied: (tick, runId) => set({ lastAppliedTick: tick, lastRunId: runId }),
  trackCommand: (cmd) =>
    set((s) => ({
      pendingCommands: { ...s.pendingCommands, [cmd.requestId]: cmd },
    })),
  pushToast: (toast) => {
    const id = crypto.randomUUID ? crypto.randomUUID() : String(Date.now() + Math.random());
    set((s) => ({ toasts: [...s.toasts.slice(-4), { ...toast, id }] }));
    setTimeout(() => {
      set((s) => ({ toasts: s.toasts.filter((t) => t.id !== id) }));
    }, 5000);
  },
  dismissToast: (id) => set((s) => ({ toasts: s.toasts.filter((t) => t.id !== id) })),
}));
