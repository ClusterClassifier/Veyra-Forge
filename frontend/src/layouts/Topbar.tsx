import React from "react";
import { Link, useLocation } from "react-router-dom";
import { Bell, Pause, Play, Settings, StepForward } from "lucide-react";
import { NAV_ITEMS } from "@/app/constants";
import { ConnectionBadge, SimulationStateBadge } from "@/components/status/StatusBadges";
import { Button } from "@/components/ui/primitives";
import { useConnectionStatus } from "@/hooks/useConnectionStatus";
import { useEvents } from "@/hooks/useEvents";
import { useSimulationControls } from "@/hooks/useSimulation";
import { useSimulationState } from "@/hooks/useSimulationState";

export function Topbar() {
  const loc = useLocation();
  const nav = NAV_ITEMS.find((n) => (n.path === "/" ? loc.pathname === "/" : loc.pathname.startsWith(n.path)));
  const { data: state } = useSimulationState();
  const { status } = useConnectionStatus();
  const { unreadAlerts, clearUnreadAlerts } = useEvents();
  const controls = useSimulationControls();

  const simState = state?.simulation.state || "STOPPED";
  const isRunning = simState === "RUNNING";
  const isPaused = simState === "PAUSED";

  return (
    <header className="flex h-12 shrink-0 items-center justify-between border-b border-slate-800 bg-slate-950/90 px-4">
      <div className="flex items-center gap-3">
        <h1 className="text-sm font-semibold text-slate-100">{nav?.label || "Veyra Forge"}</h1>
        <SimulationStateBadge state={simState} />
        {state && (
          <span className="hidden font-mono text-xs text-slate-500 md:inline">
            {state.simulation.simulation_id} / {state.simulation.run_id}
          </span>
        )}
      </div>

      <div className="flex items-center gap-2">
        {isRunning ? (
          <Button size="sm" onClick={() => controls.pause.mutate()} disabled={controls.pause.isPending}>
            <Pause className="h-3.5 w-3.5" /> Pause
          </Button>
        ) : (
          <Button
            size="sm"
            variant="primary"
            onClick={() => (isPaused ? controls.resume.mutate() : controls.start.mutate())}
            disabled={controls.start.isPending || controls.resume.isPending}
          >
            <Play className="h-3.5 w-3.5" /> {isPaused ? "Resume" : "Start"}
          </Button>
        )}
        <Button size="sm" onClick={() => controls.step.mutate(1)} disabled={!isPaused || controls.step.isPending}>
          <StepForward className="h-3.5 w-3.5" /> Step
        </Button>

        <ConnectionBadge status={status} />

        <Link
          to="/events"
          onClick={clearUnreadAlerts}
          className="relative rounded p-1.5 text-slate-400 hover:bg-slate-800 hover:text-slate-100"
          title="Events"
        >
          <Bell className="h-4 w-4" />
          {unreadAlerts > 0 && (
            <span className="absolute -right-0.5 -top-0.5 rounded-full bg-rose-500 px-1 font-mono text-[9px] text-white">
              {unreadAlerts}
            </span>
          )}
        </Link>

        <Link to="/settings" className="rounded p-1.5 text-slate-400 hover:bg-slate-800 hover:text-slate-100" title="Settings">
          <Settings className="h-4 w-4" />
        </Link>
      </div>
    </header>
  );
}
