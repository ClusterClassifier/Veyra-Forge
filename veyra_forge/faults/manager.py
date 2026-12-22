"""Central FaultManager coordinating independent fault domains, scheduling, and effect contexts."""

from __future__ import annotations

import copy
from typing import Any, Optional

from veyra_forge.core.event_bus import EventCategory, SimulationEvent
from veyra_forge.core.interfaces import (
    SCHEMA_VERSION,
    EntityType,
    FaultEngineError,
    TickContext,
)
from veyra_forge.core.registry import ObjectRegistry
from veyra_forge.core.rng import RNGManager
from veyra_forge.faults.base import (
    BaseFaultDomain,
    FaultEffectContext,
    FaultInstance,
    FaultStatus,
)
from veyra_forge.faults.registry import FaultRegistry
from veyra_forge.faults.scheduler import FaultScheduler


class FaultManager:
    """Central fault lifecycle and effect coordinator across supply, circuit, appliance, and sensor domains."""

    def __init__(
        self,
        object_registry: ObjectRegistry,
        rng_manager: RNGManager,
    ) -> None:
        self._object_registry = object_registry
        self._rng_manager = rng_manager
        self._domains: dict[str, BaseFaultDomain] = {}
        self.fault_registry = FaultRegistry()
        self.fault_scheduler = FaultScheduler()

    def register_domain(self, domain: BaseFaultDomain) -> None:
        self._domains[domain.DOMAIN_NAME] = domain

    def get_domain(self, domain_name: str) -> BaseFaultDomain:
        dom = self._domains.get(domain_name)
        if dom is None:
            raise FaultEngineError(
                f"Unknown fault domain '{domain_name}'", component_id="fault_manager"
            )
        return dom

    def create_fault(
        self,
        *,
        domain: str,
        fault_type: str,
        target_id_or_uuid: str,
        start_tick: Optional[int],
        duration_ticks: Optional[int],
        severity: float = 1.0,
        parameters: Optional[dict[str, Any]] = None,
        source_event_id: str = "",
        current_tick: int = 0,
        simulation_id: str = "",
        run_id: str = "",
        sim_time_ms: int = 0,
    ) -> tuple[FaultInstance, SimulationEvent]:
        dom = self.get_domain(domain)
        try:
            target_rec = self._object_registry.get_record(target_id_or_uuid)
        except Exception as exc:
            raise FaultEngineError(
                f"Fault target '{target_id_or_uuid}' not found",
                component_id="fault_manager",
                tick=current_tick,
            ) from exc

        params = copy.deepcopy(parameters or {})
        val = dom.validate_fault_spec(fault_type, target_rec.obj, params, severity)
        if not val.valid:
            raise FaultEngineError(
                "; ".join(val.errors),
                component_id=target_rec.identity.human_id,
                tick=current_tick,
            )

        eff_start = current_tick if start_tick is None else int(start_tick)
        if duration_ticks is not None and int(duration_ticks) <= 0:
            raise FaultEngineError(
                f"duration_ticks must be positive, got {duration_ticks}",
                component_id="fault_manager",
                tick=current_tick,
            )
        end_tick = (
            eff_start + int(duration_ticks) if duration_ticks is not None else None
        )

        # Enrich circuit faults with circuit's node/edge UUID so solver can index in O(1)
        if domain == "circuit" and hasattr(target_rec.obj, "circuit_node_uuid"):
            params.setdefault("node_uuid", target_rec.obj.circuit_node_uuid)
            mcb_uid = getattr(target_rec.obj, "mcb_uuid", None)
            if mcb_uid:
                try:
                    mcb_obj = self._object_registry.get_by_uuid(mcb_uid)
                    if mcb_obj.edge_uuid:
                        params.setdefault("edge_uuid", mcb_obj.edge_uuid)
                except Exception:
                    pass

        fault_ident = self._object_registry.allocate_id(EntityType.FAULT)
        rng_stream = self._rng_manager.fork_fault_stream(fault_ident.human_id, domain)

        fault = FaultInstance(
            fault_id=fault_ident.human_id,
            uuid=fault_ident.uuid,
            domain=domain,
            fault_type=fault_type,
            scope=dom.resolve_scope(target_rec.obj),
            target_id=target_rec.identity.human_id,
            target_uuid=target_rec.identity.uuid,
            start_tick=eff_start,
            end_tick=end_tick,
            duration_ticks=duration_ticks,
            severity=float(severity),
            parameters=params,
            rng_stream_key=rng_stream.stream_key,
            status=FaultStatus.SCHEDULED,
            creation_event_id=source_event_id,
        )
        self._object_registry.register(fault, fault_ident)
        self.fault_registry.add_fault(fault)
        self.fault_scheduler.schedule_fault(fault)

        event = SimulationEvent.create(
            category=EventCategory.FAULT,
            event_type="fault.created",
            source="fault_manager",
            simulation_id=simulation_id,
            run_id=run_id,
            target_id=fault.target_id,
            target_uuid=fault.target_uuid,
            tick=current_tick,
            sim_time_ms=sim_time_ms,
            payload=fault.serialize_state(),
        )
        return fault, event

    def remove_fault(
        self,
        fault_id_or_uuid: str,
        current_tick: int,
        reason: str = "operator_cancelled",
        simulation_id: str = "",
        run_id: str = "",
        sim_time_ms: int = 0,
    ) -> tuple[FaultInstance, SimulationEvent]:
        fault = self.fault_registry.get_fault(fault_id_or_uuid)
        self.fault_scheduler.cancel_fault(fault, self.fault_registry)
        event = SimulationEvent.create(
            category=EventCategory.FAULT,
            event_type="fault.cancelled",
            source="fault_manager",
            simulation_id=simulation_id,
            run_id=run_id,
            target_id=fault.target_id,
            target_uuid=fault.target_uuid,
            tick=current_tick,
            sim_time_ms=sim_time_ms,
            payload={
                "fault_id": fault.fault_id,
                "fault_uuid": fault.uuid,
                "reason": reason,
            },
        )
        return fault, event

    def advance_tick(self, tick_ctx: TickContext) -> list[SimulationEvent]:
        batch = self.fault_scheduler.process_tick(
            tick_ctx.tick, tick_ctx.sim_time_ms, self.fault_registry
        )
        events: list[SimulationEvent] = []
        for f in batch.expired:
            events.append(
                SimulationEvent.create(
                    category=EventCategory.FAULT,
                    event_type="fault.expired",
                    source="fault_manager",
                    simulation_id=tick_ctx.simulation_id,
                    run_id=tick_ctx.run_id,
                    target_id=f.target_id,
                    target_uuid=f.target_uuid,
                    tick=tick_ctx.tick,
                    sim_time_ms=tick_ctx.sim_time_ms,
                    payload={"fault_id": f.fault_id, "domain": f.domain, "fault_type": f.fault_type},
                )
            )
        for f in batch.activated:
            ev = SimulationEvent.create(
                category=EventCategory.FAULT,
                event_type="fault.activated",
                source="fault_manager",
                simulation_id=tick_ctx.simulation_id,
                run_id=tick_ctx.run_id,
                target_id=f.target_id,
                target_uuid=f.target_uuid,
                tick=tick_ctx.tick,
                sim_time_ms=tick_ctx.sim_time_ms,
                payload={"fault_id": f.fault_id, "domain": f.domain, "fault_type": f.fault_type},
            )
            f.activation_event_id = ev.event_id
            events.append(ev)
        return events

    def get_domain_effects(
        self, domain: str, tick_ctx: TickContext
    ) -> list[FaultEffectContext]:
        dom = self._domains.get(domain)
        if dom is None:
            return []
        effects: list[FaultEffectContext] = []
        for f in self.fault_registry.get_active_by_domain(domain):
            rng = self._rng_manager.get_stream(f.rng_stream_key)
            effects.append(dom.build_effect_context(f, tick_ctx, rng))
        return effects

    def get_target_effects(
        self, target_uuid: str, tick_ctx: TickContext
    ) -> list[FaultEffectContext]:
        effects: list[FaultEffectContext] = []
        for f in self.fault_registry.get_active_for_target(target_uuid):
            dom = self._domains.get(f.domain)
            if dom is None:
                continue
            rng = self._rng_manager.get_stream(f.rng_stream_key)
            effects.append(dom.build_effect_context(f, tick_ctx, rng))
        return effects

    def serialize_state(self) -> dict[str, Any]:
        return {
            "schema_version": SCHEMA_VERSION,
            "registry": self.fault_registry.serialize_state(),
            "scheduler": self.fault_scheduler.serialize_state(),
        }

    def restore_state(self, state_dict: dict[str, Any]) -> None:
        self.fault_registry.restore_state(state_dict.get("registry", {}))
        self.fault_scheduler.restore_state(state_dict.get("scheduler", {}))
