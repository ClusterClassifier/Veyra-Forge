# Commands Guide

Quick reference for launching Veyra Forge, running the headless CLI, calling REST endpoints, sending MQTT control messages, and executing verification suites.

---

## 1. Launching & Stopping the Platform

### Windows One-Click Scripts

| Script | Purpose |
| :--- | :--- |
| `run.bat` | Starts the FastAPI backend (`:8000`) and React frontend (`:5173`) |
| `stop.bat` | Cleanly stops running Veyra Forge backend and frontend processes |
| `open_terminal.bat` | Opens an interactive terminal pre-activated in `.venv` for `vf_cli.py` |

### Python Helper Scripts (`scripts/`)

```bash
# Verify Python, Node.js, packages, and directory health
python scripts/check_environment.py

# Start backend + frontend together in development mode
python scripts/start_dev.py

# Start backend API server only
python scripts/start_backend.py

# Build production static bundle for the React frontend
python scripts/build_frontend.py
```

### Direct Server Start

```bash
# Backend API & WebSocket server (default http://localhost:8000)
python api_server.py

# Frontend Vite dev server (default http://localhost:5173)
cd frontend && npm run dev
```

---

## 2. Headless CLI (`vf_cli.py`)

Run `python vf_cli.py --help` to view all registered commands. Common operational workflows:

```bash
# Start interactive shell
python vf_cli.py

# Inspect simulation status & clock
status
clock info
clock pause
clock resume
clock step 10
clock speed 2.0

# Inspect infrastructure, electrical panels, and appliances
rooms list
electrical summary
appliances list
appliance turn_on <appliance_id>
appliance turn_off <appliance_id>
appliance set <appliance_id> <parameter> <value>

# Sensor & actuator commands
sensors list
sensor read <sensor_id>
actuators list
actuator set <actuator_id> <value>

# Fault injection
faults list
fault create <domain> <fault_type> <target_id> [params...]
fault remove <fault_id>

# Persistence & checkpoints
checkpoint save
checkpoint list
checkpoint load <checkpoint_file>
```

The same command syntax is supported inside the **Terminal** page of the web UI.

---

## 3. REST API Quick Reference (`http://localhost:8000`)

Interactive Swagger/OpenAPI documentation is served automatically at `http://localhost:8000/docs`.

| Method & Endpoint | Description |
| :--- | :--- |
| `GET /api/health` | Backend liveness and subsystem status |
| `GET /api/simulation/status` | Current simulation ID, tick count, clock state, and speed |
| `POST /api/simulation/start` | Start or resume simulation execution |
| `POST /api/simulation/pause` | Pause simulation clock |
| `POST /api/simulation/step` | Advance simulation by `N` deterministic ticks |
| `GET /api/state` | Full current state snapshot (electrical, appliances, sensors, faults) |
| `GET /api/infrastructure` | Rooms, distribution panels, breakers, and circuits |
| `GET /api/electrical` | Live voltages, currents, power totals, and breaker states |
| `GET /api/appliances` | List all appliances and their current parameters |
| `POST /api/commands` | Submit a structured control command to the orchestrator |
| `GET /api/faults` | List active faults |
| `POST /api/faults` | Inject a new fault into a target domain/entity |
| `DELETE /api/faults/{fault_id}` | Clear an active fault |
| `GET /api/events` | Recent simulation and protection events |
| `GET /api/diagnostics` | Throughput, tick timing, queue depths, and worker health |
| `POST /api/persistence/checkpoint` | Trigger an immediate `.fhr` state checkpoint |

---

## 4. Verification & Stress-Test Commands

```bash
# Run the complete 20-case documented edge-test suite
# Generates MASTER_TEST_REPORT.md, metrics_summary.json, and TC-01..TC-20 reports
python run_documented_edge_tests.py

# Run the 100-room high-scale stress test
python testing-100-rooms.py

# Run plugin and hardware sensor tests
pytest tests_plugins/test_plugins_and_sensors.py -v

# Run core backend unit, integration, replay, recovery, and performance tests
pytest veyra_forge/tests/ -v

# Run API tests
pytest api/tests/ -v

# Run frontend unit tests
cd frontend && npm test
```
