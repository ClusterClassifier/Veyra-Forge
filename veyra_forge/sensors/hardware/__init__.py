"""Hardware-accurate sensor plugin library for Veyra Forge."""

from __future__ import annotations

from typing import Any

from veyra_forge.sensors.hardware.ac_voltage import ZMPT101BVoltageSensor
from veyra_forge.sensors.hardware.ambient_light import BH1750LightSensor, LDRLightSensor
from veyra_forge.sensors.hardware.ct_clamp import SCT013CurrentSensor
from veyra_forge.sensors.hardware.gas_air_quality import MQ2GasSensor, MQ135AirQualitySensor
from veyra_forge.sensors.hardware.hall_current import ACS712CurrentSensor
from veyra_forge.sensors.hardware.reed_switch import MagneticReedSwitchSensor
from veyra_forge.sensors.hardware.temp_humidity import DHT22Sensor, SHT31Sensor, SHT40Sensor

HARDWARE_SENSOR_CATALOG = {
    "sct013_030": SCT013CurrentSensor,
    "acs712": ACS712CurrentSensor,
    "zmpt101b": ZMPT101BVoltageSensor,
    "dht22": DHT22Sensor,
    "sht31": SHT31Sensor,
    "sht40": SHT40Sensor,
    "bh1750": BH1750LightSensor,
    "ldr": LDRLightSensor,
    "reed_switch": MagneticReedSwitchSensor,
    "mq2": MQ2GasSensor,
    "mq135": MQ135AirQualitySensor,
}


def create_hardware_sensor(part_key: str, **kwargs: Any):
    cls = HARDWARE_SENSOR_CATALOG.get(part_key.lower())
    if cls is None:
        raise ValueError(f"Unknown hardware sensor '{part_key}'. Available: {sorted(HARDWARE_SENSOR_CATALOG)}")
    return cls(**kwargs)


__all__ = [
    "SCT013CurrentSensor",
    "ACS712CurrentSensor",
    "ZMPT101BVoltageSensor",
    "DHT22Sensor",
    "SHT31Sensor",
    "SHT40Sensor",
    "BH1750LightSensor",
    "LDRLightSensor",
    "MagneticReedSwitchSensor",
    "MQ2GasSensor",
    "MQ135AirQualitySensor",
    "HARDWARE_SENSOR_CATALOG",
    "create_hardware_sensor",
]
