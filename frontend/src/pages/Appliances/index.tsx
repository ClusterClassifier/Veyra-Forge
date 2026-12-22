import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { QUERY_KEYS } from "@/app/constants";
import { CopyableId } from "@/components/common/Common";
import { QualityBadge } from "@/components/status/StatusBadges";
import { DataTable } from "@/components/tables/DataTable";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle } from "@/components/ui/primitives";
import { ActuatorControlCard } from "@/features/actuators/ActuatorControlCard";
import { AppliancePluginForm } from "@/features/appliances/forms/AppliancePluginForm";
import { useSimulationState } from "@/hooks/useSimulationState";
import { PageContainer } from "@/layouts/PageContainer";
import { apiClient } from "@/services/http";
import { useSimulationStore } from "@/stores/simulationStore";
import { fmtPower } from "@/utils/formatters";

export default function AppliancesPage() {
  const [tab, setTab] = useState<"appliances" | "plugins" | "sensors" | "actuators">("appliances");
  const { data: state } = useSimulationState();
  const { data: plugins = [] } = useQuery({ queryKey: QUERY_KEYS.plugins, queryFn: apiClient.fetchPlugins });
  const qc = useQueryClient();
  const pushToast = useSimulationStore((s) => s.pushToast);

  const createApp = useMutation({
    mutationFn: apiClient.createAppliance,
    onSuccess: (res) => {
      void qc.invalidateQueries({ queryKey: QUERY_KEYS.state });
      pushToast({ tone: res.ok ? "success" : "error", title: "Add Appliance", message: res.message });
    },
  });

  if (!state) return <PageContainer title="Appliances"><div className="text-sm text-slate-400">Loading...</div></PageContainer>;

  return (
    <PageContainer
      title="Appliances, Sensors & Actuators"
      actions={
        <div className="flex gap-1.5">
          {(["appliances", "plugins", "sensors", "actuators"] as const).map((t) => (
            <Button key={t} size="sm" variant={tab === t ? "primary" : "secondary"} onClick={() => setTab(t)}>
              {t.toUpperCase()}
            </Button>
          ))}
        </div>
      }
    >
      {tab === "appliances" && (
        <Card>
          <CardHeader><CardTitle>Installed Appliances ({state.appliances.length})</CardTitle></CardHeader>
          <CardContent>
            <DataTable
              rows={state.appliances}
              rowKey={(a) => a.uuid}
              filterFn={(a, q) => a.id.toLowerCase().includes(q) || a.appliance_type.toLowerCase().includes(q)}
              columns={[
                { key: "id", header: "ID", render: (a) => <CopyableId id={a.id} uuid={a.uuid} /> },
                { key: "type", header: "Plugin", render: (a) => a.appliance_type },
                { key: "circuit", header: "Circuit", render: (a) => a.circuit_id || "—" },
                { key: "energized", header: "Power State", render: (a) => <Badge tone={a.is_energized ? "emerald" : "neutral"}>{a.is_energized ? "ENERGIZED" : "OFF"}</Badge> },
                { key: "power", header: "Active Power", render: (a) => <span className="font-mono">{fmtPower(a.active_power_w)}</span> },
              ]}
            />
          </CardContent>
        </Card>
      )}

      {tab === "plugins" && (
        <Card>
          <CardHeader><CardTitle>Add Appliance from Plugin Catalog</CardTitle></CardHeader>
          <CardContent>
            <AppliancePluginForm
              plugins={plugins}
              circuits={state.infrastructure.circuits}
              isPending={createApp.isPending}
              onSubmit={(payload) => createApp.mutate(payload)}
            />
          </CardContent>
        </Card>
      )}

      {tab === "sensors" && (
        <Card>
          <CardHeader><CardTitle>Sensors ({state.sensors.length})</CardTitle></CardHeader>
          <CardContent>
            <DataTable
              rows={state.sensors}
              rowKey={(s) => s.uuid}
              filterFn={(s, q) => s.id.toLowerCase().includes(q) || s.measurement_type.toLowerCase().includes(q)}
              columns={[
                { key: "id", header: "Sensor ID", render: (s) => <CopyableId id={s.id} uuid={s.uuid} /> },
                { key: "parent", header: "Parent", render: (s) => s.parent_id },
                { key: "type", header: "Measurement", render: (s) => s.measurement_type },
                {
                  key: "val",
                  header: "Latest Value",
                  render: (s) => (
                    <span className="font-mono">
                      {s.latest_measurement?.value !== null && s.latest_measurement?.value !== undefined
                        ? `${s.latest_measurement.value.toFixed(2)} ${s.unit}`
                        : "—"}
                    </span>
                  ),
                },
                { key: "quality", header: "Quality", render: (s) => <QualityBadge quality={s.latest_measurement?.quality || "UNAVAILABLE"} /> },
              ]}
            />
          </CardContent>
        </Card>
      )}

      {tab === "actuators" && (
        <div className="grid grid-cols-1 gap-3 md:grid-cols-2 lg:grid-cols-3">
          {state.actuators.map((x) => (
            <ActuatorControlCard key={x.uuid} actuator={x} />
          ))}
        </div>
      )}
    </PageContainer>
  );
}
