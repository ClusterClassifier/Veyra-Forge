# Veyra Forge — Live Terminal & CLI Command Reference

Complete reference of all commands supported by Veyra Forge's live terminal, the **In-UI Terminal** (`/terminal`), the **Headless CLI** (`vf_cli.py`), and `POST /api/v1/commands/raw`.

## Usage & Conventions

* **Aliases:** `?` → `help`, `q` / `exit` / `quit` → `shutdown` (note: in `vf_cli.py`, `exit` / `quit` only close the CLI client without stopping the backend).
* **Comments & Blank Lines:** Lines starting with `#` are ignored (useful in `--file` batch scripts).
* **JSON Envelope Mode:** Any input starting with `{` is parsed as a structured JSON command envelope: `{"command": "<key>", "args": {...}}`.
* **Restricted over Web API:** `shutdown`, `mode`, `events.watch`, and `events.unwatch` are blocked by `CommandService` via HTTP for safety; use `stop_veyra_forge.bat` to stop the backend process or the WebSocket (`/ws/events`) for live events.
* **Execution Classes:**
  * `READ_ONLY` — Safe inspection; never mutates simulation state.
  * `TICK_BOUNDARY_MUTATION` — Queued and applied deterministically at the next tick boundary.
  * `CONTROLLED_RESTART` — Pauses, updates topology/registry, validates, and resumes cleanly.
  * `PROCESS_LIFECYCLE` — Affects runtime logging, MQTT, terminal mode, or process exit.

---

## 1. Clock & Simulation Lifecycle

| Command | Syntax | Purpose | Execution Class |
| :--- | :--- | :--- | :--- |
| `start` | `start` | Start simulation from `READY`/`STOPPED` | `TICK_BOUNDARY_MUTATION` |
| `pause` | `pause` | Pause simulation-time progression | `TICK_BOUNDARY_MUTATION` |
| `resume` | `resume` | Resume simulation from `PAUSED` | `TICK_BOUNDARY_MUTATION` |
| `step` | `step [count=1]` | Execute `count` complete tick transactions while `PAUSED` (e.g., `step 5`) | `TICK_BOUNDARY_MUTATION` |
| `stop` | `stop` | Stop active simulation run cleanly | `TICK_BOUNDARY_MUTATION` |
| `shutdown` | `shutdown [--no-checkpoint]` | Graceful process shutdown *(restricted on Web API)* | `PROCESS_LIFECYCLE` |
| `speed.set` | `speed set <multiplier>` | Set real-time speed multiplier (e.g., `speed set 5.0`) | `TICK_BOUNDARY_MUTATION` |
| `speed.up` | `speed up [factor]` | Increase speed multiplier (default factor `2.0`) | `TICK_BOUNDARY_MUTATION` |
| `speed.down` | `speed down [factor]` | Decrease speed multiplier (default factor `2.0`) | `TICK_BOUNDARY_MUTATION` |
| `clock.show` | `clock show` | Display clock tick, sim time, duration, speed, and state | `READ_ONLY` |
| `clock.set-tick` | `clock set-tick <ms>` | Reconfigure base tick duration in ms (requires `PAUSED`/`STOPPED`) | `TICK_BOUNDARY_MUTATION` |
| `status` | `status` | High-level simulation status summary | `READ_ONLY` |

---

## 2. Subsystem Scheduler

| Command | Syntax | Purpose | Execution Class |
| :--- | :--- | :--- | :--- |
| `sched.list` | `sched list` | List all scheduled components and intervals | `READ_ONLY` |
| `sched.set` | `sched set <component_id> <interval_ticks> [--phase <offset>]` | Queue an interval change at the next tick boundary | `TICK_BOUNDARY_MUTATION` |
| `sched.enable` | `sched enable <component_id>` | Enable a scheduled component | `TICK_BOUNDARY_MUTATION` |
| `sched.disable` | `sched disable <component_id>` | Disable a scheduled component | `TICK_BOUNDARY_MUTATION` |

---

## 3. Infrastructure & Topology Lifecycle

