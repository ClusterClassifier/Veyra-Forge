"""Mains AC voltage sensor (ZMPT101B micro voltage transformer + op-amp conditioning)."""

from __future__ import annotations

from typing import Any, Optional

from veyra_forge.core.interfaces import EntityIdentity, TickContext
from veyra_forge.core.rng import DeterministicRNGStream
from veyra_forge.sensors.base import BaseSensor
from veyra_forge.sensors.measurement import SensorMeasurement
from veyra_forge.sensors.profiles import SensorProfile, SensorProfileConfig


class ZMPT101BVoltageSensor(BaseSensor):
    """Models a ZMPT101B mains AC RMS voltage sensor module."""

    PART_NUMBER = "ZMPT101B"
    INTERFACE = "Analog"

    def __init__(
        self,
        *,
        identity: EntityIdentity,
        parent_id: str,
        parent_uuid: str,
        measurement_key: str = "supply_voltage",
        sampling_interval_ticks: int = 1,
        rng_stream: DeterministicRNGStream,
        max_voltage_v: float = 300.0,
        calibration_gain: float = 1.0,
        profile_config: Optional[SensorProfileConfig] = None,
        enabled: bool = True,
    ) -> None:
        self.calibration_gain = calibration_gain
        self.last_conditioned_rms_v = 0.0
        cfg = profile_config or SensorProfileConfig(
            min_range=0.0,
            max_range=max_voltage_v,
            resolution=0.1,
            accuracy_error_pct=0.5,
            noise_std_dev=0.25,
        )
        super().__init__(
            identity=identity,
            parent_id=parent_id,
            parent_uuid=parent_uuid,
            measurement_type="ac_voltage_zmpt101b",
            measurement_key=measurement_key,
            unit="V",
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
        scaled = (
            abs(float(raw_value)) * self.calibration_gain
            if isinstance(raw_value, (int, float))
            else raw_value
        )
        meas = super().sample(scaled, tick_ctx, active_sensor_faults)
        if isinstance(meas.value, (int, float)):
            # Conditioned analog output scaled into ~0..1.0Vrms around mid-rail
            self.last_conditioned_rms_v = round(float(meas.value) / 250.0, 4)
        return meas
