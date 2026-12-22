# Simulation Methodology

This document details the mathematical, physical, and software-engineering methodology behind Veyra Forge's deterministic electrical and smart-building simulation engine.

---

## 1. Design Principles

Veyra Forge is built around four core engineering principles:

1. **Bit-for-Bit Determinism**: Given the same initial configuration, random seed, and ordered command/fault stream, two runs produce identical state hashes (verified via SHA-256 in [TC-16](../test_results/TC-16_deterministic_replay.md)).
2. **Discrete-Time Tick Architecture**: All physical subsystems advance in fixed simulation time steps (`dt`, default `1.0 s`), avoiding wall-clock drift and race conditions between asynchronous I/O and physics calculations.
3. **Hierarchical Electrical Modeling**: Power flows strictly from supply mains through distribution panels, protective devices (MCBs/RCDs), and branch circuits down to individual appliances.
4. **Decoupled Observability**: Physics state is never mutated by telemetry consumers. Sensors observe true physical state through explicit noise, bias, and sampling models before publishing to WebSockets or MQTT.

---

## 2. Electrical Network Solver

Each tick, the electrical solver evaluates the building topology graph in bottom-up (load aggregation) and top-down (voltage & protection propagation) passes:

- **Load Aggregation**: Each active appliance reports its instantaneous real power $P$, reactive power $Q$ (or power factor $\cos\phi$), and startup surge multiplier when transitioning from `OFF` to `ON`.
- **Branch Current**: For a single-phase circuit at nominal RMS voltage $V_{\text{nom}}$ and power factor $\text{PF}$:
  $$I = \frac{P}{V \cdot \text{PF}}$$
- **Line Voltage Drop**: Each feeder and branch carries a configured loop resistance $R_{\text{line}}$, yielding a voltage drop:
  $$\Delta V = I \cdot R_{\text{line}}, \qquad V_{\text{load}} = \max(0,\, V_{\text{source}} - \Delta V)$$
- **Phase Imbalance & Phase Loss**: Multi-phase topologies track per-phase loading independently. When a phase loss fault is injected, downstream single-phase branches on that phase drop to `0 V` within **1 tick**, forcing dependent loads offline (`TC-04`).
- **Analytical Accuracy**: Steady-state zero-load and extreme voltage-drop cases are verified against closed-form analytical solutions with **0.0000%** numerical error (`TC-01`, `TC-05`).

---

## 3. Protective Devices & MCB Tripping

Circuit breakers model both **thermal overload** (inverse-time $I^2 t$ heat accumulation) and **magnetic instantaneous trip** (short-circuit / severe surge):

- **Sustained Overload**: When $I > I_{\text{rated}}$, thermal energy accumulates across ticks; once the trip threshold is exceeded, the breaker latches open (`TRIPPED`) and isolates downstream loads (`TC-02`).
- **Inrush & Startup Surges**: Short transient surges (e.g., compressor or motor startup in `TC-06` and `TC-07`) test whether simultaneous inrush currents stay within magnetic trip tolerances or trigger nuisance tripping.
- **Manual Reset**: Tripped breakers remain open until explicitly reset via command, preventing unintended auto-reclosure.

---

## 4. Appliance Physics Models

All 19 appliance plugins inherit a uniform lifecycle (`initialize`, `step`, `apply_command`, `get_state`) and model domain-specific dynamics:

- **Thermal Loads** (`air_conditioner`, `heater`, `electric_geyser`, `refrigerator`, `electric_oven`, `toaster_oven`, `air_fryer`, `electric_fireplace`, `electric_iron`, `electric_kettle`): First-order thermal mass equations with ambient heat loss, thermostat deadband hysteresis, and duty-cycle switching.
- **Motor & Cycle Loads** (`washing_machine`, `clothes_dryer`, `dishwasher`, `pool_pump`, `vacuum_cleaner`, `hair_dryer`): Multi-stage state machines (wash/rinse/spin, startup inrush spikes, variable speed/flow).
- **Resistive & Power-Electronic Loads** (`lighting`, `induction_cooktop`, `microwave_oven`): Dimming/level scaling, discrete power steps, and door-interlock safety states.

---

## 5. Hardware Sensor & Actuator Modeling

Real-world measurement imperfections are modeled explicitly in `veyra_forge/sensors/hardware/`:

- **Seeded Noise & Calibration Bias**: Each sensor draws from a deterministic PRNG stream to apply Gaussian noise $\mathcal{N}(\mu_{\text{bias}}, \sigma^2)$ around the true physical value (`TC-12`, verified mean error `0.0290` over 200 samples).
- **Range Saturation**: Readings exceeding hardware limits clamp cleanly to `[min_range, max_range]` (`TC-11`).
- **Sampling Rate Decimation**: Sensors with slower sampling intervals than the simulation tick emit updates only on their configured cadence (`TC-13`).
- **Actuator Guardrails**: Out-of-range or conflicting actuator commands are validated and rejected deterministically with structured acknowledgments (`TC-10`, `TC-14`).

---

## 6. Fault Injection & Recovery Methodology

- **Fault Overlay Engine**: Active faults are evaluated on every tick without mutating base configuration, allowing clean injection and removal across electrical, appliance, sensor, actuator, and infrastructure domains.
- **Checkpointing (`.fhr`) & Journaling (`.jsonl`)**: Periodic full-state snapshots (`.fhr`) combined with append-only JSONL journals (`commands.jsonl`, `faults.jsonl`, `simulation_events.jsonl`, `infrastructure_events.jsonl`, `interventions.jsonl`) allow exact restoration of complex runtime states (`TC-19`, **100.0%** field recovery accuracy) and isolation of background worker failures (`TC-20`).

---

## 7. Verification Strategy

Every release is validated against the 20-case documented edge-test suite ([run_documented_edge_tests.py](../run_documented_edge_tests.py)) spanning four pillars:

1. **Electrical Limits (`TC-01`–`TC-05`)**: Zero-load, overload trip, phase imbalance, phase loss, extreme voltage drop.
2. **Appliance Dynamics (`TC-06`–`TC-10`)**: Startup surges, simultaneous starts, boundary temperatures, disconnect/restart, command conflicts.
3. **Sensors & Actuators (`TC-11`–`TC-15`)**: Saturation, noise/bias accuracy, sampling mismatch, out-of-range commands, mid-run sensor failure.
4. **Engine & Persistence (`TC-16`–`TC-20`)**: Deterministic SHA-256 replay, pause/resume continuity, live command latency, `.fhr` save/restore, worker fault isolation.

See the [Master Test Report](../test_results/MASTER_TEST_REPORT.md) for complete quantitative results.