| Command | Syntax | Purpose | Execution Class |
| :--- | :--- | :--- | :--- |
| `infra.list` | `infra list [rooms\|circuits\|dbs\|mcbs\|nodes\|edges\|appliances]` | List registered infrastructure objects | `READ_ONLY` |
| `infra.show` | `infra show <id_or_uuid\|graph>` | Inspect a single entity or the full electrical graph | `READ_ONLY` |
| `infra.validate` | `infra validate` | Run a non-mutating topology and registry integrity check | `READ_ONLY` |
| `infra.add_room` | `infra add room --name <name> [--temp <c>] [--ambient <c>]` | Add a room via controlled restart | `CONTROLLED_RESTART` |
| `infra.add_db` | `infra add db --name <name> --phase <1p\|3p> [--parent <db_id>]` | Add a distribution board via controlled restart | `CONTROLLED_RESTART` |
| `infra.add_circuit` | `infra add circuit --room <room_id> --db <db_id> --phase <phase> --mcb-rating <amps> [--curve <B\|C\|D>]` | Add a circuit and MCB via controlled restart | `CONTROLLED_RESTART` |
| `infra.add_appliance` | `infra add appliance --type <plugin_type> --circuit <circuit_id> [--params <json>]` | Add an appliance via controlled restart | `CONTROLLED_RESTART` |
| `infra.add_sensor` | `infra add sensor --parent <id> --type <sensor_type> --interval <ticks> [--profile <json>]` | Add a sensor via controlled restart | `CONTROLLED_RESTART` |
| `infra.add_actuator` | `infra add actuator --parent <appliance_id> --type <actuator_type> [--config <json>]` | Add an actuator via controlled restart | `CONTROLLED_RESTART` |
| `infra.remove` | `infra remove <id_or_uuid> [--cascade]` | Remove an entity via controlled restart (retires human ID) | `CONTROLLED_RESTART` |
| `infra.move` | `infra move <appliance_id> --circuit <new_circuit_id>` | Relocate an appliance to another circuit (preserves UUID) | `CONTROLLED_RESTART` |

---

## 4. Electrical Network & MCB Protection

| Command | Syntax | Purpose | Execution Class |
| :--- | :--- | :--- | :--- |
| `elec.status` | `elec status` | Supply, DB loads, and solver convergence summary | `READ_ONLY` |
| `elec.supply` | `elec supply` | Inspect effective supply state and active supply faults | `READ_ONLY` |
| `elec.circuit` | `elec circuit <circuit_id>` | Detailed circuit RMS currents and power | `READ_ONLY` |
| `elec.node` | `elec node <node_id>` | Detailed node RMS voltages and energization | `READ_ONLY` |
| `elec.edge` | `elec edge <edge_id>` | Detailed edge RMS currents and voltage drops | `READ_ONLY` |
| `mcb.list` | `mcb list` | List all MCBs, states, thermal load %, and trip counts | `READ_ONLY` |
| `mcb.open` | `mcb open <mcb_id>` | Manually open an MCB at the next tick boundary | `TICK_BOUNDARY_MUTATION` |
| `mcb.close` | `mcb close <mcb_id>` | Manually close a `MANUALLY_OPEN` MCB | `TICK_BOUNDARY_MUTATION` |
| `mcb.reset` | `mcb reset <mcb_id>` | Reset a `TRIPPED` MCB after thermal cooldown | `TICK_BOUNDARY_MUTATION` |

---

## 5. Appliances, Sensors & Actuators

| Command | Syntax | Purpose | Execution Class |
| :--- | :--- | :--- | :--- |
| `appliance.plugins` | `appliance plugins` | List registered appliance plugin types and versions | `READ_ONLY` |
| `appliance.list` | `appliance list [--room <room_id>] [--circuit <circuit_id>]` | List active appliances | `READ_ONLY` |
| `appliance.inspect` | `appliance inspect <appliance_id>` | Inspect appliance state, electricals, sensors, and actuators | `READ_ONLY` |
| `sensor.list` | `sensor list [--parent <id>]` | List registered sensors and latest values | `READ_ONLY` |
| `sensor.read` | `sensor read <sensor_id>` | Show latest retained measurement and quality | `READ_ONLY` |
| `actuator.list` | `actuator list [--appliance <appliance_id>]` | List registered actuators and current/target states | `READ_ONLY` |
| `actuator.set` | `actuator set <appliance_id> <actuator_id> <value> [--unit <u>] [--at-tick <tick>]` | Issue standard actuator command applied at tick boundary | `TICK_BOUNDARY_MUTATION` |

**Example:**

```text
actuator set R01-C01-A01 heating_element 1.0
```

---

## 6. Live Manual Interventions

| Command | Syntax | Purpose | Execution Class |
| :--- | :--- | :--- | :--- |
| `intervene.room` | `intervene room <room_id> <param> <value> [--at-tick <tick>]` | Logged manual override of room environment state | `TICK_BOUNDARY_MUTATION` |
| `intervene.appliance` | `intervene appliance <appliance_id> <param> <value> [--at-tick <tick>]` | Logged manual override of appliance internal state | `TICK_BOUNDARY_MUTATION` |
| `intervene.actuator` | `intervene actuator <appliance_id> <actuator_id> <value> [--at-tick <tick>]` | Logged immediate physical actuator override | `TICK_BOUNDARY_MUTATION` |
| `intervene.supply` | `intervene supply <param> <value> [--at-tick <tick>]` | Logged supply parameter override | `TICK_BOUNDARY_MUTATION` |

