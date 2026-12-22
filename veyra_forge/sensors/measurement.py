"""Immutable SensorMeasurement value object and measurement quality enum."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any, Optional, Union

from veyra_forge.core.interfaces import SCHEMA_VERSION


class MeasurementQuality(str, Enum):
    GOOD = "GOOD"
    DEGRADED = "DEGRADED"
    OUT_OF_RANGE = "OUT_OF_RANGE"
    INVALID = "INVALID"
    UNAVAILABLE = "UNAVAILABLE"


@dataclass(frozen=True)
class SensorMeasurement:
    simulation_id: str
    run_id: str
    object_id: str
    object_uuid: str
    sensor_id: str
    sensor_uuid: str
    measurement_type: str
    value: Optional[Union[float, int, bool, str]]
    unit: str
    tick: int
    sim_time_ms: int
    quality: MeasurementQuality
    wall_time_iso: Optional[str] = None
    schema_version: str = SCHEMA_VERSION

    def to_telemetry_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "simulation_id": self.simulation_id,
            "run_id": self.run_id,
            "object_id": self.object_id,
            "object_uuid": self.object_uuid,
            "sensor_id": self.sensor_id,
            "sensor_uuid": self.sensor_uuid,
            "measurement_type": self.measurement_type,
            "value": self.value,
            "unit": self.unit,
            "tick": self.tick,
            "sim_time_ms": self.sim_time_ms,
            "quality": self.quality.value,
            "wall_time_iso": self.wall_time_iso,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "SensorMeasurement":
        return cls(
            simulation_id=str(data["simulation_id"]),
            run_id=str(data.get("run_id", "")),
            object_id=str(data["object_id"]),
            object_uuid=str(data["object_uuid"]),
            sensor_id=str(data["sensor_id"]),
            sensor_uuid=str(data["sensor_uuid"]),
            measurement_type=str(data["measurement_type"]),
            value=data.get("value"),
            unit=str(data.get("unit", "")),
            tick=int(data["tick"]),
            sim_time_ms=int(data["sim_time_ms"]),
            quality=MeasurementQuality(data["quality"]),
            wall_time_iso=data.get("wall_time_iso"),
            schema_version=str(data.get("schema_version", SCHEMA_VERSION)),
        )
