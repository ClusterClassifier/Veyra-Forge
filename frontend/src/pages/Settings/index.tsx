import React, { useState } from "react";
import { Button, Card, CardContent, CardHeader, CardTitle, Input } from "@/components/ui/primitives";
import { useConnectionStatus } from "@/hooks/useConnectionStatus";
import { PageContainer } from "@/layouts/PageContainer";
import { useSimulationStore } from "@/stores/simulationStore";
import { useUIStore } from "@/stores/uiStore";

export default function SettingsPage() {
  const { pollIntervalMs, maxTelemetryPoints, lanToken, setPollIntervalMs, setMaxTelemetryPoints, setLanToken } =
    useUIStore();
  const { health } = useConnectionStatus();
  const pushToast = useSimulationStore((s) => s.pushToast);

  const [pollInput, setPollInput] = useState(String(pollIntervalMs));
  const [ptsInput, setPtsInput] = useState(String(maxTelemetryPoints));
  const [tokenInput, setTokenInput] = useState(lanToken);

  const handleSave = (e: React.FormEvent) => {
    e.preventDefault();
    setPollIntervalMs(Number(pollInput) || 500);
    setMaxTelemetryPoints(Number(ptsInput) || 600);
    setLanToken(tokenInput.trim());
    pushToast({ tone: "success", title: "Settings Saved", message: "Client preferences updated." });
  };

  return (
    <PageContainer title="Settings & Version Matrix">
      <Card>
        <CardHeader><CardTitle>Client Polling & LAN Authentication</CardTitle></CardHeader>
        <CardContent>
          <form onSubmit={handleSave} className="max-w-md space-y-3">
            <label className="block space-y-1">
              <span className="text-xs text-slate-400">State Poll Interval (250–5000 ms)</span>
              <Input type="number" min={250} max={5000} value={pollInput} onChange={(e) => setPollInput(e.target.value)} />
            </label>
            <label className="block space-y-1">
              <span className="text-xs text-slate-400">Chart Buffer Points (100–3600)</span>
              <Input type="number" min={100} max={3600} value={ptsInput} onChange={(e) => setPtsInput(e.target.value)} />
            </label>
            <label className="block space-y-1">
              <span className="text-xs text-slate-400">LAN API Bearer Token (optional)</span>
              <Input type="password" value={tokenInput} onChange={(e) => setTokenInput(e.target.value)} placeholder="Leave blank for local dev" />
            </label>
            <Button type="submit" variant="primary">Save Settings</Button>
          </form>
        </CardContent>
      </Card>

      <Card>
        <CardHeader><CardTitle>Version Matrix</CardTitle></CardHeader>
        <CardContent className="font-mono text-xs text-slate-300 space-y-1">
          <div>Frontend Version: 1.0.0</div>
          <div>API Version: {health?.versions.api_version ?? "—"}</div>
          <div>API Schema Version: {health?.versions.api_schema_version ?? "—"}</div>
          <div>Backend Engine Version: {health?.versions.backend_version ?? "—"}</div>
        </CardContent>
      </Card>
    </PageContainer>
  );
}
