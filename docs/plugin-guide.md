# Veyra Forge — Adding Plugins, Sensors, Actuators & Rooms

Everything in Veyra Forge is auto-discovered by folder convention, so you don't need to edit `registry.py` or core engine files to add a new appliance plugin, hardware sensor, or room.

## 1. Add a New Appliance Plugin (with Actuators & Sensors)

Create a new folder under `veyra_forge/appliances/<plugin_name>/` with an empty `__init__.py` and a `model.py`. `AppliancePluginRegistry.discover_builtin_plugins()` automatically imports every non-underscore subfolder's `model.py` and registers any `BaseAppliance` subclass it finds.

```text
veyra_forge/
  appliances/
    smart_humidifier/
      __init__.py
      model.py
```

### Minimal `model.py` template

```python
from typing import Any
from veyra_forge.actuators.base import ActuatorConfig, ActuatorType
from veyra_forge.appliances.base import ActuatorSpec, BaseAppliance, SensorSpec
from veyra_forge.electrical.loads import ElectricalLoadDemand, LoadModelType, TerminalElectricalCondition
from veyra_forge.infrastructure.rooms import RoomEnvironmentReadView, RoomThermalEffect
from veyra_forge.sensors.profiles import SensorProfileConfig


class SmartHumidifier(BaseAppliance):
    PLUGIN_TYPE = "smart_humidifier"   # Unique ID used in configs & API
    MODEL_VERSION = "1.0.0"

    @classmethod
    def get_config_schema(cls) -> dict[str, dict[str, Any]]:
        return {
            "rated_power_w": {"type": "float", "default": 45.0, "min": 5.0, "max": 500.0},
            "mist_rate_pct_per_s": {"type": "float", "default": 0.02, "min": 0.0, "max": 0.5},
        }

    # 1. Declare Actuators (controllable elements)
    @classmethod
    def get_actuator_definitions(cls) -> list[ActuatorSpec]:
        return [
            ActuatorSpec(
                role_name="power",
                config=ActuatorConfig(
                    actuator_type=ActuatorType.RELAY_SWITCH,
                    initial_value=0.0,
                ),
            ),
            ActuatorSpec(
                role_name="mist_level",
                config=ActuatorConfig(
                    actuator_type=ActuatorType.CONTINUOUS_LEVEL,
                    unit="fraction",
                    min_value=0.0,
                    max_value=1.0,
                    max_ramp_rate_per_sec=0.5,
                    initial_value=0.5,
                ),
            ),
        ]

    # 2. Declare Sensors (measured values)
    @classmethod
    def get_sensor_definitions(cls) -> list[SensorSpec]:
        return [
            SensorSpec(
                role_name="power_meter",
                measurement_type="POWER",
                measurement_key="active_power_w",
                unit="W",
                sampling_interval_ticks=1,
                profile_config=SensorProfileConfig(
                    min_range=0.0, max_range=500.0, resolution=0.1, noise_std_dev=0.5
                ),
            ),
            SensorSpec(
                role_name="water_level",
                measurement_type="LEVEL",
                measurement_key="water_level_pct",
                unit="%",
                sampling_interval_ticks=5,
                profile_config=SensorProfileConfig(min_range=0.0, max_range=100.0, resolution=1.0),
            ),
        ]

    def initialize_state(self, config: dict[str, Any]) -> None:
        self.internal_state = {"water_level_pct": 100.0, "active_power_w": 0.0}

    def compute_electrical_load(self, active_faults: list[Any]) -> ElectricalLoadDemand:
        on = float(self.actuators["power"].state.current_value) > 0.5 if "power" in self.actuators else False
        level = float(self.actuators["mist_level"].state.current_value) if "mist_level" in self.actuators else 0.0
        has_water = self.internal_state["water_level_pct"] > 0.0
        watts = float(self.operating_params.get("rated_power_w", 45.0)) * level if (on and has_water) else 0.0

        return ElectricalLoadDemand(
            appliance_uuid=self.identity.uuid,
            terminal_node_uuid=self.terminal_node_uuid,
            phase_config=self.phase_config,
            load_type=LoadModelType.CONSTANT_POWER if watts > 0 else LoadModelType.OFF_OPEN,
            active_power_w=watts,
            power_factor=0.95,
        )

    def step_physics(
        self,
        dt_seconds: float,
        electrical_cond: TerminalElectricalCondition,
        room_env: RoomEnvironmentReadView,
        active_faults: list[Any],
    ) -> RoomThermalEffect:
        self.last_electrical_condition = electrical_cond
        self.last_room_temp_c = room_env.temperature_c
        power = electrical_cond.active_power_w if electrical_cond.is_energized else 0.0
        self.internal_state["active_power_w"] = power

        if power > 0:
            self.internal_state["water_level_pct"] = max(0.0, self.internal_state["water_level_pct"] - 0.01 * dt_seconds)
            moisture = float(self.operating_params.get("mist_rate_pct_per_s", 0.02))
        else:
            moisture = 0.0

        return RoomThermalEffect(thermal_power_w=power * 0.2, moisture_rate_pct_per_s=moisture)

    def read_measurable_value(self, measurement_key: str) -> Any:
        if measurement_key in self.internal_state:
            return self.internal_state[measurement_key]
        return super().read_measurable_value(measurement_key)
```

