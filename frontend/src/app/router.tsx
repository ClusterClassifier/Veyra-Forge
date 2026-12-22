import React, { Suspense, lazy } from "react";
import { createBrowserRouter } from "react-router-dom";
import { MainLayout } from "@/layouts/MainLayout";

const DashboardPage = lazy(() => import("@/pages/Dashboard"));
const InfrastructurePage = lazy(() => import("@/pages/Infrastructure"));
const AppliancesPage = lazy(() => import("@/pages/Appliances"));
const MonitoringPage = lazy(() => import("@/pages/Monitoring"));
const FaultsPage = lazy(() => import("@/pages/Faults"));
const ElectricalPage = lazy(() => import("@/pages/Electrical"));
const EventsPage = lazy(() => import("@/pages/Events"));
const ProjectsPage = lazy(() => import("@/pages/Projects"));
const DiagnosticsPage = lazy(() => import("@/pages/Diagnostics"));
const TerminalPage = lazy(() => import("@/pages/Terminal"));
const SettingsPage = lazy(() => import("@/pages/Settings"));

function PageFallback() {
  return (
    <div className="flex h-64 items-center justify-center text-sm text-slate-400">
      Loading workspace module...
    </div>
  );
}

const wrap = (node: React.ReactNode) => <Suspense fallback={<PageFallback />}>{node}</Suspense>;

export const router = createBrowserRouter([
  {
    path: "/",
    element: <MainLayout />,
    children: [
      { index: true, element: wrap(<DashboardPage />) },
      { path: "infrastructure", element: wrap(<InfrastructurePage />) },
      { path: "appliances", element: wrap(<AppliancesPage />) },
      { path: "appliances/:applianceId", element: wrap(<AppliancesPage />) },
      { path: "monitoring", element: wrap(<MonitoringPage />) },
      { path: "faults", element: wrap(<FaultsPage />) },
      { path: "electrical", element: wrap(<ElectricalPage />) },
      { path: "events", element: wrap(<EventsPage />) },
      { path: "projects", element: wrap(<ProjectsPage />) },
      { path: "diagnostics", element: wrap(<DiagnosticsPage />) },
      { path: "terminal", element: wrap(<TerminalPage />) },
      { path: "settings", element: wrap(<SettingsPage />) },
    ],
  },
]);
