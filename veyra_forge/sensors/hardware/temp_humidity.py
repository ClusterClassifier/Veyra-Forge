"""Ambient temperature & relative humidity sensors (DHT22 single-wire, SHT31 I2C, SHT40 I2C)."""

from __future__ import annotations

from typing import Optional

from veyra_forge.core.interfaces import EntityIdentity
from veyra_forge.core.rng import DeterministicRNGStream
from veyra_forge.sensors.base import BaseSensor
from veyra_forge.sensors.profiles import SensorProfile, SensorProfileConfig


class DHT22Sensor(BaseSensor):
    """DHT22 single-wire digital temperature or humidity sensor (2s minimum sampling cadence)."""

    PART_NUMBER = "DHT22"
    INTERFACE = "Single-wire digital"

    def __init__(
        self,
        *,
        identity: EntityIdentity,
        parent_id: str,
        parent_uuid: str,
        channel: str = "temperature",  # "temperature" or "humidity"
        sampling_interval_ticks: int = 20,  # 2.0s at 100ms tick
        rng_stream: DeterministicRNGStream,
        profile_config: Optional[SensorProfileConfig] = None,
        enabled: bool = True,
    ) -> None:
        is_hum = channel.lower() == "humidity"
        cfg = profile_config or (
            SensorProfileConfig(min_range=0.0, max_range=100.0, resolution=0.1, accuracy_error_pct=2.0, noise_std_dev=0.3)
            if is_hum
            else SensorProfileConfig(min_range=-40.0, max_range=80.0, resolution=0.1, accuracy_error_pct=0.5, noise_std_dev=0.15)
        )
        super().__init__(
            identity=identity,
            parent_id=parent_id,
            parent_uuid=parent_uuid,
            measurement_type="humidity" if is_hum else "temperature",
            measurement_key="humidity_pct" if is_hum else "room_temp",
            unit="%RH" if is_hum else "°C",
            sampling_interval_ticks=max(20, sampling_interval_ticks),
            profile=SensorProfile(config=cfg),
            rng_stream=rng_stream,
            enabled=enabled,
        )


class SHT31Sensor(BaseSensor):
    """Sensirion SHT31 I2C temperature/humidity sensor (±0.2°C, ±2% RH)."""

    PART_NUMBER = "SHT31"
    INTERFACE = "I2C (0x44)"

    def __init__(
        self,
        *,
        identity: EntityIdentity,
        parent_id: str,
        parent_uuid: str,
        channel: str = "temperature",
        i2c_address: str = "0x44",
        sampling_interval_ticks: int = 5,
        rng_stream: DeterministicRNGStream,
        profile_config: Optional[SensorProfileConfig] = None,
        enabled: bool = True,
    ) -> None:
        self.i2c_address = i2c_address
        is_hum = channel.lower() == "humidity"
        cfg = profile_config or (
            SensorProfileConfig(min_range=0.0, max_range=100.0, resolution=0.01, accuracy_error_pct=1.5, noise_std_dev=0.12)
            if is_hum
            else SensorProfileConfig(min_range=-40.0, max_range=125.0, resolution=0.01, accuracy_error_pct=0.2, noise_std_dev=0.05)
        )
        super().__init__(
            identity=identity,
            parent_id=parent_id,
            parent_uuid=parent_uuid,
            measurement_type="humidity" if is_hum else "temperature",
            measurement_key="humidity_pct" if is_hum else "room_temp",
            unit="%RH" if is_hum else "°C",
            sampling_interval_ticks=sampling_interval_ticks,
            profile=SensorProfile(config=cfg),
            rng_stream=rng_stream,
            enabled=enabled,
        )


class SHT40Sensor(BaseSensor):
    """Sensirion SHT40 high-accuracy I2C temperature/humidity sensor (±0.1°C, ±1.5% RH)."""

    PART_NUMBER = "SHT40"
    INTERFACE = "I2C (0x44)"

    def __init__(
        self,
        *,
        identity: EntityIdentity,
        parent_id: str,
        parent_uuid: str,
        channel: str = "temperature",
        i2c_address: str = "0x44",
        sampling_interval_ticks: int = 5,
        rng_stream: DeterministicRNGStream,
        profile_config: Optional[SensorProfileConfig] = None,
        enabled: bool = True,
    ) -> None:
        self.i2c_address = i2c_address
        is_hum = channel.lower() == "humidity"
        cfg = profile_config or (
            SensorProfileConfig(min_range=0.0, max_range=100.0, resolution=0.01, accuracy_error_pct=1.0, noise_std_dev=0.08)
            if is_hum
            else SensorProfileConfig(min_range=-40.0, max_range=125.0, resolution=0.01, accuracy_error_pct=0.1, noise_std_dev=0.03)
        )
        super().__init__(
            identity=identity,
            parent_id=parent_id,
            parent_uuid=parent_uuid,
            measurement_type="humidity" if is_hum else "temperature",
            measurement_key="humidity_pct" if is_hum else "room_temp",
            unit="%RH" if is_hum else "°C",
            sampling_interval_ticks=sampling_interval_ticks,
            profile=SensorProfile(config=cfg),
            rng_stream=rng_stream,
            enabled=enabled,
        )
