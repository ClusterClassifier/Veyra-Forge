import React from "react";
import { LiveLineChart } from "@/components/charts/LiveLineChart";
import { ErrorBanner } from "@/components/common/Common";
import { MCBStateBadge, MetricKpiCard } from "@/components/status/StatusBadges";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/primitives";
import { SimulationControlPanel } from "@/features/simulation/SimulationControlPanel";
import { useEvents } from "@/hooks/useEvents";
import { useSimulationState } from "@/hooks/useSimulationState";
import { useTelemetrySeries } from "@/hooks/useTelemetry";
import { PageContainer } from "@/layouts/PageContainer";
import { fmtCurrent, fmtPower, fmtTick, fmtVoltage } from "@/utils/formatters";

export default function DashboardPage() {
  const { data: state, isError, error } = useSimulationState();
  const { events } = useEvents();
  const supplyId = state?.electrical.supply.id || "SUP-01";
  const powerSeries = useTelemetrySeries(`${supplyId}:active_power_w`);
  const voltageSeries = useTelemetrySeries(`${supplyId}:voltage_L1`);

  if (isError) {
    return (
      <PageContainer title="Dashboard">
        <ErrorBanner message={`Unable to reach Veyra Forge API: ${(error as Error)?.message}`} />
      </PageContainer>
    );
  }
  if (!state) {
    return <PageContainer title="Dashboard"><div className="text-sm text-slate-400">Connecting to simulation...</div></PageContainer>;
  }

  const voltages = Object.values(state.electrical.supply.phase_voltages_v);
  const currents = Object.values(state.electrical.supply.phase_currents_a);
  const avgV = voltages.length ? voltages.reduce((a, b) => a + b, 0) / voltages.length : state.electrical.supply.nominal_voltage_v;
  const sumI = currents.reduce((a, b) => a + b, 0);

  return (
    <PageContainer title="Operations Dashboard" subtitle="Live deterministic simulation telemetry & clock control">
      <SimulationControlPanel state={state} />

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <MetricKpiCard label="Supply Voltage" value={fmtVoltage(avgV)} sublabel={`${state.electrical.supply.frequency_hz.toFixed(2)} Hz`} accent="cyan" />
        <MetricKpiCard label="Total Current" value={fmtCurrent(sumI)} sublabel={state.electrical.supply.phase_system} accent="emerald" />
        <MetricKpiCard label="Active Power" value={fmtPower(state.electrical.supply.total_active_power_w)} sublabel={`PF: ${state.electrical.supply.power_factor?.toFixed(2) ?? "—"}`} accent="amber" />
        <MetricKpiCard label="Simulation Tick" value={fmtTick(state.clock.tick)} sublabel={`${state.faults.filter((f) => f.status === "ACTIVE").length} active faults`} accent="rose" />
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader><CardTitle>Supply Power & Voltage Trend</CardTitle></CardHeader>
          <CardContent>
            <LiveLineChart
              title="Active Power (W)"
              unit="W"
              series={[{ name: "Power", color: "#06b6d4", data: powerSeries.map((p) => [p.tick, p.value]) }]}
            />
          </CardContent>
        </Card>
        <Card>
          <CardHeader><CardTitle>Phase L1 Voltage (V)</CardTitle></CardHeader>
          <CardContent>
            <LiveLineChart
              title="L1 Voltage"
              unit="V"
              series={[{ name: "L1", color: "#10b981", data: voltageSeries.map((p) => [p.tick, p.value]) }]}
            />
          </CardContent>
        </Card>
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader><CardTitle>Protection Breakers (MCBs)</CardTitle></CardHeader>
          <CardContent className="space-y-2">
            {state.infrastructure.mcbs.map((m) => (
              <div key={m.uuid} className="flex items-center justify-between rounded border border-slate-800 bg-slate-950/60 px-3 py-2 text-xs">
                <span className="font-mono text-slate-200">{m.id} ({m.rated_current_a}A {m.curve_type})</span>
                <div className="flex items-center gap-2">
                  <span className="font-mono text-slate-400">Thermal {(m.thermal_load_fraction * 100).toFixed(1)}%</span>
                  <MCBStateBadge state={m.state} />
                </div>
              </div>
            ))}
          </CardContent>
        </Card>

        <Card>
          <CardHeader><CardTitle>Recent Live Events</CardTitle></CardHeader>
          <CardContent className="max-h-56 space-y-1.5 overflow-y-auto font-mono text-xs">
            {events.length === 0 ? (
              <div className="text-slate-500">No events received yet. Start simulation or inject a fault.</div>
            ) : (
              events.slice(-12).reverse().map((ev) => (
                <div key={ev.event_id} className="flex items-center justify-between border-b border-slate-800/60 pb-1">
                  <span className="text-cyan-300">[{ev.category}] {ev.event_type}</span>
                  <span className="text-slate-500">t={ev.tick} {ev.target_id || ""}</span>
                </div>
              ))
            )}
          </CardContent>
        </Card>
      </div>
    </PageContainer>
  );
}
