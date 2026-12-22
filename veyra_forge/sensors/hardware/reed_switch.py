"""Magnetic reed switch digital contact sensor with internal pull-up modeling."""

from __future__ import annotations

from typing import Any, Optional

from veyra_forge.core.interfaces import EntityIdentity, TickContext
from veyra_forge.core.rng import DeterministicRNGStream
from veyra_forge.sensors.base import BaseSensor
from veyra_forge.sensors.measurement import SensorMeasurement
from veyra_forge.sensors.profiles import SensorProfile, SensorProfileConfig


class MagneticReedSwitchSensor(BaseSensor):
    """Digital pull-up magnetic reed switch for door/window open/closed detection."""

    PART_NUMBER = "MC-38-REED"
    INTERFACE = "Digital (pull-up)"

    def __init__(
        self,
        *,
        identity: EntityIdentity,
        parent_id: str,
        parent_uuid: str,
        measurement_key: str = "door_open",
        normally_open: bool = True,
        sampling_interval_ticks: int = 1,
        rng_stream: DeterministicRNGStream,
        enabled: bool = True,
    ) -> None:
        self.normally_open = normally_open
        self.last_gpio_high: bool = False
        super().__init__(
            identity=identity,
            parent_id=parent_id,
            parent_uuid=parent_uuid,
            measurement_type="door_contact_reed",
            measurement_key=measurement_key,
            unit="bool",
            sampling_interval_ticks=sampling_interval_ticks,
            profile=SensorProfile(config=SensorProfileConfig()),
            rng_stream=rng_stream,
            enabled=enabled,
        )

    def sample(
        self,
        raw_value: Any,
        tick_ctx: TickContext,
        active_sensor_faults: list[Any],
    ) -> SensorMeasurement:
        door_open = bool(raw_value) if raw_value is not None else None
        meas = super().sample(door_open, tick_ctx, active_sensor_faults)
        if isinstance(meas.value, bool):
            # With pull-up resistor: magnet present (door closed) shorts GPIO to GND (LOW)
            self.last_gpio_high = meas.value if self.normally_open else (not meas.value)
        return meas
