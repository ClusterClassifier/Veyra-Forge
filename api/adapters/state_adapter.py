"""Translates immutable ReadOnlySystemView snapshots into versioned Pydantic models."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional

from api import API_SCHEMA_VERSION
from api.adapters.backend_adapter import BackendAdapter
from api.schemas.actuator import ActuatorResponse
from api.schemas.appliance import ApplianceResponse
from api.schemas.clock import ClockStateResponse
from api.schemas.common import SnapshotMeta
from api.schemas.diagnostics import (
    DiagnosticsOverviewResponse,
    MQTTDiagnosticsResponse,
    QueueMetricsResponse,
    WorkerStatusResponse,
)
from api.schemas.electrical import (
    EdgeVoltageDrop,
    ElectricalOverviewResponse,
    SolverDiagnosticsResponse,
    SupplyStatusResponse,
)
from api.schemas.fault import FaultResponse
from api.schemas.infrastructure import (
    CircuitResponse,
    DistributionBoardResponse,
    GraphEdgeResponse,
    GraphNodeResponse,
    InfrastructureSummaryResponse,
    MCBResponse,
    RoomResponse,
)
from api.schemas.sensor import (
    SensorMeasurementResponse,
    SensorProfileResponse,
    SensorResponse,
)
from api.schemas.simulation import (
    FullSystemStateResponse,
    SimulationIdentity,
    StateSummaryResponse,
)
from veyra_forge.core.orchestrator import ReadOnlySystemView


class StateAdapter:
    """Reads ReadOnlySystemView once per request to preserve single-tick consistency."""

    def __init__(self, backend: BackendAdapter) -> None:
        self._backend = backend

    def _meta(self, view: ReadOnlySystemView) -> SnapshotMeta:
        return SnapshotMeta(
            schema_version=API_SCHEMA_VERSION,
            snapshot_tick=int(view.clock.get("tick", 0)),
            snapshot_sim_time_ms=int(view.clock.get("sim_time_ms", 0)),
            server_wall_time_iso=datetime.now(timezone.utc).isoformat(),
        )

    def _clock(self, view: ReadOnlySystemView) -> ClockStateResponse:
        c = view.clock
        return ClockStateResponse(
            state=str(c.get("state", "STOPPED")),
            tick=int(c.get("tick", 0)),
            sim_time_ms=int(c.get("sim_time_ms", 0)),
            tick_duration_ms=int(c.get("tick_duration_ms", 100)),
            speed_multiplier=float(c.get("speed_multiplier", 1.0)),
            missed_deadlines_count=int(c.get("missed_deadlines_count", 0)),
            last_tick_duration_real_ms=float(c.get("last_tick_duration_real_ms", 0.0)),
            wall_time_iso=str(c.get("wall_time_iso", "")),
        )

    def _identity(self, view: ReadOnlySystemView) -> SimulationIdentity:
        return SimulationIdentity(
            simulation_id=view.simulation_id,
            run_id=view.run_id,
            state=view.simulation_state,
            master_seed=view.seed_summary.get("master_seed") if isinstance(view.seed_summary, dict) else None,
        )

    def _infrastructure(self, view: ReadOnlySystemView) -> InfrastructureSummaryResponse:
        uuid_to_id: dict[str, str] = {}
        for items in (view.hierarchy.get("entities", {}) or {}).values():
            for it in items:
                if "uuid" in it and "human_id" in it:
                    uuid_to_id[str(it["uuid"])] = str(it["human_id"])

        rooms = [
            RoomResponse(
                id=str(r.get("id", "")),
                uuid=str(r.get("uuid", "")),
                name=str(r.get("name", "")),
                temperature_c=float(r.get("temperature_c", 20.0)),
                humidity_pct=r.get("humidity_pct"),
                ambient_temperature_c=float(r.get("ambient_temperature_c", 20.0)),
                door_open=bool(r.get("door_open", False)),
                occupancy_heat_gain_w=float(r.get("occupancy_heat_gain_w", 0.0)),
                last_net_thermal_power_w=float(r.get("net_thermal_power_w", 0.0)),
                circuit_ids=[c["id"] for c in view.circuits if c.get("room_id") == r.get("id") or str(c.get("id", "")).startswith(f"{r.get('id')}-")],
            )
            for r in view.rooms
        ]

        dbs = [
            DistributionBoardResponse(
                id=str(db.get("id", "")),
                uuid=str(db.get("uuid", "")),
                name=str(db.get("name", "")),
                parent_board_id=db.get("parent_board_id"),
                phase_config=str(db.get("phase", "SINGLE_PHASE")),
                circuit_ids=list(db.get("circuit_ids", [])),
                sub_board_ids=list(db.get("sub_board_ids", [])),
                phase_currents_a={k: float(v) for k, v in (db.get("phase_currents_a") or {}).items()},
                total_power_w=float(db.get("total_power_w", 0.0)),
            )
            for db in view.distribution_boards
        ]

        mcbs = [
            MCBResponse(
                id=str(m.get("id", "")),
                uuid=str(m.get("uuid", "")),
                circuit_id=m.get("circuit_id") or str(m.get("id", "")).replace("MCB-", "", 1),
                state=str(m.get("state", "CLOSED")),
                rated_current_a=float(m.get("rated_current_a", 16.0)),
                poles=int(m.get("poles", 1)),
                curve_type=str(m.get("curve", "TYPE_B")),
                thermal_load_fraction=float(m.get("thermal_load_pct", 0.0)) / 100.0,
                last_trip_reason=m.get("last_trip_reason"),
                last_trip_tick=m.get("last_trip_tick"),
                trip_count=int(m.get("trip_count", 0)),
                can_reset=bool(m.get("can_reset", False)),
            )
            for m in view.mcbs
        ]

        circuits = [
            CircuitResponse(
                id=str(c.get("id", "")),
                uuid=str(c.get("uuid", "")),
                room_id=c.get("room_id") or (str(c.get("id", "")).split("-")[0] if "-" in str(c.get("id", "")) else None),
                distribution_board_id=c.get("distribution_board_id") or (dbs[0].id if dbs else None),
                mcb_id=c.get("mcb_id") or f"MCB-{c.get('id', '')}",
                phase_config=str(c.get("phase", "SINGLE_PHASE")),
                appliance_ids=[
                    a["id"]
                    for a in view.appliances
                    if uuid_to_id.get(str(a.get("circuit_uuid", ""))) == c.get("id")
                    or str(a.get("id", "")).startswith(f"{c.get('id')}-")
                ],
                current_a={k: float(v) for k, v in (c.get("currents_a") or {}).items()},
                active_power_w=float(c.get("active_power_w", 0.0)),
                is_energized=bool(c.get("energized", False)),
            )
            for c in view.circuits
        ]

        graph_nodes = [
            GraphNodeResponse(
                id=str(n.get("id", "")),
                uuid=str(n.get("uuid", "")),
                node_type=str(n.get("type", "")),
                phase_config=str(n.get("phase", "SINGLE_PHASE")),
                is_energized=bool(n.get("energized", False)),
                voltages_v={k: float(v) for k, v in (n.get("voltages_v") or {}).items()},
                label=str(n.get("label") or n.get("id", "")),
            )
            for n in (view.graph.get("nodes") or [])
        ]

        graph_edges = [
            GraphEdgeResponse(
                id=str(e.get("id", "")),
                uuid=str(e.get("uuid", "")),
                source=str(e.get("from_node") or e.get("source", "")),
                target=str(e.get("to_node") or e.get("target", "")),
                connection_type=str(e.get("type", "CIRCUIT_CABLE")),
                resistance_ohm=float(e.get("resistance_ohm", 0.0)),
                reactance_ohm=float(e.get("reactance_ohm", 0.0)),
                phase_mapping=dict(e.get("phase_mapping") or {}),
                is_closed=bool(e.get("is_closed", True)),
                current_a={k: float(v) for k, v in (e.get("currents_a") or {}).items()},
                voltage_drop_v={k: float(v) for k, v in (e.get("voltage_drop_v") or {}).items()},
            )
            for e in (view.graph.get("connections") or view.graph.get("edges") or [])
        ]

        return InfrastructureSummaryResponse(
            rooms=rooms,
            distribution_boards=dbs,
            circuits=circuits,
            mcbs=mcbs,
            nodes=graph_nodes,
            edges=graph_edges,
            hierarchy=view.hierarchy,
        )

    def _appliances(self, view: ReadOnlySystemView) -> list[ApplianceResponse]:
        uuid_to_id: dict[str, str] = {}
        for items in (view.hierarchy.get("entities", {}) or {}).values():
            for it in items:
                if "uuid" in it and "human_id" in it:
                    uuid_to_id[str(it["uuid"])] = str(it["human_id"])

        out: list[ApplianceResponse] = []
        for a in view.appliances:
            aid = str(a.get("id", ""))
            elec = a.get("electrical") or {}
            out.append(
                ApplianceResponse(
                    id=aid,
                    uuid=str(a.get("uuid", "")),
                    appliance_type=str(a.get("type", "")),
                    model_version=str(a.get("model_version", "1.0.0")),
                    room_id=uuid_to_id.get(str(a.get("room_uuid", ""))) or a.get("room_id"),
                    circuit_id=uuid_to_id.get(str(a.get("circuit_uuid", ""))) or a.get("circuit_id"),
                    phase_config=str(a.get("phase", "SINGLE_PHASE")),
                    is_energized=bool(elec.get("is_energized", a.get("energized", a.get("is_energized", False)))),
                    terminal_voltage_v={k: float(v) for k, v in (elec.get("terminal_voltage_v") or a.get("terminal_voltage_v") or {}).items()},
                    current_a={k: float(v) for k, v in (elec.get("current_a") or a.get("currents_a") or a.get("current_a") or {}).items()},
                    active_power_w=float(elec.get("active_power_w", a.get("active_power_w", 0.0))),
                    power_factor=elec.get("power_factor", a.get("power_factor")),

                    internal_state=dict(a.get("internal_state") or {}),
                    operating_params=dict(a.get("operating_params") or a.get("params") or {}),
                    sensor_ids=[str(s.get("sensor_id")) for s in view.sensors if s.get("parent_id") == aid],
                    actuator_ids=[str(x.get("actuator_id")) for x in view.actuators if x.get("appliance_id") == aid],
                    active_fault_ids=[str(f.get("fault_id")) for f in view.faults if f.get("target_id") == aid and f.get("status") == "ACTIVE"],
                )
            )
        return out

    def _sensors(self, view: ReadOnlySystemView) -> list[SensorResponse]:
        out: list[SensorResponse] = []
        for s in view.sensors:
            sid = str(s.get("sensor_id", ""))
            val = s.get("value")
            latest = SensorMeasurementResponse(
                sensor_id=sid,
                object_id=str(s.get("parent_id", "")),
                measurement_type=str(s.get("measurement_type", "")),
                value=float(val) if isinstance(val, (int, float)) else None,
                unit=str(s.get("unit", "")),
                tick=s.get("last_sample_tick"),
                sim_time_ms=int(view.clock.get("sim_time_ms", 0)) if s.get("last_sample_tick") is not None else None,
                quality=str(s.get("quality", "UNAVAILABLE")),
            )
            out.append(
                SensorResponse(
                    id=sid,
                    uuid=str(s.get("sensor_uuid", "")),
                    parent_id=str(s.get("parent_id", "")),
                    measurement_type=str(s.get("measurement_type", "")),
                    unit=str(s.get("unit", "")),
                    sampling_interval_ticks=int(s.get("interval_ticks", 1)),
                    enabled=bool(s.get("enabled", True)),
                    profile=SensorProfileResponse(
                        accumulated_drift=float(s.get("accumulated_drift", 0.0)),
                        noise_std_dev=float(s.get("noise_std_dev", 0.0)),
                        static_bias=float(s.get("static_bias", 0.0)),
                        drift_rate_per_hour=float(s.get("drift_rate_per_hour", 0.0)),
                    ),
                    latest_measurement=latest,
                    active_fault_ids=[str(f.get("fault_id")) for f in view.faults if f.get("target_id") == sid and f.get("status") == "ACTIVE"],
                )
            )
        return out

    def _actuators(self, view: ReadOnlySystemView) -> list[ActuatorResponse]:
        return [
            ActuatorResponse(
                id=str(x.get("actuator_id", "")),
                uuid=str(x.get("actuator_uuid", "")),
                appliance_id=str(x.get("appliance_id", "")),
                role_name=str(x.get("role_name", "")),
                actuator_type=str(x.get("type", "")),
                unit=str(x.get("unit", "")),
                target_value=x.get("target_value"),
                current_value=x.get("current_value"),
                min_value=x.get("min_value"),
                max_value=x.get("max_value"),
                allowed_states=x.get("allowed_states"),
                max_ramp_rate_per_sec=x.get("max_ramp_rate_per_sec"),
                actuation_delay_ticks=int(x.get("actuation_delay_ticks", 0)),
                is_stuck=bool(x.get("is_stuck", False)),
                last_command_id=x.get("last_command_id"),
                last_updated_tick=int(x.get("last_updated_tick", 0)),
            )
            for x in view.actuators
        ]

    def _faults(self, view: ReadOnlySystemView) -> list[FaultResponse]:
        return [
            FaultResponse(
                fault_id=str(f.get("fault_id", "")),
                uuid=str(f.get("uuid", "")),
                domain=str(f.get("domain", "")),
                fault_type=str(f.get("fault_type", "")),
                scope=str(f.get("scope", f.get("domain", ""))),
                target_id=str(f.get("target_id", "")),
                target_uuid=f.get("target_uuid"),
                status=str(f.get("status", "ACTIVE")),
                start_tick=int(f.get("start_tick", 0)),
                end_tick=f.get("end_tick"),
                severity=float(f.get("severity", 1.0)),
                parameters=dict(f.get("parameters") or {}),
                rng_stream_key=f.get("rng_stream_key"),
                creation_event_id=f.get("creation_event_id"),
                activation_event_id=f.get("activation_event_id"),
            )
            for f in view.faults
        ]

    def _electrical(
        self,
        view: ReadOnlySystemView,
        meta: SnapshotMeta,
        infra: InfrastructureSummaryResponse,
    ) -> ElectricalOverviewResponse:
        sup = view.supply or {}
        eff = sup.get("effective") or {}
        supply_resp = SupplyStatusResponse(
            id=str(sup.get("id", "SUP-01")),
            phase_system=str(sup.get("phase_system", "SINGLE_PHASE")),
            nominal_voltage_v=float(sup.get("nominal_voltage_v", 230.0)),
            nominal_frequency_hz=float(sup.get("nominal_frequency_hz", 50.0)),
            frequency_hz=float(eff.get("frequency_hz", 50.0)),
            phase_voltages_v={k: float(v) for k, v in (eff.get("phase_voltages_v") or {}).items()},
            phase_currents_a={k: float(v) for k, v in (sup.get("phase_currents_a") or {}).items()},
            phase_energized={k: bool(v) for k, v in (eff.get("phase_energized") or {}).items()},
            total_active_power_w=float(sup.get("total_power_w", sup.get("total_active_power_w", 0.0))),
            total_reactive_power_var=float(sup.get("total_reactive_power_var", 0.0)),
            total_apparent_power_va=float(sup.get("total_apparent_power_va", 0.0)),
            power_factor=sup.get("power_factor"),
            active_supply_fault_ids=list(eff.get("active_supply_fault_ids") or []),
        )
        drops = [
            EdgeVoltageDrop(
                edge_id=e.id,
                source=e.source,
                target=e.target,
                resistance_ohm=e.resistance_ohm,
                current_a=e.current_a,
                voltage_drop_v=e.voltage_drop_v,
            )
            for e in infra.edges
        ]
        sm = view.last_solve_meta or {}
        solver = SolverDiagnosticsResponse(
            converged=bool(sm.get("converged", True)),
            iterations_used=int(sm.get("iterations_used", 0)),
            recalculations_used=int(sm.get("recalculations", 0)),
            max_residual_v=float(sm.get("max_residual_v", 0.0)),
            last_solve_duration_ms=float(sm.get("solve_duration_ms", 0.0)),
            last_error=str(view.last_error.get("message")) if isinstance(view.last_error, dict) else None,
        )
        return ElectricalOverviewResponse(
            meta=meta,
            supply=supply_resp,
            distribution_boards=infra.distribution_boards,
            circuits=infra.circuits,
            voltage_drops=drops,
            solver=solver,
        )

    def _diagnostics(self, view: ReadOnlySystemView, ws_client_count: int = 0) -> DiagnosticsOverviewResponse:
        wh = self._backend.get_worker_health()
        sm = view.last_solve_meta or {}
        return DiagnosticsOverviewResponse(
            workers=[WorkerStatusResponse(**w) for w in wh["workers"]],
            mqtt=MQTTDiagnosticsResponse(**wh["mqtt"]),
            queues=QueueMetricsResponse(**wh["queues"], ws_client_count=ws_client_count),
            solver=SolverDiagnosticsResponse(
                converged=bool(sm.get("converged", True)),
                iterations_used=int(sm.get("iterations_used", 0)),
                recalculations_used=int(sm.get("recalculations", 0)),
                last_error=str(view.last_error.get("message")) if isinstance(view.last_error, dict) else None,
            ),
            last_error=view.last_error,
        )

    def build_full_state(self, ws_client_count: int = 0) -> FullSystemStateResponse:
        view = self._backend.get_read_view()
        meta = self._meta(view)
        infra = self._infrastructure(view)
        return FullSystemStateResponse(
            meta=meta,
            simulation=self._identity(view),
            clock=self._clock(view),
            infrastructure=infra,
            appliances=self._appliances(view),
            sensors=self._sensors(view),
            actuators=self._actuators(view),
            faults=self._faults(view),
            electrical=self._electrical(view, meta, infra),
            diagnostics=self._diagnostics(view, ws_client_count=ws_client_count),
        )

    def build_summary(self) -> StateSummaryResponse:
        view = self._backend.get_read_view()
        meta = self._meta(view)
        sup = view.supply or {}
        eff = sup.get("effective") or {}
        voltages = list((eff.get("phase_voltages_v") or {}).values())
        avg_v = sum(voltages) / len(voltages) if voltages else float(sup.get("nominal_voltage_v", 0.0))
        return StateSummaryResponse(
            meta=meta,
            simulation=self._identity(view),
            clock=self._clock(view),
            total_active_power_w=float(sup.get("total_power_w", sup.get("total_active_power_w", 0.0))),
            supply_voltage_v=round(avg_v, 2),
            room_count=len(view.rooms),
            circuit_count=len(view.circuits),
            appliance_count=len(view.appliances),
            active_fault_count=sum(1 for f in view.faults if f.get("status") == "ACTIVE"),
            tripped_mcb_count=sum(1 for m in view.mcbs if m.get("state") == "TRIPPED"),
        )
