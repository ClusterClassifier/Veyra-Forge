import React from "react";
import { DataTable } from "@/components/tables/DataTable";
import { Badge, Card, CardContent, CardHeader, CardTitle } from "@/components/ui/primitives";
import { useSimulationState } from "@/hooks/useSimulationState";
import { PageContainer } from "@/layouts/PageContainer";
import { fmtPower } from "@/utils/formatters";

export default function ElectricalPage() {
  const { data: state } = useSimulationState();
  if (!state) return <PageContainer title="Electrical"><div className="text-sm text-slate-400">Loading...</div></PageContainer>;

  const { supply, circuits, solver } = state.electrical;

  return (
    <PageContainer title="Electrical Network & Solver" subtitle="Phase voltages, currents, circuit loads, and nodal solver diagnostics">
      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        <Card>
          <CardHeader><CardTitle>Supply ({supply.id} — {supply.phase_system})</CardTitle></CardHeader>
          <CardContent className="space-y-2 font-mono text-xs">
            <div>Nominal: {supply.nominal_voltage_v} V / {supply.frequency_hz.toFixed(2)} Hz</div>
            <div>Phase Voltages: {JSON.stringify(supply.phase_voltages_v)}</div>
            <div>Phase Currents: {JSON.stringify(supply.phase_currents_a)}</div>
            <div>Active Power: {fmtPower(supply.total_active_power_w)}</div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Electrical Solver</CardTitle>
            <Badge tone={solver.converged ? "emerald" : "rose"}>{solver.converged ? "CONVERGED" : "DIVERGED"}</Badge>
          </CardHeader>
          <CardContent className="space-y-1 font-mono text-xs text-slate-300">
            <div>Iterations: {solver.iterations_used}</div>
            <div>Protection Recalculations: {solver.recalculations_used}</div>
            <div>Max Residual: {solver.max_residual_v.toFixed(6)} V</div>
            {solver.last_error && <div className="text-rose-400">Last Error: {solver.last_error}</div>}
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader><CardTitle>Circuits ({circuits.length})</CardTitle></CardHeader>
        <CardContent>
          <DataTable
            rows={circuits}
            rowKey={(c) => c.uuid}
            columns={[
              { key: "id", header: "Circuit", render: (c) => <span className="font-mono text-cyan-300">{c.id}</span> },
              { key: "phase", header: "Phase", render: (c) => c.phase_config },
              { key: "energized", header: "Status", render: (c) => <Badge tone={c.is_energized ? "emerald" : "neutral"}>{c.is_energized ? "ENERGIZED" : "OPEN"}</Badge> },
              { key: "power", header: "Active Power", render: (c) => <span className="font-mono">{fmtPower(c.active_power_w)}</span> },
              { key: "apps", header: "Appliances", render: (c) => c.appliance_ids.join(", ") || "—" },
            ]}
          />
        </CardContent>
      </Card>
    </PageContainer>
  );
}
