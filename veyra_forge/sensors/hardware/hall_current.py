"""Hall-effect AC/DC current sensor (ACS712 5A / 20A / 30A variants)."""

from __future__ import annotations

from typing import Any, Optional

from veyra_forge.core.interfaces import EntityIdentity, TickContext
from veyra_forge.core.rng import DeterministicRNGStream
from veyra_forge.sensors.base import BaseSensor
from veyra_forge.sensors.measurement import SensorMeasurement
from veyra_forge.sensors.profiles import SensorProfile, SensorProfileConfig

ACS712_VARIANTS = {
    "5A": {"max_a": 5.0, "sensitivity_v_per_a": 0.185, "noise_a": 0.025},
    "20A": {"max_a": 20.0, "sensitivity_v_per_a": 0.100, "noise_a": 0.05},
    "30A": {"max_a": 30.0, "sensitivity_v_per_a": 0.066, "noise_a": 0.08},
}


class ACS712CurrentSensor(BaseSensor):
    """Models Allegro ACS712 Hall-effect AC/DC current sensor with 2.5V zero-current midpoint."""

    PART_NUMBER = "ACS712"
    INTERFACE = "Analog"

    def __init__(
        self,
        *,
        identity: EntityIdentity,
        parent_id: str,
        parent_uuid: str,
        variant: str = "20A",
        measurement_key: str = "current_a",
        sampling_interval_ticks: int = 1,
        rng_stream: DeterministicRNGStream,
        vcc_v: float = 5.0,
        profile_config: Optional[SensorProfileConfig] = None,
        enabled: bool = True,
    ) -> None:
        spec = ACS712_VARIANTS.get(variant.upper(), ACS712_VARIANTS["20A"])
        self.variant = variant.upper()
        self.sensitivity_v_per_a = spec["sensitivity_v_per_a"]
        self.vcc_v = vcc_v
        self.zero_current_v = vcc_v / 2.0
        self.last_output_voltage_v = self.zero_current_v

        cfg = profile_config or SensorProfileConfig(
            min_range=-spec["max_a"],
            max_range=spec["max_a"],
            resolution=0.01,
            accuracy_error_pct=1.5,
            drift_rate_per_hour=0.005,
            noise_std_dev=spec["noise_a"],
        )
        super().__init__(
            identity=identity,
            parent_id=parent_id,
            parent_uuid=parent_uuid,
            measurement_type=f"hall_current_acs712_{self.variant.lower()}",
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
        meas = super().sample(raw_value, tick_ctx, active_sensor_faults)
        if isinstance(meas.value, (int, float)):
            self.last_output_voltage_v = round(
                self.zero_current_v + float(meas.value) * self.sensitivity_v_per_a, 4
            )
        return meas
