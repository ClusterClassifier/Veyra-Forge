# Veyra Forge — MQTT Topics & Message Protocol Guide

Reference for every MQTT topic that Veyra Forge **publishes to subscribed clients** (outbound) and every topic Veyra Forge **listens on** (inbound), including the versioned JSON envelope schema, QoS, and retain settings.

All topics are namespaced under `simulation/{simulation_id}/...` (e.g., `simulation/SIM-0001/...` or `simulation/SIM-STRESS-25R/...`).

---

## 1. Standard JSON Message Envelope (`schema_version: "1.0"`)

Every outbound and inbound MQTT payload uses the same versioned JSON envelope:

```json
{
  "schema_version": "1.0",
  "simulation_id": "SIM-0001",
  "message_id": "550e8400-e29b-41d4-a716-446655440000",
  "object_id": "R01-C01-A01",
  "object_uuid": "a1b2c3d4-...",
  "tick": 120,
  "sim_time_ms": 12000,
  "wall_time_iso": "2026-12-22T09:30:00.123456+00:00",
  "payload": { }
}
```

---

## 2. Outbound Topics (Published by Veyra Forge to Subscribed Clients)

External MQTT clients should subscribe to these topics to receive live telemetry, events, command acknowledgements, and simulation status.

| Topic Pattern | Default QoS | Retain | What It Sends (`payload`) |
| :--- | :---: | :---: | :--- |
| `simulation/{simulation_id}/telemetry/{object_id}/{sensor_id}` | `qos_telemetry` (`0`) | `false` | Committed sensor readings (`SensorMeasurement.to_telemetry_dict()`): value, unit, quality (`GOOD`/`DEGRADED`/`BAD`), sensor ID, and measurement type. Published on the `mqtt_publish_interval` schedule. |
| `simulation/{simulation_id}/events` | `qos_control` (`1`) | `false` | Committed `SimulationEvent` records (`ev.to_dict()`): MCB trips, fault activations/expirations, manual interventions, topology changes, and lifecycle transitions. `message_id` equals `ev.event_id`. |
| `simulation/{simulation_id}/ack/{command_id}` | `qos_control` (`1`) | `false` | `CommandAcknowledgement` (`ack.to_dict()`) confirming whether an actuator command was accepted, applied, or rejected, including `applied_tick` and target actuator ID. |
| `simulation/{simulation_id}/status/{object_id}` | `qos_control` (`1`) | `true` *(default)* | Snapshot of simulation or entity status (`object_id` defaults to `"simulation"`). Retained on the broker so newly connected subscribers immediately receive the latest state. |

### Recommended Client Wildcard Subscriptions

* **Everything for one simulation:** `simulation/{simulation_id}/#`
* **All sensor telemetry:** `simulation/{simulation_id}/telemetry/+/+`
* **All sensors on one appliance:** `simulation/{simulation_id}/telemetry/R01-C01-A01/+`
* **Only events & status:** `simulation/{simulation_id}/events` and `simulation/{simulation_id}/status/+`
* **Only command ACKs:** `simulation/{simulation_id}/ack/+`

### Example Outbound Telemetry Message

**Topic:** `simulation/SIM-0001/telemetry/R01-C01-A01/R01-C01-A01-S01`

```json
{
  "schema_version": "1.0",
  "simulation_id": "SIM-0001",
  "message_id": "9f8c2a10-...",
  "object_id": "R01-C01-A01",
  "object_uuid": "3c4d5e6f-...",
  "tick": 40,
  "sim_time_ms": 4000,
  "wall_time_iso": "2026-12-22T09:30:04.012000+00:00",
  "payload": {
    "sensor_id": "R01-C01-A01-S01",
    "measurement_type": "POWER",
    "value": 1998.4,
    "unit": "W",
    "quality": "GOOD"
  }
}
```

---

## 3. Inbound Topics (Subscribed by Veyra Forge for Remote Control)

Veyra Forge subscribes to these 6 topics at `qos_control` (default `1`). Inbound messages **must** include `schema_version: "1.0"`, a matching `simulation_id`, a non-empty `message_id`, and a JSON object `payload`.

| Topic Pattern | Route Type | Purpose & Required `payload` Fields |
| :--- | :--- | :--- |
| `simulation/{simulation_id}/actuator/{appliance_id}/{actuator_id}/set` | `actuator_set` | Set an actuator value. Requires `appliance_id` & `actuator_id` matching the topic, `command_id`, and `requested_value` (optional `unit`, `apply_at_tick`). |
| `simulation/{simulation_id}/command/{object_id}` | `object_command` | Protection / MCB control (`mcb.<action>`). Requires `action` (e.g., `open`, `close`, `reset`). |
| `simulation/{simulation_id}/fault/create` | `fault_create` | Schedule or inject a fault (`domain`, `fault_type`, `target`, optional `duration`, `severity`, `parameters`). |
| `simulation/{simulation_id}/fault/remove` | `fault_remove` | Cancel an active/scheduled fault (`fault_id`, optional `reason`). |
| `simulation/{simulation_id}/clock/control` | `clock_control` | Control simulation clock (`action`: e.g., `start`, `pause`, `resume`, `step`, `stop`). |
| `simulation/{simulation_id}/infrastructure/update` | `infra_update` | Queue a controlled topology change (`operation` + operation parameters). |

### Strict Inbound Validation Rules

* **Retained commands rejected:** When `mqtt.reject_retained_commands` is `true` (default), any inbound message with `retain=True` is dropped (`RETAINED_COMMAND_REJECTED`) to prevent stale broker commands from replaying on reconnect.
* **Topic-to-payload consistency:** `simulation_id` (and `appliance_id` / `actuator_id` on `actuator/.../set`) must match the topic path verbatim, or the message is rejected (`TOPIC_PAYLOAD_MISMATCH`).
* **Schema version check:** Only `schema_version: "1.0"` is accepted.

---

## 4. Enabling & Inspecting MQTT

In your config JSON (`defaults.json` or `config/stress_100_rooms.json`), enable the broker connection under `"mqtt"`:

```json
"mqtt": {
  "enabled": true,
  "broker_host": "localhost",
  "broker_port": 1883,
  "client_id": "veyra-forge-backend",
  "qos_telemetry": 0,
  "qos_control": 1,
  "reconnect_backoff_s": 2.0,
  "max_queue_size": 1000,
  "reject_retained_commands": true
}
```

Inspect active connection stats and topics anytime via CLI:

```powershell
python vf_cli.py -c "mqtt status"
python vf_cli.py -c "mqtt topics"
```