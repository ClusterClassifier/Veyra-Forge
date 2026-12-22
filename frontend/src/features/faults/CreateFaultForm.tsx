import React, { useMemo, useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { QUERY_KEYS } from "@/app/constants";
import { JsonParamsEditor } from "@/components/forms/FormControls";
import { Button, Input, Select } from "@/components/ui/primitives";
import { apiClient } from "@/services/http";
import { useSimulationStore } from "@/stores/simulationStore";
import type { FaultCatalogResponse, FaultDomain, FullSystemStateResponse } from "@/types";
import { safeParseJson } from "@/utils/validation";

export function CreateFaultForm({
  catalog,
  state,
}: {
  catalog: FaultCatalogResponse;
  state: FullSystemStateResponse;
}) {
  const qc = useQueryClient();
  const pushToast = useSimulationStore((s) => s.pushToast);

  const [domain, setDomain] = useState<FaultDomain>("supply");
  const typesForDomain = catalog.domains[domain] || [];
  const [faultType, setFaultType] = useState(typesForDomain[0]?.fault_type || "voltage_sag");
  const [targetId, setTargetId] = useState("SUP-01");
  const [startTick, setStartTick] = useState("");
  const [durationTicks, setDurationTicks] = useState("50");
  const [severity, setSeverity] = useState("1.0");
  const [paramsText, setParamsText] = useState("{}");

  const validTargets = useMemo(() => {
    if (domain === "supply") return [state.electrical.supply.id];
    if (domain === "circuit") return state.infrastructure.circuits.map((c) => c.id);
    if (domain === "appliance") return state.appliances.map((a) => a.id);
    return state.sensors.map((s) => s.id);
  }, [domain, state]);

  const mutation = useMutation({
    mutationFn: apiClient.createFault,
    onSuccess: (res) => {
      void qc.invalidateQueries({ queryKey: QUERY_KEYS.state });
      pushToast({
        tone: res.ok ? "success" : "error",
        title: res.ok ? "Fault Scheduled" : "Fault Rejected",
        message: res.message,
      });
    },
  });

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const parsed = safeParseJson(paramsText);
    if (!parsed.ok) return;
    mutation.mutate({
      domain,
      fault_type: faultType,
      target_id: targetId || validTargets[0] || "",
      start_tick: startTick ? Number(startTick) : undefined,
      duration_ticks: durationTicks ? Number(durationTicks) : undefined,
      severity: Number(severity) || 1.0,
      parameters: parsed.value,
    });
  };

  return (
    <form onSubmit={handleSubmit} className="grid grid-cols-1 gap-3 md:grid-cols-3">
      <label className="space-y-1">
        <span className="text-xs text-slate-400">1. Domain</span>
        <Select
          value={domain}
          onChange={(e) => {
            const d = e.target.value as FaultDomain;
            setDomain(d);
            const first = catalog.domains[d]?.[0];
            if (first) setFaultType(first.fault_type);
            if (d === "supply") setTargetId(state.electrical.supply.id);
            else if (d === "circuit") setTargetId(state.infrastructure.circuits[0]?.id || "");
            else if (d === "appliance") setTargetId(state.appliances[0]?.id || "");
            else setTargetId(state.sensors[0]?.id || "");
          }}
        >
          <option value="supply">supply</option>
          <option value="circuit">circuit</option>
          <option value="appliance">appliance</option>
          <option value="sensor">sensor</option>
        </Select>
      </label>

      <label className="space-y-1">
        <span className="text-xs text-slate-400">2. Fault Type</span>
        <Select value={faultType} onChange={(e) => setFaultType(e.target.value)}>
          {typesForDomain.map((ft) => (
            <option key={ft.fault_type} value={ft.fault_type}>
              {ft.fault_type}
            </option>
          ))}
        </Select>
      </label>

      <label className="space-y-1">
        <span className="text-xs text-slate-400">3. Target Object</span>
        <Select value={targetId} onChange={(e) => setTargetId(e.target.value)}>
          {validTargets.map((t) => (
            <option key={t} value={t}>
              {t}
            </option>
          ))}
        </Select>
      </label>

      <label className="space-y-1">
        <span className="text-xs text-slate-400">4. Start Tick (optional)</span>
        <Input type="number" placeholder="Immediate" value={startTick} onChange={(e) => setStartTick(e.target.value)} />
      </label>

      <label className="space-y-1">
        <span className="text-xs text-slate-400">5. Duration (ticks)</span>
        <Input type="number" value={durationTicks} onChange={(e) => setDurationTicks(e.target.value)} />
      </label>

      <label className="space-y-1">
        <span className="text-xs text-slate-400">6. Severity (0.0 – 1.0)</span>
        <Input type="number" step="0.1" min="0" max="1" value={severity} onChange={(e) => setSeverity(e.target.value)} />
      </label>

      <div className="md:col-span-3">
        <JsonParamsEditor label="7. Fault Parameters (JSON)" value={paramsText} onChange={setParamsText} />
      </div>

      <div className="md:col-span-3">
        <Button type="submit" variant="danger" disabled={mutation.isPending}>
          Inject Fault
        </Button>
      </div>
    </form>
  );
}
