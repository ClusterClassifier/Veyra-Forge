"""Ambient light sensors: BH1750 (I2C digital lux) and LDR (analog photoresistor divider)."""

from __future__ import annotations

from typing import Any, Optional

from veyra_forge.core.interfaces import EntityIdentity, TickContext
from veyra_forge.core.rng import DeterministicRNGStream
from veyra_forge.sensors.base import BaseSensor
from veyra_forge.sensors.measurement import SensorMeasurement
from veyra_forge.sensors.profiles import SensorProfile, SensorProfileConfig


class BH1750LightSensor(BaseSensor):
    """ROHM BH1750FVI I2C digital ambient light sensor (1–65535 lux, 1 lux resolution)."""

    PART_NUMBER = "BH1750"
    INTERFACE = "I2C (0x23)"

    def __init__(
        self,
        *,
        identity: EntityIdentity,
        parent_id: str,
        parent_uuid: str,
        measurement_key: str = "illuminance_lux",
        i2c_address: str = "0x23",
        sampling_interval_ticks: int = 5,
        rng_stream: DeterministicRNGStream,
        profile_config: Optional[SensorProfileConfig] = None,
        enabled: bool = True,
    ) -> None:
        self.i2c_address = i2c_address
        cfg = profile_config or SensorProfileConfig(
            min_range=0.0,
            max_range=65535.0,
            resolution=1.0,
            accuracy_error_pct=2.0,
            noise_std_dev=0.8,
        )
        super().__init__(
            identity=identity,
            parent_id=parent_id,
            parent_uuid=parent_uuid,
            measurement_type="illuminance_bh1750",
            measurement_key=measurement_key,
            unit="lux",
            sampling_interval_ticks=sampling_interval_ticks,
            profile=SensorProfile(config=cfg),
            rng_stream=rng_stream,
            enabled=enabled,
        )


class LDRLightSensor(BaseSensor):
    """Analog CdS photoresistor (LDR) in a voltage divider reporting estimated illuminance (lux)."""

    PART_NUMBER = "LDR-GL5528"
    INTERFACE = "Analog (voltage divider)"

    def __init__(
        self,
        *,
        identity: EntityIdentity,
        parent_id: str,
        parent_uuid: str,
        measurement_key: str = "illuminance_lux",
        r_fixed_ohm: float = 10000.0,
        vcc_v: float = 3.3,
        sampling_interval_ticks: int = 5,
        rng_stream: DeterministicRNGStream,
        profile_config: Optional[SensorProfileConfig] = None,
        enabled: bool = True,
    ) -> None:
        self.r_fixed_ohm = r_fixed_ohm
        self.vcc_v = vcc_v
        self.last_divider_voltage_v = 0.0
        cfg = profile_config or SensorProfileConfig(
            min_range=0.0,
            max_range=10000.0,
            resolution=1.0,
            accuracy_error_pct=8.0,
            noise_std_dev=3.0,
        )
        super().__init__(
            identity=identity,
            parent_id=parent_id,
            parent_uuid=parent_uuid,
            measurement_type="illuminance_ldr",
            measurement_key=measurement_key,
            unit="lux",
            sampling_interval_ticks=sampling_interval_ticks,
            profile=SensorProfile(config=cfg),
            rng_stream=rng_stream,
            enabled=enabled,
        )

    def sample(
        self,
        raw_value: Any,
        tick_ctx: TickContext,
        active_sensor_faults: list[Any],
    ) -> SensorMeasurement:
        meas = super().sample(raw_value, tick_ctx, active_sensor_faults)
        if isinstance(meas.value, (int, float)):
            lux = max(0.1, float(meas.value))
            # Typical CdS LDR power-law curve: R_ldr ≈ 50000 * lux^-0.7
            r_ldr = 50000.0 * (lux ** -0.7)
            self.last_divider_voltage_v = round(self.vcc_v * (self.r_fixed_ohm / (self.r_fixed_ohm + r_ldr)), 4)
        return meas
