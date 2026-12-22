import React, { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { QUERY_KEYS } from "@/app/constants";
import { Badge, Button, Card, CardContent, Input } from "@/components/ui/primitives";
import { apiClient } from "@/services/http";
import { useSimulationStore } from "@/stores/simulationStore";
import type { ActuatorResponse } from "@/types";

export function ActuatorControlCard({ actuator }: { actuator: ActuatorResponse }) {
  const qc = useQueryClient();
  const pushToast = useSimulationStore((s) => s.pushToast);
  const [val, setVal] = useState(String(actuator.target_value ?? 0));

  const mutation = useMutation({
    mutationFn: (requested: unknown) => apiClient.setActuator(actuator.id, requested),
    onSuccess: (res) => {
      void qc.invalidateQueries({ queryKey: QUERY_KEYS.state });
      pushToast({
        tone: res.ok ? "success" : "error",
        title: `${actuator.id} (${res.status})`,
        message: res.message,
      });
    },
  });

  return (
    <Card>
      <CardContent className="space-y-3 p-3.5">
        <div className="flex items-center justify-between">
          <div>
            <div className="font-mono text-xs font-semibold text-cyan-300">{actuator.id}</div>
            <div className="text-[11px] text-slate-400">
              {actuator.role_name} • {actuator.actuator_type}
            </div>
          </div>
          {actuator.is_stuck ? <Badge tone="rose">STUCK</Badge> : <Badge tone="emerald">OK</Badge>}
        </div>

        <div className="grid grid-cols-2 gap-2 rounded bg-slate-950 p-2 font-mono text-xs">
          <div>
            <div className="text-[10px] text-slate-500">TARGET</div>
            <div className="text-amber-300">
              {String(actuator.target_value)} {actuator.unit}
            </div>
          </div>
          <div>
            <div className="text-[10px] text-slate-500">ACTUAL (PHYSICAL)</div>
            <div className="text-emerald-300">
              {String(actuator.current_value)} {actuator.unit}
            </div>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <Input value={val} onChange={(e) => setVal(e.target.value)} className="font-mono text-xs" />
          <Button
            size="sm"
            variant="primary"
            disabled={mutation.isPending}
            onClick={() => {
              const num = Number(val);
              mutation.mutate(Number.isNaN(num) ? val : num);
            }}
          >
            Set
          </Button>
        </div>
      </CardContent>
    </Card>
  );
}
