# MQTT & Tested Reference Telemetry Pipeline

Veyra Forge publishes live sensor telemetry, object status, events, and command acknowledgments over MQTT, and accepts remote control commands on subscribed topics.

---

## 1. Configuring MQTT in Veyra Forge

Add or enable the `mqtt` block in your simulation configuration JSON:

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

Set `MQTT_USERNAME` and `MQTT_PASSWORD` in `.env` (or your shell environment) when connecting to an authenticated broker. Keep `reject_retained_commands: true` in production to prevent stale broker-retained commands from re-executing on reconnect.

---

## 2. MQTT Topic Schema

### Outbound (Published by Veyra Forge)

| Topic Pattern | QoS | Payload Purpose |
| :--- | :---: | :--- |
| `simulation/<sim_id>/telemetry/<object_id>/<sensor_id>` | `0` | Periodic sensor reading with measurement type, value, unit, and tick |
| `simulation/<sim_id>/status/<object_id>` | `0` | Appliance, breaker, or subsystem status updates |
| `simulation/<sim_id>/events` | `1` | Protection trips, fault lifecycle, and simulation state transitions |
| `simulation/<sim_id>/ack/<command_id>` | `1` | Deterministic acceptance/rejection result for inbound commands |

### Inbound (Subscribed by Veyra Forge)

| Topic Pattern | Purpose |
| :--- | :--- |
| `simulation/<sim_id>/command/+` | General simulation or appliance commands |
| `simulation/<sim_id>/actuator/+/+/set` | Direct actuator setpoint updates |
| `simulation/<sim_id>/fault/create` | Inject a fault payload into the running simulation |
| `simulation/<sim_id>/fault/remove` | Clear an active fault by ID |
| `simulation/<sim_id>/clock/control` | Pause, resume, step, or change simulation speed |
| `simulation/<sim_id>/infrastructure/update` | Runtime infrastructure/breaker operations (e.g., breaker reset) |

### Telemetry JSON Envelope

```json
{
  "sim_id": "SIM-0001",
  "tick": 1240,
  "timestamp": "2026-12-22T17:41:25.584482Z",
  "object_id": "kitchen_fridge_1",
  "sensor_id": "ct_clamp_01",
  "payload": {
    "measurement_type": "current",
    "value": 1.42,
    "unit": "A"
  }
}
```

---

## 3. Tested Reference Telemetry Pipeline

The following self-hosted observability stack has been verified end to end with Veyra Forge (running containers via Podman or Docker):

```text
Veyra Forge  ──(MQTT :1883)──>  HiveMQ  ──>  Telegraf (json_v2)  ──(HTTP :8181)──>  InfluxDB 3  ──(FlightSQL :8181)──>  Grafana
```

![Grafana Telemetry Dashboard](images/grafana_telemetry.png)

### Step A — Telegraf Configuration (`telegraf.conf`)

Use Telegraf's `inputs.mqtt_consumer` with the `json_v2` parser so each `payload.measurement_type` routes cleanly into its own InfluxDB 3 table while keeping `payload.value` typed properly:

```toml
[[inputs.mqtt_consumer]]
  servers = ["tcp://<broker-host>:1883"]
  topics = ["simulation/+/telemetry/#"]
  username = "${MQTT_USERNAME}"
  password = "${MQTT_PASSWORD}"
  qos = 0
  data_format = "json_v2"

  [[inputs.mqtt_consumer.json_v2]]
    measurement_name_path = "payload.measurement_type"

    [[inputs.mqtt_consumer.json_v2.tag]]
      path = "sim_id"
    [[inputs.mqtt_consumer.json_v2.tag]]
      path = "object_id"
    [[inputs.mqtt_consumer.json_v2.tag]]
      path = "sensor_id"
    [[inputs.mqtt_consumer.json_v2.tag]]
      path = "payload.unit"
      rename = "unit"

    [[inputs.mqtt_consumer.json_v2.field]]
      path = "payload.value"
      rename = "value"
      type = "float"
      optional = true

[[outputs.influxdb_v2]]
  urls = ["http://<influxdb3-host>:8181"]
  token = "${INFLUXDB_TOKEN}"
  organization = ""
  bucket = "enersense"
```

> **Note on boolean sensors**: `door_state` emits boolean values (`true`/`false`), which InfluxDB 3 stores in its own `door_state` table (`value: boolean`), while numeric sensors (`voltage`, `current`, `power`, `temperature`, `humidity`, `illuminance`, `flow`, `speed`) store `value: float`.

### Step B — Auto-Created InfluxDB 3 Tables

Once data flows, InfluxDB 3 automatically creates one SQL table per `measurement_type`:

| Table (`measurement`) | Value Column Type | Typical Source Sensors |
| :--- | :--- | :--- |
| `voltage` | `float` | `ac_voltage` |
| `current` | `float` | `ct_clamp`, `hall_current` |
| `power` | `float` | Computed branch/appliance wattage |
| `temperature` | `float` | `temp_humidity`, thermal appliances |
| `humidity` | `float` | `temp_humidity` |
| `illuminance` | `float` | `ambient_light` |
| `flow` | `float` | `pool_pump`, water/air flow sensors |
| `speed` | `float` | Motor/fan speed telemetry |
| `door_state` | `boolean` | `reed_switch`, fridge/oven door interlocks |

### Step C — Connecting Self-Hosted Grafana to InfluxDB 3

1. In Grafana, go to **Connections -> Data sources -> Add data source -> InfluxDB**.
2. Set **Query Language** to **SQL** (uses Arrow FlightSQL on port `8181`).
3. Set **Host** to `<influxdb3-ipv4>:8181` (avoid IPv6 link-local `fe80::` addresses).
4. Set **Database** to your database name (e.g., `enersense`).
5. Paste your InfluxDB 3 admin/read token into **Token** (leave username empty).
6. For local non-TLS LAN instances, toggle **Insecure Connection (skip TLS)** so FlightSQL does not attempt a TLS handshake on plain HTTP/gRPC.
7. Enable dashboard auto-refresh (e.g., `5s`) in the top-right time picker and customize Y-axis min/max bounds under **Standard options -> Min / Max**.

### Sample Grafana SQL Query

```sql
SELECT
  time,
  object_id,
  value
FROM power
WHERE time >= $__timeFrom AND time <= $__timeTo
ORDER BY time ASC
```
