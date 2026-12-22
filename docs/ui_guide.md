# Web UI Guide

The Veyra Forge frontend (`frontend/`) is a React + TypeScript + Vite single-page application that connects to the FastAPI backend over REST (`:8000`) and live WebSockets.

![Veyra Forge Dashboard](images/dashboard.png)

---

## 1. Layout & Global Controls

- **Sidebar (`Sidebar.tsx`)**: Navigation across all 11 operational views.
- **Topbar (`Topbar.tsx`)**: Active simulation selector, quick Play / Pause / Step clock controls, and live speed multiplier.
- **Status Bar (`StatusBar.tsx`)**: Real-time WebSocket connection indicator, current tick counter, simulation time, active fault badge count, and backend health state.

---

## 2. Page-by-Page Walkthrough

| Page | Route / Module | Purpose & Key Controls |
| :--- | :--- | :--- |
| **Dashboard** | `pages/Dashboard` | Executive overview of total power draw (W/kW), bus voltage, active appliances, tripped breakers, recent events, and live line charts |
| **Infrastructure** | `pages/Infrastructure` | Interactive electrical topology graph (`ElectricalTopologyGraph.tsx`) showing mains -> panels -> breakers -> circuits -> rooms |
| **Electrical** | `pages/Electrical` | Per-panel and per-circuit electrical tables (voltage, current, power factor, load %, thermal utilization, breaker reset actions) |
| **Appliances** | `pages/Appliances` | Inventory of all mounted appliances with plugin-specific forms (`AppliancePluginForm.tsx`) for power toggle, setpoints, and modes |
| **Monitoring** | `pages/Monitoring` | Real-time sensor streams, multi-series `LiveLineChart.tsx` plots, sampling intervals, and actuator control cards (`ActuatorControlCard.tsx`) |
| **Faults** | `pages/Faults` | Fault creation wizard (`CreateFaultForm.tsx`) across all domains plus active fault table with one-click clearance |
| **Events** | `pages/Events` | Filterable chronological stream of protection trips, command ACKs, fault transitions, and system alerts |
| **Diagnostics** | `pages/Diagnostics` | Engine health metrics: tick execution time, throughput (ticks/s), worker thread status, MQTT queue depth, and memory/persistence status |
| **Projects** | `pages/Projects` | Load simulation configurations, save/restore `.fhr` checkpoints, and inspect saved project snapshots |
| **Terminal** | `pages/Terminal` | Browser-based interactive CLI mirroring `vf_cli.py` commands with history and structured output |
| **Settings** | `pages/Settings` | API/WebSocket endpoint configuration, UI refresh cadence, unit formatting, and theme preferences |

---

## 3. Interactive Topology & Fault Workflow

1. Open **Infrastructure** to inspect the electrical hierarchy and identify which breaker feeds each room and appliance.
2. Open **Appliances** to turn loads on/off or adjust thermal/mode setpoints, then watch current and voltage drop respond live in **Electrical** and **Monitoring**.
3. Open **Faults** to inject an overload, phase loss, or sensor failure, confirm the resulting breaker trip or alarm in **Events**, and clear the fault or reset the breaker directly from the UI.

![Electrical Topology Graph](images/topology.png)

---

## 4. Additional UI Screenshots

Place your captured screenshots inside `images/` using the exact filenames listed in [images/README.md](../images/README.md). Optional UI views supported in the gallery:

- `images/appliances.png` — Appliances & plugin control view
- `images/faults.png` — Fault injection & active alerts panel
- `images/terminal.png` — Built-in Web Terminal / Diagnostics view
