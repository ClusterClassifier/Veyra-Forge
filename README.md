# Veyra Forge

**Deterministic Electrical, Appliance, Sensor & Fault Simulation Platform**

Veyra Forge is a modular, tick-deterministic smart-building and micro-grid electrical simulation engine paired with a FastAPI + WebSocket backend, a React + TypeScript control dashboard, a headless CLI, and an MQTT telemetry/control bridge. It models multi-room electrical topologies (mains, panels, MCB breakers, circuits, outlets), 19 realistic appliance plugins, 7 hardware sensor families, controllable actuators, and multi-domain fault injection—while guaranteeing bit-for-bit deterministic replay and `.fhr` state recovery.

![Veyra Forge Dashboard](images/dashboard.png)

---

## Key Capabilities

- **Deterministic Tick Engine**: Seeded RNG and ordered execution pipeline ensure identical outputs across repeated runs and full checkpoint/journal replay.
- **Electrical Topology & Protection Solver**: Models mains feeders, distribution panels, branch circuits, line impedance, voltage drop, phase imbalance, startup surges, and thermal/magnetic MCB tripping.
- **19 Appliance Plugins & 7 Hardware Sensor Families**: Plug-and-play residential and commercial loads (`air_conditioner`, `refrigerator`, `washing_machine`, `electric_geyser`, `induction_cooktop`, etc.) and physical sensor models (`ac_voltage`, `ct_clamp`, `hall_current`, `temp_humidity`, `ambient_light`, `gas_air_quality`, `reed_switch`) with realistic noise, bias, and saturation.
- **Multi-Domain Fault Injection**: Inject and clear live faults across electrical, appliance, sensor, actuator, and infrastructure domains via UI, REST API, CLI, or MQTT.
- **Real-Time Telemetry & Control**: Publishes structured JSON telemetry over MQTT and streams live state/events over WebSockets to the React UI.
- **Verified Reliability**: 20/20 documented edge-case tests passing in **1,455.6 ms** at **933.1 ticks/s** with **0.0000%** analytical electrical error.

---

## Documentation Hub

| Guide | What You'll Find |
| :--- | :--- |
| [Methodology](docs/methodology.md) | Deterministic physics model, electrical solver math, MCB curves, sensor noise modeling, and verification strategy |
| [How It Works](docs/working.md) | End-to-end architecture, tick execution loop, API/WebSocket bridge, persistence (`.fhr`/`.jsonl`), and UI state flow |
| [Commands Guide](docs/commands_guide.md) | Launchers, `vf_cli.py`, REST/WebSocket endpoints, MQTT control commands, and test/stress-test runners |
| [UI Guide](docs/ui_guide.md) | Walkthrough of all 11 web interface pages, live charts, topology graph, and screenshot catalog |
| [MQTT & Telemetry Pipeline](docs/mqtt_pipeline.md) | MQTT topic tree, JSON envelope, broker setup, and the tested HiveMQ -> Telegraf -> InfluxDB 3 -> Grafana path |
| [Faults & Plugins Reference](docs/faults_plugins.md) | Fault domains, breaker protection behavior, 19 appliance plugins, 7 hardware sensors, and custom plugin authoring |
| [Future Work](docs/future_work.md) | Planned enhancements, roadmap, and research directions |
| [Plugin Overview](README_PLUGINS.md) | Quick reference for bundled appliance and hardware sensor modules |
| [Test Suite Master Report](test_results/MASTER_TEST_REPORT.md) | Detailed 20-case verification report and 8 engineering metrics |

---

## Repository Structure

Explore the core directories and entry points directly:

