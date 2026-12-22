"""Thermal-magnetic electrical protection engine for MCBs."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Mapping

from veyra_forge.core.event_bus import EventCategory, SimulationEvent
from veyra_forge.core.interfaces import TickContext
from veyra_forge.infrastructure.mcb import MCB, MCBState


@dataclass(frozen=True)
class ProtectionEvaluationResult:
    tripped_mcb_uuids: tuple[str, ...]
    events_to_journal: tuple[SimulationEvent, ...]
    network_topology_changed: bool


@dataclass(frozen=True)
class ProtectionCommandResult:
    ok: bool
    mcb_id: str
    action: str
    message: str
    state_changed: bool
    event: SimulationEvent | None = None


class ProtectionEngine:
    """Evaluates MCB thermal overload and magnetic instantaneous trip behavior."""

    def evaluate_all(
        self,
        mcbs: list[MCB],
        solved_edge_currents: Mapping[str, Mapping[str, float]],
        tick_ctx: TickContext,
    ) -> ProtectionEvaluationResult:
        tripped: list[str] = []
        events: list[SimulationEvent] = []
        changed = False

        for mcb in sorted(mcbs, key=lambda m: m.identity.human_id):
            edge_currents = (
                solved_edge_currents.get(mcb.edge_uuid, {}) if mcb.edge_uuid else {}
            )
            i_max = max((abs(float(v)) for v in edge_currents.values()), default=0.0)
            i_n = max(1e-6, mcb.config.rated_current_a)
            ratio = i_max / i_n
            dt = tick_ctx.dt_seconds
            tau = max(1e-3, mcb.config.thermal_time_constant_s)

            if mcb.runtime_state.state == MCBState.CLOSED:
                # 1. Instantaneous magnetic trip check
                if i_max >= i_n * mcb.config.magnetic_trip_multiplier:
                    if mcb.trip("MAGNETIC_INSTANTANEOUS", tick_ctx.tick):
                        tripped.append(mcb.identity.uuid)
                        changed = True
                        events.append(
                            SimulationEvent.create(
                                category=EventCategory.PROTECTION_CONTROL,
                                event_type="mcb.tripped",
                                source="protection",
                                simulation_id=tick_ctx.simulation_id,
                                run_id=tick_ctx.run_id,
                                target_id=mcb.identity.human_id,
                                target_uuid=mcb.identity.uuid,
                                tick=tick_ctx.tick,
                                sim_time_ms=tick_ctx.sim_time_ms,
                                payload={
                                    "reason": "MAGNETIC_INSTANTANEOUS",
                                    "peak_current_a": round(i_max, 4),
                                    "rated_current_a": i_n,
                                    "thermal_load_fraction": round(
                                        mcb.runtime_state.thermal_load_fraction, 6
                                    ),
                                },
                            )
                        )
                    continue

                # 2. Time-dependent thermal overload integration
                if ratio > 1.0:
                    delta_thermal = ((ratio * ratio - 1.0) / tau) * dt
                    mcb.runtime_state.thermal_load_fraction += delta_thermal
                    if (
                        mcb.runtime_state.thermal_load_fraction
                        >= mcb.config.thermal_trip_threshold
                    ):
                        if mcb.trip("THERMAL_OVERLOAD", tick_ctx.tick):
                            tripped.append(mcb.identity.uuid)
                            changed = True
                            events.append(
                                SimulationEvent.create(
                                    category=EventCategory.PROTECTION_CONTROL,
                                    event_type="mcb.tripped",
                                    source="protection",
                                    simulation_id=tick_ctx.simulation_id,
                                    run_id=tick_ctx.run_id,
                                    target_id=mcb.identity.human_id,
                                    target_uuid=mcb.identity.uuid,
                                    tick=tick_ctx.tick,
                                    sim_time_ms=tick_ctx.sim_time_ms,
                                    payload={
                                        "reason": "THERMAL_OVERLOAD",
                                        "peak_current_a": round(i_max, 4),
                                        "rated_current_a": i_n,
                                        "thermal_load_fraction": round(
                                            mcb.runtime_state.thermal_load_fraction, 6
                                        ),
                                    },
                                )
                            )
                else:
                    # Cooling while closed and within rated current
                    mcb.runtime_state.thermal_load_fraction = max(
                        0.0,
                        mcb.runtime_state.thermal_load_fraction * math.exp(-dt / tau),
                    )
            else:
                # Cooling while TRIPPED / MANUALLY_OPEN / READY_FOR_RESET
                mcb.runtime_state.thermal_load_fraction = max(
                    0.0,
                    mcb.runtime_state.thermal_load_fraction * math.exp(-dt / tau),
                )
                if (
                    mcb.runtime_state.state == MCBState.TRIPPED
                    and mcb.runtime_state.thermal_load_fraction
                    <= mcb.config.cooldown_reset_threshold
                ):
                    if mcb.config.auto_reset_enabled:
                        mcb.runtime_state.state = MCBState.CLOSED
                        changed = True
                        events.append(
                            SimulationEvent.create(
                                category=EventCategory.PROTECTION_CONTROL,
                                event_type="mcb.auto_reset",
                                source="protection",
                                simulation_id=tick_ctx.simulation_id,
                                run_id=tick_ctx.run_id,
                                target_id=mcb.identity.human_id,
                                target_uuid=mcb.identity.uuid,
                                tick=tick_ctx.tick,
                                sim_time_ms=tick_ctx.sim_time_ms,
                                payload={
                                    "thermal_load_fraction": round(
                                        mcb.runtime_state.thermal_load_fraction, 6
                                    )
                                },
                            )
                        )

        return ProtectionEvaluationResult(
            tripped_mcb_uuids=tuple(tripped),
            events_to_journal=tuple(events),
            network_topology_changed=changed,
        )

    def handle_manual_command(
        self,
        mcb: MCB,
        action: str,
        tick_ctx: TickContext,
        source: str = "terminal",
    ) -> ProtectionCommandResult:
        act = action.lower().strip()
        prev_state = mcb.runtime_state.state
        if act == "open":
            ok, msg = mcb.manual_open(tick_ctx.tick)
            ev_type = "mcb.opened"
        elif act == "close":
            ok, msg = mcb.manual_close(tick_ctx.tick)
            ev_type = "mcb.closed"
        elif act == "reset":
            ok, msg = mcb.reset(tick_ctx.tick)
            ev_type = "mcb.reset"
        else:
            return ProtectionCommandResult(
                ok=False,
                mcb_id=mcb.identity.human_id,
                action=act,
                message=f"Unsupported MCB action '{action}'",
                state_changed=False,
            )

        state_changed = mcb.runtime_state.state != prev_state
        event = SimulationEvent.create(
            category=EventCategory.PROTECTION_CONTROL,
            event_type=ev_type if ok else "mcb.command_rejected",
            source=source,
            simulation_id=tick_ctx.simulation_id,
            run_id=tick_ctx.run_id,
            target_id=mcb.identity.human_id,
            target_uuid=mcb.identity.uuid,
            tick=tick_ctx.tick,
            sim_time_ms=tick_ctx.sim_time_ms,
            payload={
                "action": act,
                "ok": ok,
                "message": msg,
                "new_state": mcb.runtime_state.state.value,
            },
        )
        return ProtectionCommandResult(
            ok=ok,
            mcb_id=mcb.identity.human_id,
            action=act,
            message=msg,
            state_changed=state_changed,
            event=event,
        )
