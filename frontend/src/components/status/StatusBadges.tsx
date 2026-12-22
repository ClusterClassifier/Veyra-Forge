import React from "react";
import { Badge, Card, CardContent } from "@/components/ui/primitives";
import type { ConnectionStatus } from "@/types";

export function ConnectionBadge({ status }: { status: ConnectionStatus }) {
  const map: Record<ConnectionStatus, { tone: "emerald" | "amber" | "rose" | "neutral"; label: string }> = {
    CONNECTED: { tone: "emerald", label: "CONNECTED" },
    CONNECTING: { tone: "amber", label: "CONNECTING" },
    RECONNECTING: { tone: "amber", label: "RECONNECTING" },
    DISCONNECTED: { tone: "neutral", label: "DISCONNECTED" },
    BACKEND_UNAVAILABLE: { tone: "rose", label: "BACKEND UNAVAILABLE" },
  };
  const cfg = map[status] || map.DISCONNECTED;
  return <Badge tone={cfg.tone}>{cfg.label}</Badge>;
}

export function SimulationStateBadge({ state }: { state?: string }) {
  const s = (state || "UNKNOWN").toUpperCase();
  const tone =
    s === "RUNNING"
      ? "emerald"
      : s === "PAUSED" || s === "STEPPING" || s === "RESTARTING"
        ? "amber"
        : s === "ERROR"
          ? "rose"
          : "neutral";
  return <Badge tone={tone}>{s}</Badge>;
}

export function MCBStateBadge({ state }: { state: string }) {
  const s = state.toUpperCase();
  const tone = s === "CLOSED" ? "emerald" : s === "TRIPPED" ? "rose" : "amber";
  return <Badge tone={tone}>{s}</Badge>;
}

export function QualityBadge({ quality }: { quality: string }) {
  const q = quality.toUpperCase();
  const tone = q === "GOOD" ? "emerald" : q === "DEGRADED" ? "amber" : "rose";
  return <Badge tone={tone}>{q}</Badge>;
}

export function MetricKpiCard({
  label,
  value,
  sublabel,
  accent = "cyan",
}: {
  label: string;
  value: string;
  sublabel?: string;
  accent?: "cyan" | "emerald" | "amber" | "rose";
}) {
  const borderAccent = {
    cyan: "border-t-cyan-500",
    emerald: "border-t-emerald-500",
    amber: "border-t-amber-500",
    rose: "border-t-rose-500",
  }[accent];
  return (
    <Card className={`border-t-2 ${borderAccent}`}>
      <CardContent className="p-3.5">
        <div className="text-xs uppercase tracking-wider text-slate-400">{label}</div>
        <div className="mt-1 font-mono text-2xl font-semibold tabular-nums text-slate-100">{value}</div>
        {sublabel && <div className="mt-1 text-xs text-slate-400">{sublabel}</div>}
      </CardContent>
    </Card>
  );
}