**Example:**

```text
intervene room R01 temperature_c 35.0
```

---

## 7. Fault Management

| Command | Syntax | Purpose | Execution Class |
| :--- | :--- | :--- | :--- |
| `fault.list` | `fault list [--status <s>] [--domain <d>] [--target <id>]` | List faults across all domains | `READ_ONLY` |
| `fault.show` | `fault show <fault_id>` | Show full fault metadata and parameters | `READ_ONLY` |
| `fault.create` | `fault create <domain> <fault_type> --target <id> [--start-tick <t>] [--duration <n>] [--severity <0..1>] [--params <json>]` | Create and schedule a fault | `TICK_BOUNDARY_MUTATION` |
| `fault.remove` | `fault remove <fault_id> [--reason <text>]` | Cancel an active or scheduled fault | `TICK_BOUNDARY_MUTATION` |

**Example:**

```text
fault create supply voltage_sag --target SUP-01 --duration 50 --params '{"voltage_multiplier": 0.8}'
```

---

## 8. Room Environmental Inspection

| Command | Syntax | Purpose | Execution Class |
| :--- | :--- | :--- | :--- |
| `room.list` | `room list` | List rooms and environmental states | `READ_ONLY` |
| `room.inspect` | `room inspect <room_id>` | Inspect detailed room thermal state | `READ_ONLY` |

---

## 9. MQTT Adapter Control & Inspection

| Command | Syntax | Purpose | Execution Class |
| :--- | :--- | :--- | :--- |
| `mqtt.status` | `mqtt status` | Inspect MQTT broker connection and queue stats | `READ_ONLY` |
| `mqtt.reconnect` | `mqtt reconnect` | Trigger a controlled broker reconnect | `PROCESS_LIFECYCLE` |
| `mqtt.topics` | `mqtt topics` | List active MQTT topic hierarchy | `READ_ONLY` |

---

## 10. Persistence, Checkpoints, Journal & Replay

| Command | Syntax | Purpose | Execution Class |
| :--- | :--- | :--- | :--- |
| `save` | `save <path.fhr>` | Save an immutable `.fhr` project archive | `TICK_BOUNDARY_MUTATION` |
| `restore` | `restore <path.fhr>` | Validate and atomically restore a `.fhr` archive | `TICK_BOUNDARY_MUTATION` |
| `checkpoint.now` | `checkpoint now` | Trigger an immediate atomic recovery checkpoint | `TICK_BOUNDARY_MUTATION` |
| `checkpoint.list` | `checkpoint list` | List retained verified checkpoints | `READ_ONLY` |
| `checkpoint.config` | `checkpoint config [--interval-ticks <n>] [--max-retained <n>]` | Update checkpoint interval or retention count | `TICK_BOUNDARY_MUTATION` |
| `journal.tail` | `journal tail [count=20] [--category <cat>]` | Display recent event journal records | `READ_ONLY` |
| `replay.verify` | `replay verify <path.fhr> [--until-tick <t>]` | Verify archive integrity and replay compatibility | `READ_ONLY` |

---

## 11. Diagnostics, Seeds, Mode & Help

| Command | Syntax | Purpose | Execution Class |
| :--- | :--- | :--- | :--- |
| `health` | `health` | Show thread health, tick metrics, and queue depths | `READ_ONLY` |
| `seed.show` | `seed show` | Show master seed, RNG algorithm, and active streams | `READ_ONLY` |
| `logs.level` | `logs level <DEBUG\|INFO\|WARNING\|ERROR>` | Change runtime logging verbosity | `PROCESS_LIFECYCLE` |
| `logs.tail` | `logs tail [count=20]` | Display recent structured log entries | `READ_ONLY` |
| `events.watch` | `events watch [--filter <category>]` | Enable live async event notifications *(restricted on Web API)* | `PROCESS_LIFECYCLE` |
| `events.unwatch` | `events unwatch` | Disable live async event notifications *(restricted on Web API)* | `PROCESS_LIFECYCLE` |
| `mode` | `mode <human\|json>` | Switch terminal output format *(restricted on Web API)* | `PROCESS_LIFECYCLE` |
| `help` | `help [command]` | Display command usage and help | `PROCESS_LIFECYCLE` |