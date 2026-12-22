# Future Work & Roadmap

Veyra Forge already delivers a deterministic, high-throughput simulation core with 19 appliances, 7 hardware sensors, full API/UI control, and MQTT telemetry. The roadmap below outlines planned architectural, physical, and ecosystem extensions.

---

## 1. Electrical & Energy Modeling

- **Harmonics & Power Quality**: Extend the electrical solver beyond fundamental RMS quantities to model Total Harmonic Distortion (THD), neutral current harmonics, and voltage sags/swells.
- **Distributed Energy Resources (DER)**: Add native plugins for rooftop solar PV inverters, home battery storage (BESS) with state-of-charge curves, and bidirectional EV chargers (V2G/V2H).
- **Dynamic Tariff & Demand-Response Engine**: Introduce time-of-use (ToU) pricing schedules and automated load-shedding signals so control algorithms can benchmark cost savings.
- **Three-Phase Unbalanced Network Solver**: Full complex-impedance matrix solver for multi-building micro-grids and feeder-level transformer loading.

---

## 2. Smart-Building & IoT Ecosystem

- **Additional Protocol Bridges**: Alongside MQTT, add optional adapters for **Modbus TCP**, **BACnet/IP**, and **OPC UA** to integrate with industrial BMS and PLC testbeds.
- **Occupancy & Weather Profiles**: Couple room ambient temperatures, solar irradiance, and appliance usage schedules to real or synthetic weather/occupancy time-series datasets.
- **Hardware-in-the-Loop (HIL)**: Support bidirectional real-time synchronization where external microcontrollers (ESP32, Raspberry Pi) read simulated sensors and drive virtual actuators over MQTT.

---

## 3. Observability, Analytics & AI

- **Pre-Built Grafana Dashboard Provisioning**: Ship versioned JSON dashboards and Telegraf/InfluxDB 3 Docker/Podman Compose stacks for single-command observability deployment.
- **Anomaly Detection & Fault Forecasting**: Export labeled fault-injection datasets (normal vs. overload, phase-loss, sensor-drift, and short-circuit regimes) directly to Parquet/CSV for training ML fault-detection models.
- **Automated Regression Benchmarking**: Integrate `run_documented_edge_tests.py` and `testing-100-rooms.py` into GitHub Actions CI with throughput and numerical-accuracy trend gates.

---

## 4. Platform & Developer Experience

- **Visual Topology Editor**: Drag-and-drop room, panel, breaker, and appliance wiring directly inside the `Infrastructure` UI page with live JSON export.
- **Multi-Simulation Workspace**: Run and compare multiple isolated simulations side by side (e.g., baseline vs. fault-injected scenario) from the `Projects` page.
- **Plugin SDK & CLI Generator**: Add `vf_cli.py plugin init <name>` scaffolding to generate boilerplate appliance or sensor plugins with unit tests automatically.
- **Containerized Full-Stack Deployment**: Provide production `Dockerfile` and `compose.yaml` definitions bundling the FastAPI backend, built React frontend, and optional MQTT broker.
