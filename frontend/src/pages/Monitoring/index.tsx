import React, { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { QUERY_KEYS } from "@/app/constants";
import { LiveLineChart } from "@/components/charts/LiveLineChart";
import { Button, Card, CardContent, CardHeader, CardTitle, Input } from "@/components/ui/primitives";
import { useSimulationState } from "@/hooks/useSimulationState";
import { useTelemetrySeries } from "@/hooks/useTelemetry";
import { PageContainer } from "@/layouts/PageContainer";
import { apiClient } from "@/services/http";
import { useSimulationStore } from "@/stores/simulationStore";
import { fmtTemp } from "@/utils/formatters";

export default function MonitoringPage() {
  const { data: state } = useSimulationState();
  const qc = useQueryClient();
  const pushToast = useSimulationStore((s) => s.pushToast);
  const [overrideTemp, setOverrideTemp] = useState("25.0");

  const roomId = state?.infrastructure.rooms[0]?.id || "R01";
  const roomTempSeries = useTelemetrySeries(`${roomId}:temperature_c`);
  const supplyPowerSeries = useTelemetrySeries(`${state?.electrical.supply.id || "SUP-01"}:active_power_w`);

  const intervene = useMutation({
    mutationFn: ({ id, temp }: { id: string; temp: number }) => apiClient.interveneRoom(id, "temperature_c", temp),
    onSuccess: (res) => {
      void qc.invalidateQueries({ queryKey: QUERY_KEYS.state });
      pushToast({ tone: res.ok ? "success" : "error", title: "Room Override", message: res.message });
    },
  });

  if (!state) return <PageContainer title="Monitoring"><div className="text-sm text-slate-400">Loading...</div></PageContainer>;

  return (
    <PageContainer title="Telemetry Monitoring" subtitle="Live electrical & thermal trends with manual room intervention">
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader><CardTitle>Room Temperature ({roomId})</CardTitle></CardHeader>
          <CardContent>
            <LiveLineChart
              title="Temperature (°C)"
              unit="°C"
              series={[{ name: roomId, color: "#f59e0b", data: roomTempSeries.map((p) => [p.tick, p.value]) }]}
            />
          </CardContent>
        </Card>
        <Card>
          <CardHeader><CardTitle>Supply Active Power</CardTitle></CardHeader>
          <CardContent>
            <LiveLineChart
              title="Active Power (W)"
              unit="W"
              series={[{ name: "Supply", color: "#06b6d4", data: supplyPowerSeries.map((p) => [p.tick, p.value]) }]}
            />
          </CardContent>
        </Card>
      </div>

      <div className="grid grid-cols-1 gap-3 md:grid-cols-2 lg:grid-cols-3">
        {state.infrastructure.rooms.map((r) => (
          <Card key={r.uuid}>
            <CardHeader>
              <CardTitle>{r.id} — {r.name}</CardTitle>
              <span className="font-mono text-xs text-amber-300">{fmtTemp(r.temperature_c)}</span>
            </CardHeader>
            <CardContent className="space-y-2 text-xs">
              <div className="text-slate-400">Ambient: {fmtTemp(r.ambient_temperature_c)} • Net thermal: {r.last_net_thermal_power_w.toFixed(1)} W</div>
              <div className="flex items-center gap-2">
                <Input type="number" step="0.5" value={overrideTemp} onChange={(e) => setOverrideTemp(e.target.value)} className="w-28 font-mono text-xs" />
                <Button size="sm" variant="primary" onClick={() => intervene.mutate({ id: r.id, temp: Number(overrideTemp) })}>
                  Override °C
                </Button>
              </div>
            </CardContent>
          </Card>
        ))}
      </div>
    </PageContainer>
  );
}
