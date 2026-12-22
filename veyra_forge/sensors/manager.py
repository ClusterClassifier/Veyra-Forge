"""SensorManager coordinating scheduled sensor sampling and retained latest measurements."""

from __future__ import annotations

from typing import Any, Optional

from veyra_forge.core.interfaces import SCHEMA_VERSION, SubsystemType, TickContext
from veyra_forge.core.scheduler import ScheduleEntry, TickScheduler
from veyra_forge.sensors.base import BaseSensor
from veyra_forge.sensors.measurement import SensorMeasurement


class SensorManager:
    """Manages all registered BaseSensor instances on the Simulation Thread."""

    def __init__(self) -> None:
        self._sensors: dict[str, BaseSensor] = {}

    def register_sensor(
        self, sensor: BaseSensor, scheduler: TickScheduler
    ) -> None:
        uid = sensor.identity.uuid
        self._sensors[uid] = sensor
        scheduler.register_or_replace(
            ScheduleEntry(
                component_id=uid,
                subsystem_type=SubsystemType.SENSOR,
                interval_ticks=sensor.sampling_interval_ticks,
                phase_offset_ticks=0,
                priority=50,
                enabled=sensor.enabled,
            )
        )

    def unregister_sensor(
        self, sensor_uuid: str, scheduler: TickScheduler
    ) -> None:
        self._sensors.pop(sensor_uuid, None)
        scheduler.unregister(sensor_uuid)

    def get_sensor(self, sensor_uuid: str) -> Optional[BaseSensor]:
        return self._sensors.get(sensor_uuid)

    def all_sensors(self) -> list[BaseSensor]:
        return sorted(self._sensors.values(), key=lambda s: s.identity.human_id)

    def execute_due_sensors(
        self,
        due_sensor_uuids: list[str],
        tick_ctx: TickContext,
        registry: Any,
        fault_manager: Any,
    ) -> list[SensorMeasurement]:
        produced: list[SensorMeasurement] = []
        for s_uid in due_sensor_uuids:
            sensor = self._sensors.get(s_uid)
            if sensor is None or not sensor.enabled:
                continue
            try:
                parent_obj = registry.get_by_uuid(sensor.parent_uuid)
                raw_value = parent_obj.read_measurable_value(sensor.measurement_key)
            except Exception:
                raw_value = None
            active_faults = fault_manager.get_target_effects(s_uid, tick_ctx)
            measurement = sensor.sample(raw_value, tick_ctx, active_faults)
            produced.append(measurement)
        return produced

    def get_latest_measurements(
        self, filter_object_id: Optional[str] = None
    ) -> list[SensorMeasurement]:
        out: list[SensorMeasurement] = []
        for sensor in self.all_sensors():
            if filter_object_id and sensor.parent_id != filter_object_id:
                continue
            m = sensor.get_latest_measurement()
            if m is not None:
                out.append(m)
        return out

    def list_sensors(self, parent_filter: Optional[str] = None) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        for s in self.all_sensors():
            if parent_filter and s.parent_id != parent_filter and s.parent_uuid != parent_filter:
                continue
            m = s.get_latest_measurement()
            rows.append(
                {
                    "sensor_id": s.identity.human_id,
                    "sensor_uuid": s.identity.uuid,
                    "parent_id": s.parent_id,
                    "measurement_type": s.measurement_type,
                    "unit": s.unit,
                    "interval_ticks": s.sampling_interval_ticks,
                    "enabled": s.enabled,
                    "last_sample_tick": s.last_sample_tick,
                    "value": m.value if m else None,
                    "quality": m.quality.value if m else "UNAVAILABLE",
                    "accumulated_drift": round(s.profile.accumulated_drift, 6),
                }
            )
        return rows

    def serialize_all(self) -> dict[str, Any]:
        return {
            "schema_version": SCHEMA_VERSION,
            "sensors": {
                uid: self._sensors[uid].serialize_state()
                for uid in sorted(self._sensors.keys())
            },
        }

    def restore_all(self, state_dict: dict[str, Any]) -> None:
        for uid, sdata in state_dict.get("sensors", {}).items():
            sensor = self._sensors.get(uid)
            if sensor is not None:
                sensor.restore_state(sdata)
