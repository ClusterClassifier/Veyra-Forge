# Veyra Forge — Fault Injection & Management Guide

Complete reference for Veyra Forge's 4 fault domains (`supply`, `circuit`, `appliance`, `sensor`), all 22 supported fault types, parameter validation rules, lifecycle states, and injection examples.

## Fault Lifecycle & Structure

Every fault instance transitions through these `FaultStatus` states:

* `SCHEDULED` — Created for a future `start_tick`, not yet affecting physics or measurements.
* `ACTIVE` — Currently applied at each tick (isolated per domain with its own deterministic RNG stream).
* `EXPIRED` — Automatically ended once `end_tick` / `duration_ticks` elapsed.
* `CANCELLED` — Manually removed early via `fault remove` / API / MQTT.

All faults accept:

* `domain` — `supply`, `circuit`, `appliance`, or `sensor`
* `fault_type` — One of the supported types for that domain (see below)
* `target` — Human ID or UUID matching the domain's allowed entity type
* `start_tick` *(optional)* — Tick to activate (defaults to next tick boundary)
* `duration` *(optional)* — Duration in ticks (`None` = persists until manually removed)
* `severity` *(optional, `0.0..1.0`)* — Fault severity scalar
* `params` *(optional JSON object)* — Fault-specific parameters

---

## 1. Supply Fault Domain (`domain = "supply"`)

* **Allowed Target:** `SUPPLY` entity (e.g., `SUP-01`)
* **Scope:** `SUPPLY`
* **Optional common parameter:** `phases` — list of valid phase names on the supply (e.g., `["L1"]` or `["L2"]`).

| Fault Type | Effect | Parameters & Validation |
| :--- | :--- | :--- |
| `voltage_sag` | Reduces supply voltage by a multiplier | `voltage_multiplier` (default `0.8`, must be `0.0 < m < 1.0`), optional `phases` |
| `voltage_swell` | Raises supply voltage above nominal | `voltage_multiplier` (default `1.15`, must be `1.0 < m <= 1.5`), optional `phases` |
| `total_outage` | Drops supply completely (blackout) | Optional `phases` |
| `phase_loss` | Drops one or more specific phases | `phases` (**required**, e.g., `["L2"]`) |
| `frequency_drift` | Shifts mains frequency away from nominal | Frequency offset/target parameters |
| `intermittent_flicker` | Randomly dips voltage per tick using deterministic RNG | `flicker_prob` (default `0.3`), `min_multiplier` (default `0.75`), `max_multiplier` (default `0.95`) |

---

## 2. Circuit Fault Domain (`domain = "circuit"`)

* **Allowed Targets:** `CIRCUIT`, `CONNECTION` (edge), or `NODE` (e.g., `R01-C01`)
* **Scope:** Resolves automatically to `CIRCUIT`, `EDGE`, or `NODE` based on target entity type.

| Fault Type | Effect | Parameters & Validation |
| :--- | :--- | :--- |
| `short_circuit` | Injects a low-resistance short, spiking current and triggering MCB magnetic/thermal trip | `fault_resistance_ohm` (default `0.1`, must be `> 0`) |
| `open_circuit` | Breaks continuity on the circuit/edge, de-energizing downstream loads | *(none required)* |
| `high_resistance_connection` | Simulates a loose/corroded terminal causing voltage drop and heating | `added_resistance_ohm` (default `2.0`, must be `> 0`) |
| `sustained_overload_shunt` | Adds extra shunt load current to push the circuit into thermal overload | Shunt current/power parameters |

---

## 3. Appliance Fault Domain (`domain = "appliance"`)

* **Allowed Target:** `APPLIANCE` entity (e.g., `R01-C01-A01`)
* **Scope:** `APPLIANCE`

| Fault Type | Effect | Parameters & Validation |
| :--- | :--- | :--- |
| `efficiency_degradation` | Reduces useful thermal/mechanical output for the same electrical input | `efficiency_multiplier` (default `0.5`, must be `0.0 < m < 1.0`) |
| `stuck_actuator` | Locks an appliance actuator at its current state, ignoring commands | Optional actuator role/target parameters |
| `internal_short` | Internal low-resistance winding/element short inside the appliance | `fault_resistance_ohm` (default `0.2`, must be `> 0`) |
| `internal_open` | Open internal circuit/blown element (0 A draw even when switched ON) | *(none required)* |
| `mechanical_jam` | Locked rotor / stalled motor condition | Severity / current multiplier parameters |
| `insulation_leak` | Increases thermal heat loss (e.g., failed fridge/geyser/oven insulation) | `conductance_multiplier` (default `2.0`, must be `> 1.0`) |

---

## 4. Sensor Fault Domain (`domain = "sensor"`)

* **Allowed Target:** `SENSOR` entity (e.g., `R01-C01-A01-S01`)
* **Scope:** `SENSOR`
* **Isolation:** Sensor faults distort only the sensor's reported measurements (`SensorMeasurement`); they never corrupt true underlying physical state.

| Fault Type | Effect | Parameters & Validation |
| :--- | :--- | :--- |
| `stuck_at` | Freezes sensor output at a fixed value | Stuck value parameter |
| `bias_offset` | Adds a constant offset to every reading | Offset value parameter |
| `drift` | Adds linear time-growing drift (`drift_per_second * elapsed_s`) | `drift_per_second` (default `0.05`) |
| `noise_spike` | Injects random spikes and/or extra Gaussian noise | `spike_probability` (default `0.25`), `spike_magnitude` (default `5.0`), `extra_std_dev` (default `0.0`) |
| `dropout` | Drops readings / marks measurement quality degraded or bad | Dropout parameters |
| `scale_error` | Multiplies readings by an erroneous gain factor | Scale factor parameter |

---

## How to Inject, Inspect & Remove Faults

### Via Live Terminal / Headless CLI (`vf_cli.py`)

```text
# 1. Create a 50-tick 20% voltage sag on SUP-01
fault create supply voltage_sag --target SUP-01 --duration 50 --params '{"voltage_multiplier": 0.8}'

# 2. Create a short circuit on circuit R01-C01
fault create circuit short_circuit --target R01-C01 --duration 20 --params '{"fault_resistance_ohm": 0.1}'

# 3. Degrade an appliance's efficiency by 50%
fault create appliance efficiency_degradation --target R01-C01-A01 --params '{"efficiency_multiplier": 0.5}'

# 4. Inject drift on a sensor
fault create sensor drift --target R01-C01-A01-S01 --params '{"drift_per_second": 0.1}'

# 5. List, inspect, and remove faults
fault list --status ACTIVE
fault show FLT-0001
fault remove FLT-0001 --reason "test complete"
```

### Via REST API (`POST /api/v1/faults`)

```json
{
  "domain": "supply",
  "fault_type": "voltage_sag",
  "target_id": "SUP-01",
  "duration_ticks": 50,
  "severity": 0.5,
  "parameters": {
    "voltage_multiplier": 0.8
  }
}
```

* **Catalog endpoint:** `GET /api/v1/faults/catalog`
* **Remove endpoint:** `POST /api/v1/faults/{fault_id}/remove` with `{"reason": "..."}`