### Key rules

* **Actuators** are declared via `get_actuator_definitions()` using `ActuatorType` (`RELAY_SWITCH`, `CONTINUOUS_LEVEL`, `MOTOR_SPEED`, `COMPRESSOR`, `HEATING_ELEMENT`, `VALVE`, `SETPOINT`).
* **Sensors** are declared via `get_sensor_definitions()`. Return any custom `measurement_key` values from `read_measurable_value()` (falling back to `super().read_measurable_value(measurement_key)` for built-in keys like `voltage` and `current`).
* **State persistence** (`serialize_state()` / `restore_state()`) works automatically as long as all state lives in JSON-serializable keys inside `self.internal_state`.

## 2. Add a Standalone Hardware Sensor

To model a specific physical sensor chip (e.g., ADC burden voltage, warm-up curve, or I2C quantization), place a new module under `veyra_forge/sensors/hardware/` subclassing `BaseSensor`:

```python
from veyra_forge.sensors.base import BaseSensor
from veyra_forge.sensors.measurement import SensorMeasurement
from veyra_forge.sensors.profiles import SensorProfileConfig


class MyCustomSensor(BaseSensor):
    def __init__(self, *, identity, parent_id, parent_uuid, rng_stream, **kwargs):
        super().__init__(
            identity=identity,
            parent_id=parent_id,
            parent_uuid=parent_uuid,
            measurement_type="TEMPERATURE",
            measurement_key="temperature_c",
            unit="C",
            sampling_interval_ticks=1,
            profile=SensorProfileConfig(min_range=-40.0, max_range=85.0, resolution=0.1, noise_std_dev=0.2),
            rng_stream=rng_stream,
            **kwargs,
        )

    def sample(self, raw_value, tick_ctx, active_sensor_faults) -> SensorMeasurement:
        # Optional: compute raw voltage/ADC value or warm-up state here
        return super().sample(raw_value, tick_ctx, active_sensor_faults)
```

Export the new class from `veyra_forge/sensors/hardware/__init__.py` (and register a factory alias in `create_hardware_sensor()` if you want string-based lookup).

## 3. Add a New Room

Rooms are **infrastructure configuration**, not plugins. Each room carries its own independent thermal/humidity model via `RoomEnvironmentConfig`.

### Via simulation config (YAML/JSON)

Add a new room entry with its `human_id` (e.g., `R02`), linked circuit(s), and optional environment settings:

```yaml
rooms:
  - human_id: "R02"
    name: "Laundry Room"
    environment:
      initial_temperature_c: 23.0
      initial_humidity_pct: 55.0
      ambient_temperature_c: 21.0
      thermal_capacity_j_per_k: 45000.0
      thermal_conductance_w_per_k: 30.0
      door_open_conductance_bonus_w_per_k: 40.0
```

### In Python

Pass `RoomEnvironmentConfig(...)` when creating the room entity, then attach circuits, terminal nodes, and appliance instances to that room's `uuid`. Every appliance's returned `RoomThermalEffect(thermal_power_w, moisture_rate_pct_per_s)` automatically updates its parent room's temperature and humidity on each tick.

## 4. Verify & Reload

1. Confirm your plugin auto-discovers:

   ```powershell
   python -c "from veyra_forge.appliances.registry import AppliancePluginRegistry; r=AppliancePluginRegistry(); print(sorted(r.discover_builtin_plugins()))"
   ```
2. Restart the backend using `stop_veyra_forge.bat` then `start_veyra_forge.bat` so the live FastAPI server loads your new plugin.