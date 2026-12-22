import React from "react";
import { NavLink } from "react-router-dom";
import {
  Activity,
  AlertTriangle,
  Archive,
  Cpu,
  LayoutDashboard,
  Network,
  ScrollText,
  Settings,
  Stethoscope,
  Zap,
  Terminal,
} from "lucide-react";
import { NAV_ITEMS } from "@/app/constants";
import { useConnectionStatus } from "@/hooks/useConnectionStatus";
import { useSimulationState } from "@/hooks/useSimulationState";
import { cn } from "@/utils/cn";

const ICON_MAP: Record<string, React.ComponentType<{ className?: string }>> = {
  LayoutDashboard,
  Network,
  Cpu,
  Activity,
  AlertTriangle,
  Zap,
  ScrollText,
  Archive,
  Stethoscope,
  Terminal,
  Settings,
};

export function Sidebar() {
  const { status } = useConnectionStatus();
  const { data: state } = useSimulationState();
  const activeFaults = state?.faults.filter((f) => f.status === "ACTIVE").length ?? 0;
  const trippedMcbs = state?.infrastructure.mcbs.filter((m) => m.state === "TRIPPED").length ?? 0;

  return (
    <aside className="flex w-56 shrink-0 flex-col border-r border-slate-800 bg-slate-950">
      <div className="flex items-center gap-2.5 border-b border-slate-800 px-4 py-3.5">
        <div className="flex h-7 w-7 items-center justify-center rounded bg-cyan-500/20 font-mono text-sm font-bold text-cyan-400">
          VF
        </div>
        <div>
          <div className="text-xs font-bold tracking-widest text-slate-100">VEYRA FORGE</div>
          <div className="flex items-center gap-1.5 text-[11px] text-slate-400">
            <span
              className={cn(
                "h-2 w-2 rounded-full",
                status === "CONNECTED" ? "bg-emerald-400" : status === "BACKEND_UNAVAILABLE" ? "bg-rose-500" : "bg-amber-400"
              )}
            />
            <span>{state?.simulation.simulation_id || "SIM"}</span>
          </div>
        </div>
      </div>

      <nav className="flex-1 space-y-1 overflow-y-auto p-2">
        {NAV_ITEMS.map((item) => {
          const Icon = ICON_MAP[item.icon] || LayoutDashboard;
          const badge =
            item.path === "/faults" && activeFaults > 0
              ? activeFaults
              : item.path === "/infrastructure" && trippedMcbs > 0
                ? trippedMcbs
                : null;
          return (
            <NavLink
              key={item.path}
              to={item.path}
              end={item.path === "/"}
              className={({ isActive }) =>
                cn(
                  "flex items-center justify-between rounded-md px-3 py-2 text-xs font-medium transition",
                  isActive
                    ? "bg-cyan-500/15 text-cyan-300 border border-cyan-500/30"
                    : "text-slate-400 hover:bg-slate-900 hover:text-slate-100 border border-transparent"
                )
              }
            >
              <span className="flex items-center gap-2.5">
                <Icon className="h-4 w-4" />
                {item.label}
              </span>
              {badge !== null && (
                <span className="rounded-full bg-rose-500/20 px-1.5 py-0.5 font-mono text-[10px] text-rose-300">
                  {badge}
                </span>
              )}
            </NavLink>
          );
        })}
      </nav>
    </aside>
  );
}
