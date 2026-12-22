import React from "react";
import { useConnectionStatus } from "@/hooks/useConnectionStatus";
import { useEvents } from "@/hooks/useEvents";
import { useSimulationState } from "@/hooks/useSimulationState";
import { fmtTick } from "@/utils/formatters";
import { formatSimDuration } from "@/utils/units";

export function StatusBar() {
  const { data: state } = useSimulationState();
  const { status } = useConnectionStatus();
  const { events } = useEvents();
  const latest = events[events.length - 1];

  return (
    <footer className="flex h-7 shrink-0 items-center justify-between border-t border-slate-800 bg-slate-950 px-4 font-mono text-[11px] text-slate-400">
      <div className="flex items-center gap-4 tabular-nums">
        <span>SIM: {state?.simulation.simulation_id ?? "—"}</span>
        <span>TICK: {fmtTick(state?.clock.tick)}</span>
        <span>TIME: {state ? formatSimDuration(state.clock.sim_time_ms) : "00:00:00.000"}</span>
        <span>SPEED: {state ? `${state.clock.speed_multiplier.toFixed(2)}x` : "—"}</span>
      </div>
      <div className="flex items-center gap-4 truncate">
        {latest && (
          <span className="hidden truncate text-slate-500 lg:inline">
            Last event: [{latest.category}] {latest.event_type} (t={latest.tick})
          </span>
        )}
        <span className={status === "CONNECTED" ? "text-emerald-400" : "text-amber-400"}>{status}</span>
      </div>
    </footer>
  );
}
