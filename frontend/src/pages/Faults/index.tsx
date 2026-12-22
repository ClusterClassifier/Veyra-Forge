import React from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { QUERY_KEYS } from "@/app/constants";
import { DataTable } from "@/components/tables/DataTable";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle } from "@/components/ui/primitives";
import { CreateFaultForm } from "@/features/faults/CreateFaultForm";
import { useSimulationState } from "@/hooks/useSimulationState";
import { PageContainer } from "@/layouts/PageContainer";
import { apiClient } from "@/services/http";
import { useSimulationStore } from "@/stores/simulationStore";

export default function FaultsPage() {
  const { data: state } = useSimulationState();
  const { data: catalog } = useQuery({ queryKey: QUERY_KEYS.faultCatalog, queryFn: apiClient.fetchFaultCatalog });
  const qc = useQueryClient();
  const pushToast = useSimulationStore((s) => s.pushToast);

  const removeMutation = useMutation({
    mutationFn: (faultId: string) => apiClient.removeFault(faultId, "Removed via Web UI"),
    onSuccess: (res) => {
      void qc.invalidateQueries({ queryKey: QUERY_KEYS.state });
      pushToast({ tone: res.ok ? "success" : "error", title: "Remove Fault", message: res.message });
    },
  });

  if (!state) return <PageContainer title="Faults"><div className="text-sm text-slate-400">Loading...</div></PageContainer>;

  return (
    <PageContainer title="Fault Injection & Management" subtitle="4-domain fault scheduling and lifecycle tracking">
      {catalog && (
        <Card>
          <CardHeader><CardTitle>Create Fault</CardTitle></CardHeader>
          <CardContent>
            <CreateFaultForm catalog={catalog} state={state} />
          </CardContent>
        </Card>
      )}

      <Card>
        <CardHeader><CardTitle>Fault Registry ({state.faults.length})</CardTitle></CardHeader>
        <CardContent>
          <DataTable
            rows={state.faults}
            rowKey={(f) => f.uuid || f.fault_id}
            filterFn={(f, q) =>
              f.fault_id.toLowerCase().includes(q) ||
              f.fault_type.toLowerCase().includes(q) ||
              f.target_id.toLowerCase().includes(q)
            }
            columns={[
              { key: "id", header: "Fault ID", render: (f) => <span className="font-mono text-cyan-300">{f.fault_id}</span> },
              { key: "domain", header: "Domain", render: (f) => f.domain },
              { key: "type", header: "Type", render: (f) => f.fault_type },
              { key: "target", header: "Target", render: (f) => <span className="font-mono">{f.target_id}</span> },
              {
                key: "status",
                header: "Status",
                render: (f) => (
                  <Badge tone={f.status === "ACTIVE" ? "rose" : f.status === "SCHEDULED" ? "amber" : "neutral"}>
                    {f.status}
                  </Badge>
                ),
              },
              { key: "ticks", header: "Ticks", render: (f) => <span className="font-mono">{f.start_tick} → {f.end_tick ?? "∞"}</span> },
              {
                key: "actions",
                header: "Action",
                render: (f) =>
                  f.status === "ACTIVE" || f.status === "SCHEDULED" ? (
                    <Button size="sm" variant="danger" onClick={() => removeMutation.mutate(f.fault_id)}>
                      Remove
                    </Button>
                  ) : (
                    "—"
                  ),
              },
            ]}
          />
        </CardContent>
      </Card>
    </PageContainer>
  );
}
