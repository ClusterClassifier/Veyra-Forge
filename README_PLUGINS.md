# Veyra Forge — Hardware Sensors & Appliance Plugins Pack

## Included Hardware Sensors (`veyra_forge/sensors/hardware/`)
- **SCT-013-030** (`SCT013CurrentSensor`): Non-invasive CT clamp (0–30 A AC RMS, burden resistor voltage + 12-bit ADC quantization)
- **ACS712** (`ACS712CurrentSensor`): Hall-effect AC/DC current sensor (`5A`, `20A`, `30A` variants, 2.5 V midpoint output)
- **ZMPT101B** (`ZMPT101BVoltageSensor`): Mains AC RMS voltage sensor (calibration gain + conditioned analog RMS output)
- **DHT22 / SHT31 / SHT40** (`DHT22Sensor`, `SHT31Sensor`, `SHT40Sensor`): Ambient temperature (°C) and relative humidity (%RH) with datasheet sampling intervals & accuracy
- **BH1750 / LDR** (`BH1750LightSensor`, `LDRLightSensor`): Illuminance (lux), I2C digital or CdS voltage-divider curve
- **Magnetic Reed Switch** (`MagneticReedSwitchSensor`): Digital pull-up door/window open/closed contact state
- **MQ-2 / MQ-135** (`MQ2GasSensor`, `MQ135AirQualitySensor`): Combustible gas / smoke / air quality ppm with heater warm-up (`DEGRADED` until warmed up) and `R0` calibration

## Included Appliance Plugins (`veyra_forge/appliances/`)
`air_conditioner`, `heater`, `refrigerator`, and `lighting` are already built into your existing `veyra_forge/` directory. This pack adds the 15 additional appliances (auto-discovered on startup by `AppliancePluginRegistry.discover_builtin_plugins()`):
1. `electric_geyser`
2. `electric_kettle`
3. `washing_machine`
4. `microwave_oven`
5. `clothes_dryer`
6. `dishwasher`
7. `electric_oven`
8. `vacuum_cleaner`
9. `induction_cooktop`
10. `hair_dryer`
11. `electric_iron`
12. `toaster_oven`
13. `pool_pump`
14. `electric_fireplace`
15. `air_fryer`

## Installation
Extract this zip into the **parent folder** containing your existing `veyra_forge/` directory (e.g., `Veyra-Forge\`). It only adds new folders under `veyra_forge\appliances\` and `veyra_forge\sensors\hardware\` and does not overwrite any existing backend files.
