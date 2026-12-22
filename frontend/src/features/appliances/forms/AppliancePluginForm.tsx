import React, { useState } from "react";
import { Button, Input, Select } from "@/components/ui/primitives";
import type { AppliancePluginInfo, CircuitResponse } from "@/types";

export function AppliancePluginForm({
  plugins,
  circuits,
  onSubmit,
  isPending,
}: {
  plugins: AppliancePluginInfo[];
  circuits: CircuitResponse[];
  onSubmit: (payload: { appliance_type: string; circuit_id: string; params: Record<string, unknown> }) => void;
  isPending?: boolean;
}) {
  const [pluginType, setPluginType] = useState(plugins[0]?.plugin_type || "heater");
  const [circuitId, setCircuitId] = useState(circuits[0]?.id || "R01-C01");
  const activePlugin = plugins.find((p) => p.plugin_type === pluginType) || plugins[0];

  const [paramValues, setParamValues] = useState<Record<string, string>>({});

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const params: Record<string, unknown> = {};
    if (activePlugin) {
      for (const [key, spec] of Object.entries(activePlugin.config_schema)) {
        const raw = paramValues[key];
        if (raw === undefined || raw === "") continue;
        params[key] = spec.type === "float" ? Number(raw) : spec.type === "int" ? parseInt(raw, 10) : raw;
      }
    }
    onSubmit({ appliance_type: pluginType, circuit_id: circuitId, params });
  };

  return (
    <form onSubmit={handleSubmit} className="space-y-3">
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <label className="block space-y-1">
          <span className="text-xs text-slate-400">Appliance Plugin</span>
          <Select
            value={pluginType}
            onChange={(e) => {
              setPluginType(e.target.value);
              setParamValues({});
            }}
          >
            {plugins.map((p) => (
              <option key={p.plugin_type} value={p.plugin_type}>
                {p.plugin_type} (v{p.model_version})
              </option>
            ))}
          </Select>
        </label>
        <label className="block space-y-1">
          <span className="text-xs text-slate-400">Target Circuit</span>
          <Select value={circuitId} onChange={(e) => setCircuitId(e.target.value)}>
            {circuits.map((c) => (
              <option key={c.id} value={c.id}>
                {c.id} ({c.phase_config})
              </option>
            ))}
          </Select>
        </label>
      </div>

      {activePlugin && (
        <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
          {Object.entries(activePlugin.config_schema).map(([key, spec]) => (
            <label key={key} className="block space-y-1">
              <span className="font-mono text-[11px] text-slate-400">
                {key} (default: {String(spec.default ?? "—")})
              </span>
              <Input
                type={spec.type === "float" || spec.type === "int" ? "number" : "text"}
                step="any"
                placeholder={String(spec.default ?? "")}
                value={paramValues[key] ?? ""}
                onChange={(e) => setParamValues((prev) => ({ ...prev, [key]: e.target.value }))}
              />
            </label>
          ))}
        </div>
      )}

      <Button type="submit" variant="primary" disabled={isPending}>
        Add Appliance (Controlled Restart)
      </Button>
    </form>
  );
}
