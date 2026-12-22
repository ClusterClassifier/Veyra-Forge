import React from "react";
import { Outlet } from "react-router-dom";
import { Sidebar } from "@/layouts/Sidebar";
import { StatusBar } from "@/layouts/StatusBar";
import { Topbar } from "@/layouts/Topbar";
import { useSimulationStore } from "@/stores/simulationStore";

export function MainLayout() {
  const { toasts, dismissToast } = useSimulationStore();

  return (
    <div className="flex h-screen w-screen overflow-hidden bg-slate-950 text-slate-100">
      <Sidebar />
      <div className="flex min-w-0 flex-1 flex-col">
        <Topbar />
        <main className="flex-1 overflow-y-auto bg-slate-950/60">
          <Outlet />
        </main>
        <StatusBar />
      </div>

      {toasts.length > 0 && (
        <div className="fixed bottom-10 right-4 z-50 flex w-80 flex-col gap-2">
          {toasts.map((t) => (
            <div
              key={t.id}
              onClick={() => dismissToast(t.id)}
              className={`cursor-pointer rounded-md border p-3 text-xs shadow-lg ${
                t.tone === "error"
                  ? "border-rose-500/50 bg-rose-950/95 text-rose-100"
                  : t.tone === "success"
                    ? "border-emerald-500/50 bg-emerald-950/95 text-emerald-100"
                    : "border-slate-700 bg-slate-900/95 text-slate-100"
              }`}
            >
              <div className="font-semibold">{t.title}</div>
              <div className="mt-0.5 text-slate-300">{t.message}</div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
