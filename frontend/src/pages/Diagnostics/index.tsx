import React from "react";
import { useQuery } from "@tanstack/react-query";
import { QUERY_KEYS } from "@/app/constants";
import { DataTable } from "@/components/tables/DataTable";
import { Badge, Card, CardContent, CardHeader, CardTitle } from "@/components/ui/primitives";
import { PageContainer } from "@/layouts/PageContainer";
import { apiClient } from "@/services/http";

export default function DiagnosticsPage() {
  const { data: diag } = useQuery({
    queryKey: QUERY_KEYS.diagnostics,
    queryFn: apiClient.fetchDiagnostics,
    refetchInterval: 2000,
  });

  if (!diag) return <PageContainer title="Diagnostics"><div className="text-sm text-slate-400">Loading...</div></PageContainer>;

  return (
    <PageContainer
      title="System Diagnostics"
      actions={
        <a
          href="/api/v1/diagnostics/export"
          className="rounded-md border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs font-medium text-slate-200 hover:bg-slate-700"
        >
          Export Diagnostics JSON
        </a>
      }
    >
      <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
        {diag.workers.map((w) => (
          <Card key={w.name}>
            <CardHeader>
              <CardTitle>{w.name}</CardTitle>
              <Badge tone={w.alive ? "emerald" : "rose"}>{w.status}</Badge>
            </CardHeader>
            <CardContent className="font-mono text-xs text-slate-400">{JSON.stringify(w.details)}</CardContent>
          </Card>
        ))}
      </div>

      <Card>
        <CardHeader><CardTitle>Command History ({diag.command_history.length})</CardTitle></CardHeader>
        <CardContent>
          <DataTable
            rows={diag.command_history}
            rowKey={(c) => c.request_id}
            columns={[
              { key: "cmd", header: "Command", render: (c) => <span className="font-mono text-cyan-300">{c.command_key}</span> },
              { key: "status", header: "Status", render: (c) => <Badge tone={c.ok ? "emerald" : "rose"}>{c.status}</Badge> },
              { key: "tick", header: "Tick", render: (c) => <span className="font-mono">{c.tick ?? "—"}</span> },
              { key: "msg", header: "Message", render: (c) => c.message },
            ]}
          />
        </CardContent>
      </Card>
    </PageContainer>
  );
}
