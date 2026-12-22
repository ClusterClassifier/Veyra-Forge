"""Reusable BaseSensor with independent retained measurement state and sensor-fault overlay."""

from __future__ import annotations

import logging
from typing import Any, Optional

from veyra_forge.core.interfaces import (
    SCHEMA_VERSION,
    EntityIdentity,
    ErrorCategory,
    TickContext,
)
from veyra_forge.core.rng import DeterministicRNGStream
from veyra_forge.logs.logging_setup import log_event
from veyra_forge.sensors.measurement import MeasurementQuality, SensorMeasurement
from veyra_forge.sensors.profiles import SensorProfile

_logger = logging.getLogger("veyra_forge.sensors")


class BaseSensor:
    """Standard reusable sensor attached to appliances, rooms, circuits, or supply."""

    def __init__(
        self,
        *,
        identity: EntityIdentity,
        parent_id: str,
        parent_uuid: str,
        measurement_type: str,
        measurement_key: str,
        unit: str,
        sampling_interval_ticks: int,
        profile: SensorProfile,
        rng_stream: DeterministicRNGStream,
        enabled: bool = True,
    ) -> None:
        self.identity = identity
        self.parent_id = parent_id
        self.parent_uuid = parent_uuid
        self.measurement_type = measurement_type
        self.measurement_key = measurement_key
        self.unit = unit
        self.sampling_interval_ticks = max(1, int(sampling_interval_ticks))
        self.profile = profile
        self.rng_stream = rng_stream
        self.enabled = enabled

        self.latest_measurement: Optional[SensorMeasurement] = None
        self.last_sample_tick: Optional[int] = None
        self._last_sample_sim_time_ms: Optional[int] = None
        self._stuck_captured_value: dict[str, Any] = {}

    def get_latest_measurement(self) -> Optional[SensorMeasurement]:
        return self.latest_measurement

    def sample(
        self,
        raw_value: Any,
        tick_ctx: TickContext,
        active_sensor_faults: list[Any],
    ) -> SensorMeasurement:
        try:
            if self._last_sample_sim_time_ms is not None:
                elapsed_dt = max(
                    0.0, (tick_ctx.sim_time_ms - self._last_sample_sim_time_ms) / 1000.0
                )
            else:
                elapsed_dt = tick_ctx.dt_seconds

            reading, quality = self.profile.apply(
                raw_value, elapsed_dt, self.rng_stream
            )
            reading, quality = self._apply_sensor_faults(
                reading, quality, active_sensor_faults
            )
        except Exception as exc:
            log_event(
                _logger,
                logging.ERROR,
                f"Sensor sampling failed for {self.identity.human_id}: {exc}",
                component_id=self.identity.human_id,
                tick=tick_ctx.tick,
                sim_time_ms=tick_ctx.sim_time_ms,
                error_category=ErrorCategory.SENSOR_ACTUATOR.value,
            )
            reading = None
            quality = MeasurementQuality.INVALID

        measurement = SensorMeasurement(
            simulation_id=tick_ctx.simulation_id,
            run_id=tick_ctx.run_id,
            object_id=self.parent_id,
            object_uuid=self.parent_uuid,
            sensor_id=self.identity.human_id,
            sensor_uuid=self.identity.uuid,
            measurement_type=self.measurement_type,
            value=reading,
            unit=self.unit,
            tick=tick_ctx.tick,
            sim_time_ms=tick_ctx.sim_time_ms,
            quality=quality,
            wall_time_iso=tick_ctx.wall_time_iso,
        )
        self.latest_measurement = measurement
        self.last_sample_tick = tick_ctx.tick
        self._last_sample_sim_time_ms = tick_ctx.sim_time_ms
        return measurement

    def _apply_sensor_faults(
        self,
        reading: Any,
        quality: MeasurementQuality,
        active_sensor_faults: list[Any],
    ) -> tuple[Any, MeasurementQuality]:
        active_ids = {f.fault_id for f in active_sensor_faults}
        for stale_id in list(self._stuck_captured_value.keys()):
            if stale_id not in active_ids:
                del self._stuck_captured_value[stale_id]

        for fctx in active_sensor_faults:
            ftype = fctx.fault_type
            params = fctx.parameters

            if ftype == "dropout":
                return None, MeasurementQuality.UNAVAILABLE

            if ftype == "stuck_at":
                if "fixed_value" in params and params["fixed_value"] is not None:
                    reading = params["fixed_value"]
                else:
                    if fctx.fault_id not in self._stuck_captured_value:
                        prior = (
                            self.latest_measurement.value
                            if self.latest_measurement is not None
                            else reading
                        )
                        self._stuck_captured_value[fctx.fault_id] = prior
                    reading = self._stuck_captured_value[fctx.fault_id]
                continue

            if reading is None or isinstance(reading, (bool, str)):
                continue

            num_val = float(reading)
            if ftype == "bias_offset":
                num_val += float(params.get("offset_value", 0.0))
            elif ftype == "scale_error":
                num_val *= float(params.get("scale_factor", 1.0))
            elif ftype == "drift":
                num_val += float(params.get("effective_drift", 0.0))
            elif ftype == "noise_spike":
                num_val += float(params.get("effective_spike", 0.0))
                if abs(float(params.get("effective_spike", 0.0))) > 0.0:
                    quality = MeasurementQuality.DEGRADED
            reading = num_val

        return reading, quality

    def serialize_state(self) -> dict[str, Any]:
        return {
            "schema_version": SCHEMA_VERSION,
            "identity": self.identity.to_dict(),
            "parent_id": self.parent_id,
            "parent_uuid": self.parent_uuid,
            "measurement_type": self.measurement_type,
            "measurement_key": self.measurement_key,
            "unit": self.unit,
            "sampling_interval_ticks": self.sampling_interval_ticks,
            "enabled": self.enabled,
            "last_sample_tick": self.last_sample_tick,
            "last_sample_sim_time_ms": self._last_sample_sim_time_ms,
            "profile": self.profile.serialize_state(),
            "latest_measurement": (
                self.latest_measurement.to_telemetry_dict()
                if self.latest_measurement is not None
                else None
            ),
            "stuck_captured_value": dict(self._stuck_captured_value),
        }

    def restore_state(self, state_dict: dict[str, Any]) -> None:
        self.enabled = bool(state_dict.get("enabled", True))
        self.last_sample_tick = state_dict.get("last_sample_tick")
        self._last_sample_sim_time_ms = state_dict.get("last_sample_sim_time_ms")
        if "profile" in state_dict:
            self.profile.restore_state(state_dict["profile"])
        lm = state_dict.get("latest_measurement")
        self.latest_measurement = (
            SensorMeasurement.from_dict(lm) if lm is not None else None
        )
        self._stuck_captured_value = dict(state_dict.get("stuck_captured_value", {}))
