import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { QUERY_KEYS } from "@/app/constants";
import { DataTable } from "@/components/tables/DataTable";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle, Input } from "@/components/ui/primitives";
import { PageContainer } from "@/layouts/PageContainer";
import { apiClient } from "@/services/http";
import { useSimulationStore } from "@/stores/simulationStore";

export default function ProjectsPage() {
  const qc = useQueryClient();
  const pushToast = useSimulationStore((s) => s.pushToast);
  const [filename, setFilename] = useState("snapshot.fhr");

  const { data: archives = [] } = useQuery({ queryKey: QUERY_KEYS.archives, queryFn: apiClient.listArchives });
  const { data: checkpoints = [] } = useQuery({ queryKey: QUERY_KEYS.checkpoints, queryFn: apiClient.listCheckpoints });

  const saveMut = useMutation({
    mutationFn: () => apiClient.saveArchive(filename),
    onSuccess: (res) => {
      void qc.invalidateQueries({ queryKey: QUERY_KEYS.archives });
      pushToast({ tone: res.ok ? "success" : "error", title: "Save Archive", message: res.message });
    },
  });

  const restoreMut = useMutation({
    mutationFn: (name: string) => apiClient.restoreArchive(name),
    onSuccess: (res) => {
      void qc.invalidateQueries({ queryKey: QUERY_KEYS.state });
      pushToast({ tone: res.ok ? "success" : "error", title: "Restore Archive", message: res.message });
    },
  });

  const uploadMut = useMutation({
    mutationFn: (file: File) => apiClient.uploadArchive(file),
    onSuccess: (meta) => {
      void qc.invalidateQueries({ queryKey: QUERY_KEYS.archives });
      pushToast({ tone: "success", title: "Uploaded", message: `${meta.filename} verified (tick ${meta.committed_tick})` });
    },
    onError: (err) => pushToast({ tone: "error", title: "Upload Rejected", message: (err as Error).message }),
  });

  const cpMut = useMutation({
    mutationFn: apiClient.checkpointNow,
    onSuccess: (res) => {
      void qc.invalidateQueries({ queryKey: QUERY_KEYS.checkpoints });
      pushToast({ tone: res.ok ? "success" : "error", title: "Checkpoint", message: res.message });
    },
  });

  return (
    <PageContainer title="Projects & Persistence (.fhr)" subtitle="Save, upload, validate, download, and restore deterministic archives">
      <Card>
        <CardHeader><CardTitle>Save / Upload / Checkpoint</CardTitle></CardHeader>
        <CardContent className="flex flex-wrap items-center gap-3">
          <div className="w-60">
            <Input value={filename} onChange={(e) => setFilename(e.target.value)} placeholder="my_run.fhr" />
          </div>
          <Button variant="primary" onClick={() => saveMut.mutate()} disabled={saveMut.isPending}>Save .fhr</Button>
          <Button onClick={() => cpMut.mutate()} disabled={cpMut.isPending}>Checkpoint Now</Button>
          <label className="cursor-pointer rounded-md border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs font-medium text-slate-200 hover:bg-slate-700">
            Upload .fhr
            <input
              type="file"
              accept=".fhr"
              className="hidden"
              onChange={(e) => {
                const file = e.target.files?.[0];
                if (file) uploadMut.mutate(file);
              }}
            />
          </label>
        </CardContent>
      </Card>

      <Card>
        <CardHeader><CardTitle>Saved Archives ({archives.length})</CardTitle></CardHeader>
        <CardContent>
          <DataTable
            rows={archives}
            rowKey={(a) => a.filename}
            columns={[
              { key: "name", header: "Filename", render: (a) => <span className="font-mono text-cyan-300">{a.filename}</span> },
              { key: "tick", header: "Tick", render: (a) => <span className="font-mono">{a.committed_tick}</span> },
              { key: "valid", header: "Integrity", render: (a) => <Badge tone={a.checksum_valid ? "emerald" : "rose"}>{a.checksum_valid ? "VALID" : "CORRUPT"}</Badge> },
              {
                key: "actions",
                header: "Actions",
                render: (a) => (
                  <div className="flex gap-1.5">
                    <Button size="sm" variant="primary" disabled={!a.checksum_valid} onClick={() => restoreMut.mutate(a.filename)}>
                      Restore
                    </Button>
                    <a
                      href={apiClient.getDownloadArchiveUrl(a.filename)}
                      className="inline-flex items-center rounded border border-slate-700 bg-slate-800 px-2.5 py-1 text-xs text-slate-200 hover:bg-slate-700"
                    >
                      Download
                    </a>
                  </div>
                ),
              },
            ]}
          />
        </CardContent>
      </Card>

      <Card>
        <CardHeader><CardTitle>Recovery Checkpoints ({checkpoints.length})</CardTitle></CardHeader>
        <CardContent>
          <DataTable
            rows={checkpoints}
            rowKey={(c) => c.filename}
            columns={[
              { key: "name", header: "Checkpoint", render: (c) => <span className="font-mono">{c.filename}</span> },
              { key: "tick", header: "Tick", render: (c) => <span className="font-mono">{c.tick}</span> },
              { key: "size", header: "Size", render: (c) => `${(c.size_bytes / 1024).toFixed(1)} KB` },
            ]}
          />
        </CardContent>
      </Card>
    </PageContainer>
  );
}
