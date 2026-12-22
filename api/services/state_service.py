"""Serves consistent immutable system snapshots and bounded telemetry history ring buffers."""

from __future__ import annotations

from collections import defaultdict, deque
from typing import Optional

from api.adapters.state_adapter import StateAdapter
from api.schemas.actuator import ActuatorResponse
from api.schemas.appliance import ApplianceResponse
from api.schemas.clock import ClockStateResponse
from api.schemas.electrical import ElectricalOverviewResponse
from api.schemas.fault import FaultResponse
from api.schemas.infrastructure import InfrastructureSummaryResponse
from api.schemas.sensor import SensorResponse, TelemetryHistoryPoint, TelemetryHistoryResponse
from api.schemas.simulation import FullSystemStateResponse, StateSummaryResponse
from api.websocket.manager import WebSocketManager


class StateService:
    def __init__(
        self,
        state_adapter: StateAdapter,
        ws_manager: WebSocketManager,
        history_max_points: int = 3600,
    ) -> None:
        self._adapter = state_adapter
        self._ws_manager = ws_manager
        self._max_points = history_max_points
        self._buffers: dict[tuple[str, str], deque[TelemetryHistoryPoint]] = defaultdict(
            lambda: deque(maxlen=self._max_points)
        )
        self._units: dict[tuple[str, str], str] = {}
        self._last_run_id: Optional[str] = None

    def get_full_state(self) -> FullSystemStateResponse:
        return self._adapter.build_full_state(ws_client_count=self._ws_manager.active_client_count)

    def get_summary(self) -> StateSummaryResponse:
        return self._adapter.build_summary()

    def get_clock(self) -> ClockStateResponse:
        return self.get_full_state().clock

    def get_infrastructure(self) -> InfrastructureSummaryResponse:
        return self.get_full_state().infrastructure

    def get_electrical(self) -> ElectricalOverviewResponse:
        return self.get_full_state().electrical

    def get_appliances(
        self, room_id: Optional[str] = None, circuit_id: Optional[str] = None
    ) -> list[ApplianceResponse]:
        items = self.get_full_state().appliances
        if room_id:
            items = [a for a in items if a.room_id == room_id]
        if circuit_id:
            items = [a for a in items if a.circuit_id == circuit_id]
        return items

    def get_sensors(
        self, parent_id: Optional[str] = None, measurement_type: Optional[str] = None
    ) -> list[SensorResponse]:
        items = self.get_full_state().sensors
        if parent_id:
            items = [s for s in items if s.parent_id == parent_id]
        if measurement_type:
            items = [s for s in items if s.measurement_type == measurement_type]
        return items

    def get_actuators(self, appliance_id: Optional[str] = None) -> list[ActuatorResponse]:
        items = self.get_full_state().actuators
        if appliance_id:
            items = [x for x in items if x.appliance_id == appliance_id]
        return items

    def get_faults(
        self,
        status: Optional[str] = None,
        domain: Optional[str] = None,
        target_id: Optional[str] = None,
    ) -> list[FaultResponse]:
        items = self.get_full_state().faults
        if status:
            items = [f for f in items if f.status.upper() == status.upper()]
        if domain:
            items = [f for f in items if f.domain.lower() == domain.lower()]
        if target_id:
            items = [f for f in items if f.target_id == target_id]
        return items

    def record_telemetry_sample(self) -> None:
        state = self.get_full_state()
        if self._last_run_id and state.simulation.run_id != self._last_run_id:
            self._buffers.clear()
        self._last_run_id = state.simulation.run_id

        tick = state.meta.snapshot_tick
        sim_ms = state.meta.snapshot_sim_time_ms

        def _append(target: str, metric: str, value: float, unit: str, quality: str = "GOOD") -> None:
            buf = self._buffers[(target, metric)]
            if buf and buf[-1].tick == tick:
                return
            buf.append(TelemetryHistoryPoint(tick=tick, sim_time_ms=sim_ms, value=float(value), quality=quality))
            self._units[(target, metric)] = unit

        sup = state.electrical.supply
        _append(sup.id, "active_power_w", sup.total_active_power_w, "W")
        for phase, v in sup.phase_voltages_v.items():
            _append(sup.id, f"voltage_{phase}", v, "V")
        for phase, i in sup.phase_currents_a.items():
            _append(sup.id, f"current_{phase}", i, "A")

        for r in state.infrastructure.rooms:
            _append(r.id, "temperature_c", r.temperature_c, "°C")
            if r.humidity_pct is not None:
                _append(r.id, "humidity_pct", r.humidity_pct, "%RH")

        for c in state.infrastructure.circuits:
            _append(c.id, "active_power_w", c.active_power_w, "W")
            for phase, i in c.current_a.items():
                _append(c.id, f"current_{phase}", i, "A")

        for s in state.sensors:
            if s.latest_measurement and s.latest_measurement.value is not None:
                _append(
                    s.id,
                    s.measurement_type,
                    s.latest_measurement.value,
                    s.unit,
                    s.latest_measurement.quality,
                )

    def query_history(
        self,
        *,
        target_id: str,
        metric: str,
        from_tick: Optional[int] = None,
        to_tick: Optional[int] = None,
        max_points: int = 500,
    ) -> TelemetryHistoryResponse:
        points = list(self._buffers.get((target_id, metric), ()))
        if from_tick is not None:
            points = [p for p in points if p.tick >= from_tick]
        if to_tick is not None:
            points = [p for p in points if p.tick <= to_tick]
        if len(points) > max_points > 0:
            step = max(1, len(points) // max_points)
            points = points[::step][-max_points:]
        return TelemetryHistoryResponse(
            target_id=target_id,
            metric=metric,
            unit=self._units.get((target_id, metric), ""),
            ticks=[p.tick for p in points],
            sim_times_ms=[p.sim_time_ms for p in points],
            values=[p.value for p in points],
            quality=[p.quality for p in points],
        )