| Path | Description |
| :--- | :--- |
| [veyra_forge/](veyra_forge/) | Core simulation engine (`core/`, `electrical/`, `appliances/`, `sensors/`, `actuators/`, `faults/`, `infrastructure/`, `communication/`, `persistence/`, `terminal/`, `tests/`) |
| [api/](api/) | FastAPI backend (`routes/`, `schemas/`, `services/`, `adapters/`, `websocket/`, `tests/`) |
| [frontend/](frontend/) | React + TypeScript + Vite web application (`src/pages/`, `src/features/`, `src/stores/`, `src/services/`) |
| [config/](config/) | Runtime configuration files ([api.json](config/api.json), [frontend.json](config/frontend.json), [stress_100_rooms.json](config/stress_100_rooms.json)) |
| [scripts/](scripts/) | Environment check, dev launcher, backend launcher, and frontend build helpers |
| [docs/](docs/) | Technical guides and architecture documentation |
| [test_results/](test_results/) | Full 20-case edge test reports (`TC-01`–`TC-20`) and [metrics_summary.json](test_results/metrics_summary.json) |
| [tests_plugins/](tests_plugins/) | Plugin and hardware sensor test suite ([test_plugins_and_sensors.py](tests_plugins/test_plugins_and_sensors.py)) |
| [images/](images/) | Software screenshots and [screenshot naming guide](images/README.md) |
| [api_server.py](api_server.py) | Standalone FastAPI + Uvicorn server entry point |
| [vf_cli.py](vf_cli.py) | Headless command-line interface for simulation control |
| [run_documented_edge_tests.py](run_documented_edge_tests.py) | Automated 20-case documented edge-test runner |
| [testing-100-rooms.py](testing-100-rooms.py) | 100-room high-scale stress-test harness |
| [run.bat](run.bat) / [stop.bat](stop.bat) / [open_terminal.bat](open_terminal.bat) | One-click Windows launchers and CLI shortcut |

---

## How Veyra Forge Works (At a Glance)

Each simulation tick advances deterministically through a fixed pipeline:

1. **Clock & Commands**: The simulation clock advances by `dt` seconds and drains queued commands (from the UI, CLI, REST API, or MQTT) in deterministic order.
2. **Infrastructure & Electrical Solve**: Active rooms, panels, breakers, and circuits compute branch currents, node voltages, line losses, and phase loading. Breakers evaluate thermal/magnetic trip thresholds and isolate overloaded or faulted branches.
3. **Appliances & Actuators**: Each of the 19 appliance models updates its internal thermal/mechanical/electrical state (e.g., compressor cycling, heating curves, startup surges) based on bus voltage and actuator setpoints.
4. **Sensors & Fault Overlay**: Hardware sensor models sample true physical values, apply seeded Gaussian noise, calibration bias, and range saturation, and reflect any active fault injections.
5. **Broadcast & Persistence**: State deltas stream over WebSockets to the frontend, telemetry frames publish to the MQTT broker, and checkpoints (`.fhr`) plus event journals (`.jsonl`) persist to disk for crash recovery and deterministic replay.

![Electrical Topology Graph](images/topology.png)

For the full engine internals and physics equations, see [How It Works](docs/working.md) and [Methodology](docs/methodology.md).

---

## Installation & Quick Start

### Prerequisites

- **Python 3.11+**
- **Node.js 18+** & **npm** (for the React frontend)
- *(Optional)* An **MQTT broker** (e.g., HiveMQ, Mosquitto, or EMQX) for live telemetry export and remote control

### 1. Clone & Set Up Python Environment

```bash
git clone https://github.com/ClusterClassifier/veyra-forge.git
cd veyra-forge

python -m venv .venv
# Windows (PowerShell):
.\.venv\Scripts\Activate.ps1
# Linux / macOS:
source .venv/bin/activate

pip install -r requirements.txt
```

### 2. Install Frontend Dependencies

```bash
cd frontend
npm install
cd ..
```

### 3. Configure Environment Variables

Copy [.env.example](.env.example) to `.env` and set any optional MQTT credentials:

```bash
cp .env.example .env
```

```ini
# Example .env entries for authenticated MQTT brokers
MQTT_USERNAME=veyra_user
MQTT_PASSWORD=your_secure_password
```

### 4. Run the Platform

