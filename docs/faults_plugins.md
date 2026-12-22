# Faults & Plugins Reference

Veyra Forge separates its simulation core from domain behaviors through modular appliance plugins, physical hardware sensor models, and a multi-domain fault injection engine.

---

## 1. Fault Injection Domains (`veyra_forge/faults/`)

Faults can be injected via the **Faults** UI page, `POST /api/faults`, `vf_cli.py`, or MQTT (`simulation/<sim_id>/fault/create`).

| Domain | Typical Fault Modes | Observable Effect |
| :--- | :--- | :--- |
| **Electrical** | `phase_loss`, `voltage_sag`, `voltage_swell`, `short_circuit`, `overload`, `high_line_resistance` | Drops phase voltage to `0 V` within 1 tick, increases voltage drop, or trips thermal/magnetic MCBs |
| **Appliance** | `stuck_on`, `stuck_off`, `power_spike`, `thermal_runaway`, `disconnect` | Overrides load power/thermal behavior or simulates sudden load loss |
| **Sensor** | `sensor_failure`, `stuck_value`, `bias_drift`, `high_noise`, `saturation` | Freezes readings, injects calibration drift, or drops telemetry availability |
| **Actuator** | `jammed`, `command_ignored`, `delayed_response` | Prevents setpoint changes or returns deterministic rejection ACKs |
| **Infrastructure** | `breaker_stuck_open`, `panel_outage`, `worker_degradation` | Isolates downstream circuits or exercises subsystem fault isolation (`TC-20`) |

---

## 2. Bundled Appliance Plugins (`veyra_forge/appliances/`)

Veyra Forge ships with **19 appliance plugins**:

| Category | Appliance Plugins |
| :--- | :--- |
| **HVAC & Climate** | `air_conditioner`, `heater`, `electric_fireplace`, `electric_geyser` |
| **Kitchen & Cooking** | `refrigerator`, `induction_cooktop`, `electric_oven`, `microwave_oven`, `toaster_oven`, `air_fryer`, `electric_kettle`, `dishwasher` |
| **Laundry & Home Care** | `washing_machine`, `clothes_dryer`, `electric_iron`, `vacuum_cleaner`, `hair_dryer` |
| **Lighting & Utility** | `lighting`, `pool_pump` |

Each plugin directory encapsulates its own state schema, physics step equation, startup surge profile, and command handlers.

---

## 3. Bundled Hardware Sensor Families (`veyra_forge/sensors/hardware/`)

Veyra Forge ships with **7 physical sensor models**:

| Module | Physical Quantity | Output Measurement Type |
| :--- | :--- | :--- |
| `ac_voltage` | RMS line/load voltage | `voltage` (V) |
| `ct_clamp` | Non-invasive AC current | `current` (A) |
| `hall_current` | Hall-effect branch/appliance current | `current` (A) |
| `temp_humidity` | Ambient / appliance temperature & RH | `temperature` (°C), `humidity` (%) |
| `ambient_light` | Room illuminance | `illuminance` (lux) |
| `gas_air_quality` | Air quality / gas concentration | `gas_ppm` / air-quality index |
| `reed_switch` | Magnetic door/interlock state | `door_state` (boolean) |

---

## 4. Adding a Custom Appliance or Sensor Plugin

1. **Create the plugin folder** under `veyra_forge/appliances/<your_appliance>/` (or a module under `veyra_forge/sensors/hardware/`).
2. **Implement the base interface**: subclass the base appliance/sensor class, define its configuration schema, deterministic `step(dt, context)` logic, and supported commands.
3. **Register the plugin**: expose it in the plugin registry so both `vf_cli.py`, the FastAPI `/api/appliances` routes, and the React `AppliancePluginForm.tsx` discover it automatically.
4. **Add verification tests**: add unit and edge-case tests to `tests_plugins/test_plugins_and_sensors.py` and run:
   ```bash
   pytest tests_plugins/test_plugins_and_sensors.py -v
   ```

See [README_PLUGINS.md](../README_PLUGINS.md) for the bundled plugin catalog.
