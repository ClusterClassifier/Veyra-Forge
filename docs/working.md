# How Veyra Forge Works

This guide explains the runtime architecture of Veyra Forge—from the Python simulation core to the FastAPI/WebSocket layer, React dashboard, persistence engine, and external MQTT telemetry pipeline.

---

## 1. High-Level Architecture

```text
+-----------------------+       HTTP REST + WebSocket       +------------------------+
|   React + TypeScript  | <-------------------------------> |   FastAPI + Uvicorn    |
|   Frontend (:5173)    |     /api/*  &  /ws/telemetry      |   API Server (:8000)   |
+-----------------------+                                   +-----------+------------+
                                                                        |
                                                                Backend Adapter
                                                                        |
+-----------------------+         Direct Python API         +-----------v------------+
|   Headless CLI        | <-------------------------------> |   Veyra Forge Core     |
|   vf_cli.py           |                                   |   Orchestrator & Clock |
+-----------------------+                                   +--+---------+--------+--+
                                                               |         |        |
                             +---------------------------------+         |        +------------------------------+
                             |                                           |                                       |
                             v                                           v                                       v
                  +---------------------+                     +---------------------+                 +---------------------+
                  |  Physics & Plugins  |                     |  Persistence Layer  |                 |  MQTT Bridge        |
                  |  - Electrical       |                     |  - .fhr Checkpoints |                 |  - Telemetry Pub    |
                  |  - 19 Appliances    |                     |  - .jsonl Journals  |                 |  - Control Sub      |
                  |  - 7 Sensors        |                     |  - Replay Engine    |                 |  - Event/Ack Pub    |
                  |  - Faults           |                     +---------------------+                 +----------+----------+
                  +---------------------+                                                                        |
                                                                                                                 v
                                                                                                      External Broker / TSDB
                                                                                                      (e.g., HiveMQ -> Telegraf
                                                                                                       -> InfluxDB 3 -> Grafana)
```

---

## 2. Core Engine (`veyra_forge/`)

| Subpackage | Responsibility |
| :--- | :--- |
| `veyra_forge/core/` | Simulation orchestrator, deterministic tick clock, seeded RNG manager, event bus, and worker supervisor |
| `veyra_forge/configuration/` | Schema validation and loading for building topology, rooms, panels, circuits, appliances, sensors, and MQTT |
| `veyra_forge/infrastructure/` | Room, floor, panel, breaker, and circuit hierarchy management |
| `veyra_forge/electrical/` | Branch current solver, voltage drop computation, phase loading, and breaker thermal/magnetic trip logic |
| `veyra_forge/appliances/` | Base appliance contract plus 19 concrete appliance plugin packages |
| `veyra_forge/sensors/` | Base sensor abstraction plus 7 physical hardware sensor models under `sensors/hardware/` |
| `veyra_forge/actuators/` | Command validation, range clamping, and actuator state registry |
| `veyra_forge/faults/` | Fault registry, lifecycle manager, and domain handlers under `faults/domains/` |
| `veyra_forge/communication/` | Non-blocking MQTT publisher/subscriber with reconnect backoff and outbound queue |
| `veyra_forge/persistence/` | `.fhr` checkpoint writer/loader, JSONL event/command journals, and deterministic replay |
| `veyra_forge/terminal/` | Interactive command parser backing both `vf_cli.py` and the in-app Web Terminal |

---

## 3. Single-Tick Execution Lifecycle

Every tick `k` executes synchronously inside the orchestrator loop:

1. **Command Ingestion**: Drain pending commands from API, CLI, and MQTT queues. Validate targets and reject malformed or retained control messages (when `reject_retained_commands: true`).
2. **Fault Update**: Activate scheduled faults, expire timed faults, and clear removed faults.
3. **Electrical Pass**: Compute circuit voltages, currents, power factors, and breaker states across all panels and rooms.
4. **Appliance Step**: Advance every appliance plugin by `dt`, updating internal temperatures, cycle timers, and power draw.
5. **Sensor Sampling**: Hardware sensors read updated physical quantities, apply seeded noise/bias/saturation, and produce typed measurement envelopes (`voltage`, `current`, `power`, `temperature`, `humidity`, `illuminance`, `flow`, `speed`, `door_state`).
6. **Event & Telemetry Dispatch**:
   - Emit structured events (`BREAKER_TRIPPED`, `FAULT_CREATED`, `APPLIANCE_STATE_CHANGED`, etc.) to the internal bus.
   - Push live snapshots/deltas to connected WebSocket clients.
   - Enqueue MQTT telemetry frames for asynchronous publication.
7. **Persistence**: Append commands, faults, and events to `.jsonl` journals and periodically write `.fhr` checkpoints on the configured tick interval.

---

## 4. API & WebSocket Layer (`api/`)

`api_server.py` boots the FastAPI application defined in `api/application.py`:

- **Routes (`api/routes/`)**: 13 domain routers covering `health`, `simulation`, `state`, `infrastructure`, `electrical`, `appliances`, `sensors`, `actuators`, `commands`, `faults`, `events`, `diagnostics`, and `persistence`.
- **Services & Adapters (`api/services/`, `api/adapters/`)**: Translate HTTP payloads and Pydantic schemas (`api/schemas/`) into thread-safe calls against the running simulation orchestrator.
- **WebSocket Broadcaster (`api/websocket/`)**: Manages client connections and streams real-time telemetry frames and event notifications without blocking the simulation tick thread.

---

## 5. Frontend Layer (`frontend/`)

Built with React, TypeScript, Vite, and Tailwind CSS:

- **State Stores (`frontend/src/stores/`)**: Dedicated reactive stores (`simulationStore`, `infrastructureStore`, `monitoringStore`, `eventStore`, `uiStore`) keep UI rendering decoupled from raw socket messages.
- **Data Services (`frontend/src/services/`)**: `http.ts` handles REST requests while `websocket.ts`, `telemetry-client.ts`, and `event-client.ts` maintain live subscriptions and automatic reconnection.
- **11 Dedicated Pages (`frontend/src/pages/`)**: Full operational visibility from high-level KPIs on `Dashboard` down to raw CLI execution on `Terminal`. See [UI Guide](docs/ui_guide.md) for details.

---

## 6. Persistence & Deterministic Replay

Runtime artifacts are stored under `data/` (ignored by Git except `.gitkeep`):

- `data/checkpoints/checkpoint_<sim_id>_tick_<N>.fhr` — Complete serialized simulation state for fast restart or branching.
- `data/journals/*.jsonl` — Append-only logs for commands, faults, interventions, infrastructure changes, and simulation events.
- `data/logs/` — Application and error logs (`veyra_forge.log`, `errors.log`).

Restoring a `.fhr` checkpoint and replaying subsequent journal entries reproduces the exact original state vector (`TC-16`, `TC-19`).
