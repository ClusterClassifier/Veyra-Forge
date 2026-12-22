import React, { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { QUERY_KEYS } from "@/app/constants";
import { ConfirmActionDialog } from "@/components/dialogs/ConfirmActionDialog";
import { MCBStateBadge } from "@/components/status/StatusBadges";
import { Button, Card, CardContent, CardHeader, CardTitle, Input } from "@/components/ui/primitives";
import { ElectricalTopologyGraph } from "@/features/infrastructure/ElectricalTopologyGraph";
import { useSimulationState } from "@/hooks/useSimulationState";
import { PageContainer } from "@/layouts/PageContainer";
import { apiClient } from "@/services/http";
import { useInfrastructureStore } from "@/stores/infrastructureStore";
import { useSimulationStore } from "@/stores/simulationStore";
import { fmtTemp } from "@/utils/formatters";

export default function InfrastructurePage() {
  const { data: state } = useSimulationState();
  const { viewMode, setViewMode } = useInfrastructureStore();
  const qc = useQueryClient();
  const pushToast = useSimulationStore((s) => s.pushToast);

  const [roomName, setRoomName] = useState("");
  const [confirmRoomOpen, setConfirmRoomOpen] = useState(false);

  const addRoom = useMutation({
    mutationFn: () => apiClient.addRoom({ name: roomName.trim(), temperature_c: 22, ambient_temperature_c: 20 }),
    onSuccess: (res) => {
      setConfirmRoomOpen(false);
      setRoomName("");
      void qc.invalidateQueries({ queryKey: QUERY_KEYS.state });
      pushToast({ tone: res.ok ? "success" : "error", title: "Add Room", message: res.message });
    },
  });

  const mcbAct = useMutation({
    mutationFn: ({ id, action }: { id: string; action: "open" | "close" | "reset" }) => apiClient.mcbAction(id, action),
    onSuccess: (res) => {
      void qc.invalidateQueries({ queryKey: QUERY_KEYS.state });
      pushToast({ tone: res.ok ? "success" : "error", title: res.command_key, message: res.message });
    },
  });

  if (!state) return <PageContainer title="Infrastructure"><div className="text-sm text-slate-400">Loading...</div></PageContainer>;

  return (
    <PageContainer
      title="Infrastructure & Topology"
      subtitle="Interactive electrical graph, rooms, circuits, and MCB breaker controls"
      actions={
        <>
          <Button size="sm" variant={viewMode === "topology" ? "primary" : "secondary"} onClick={() => setViewMode("topology")}>
            Electrical Topology
          </Button>
          <Button size="sm" variant={viewMode === "hierarchy" ? "primary" : "secondary"} onClick={() => setViewMode("hierarchy")}>
            Hierarchy List
          </Button>
        </>
      }
    >
      {viewMode === "topology" ? (
        <ElectricalTopologyGraph infra={state.infrastructure} />
      ) : (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          <Card>
            <CardHeader><CardTitle>Rooms ({state.infrastructure.rooms.length})</CardTitle></CardHeader>
            <CardContent className="space-y-2 text-xs">
              {state.infrastructure.rooms.map((r) => (
                <div key={r.uuid} className="flex items-center justify-between rounded border border-slate-800 p-2.5">
                  <div>
                    <div className="font-mono font-semibold text-cyan-300">{r.id} — {r.name}</div>
                    <div className="text-slate-400">Temp: {fmtTemp(r.temperature_c)} • Ambient: {fmtTemp(r.ambient_temperature_c)}</div>
                  </div>
                  <span className="font-mono text-slate-400">{r.circuit_ids.length} circuits</span>
                </div>
              ))}
            </CardContent>
          </Card>

          <Card>
            <CardHeader><CardTitle>MCB Controls ({state.infrastructure.mcbs.length})</CardTitle></CardHeader>
            <CardContent className="space-y-2 text-xs">
              {state.infrastructure.mcbs.map((m) => (
                <div key={m.uuid} className="flex flex-wrap items-center justify-between gap-2 rounded border border-slate-800 p-2.5">
                  <div>
                    <div className="font-mono font-semibold text-slate-100">{m.id}</div>
                    <MCBStateBadge state={m.state} />
                  </div>
                  <div className="flex gap-1.5">
                    <Button size="sm" onClick={() => mcbAct.mutate({ id: m.id, action: "open" })}>Open</Button>
                    <Button size="sm" onClick={() => mcbAct.mutate({ id: m.id, action: "close" })}>Close</Button>
                    <Button size="sm" variant="primary" onClick={() => mcbAct.mutate({ id: m.id, action: "reset" })}>Reset</Button>
                  </div>
                </div>
              ))}
            </CardContent>
          </Card>
        </div>
      )}

      <Card>
        <CardHeader><CardTitle>Add Room (Controlled Restart)</CardTitle></CardHeader>
        <CardContent className="flex flex-wrap items-center gap-2">
          <div className="w-64">
            <Input placeholder="Room name (e.g., Kitchen)" value={roomName} onChange={(e) => setRoomName(e.target.value)} />
          </div>
          <Button variant="primary" disabled={!roomName.trim()} onClick={() => setConfirmRoomOpen(true)}>
            Add Room
          </Button>
        </CardContent>
      </Card>

      <ConfirmActionDialog
        open={confirmRoomOpen}
        title="Confirm Controlled Restart"
        description={`Adding room "${roomName}" will pause the simulation, checkpoint state, rebuild topology, and start a new run_id.`}
        confirmLabel="Proceed"
        onConfirm={() => addRoom.mutate()}
        onCancel={() => setConfirmRoomOpen(false)}
      />
    </PageContainer>
  );
}