- **Windows (one-click)**: Double-click [run.bat](run.bat) (launches backend + frontend; use [stop.bat](stop.bat) to shut down and [open_terminal.bat](open_terminal.bat) for the CLI).
- **Cross-platform dev mode**:
  ```bash
  python scripts/check_environment.py
  python scripts/start_dev.py
  ```
- **Manual two-terminal start**:
  ```bash
  # Terminal 1 — FastAPI + WebSocket backend (http://localhost:8000)
  python api_server.py

  # Terminal 2 — React + Vite frontend (http://localhost:5173)
  cd frontend && npm run dev
  ```
- **Headless CLI**:
  ```bash
  python vf_cli.py --help
  ```

---

## Connecting MQTT & Tested Reference Telemetry Pipeline

Veyra Forge includes a built-in MQTT client configured through `MQTTConfig` in your simulation configuration JSON:

```json
"mqtt": {
  "enabled": true,
  "broker_host": "127.0.0.1",
  "broker_port": 1883,
  "client_id": "veyra-forge-sim",
  "qos_telemetry": 0,
  "qos_control": 1,
  "reconnect_backoff_s": 5.0,
  "max_queue_size": 10000,
  "reject_retained_commands": true,
  "username_env": "MQTT_USERNAME",
  "password_env": "MQTT_PASSWORD"
}
```

Telemetry publishes automatically to:
- `simulation/<sim_id>/telemetry/<object_id>/<sensor_id>`
- `simulation/<sim_id>/status/<object_id>`
- `simulation/<sim_id>/events`
- `simulation/<sim_id>/ack/<command_id>`

### Tested Reference Pipeline (MQTT -> Time-Series DB -> Dashboard)

The following end-to-end observability path has been verified with Veyra Forge's live telemetry stream:

```text
Veyra Forge (MQTT Publisher)
    │  simulation/+/telemetry/#  (JSON envelope, QoS 0)
    ▼
HiveMQ Broker (TCP :1883, username/password auth)
    │
    ▼
Telegraf (inputs.mqtt_consumer + json_v2 parser)
    │  measurement_name_path = "payload.measurement_type"
    │  value field           = "payload.value" (float)
    ▼
InfluxDB 3 (HTTP/FlightSQL :8181, Token auth)
    │  Auto-created SQL tables:
    │  voltage, current, power, temperature, humidity,
    │  illuminance, flow, speed, door_state
    ▼
Grafana (InfluxDB SQL / FlightSQL Data Source)
    └─ Real-time multi-panel electrical & environmental dashboards
```

![Grafana Telemetry Dashboard](images/grafana_telemetry.png)

Complete Telegraf `json_v2` mappings, Podman/Docker container notes, InfluxDB 3 FlightSQL configuration, and Grafana SQL query templates are documented in [MQTT & Telemetry Pipeline](docs/mqtt_pipeline.md).

---

## Verification & 20 Edge-Case Test Results

Veyra Forge ships with an automated 20-case edge-test suite ([run_documented_edge_tests.py](run_documented_edge_tests.py)) covering electrical limits, appliance dynamics, sensor/actuator boundaries, and deterministic execution/recovery.

### Run the Test Suite

```bash
python run_documented_edge_tests.py
```

### Headline Engineering Metrics (Verified Run)

| Metric | Verified Result | Validation Scope |
| :--- | :--- | :--- |
| **Overall Pass Rate** | **20 / 20 (100.0%)** | Full suite completed in **1,455.6 ms** |
| **Edge-Case Coverage** | **100.0%** | 20/20 documented boundary scenarios |
| **Deterministic Replay Success** | **100.0%** | 3/3 identical SHA-256 state hashes (`TC-16`) |
| **Electrical Calculation Error** | **0.0000%** | Matched against analytical reference (`TC-01`, `TC-05`) |
| **Fault Detection Latency** | **1 tick** | Immediate phase-loss / protection detection (`TC-04`) |
| **Command Processing Latency** | **50.51 ms** | Live command injection during active run (`TC-18`) |
| **State Recovery Accuracy** | **100.0%** | 6/6 state fields restored from `.fhr` checkpoint (`TC-19`) |
| **Sensor Measurement Error** | **0.0290** | Mean error vs. reference + bias over 200 samples (`TC-12`) |
| **Simulation Throughput** | **933.1 ticks/s** | 200 ticks executed in 0.214 s |

