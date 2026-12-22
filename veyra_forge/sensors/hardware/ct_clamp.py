"""Non-invasive CT clamp AC current sensor (e.g., SCT-013-030) with burden resistor & ADC quantization."""

from __future__ import annotations

from typing import Any, Optional

from veyra_forge.core.interfaces import EntityIdentity, TickContext
from veyra_forge.core.rng import DeterministicRNGStream
from veyra_forge.sensors.base import BaseSensor
from veyra_forge.sensors.measurement import MeasurementQuality, SensorMeasurement
from veyra_forge.sensors.profiles import SensorProfile, SensorProfileConfig


class SCT013CurrentSensor(BaseSensor):
    """Models an SCT-013-030 (30A/1V) non-invasive CT clamp wired to an ESP32/Arduino ADC."""

    PART_NUMBER = "SCT-013-030"
    INTERFACE = "Analog ADC (with burden resistor)"

    def __init__(
        self,
        *,
        identity: EntityIdentity,
        parent_id: str,
        parent_uuid: str,
        measurement_key: str = "current_a",
        sampling_interval_ticks: int = 1,
        rng_stream: DeterministicRNGStream,
        max_current_a: float = 30.0,
        turns_ratio: float = 1800.0,
        burden_resistor_ohm: float = 62.0,
        adc_bits: int = 12,
        adc_vref_v: float = 3.3,
        profile_config: Optional[SensorProfileConfig] = None,
        enabled: bool = True,
    ) -> None:
        self.max_current_a = max_current_a
        self.turns_ratio = turns_ratio
        self.burden_resistor_ohm = burden_resistor_ohm
        self.adc_bits = adc_bits
        self.adc_vref_v = adc_vref_v
        self.last_burden_voltage_v: float = 0.0
        self.last_adc_counts: int = 0

        # Resolution derived from ADC quantization over full clamp range
        adc_res_a = round(max_current_a / max(1, (2 ** (adc_bits - 1))), 4)
        cfg = profile_config or SensorProfileConfig(
            min_range=0.0,
            max_range=max_current_a,
            resolution=max(0.01, adc_res_a),
            accuracy_error_pct=1.0,
            noise_std_dev=0.04,
        )
        super().__init__(
            identity=identity,
            parent_id=parent_id,
            parent_uuid=parent_uuid,
            measurement_type="ac_current_ct_clamp",
            measurement_key=measurement_key,
            unit="A",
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
        # CT clamp measures AC RMS magnitude only (non-negative)
        ac_rms = abs(float(raw_value)) if isinstance(raw_value, (int, float)) else raw_value
        meas = super().sample(ac_rms, tick_ctx, active_sensor_faults)
        if isinstance(meas.value, (int, float)):
            i_sec = float(meas.value) / self.turns_ratio
            self.last_burden_voltage_v = round(i_sec * self.burden_resistor_ohm, 5)
            max_counts = (1 << self.adc_bits) - 1
            self.last_adc_counts = int(
                min(max_counts, max(0, (self.last_burden_voltage_v / self.adc_vref_v) * max_counts))
            )
        return meas
