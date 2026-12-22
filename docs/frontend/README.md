# Frontend Architecture

- **Stack:** React, TypeScript, Vite, Tailwind CSS, Zustand, TanStack Query, Apache ECharts, React Flow, Lucide React.
- **State Split:** TanStack Query owns authoritative backend snapshots (`['state']`), while Zustand stores manage live connection status, command tracking, bounded telemetry ring buffers, event buffers, and UI preferences.
- **Stale Snapshot Guard:** Responses with `meta.snapshot_tick < lastAppliedTick` are discarded unless `simulation.run_id` changed.