### 20-Case Edge-Test Summary

Full per-case methodology, assertions, and telemetry tables live in [test_results/](test_results/) and the [Master Test Report](test_results/MASTER_TEST_REPORT.md).

| ID | Category | Test Case | Status | Detailed Report |
| :--- | :--- | :--- | :---: | :--- |
| `TC-01` | Electrical | Zero-load circuit baseline | PASS | [View Report](test_results/TC-01_zero_load_circuit.md) |
| `TC-02` | Electrical | Maximum circuit loading & thermal trip | PASS | [View Report](test_results/TC-02_max_circuit_loading.md) |
| `TC-03` | Electrical | Single-phase imbalance handling | PASS | [View Report](test_results/TC-03_single_phase_imbalance.md) |
| `TC-04` | Electrical | Complete phase loss detection | PASS | [View Report](test_results/TC-04_complete_phase_loss.md) |
| `TC-05` | Electrical | Extreme voltage drop calculation | PASS | [View Report](test_results/TC-05_extreme_voltage_drop.md) |
| `TC-06` | Appliances | Appliance startup surge current | PASS | [View Report](test_results/TC-06_appliance_startup_surge.md) |
| `TC-07` | Appliances | Simultaneous multi-appliance startup | PASS | [View Report](test_results/TC-07_simultaneous_startup.md) |
| `TC-08` | Appliances | Thermal & operating boundary conditions | PASS | [View Report](test_results/TC-08_boundary_conditions.md) |
| `TC-09` | Appliances | Appliance disconnection & controlled restart | PASS | [View Report](test_results/TC-09_appliance_disconnection.md) |
| `TC-10` | Appliances | Conflicting concurrent commands | PASS | [View Report](test_results/TC-10_conflicting_commands.md) |
| `TC-11` | Sensors/Actuators | Sensor upper/lower saturation clamping | PASS | [View Report](test_results/TC-11_sensor_saturation.md) |
| `TC-12` | Sensors/Actuators | Sensor Gaussian noise & calibration bias | PASS | [View Report](test_results/TC-12_sensor_noise_calibration.md) |
| `TC-13` | Sensors/Actuators | Sensor sampling-rate mismatch | PASS | [View Report](test_results/TC-13_sensor_sampling_mismatch.md) |
| `TC-14` | Sensors/Actuators | Actuator out-of-range command rejection | PASS | [View Report](test_results/TC-14_actuator_out_of_range.md) |
| `TC-15` | Sensors/Actuators | Sensor failure during active operation | PASS | [View Report](test_results/TC-15_sensor_failure_during_op.md) |
| `TC-16` | Engine/Recovery | Deterministic replay (SHA-256 verification) | PASS | [View Report](test_results/TC-16_deterministic_replay.md) |
| `TC-17` | Engine/Recovery | Pause / resume state continuity | PASS | [View Report](test_results/TC-17_pause_resume_transition.md) |
| `TC-18` | Engine/Recovery | Command injection during live execution | PASS | [View Report](test_results/TC-18_command_during_execution.md) |
| `TC-19` | Engine/Recovery | Save & restore complex state (`.fhr`) | PASS | [View Report](test_results/TC-19_save_restore_complex.md) |
| `TC-20` | Engine/Recovery | Worker subsystem failure isolation | PASS | [View Report](test_results/TC-20_worker_subsystem_failure.md) |

---

## Contributing & License

Contributions, new appliance plugins, and hardware sensor models are welcome. See [Faults & Plugins Reference](docs/faults_plugins.md) and [Future Work](docs/future_work.md) for extension guidelines and open priorities.
