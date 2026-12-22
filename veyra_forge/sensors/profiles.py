"""Reusable sensor measurement profiles: range, resolution, accuracy, bias, drift, and deterministic noise."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional

from veyra_forge.core.rng import DeterministicRNGStream
from veyra_forge.sensors.measurement import MeasurementQuality


@dataclass(frozen=True)
class SensorProfileConfig:
    min_range: Optional[float] = None
    max_range: Optional[float] = None
    resolution: Optional[float] = None
    accuracy_error_pct: float = 0.0
    static_bias: float = 0.0
    drift_rate_per_hour: float = 0.0
    noise_std_dev: float = 0.0
    noise_distribution: str = "gaussian"  # "gaussian", "uniform", "none"

    def to_dict(self) -> dict[str, Any]:
        return {
            "min_range": self.min_range,
            "max_range": self.max_range,
            "resolution": self.resolution,
            "accuracy_error_pct": self.accuracy_error_pct,
            "static_bias": self.static_bias,
            "drift_rate_per_hour": self.drift_rate_per_hour,
            "noise_std_dev": self.noise_std_dev,
            "noise_distribution": self.noise_distribution,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "SensorProfileConfig":
        return cls(
            min_range=data.get("min_range"),
            max_range=data.get("max_range"),
            resolution=data.get("resolution"),
            accuracy_error_pct=float(data.get("accuracy_error_pct", 0.0)),
            static_bias=float(data.get("static_bias", 0.0)),
            drift_rate_per_hour=float(data.get("drift_rate_per_hour", 0.0)),
            noise_std_dev=float(data.get("noise_std_dev", 0.0)),
            noise_distribution=str(data.get("noise_distribution", "gaussian")),
        )


@dataclass
class SensorProfile:
    config: SensorProfileConfig = field(default_factory=SensorProfileConfig)
    accumulated_drift: float = 0.0

    def apply(
        self,
        raw_value: Any,
        dt_seconds: float,
        rng_stream: DeterministicRNGStream,
    ) -> tuple[Any, MeasurementQuality]:
        if raw_value is None:
            return None, MeasurementQuality.UNAVAILABLE
        if isinstance(raw_value, (bool, str)):
            return raw_value, MeasurementQuality.GOOD

        val = float(raw_value)
        if self.config.drift_rate_per_hour != 0.0 and dt_seconds > 0.0:
            self.accumulated_drift += self.config.drift_rate_per_hour * (
                dt_seconds / 3600.0
            )

        if self.config.accuracy_error_pct != 0.0:
            val = val * (1.0 + self.config.accuracy_error_pct / 100.0)

        val += self.config.static_bias + self.accumulated_drift

        if self.config.noise_std_dev > 0.0 and self.config.noise_distribution != "none":
            if self.config.noise_distribution == "uniform":
                val += rng_stream.uniform(
                    -self.config.noise_std_dev, self.config.noise_std_dev
                )
            else:
                val += rng_stream.gauss(0.0, self.config.noise_std_dev)

        if self.config.resolution is not None and self.config.resolution > 0.0:
            res = self.config.resolution
            val = round(round(val / res) * res, 10)

        quality = MeasurementQuality.GOOD
        if self.config.min_range is not None and val < self.config.min_range:
            val = self.config.min_range
            quality = MeasurementQuality.OUT_OF_RANGE
        if self.config.max_range is not None and val > self.config.max_range:
            val = self.config.max_range
            quality = MeasurementQuality.OUT_OF_RANGE

        return val, quality

    def serialize_state(self) -> dict[str, Any]:
        return {
            "config": self.config.to_dict(),
            "accumulated_drift": self.accumulated_drift,
        }

    def restore_state(self, state_dict: dict[str, Any]) -> None:
        self.accumulated_drift = float(state_dict.get("accumulated_drift", 0.0))
