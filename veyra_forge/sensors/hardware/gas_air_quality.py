"""MOX gas & air quality sensors (MQ-2 combustible/smoke, MQ-135 air quality) with warm-up & R0 calibration."""

from __future__ import annotations

from typing import Any, Optional

from veyra_forge.core.interfaces import EntityIdentity, TickContext
from veyra_forge.core.rng import DeterministicRNGStream
from veyra_forge.sensors.base import BaseSensor
from veyra_forge.sensors.measurement import MeasurementQuality, SensorMeasurement
from veyra_forge.sensors.profiles import SensorProfile, SensorProfileConfig


class _BaseMQSensor(BaseSensor):
    PART_NUMBER = "MQ-GENERIC"
    INTERFACE = "Analog (heater warm-up + calibration)"

    def __init__(
        self,
        *,
        identity: EntityIdentity,
        parent_id: str,
        parent_uuid: str,
        measurement_type: str,
        measurement_key: str,
        sampling_interval_ticks: int = 10,
        rng_stream: DeterministicRNGStream,
        warmup_seconds: float = 30.0,
        r0_calibration_kohm: float = 10.0,
        max_ppm: float = 10000.0,
        profile_config: Optional[SensorProfileConfig] = None,
        enabled: bool = True,
    ) -> None:
        self.warmup_seconds = warmup_seconds
        self.elapsed_powered_seconds: float = 0.0
        self.r0_calibration_kohm = r0_calibration_kohm
        self.is_warmed_up: bool = False

        cfg = profile_config or SensorProfileConfig(
            min_range=0.0,
            max_range=max_ppm,
            resolution=1.0,
            accuracy_error_pct=5.0,
            drift_rate_per_hour=0.5,
            noise_std_dev=4.0,
        )
        super().__init__(
            identity=identity,
            parent_id=parent_id,
            parent_uuid=parent_uuid,
            measurement_type=measurement_type,
            measurement_key=measurement_key,
            unit="ppm",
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
        dt = tick_ctx.dt_seconds * self.sampling_interval_ticks
        self.elapsed_powered_seconds += max(0.0, dt)
        warmup_frac = min(1.0, self.elapsed_powered_seconds / max(0.1, self.warmup_seconds))
        self.is_warmed_up = warmup_frac >= 1.0

        # Cold MOX heater reads elevated transient baseline until warmed up
        effective_raw = raw_value
        if isinstance(raw_value, (int, float)) and not self.is_warmed_up:
            effective_raw = float(raw_value) + (1.0 - warmup_frac) * 180.0

        meas = super().sample(effective_raw, tick_ctx, active_sensor_faults)
        if not self.is_warmed_up and meas.quality == MeasurementQuality.GOOD:
            meas = SensorMeasurement(
                simulation_id=meas.simulation_id,
                run_id=meas.run_id,
                object_id=meas.object_id,
                object_uuid=meas.object_uuid,
                sensor_id=meas.sensor_id,
                sensor_uuid=meas.sensor_uuid,
                measurement_type=meas.measurement_type,
                value=meas.value,
                unit=meas.unit,
                tick=meas.tick,
                sim_time_ms=meas.sim_time_ms,
                quality=MeasurementQuality.DEGRADED,
                wall_time_iso=meas.wall_time_iso,
            )
            self.latest_measurement = meas
        return meas


class MQ2GasSensor(_BaseMQSensor):
    """MQ-2 combustible gas (LPG, propane, methane) and smoke sensor (300–10000 ppm)."""

    PART_NUMBER = "MQ-2"

    def __init__(self, *, measurement_key: str = "combustible_gas_ppm", **kwargs: Any) -> None:
        super().__init__(
            measurement_type="combustible_gas_mq2",
            measurement_key=measurement_key,
            max_ppm=10000.0,
            **kwargs,
        )


class MQ135AirQualitySensor(_BaseMQSensor):
    """MQ-135 air quality sensor (CO2 eq, NH3, NOx, benzene, smoke: 10–1000 ppm)."""

    PART_NUMBER = "MQ-135"

    def __init__(self, *, measurement_key: str = "air_quality_ppm", **kwargs: Any) -> None:
        super().__init__(
            measurement_type="air_quality_mq135",
            measurement_key=measurement_key,
            max_ppm=1000.0,
            **kwargs,
        )
