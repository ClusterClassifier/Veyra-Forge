"""Tick-indexed FaultScheduler managing fault activation and expiration transitions."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from veyra_forge.core.interfaces import SCHEMA_VERSION
from veyra_forge.faults.base import FaultInstance, FaultStatus
from veyra_forge.faults.registry import FaultRegistry


@dataclass(frozen=True)
class FaultTransitionBatch:
    expired: tuple[FaultInstance, ...]
    activated: tuple[FaultInstance, ...]


class FaultScheduler:
    """Manages time-ordered fault activations and expirations on integer master ticks."""

    def __init__(self) -> None:
        self.activations_by_tick: dict[int, list[str]] = {}
        self.expirations_by_tick: dict[int, list[str]] = {}

    def schedule_fault(self, fault: FaultInstance) -> None:
        self.activations_by_tick.setdefault(fault.start_tick, []).append(fault.uuid)
        if fault.end_tick is not None:
            self.expirations_by_tick.setdefault(fault.end_tick, []).append(fault.uuid)

    def cancel_fault(
        self, fault: FaultInstance, registry: FaultRegistry
    ) -> None:
        if fault.start_tick in self.activations_by_tick:
            self.activations_by_tick[fault.start_tick] = [
                u for u in self.activations_by_tick[fault.start_tick] if u != fault.uuid
            ]
            if not self.activations_by_tick[fault.start_tick]:
                del self.activations_by_tick[fault.start_tick]
        if fault.end_tick is not None and fault.end_tick in self.expirations_by_tick:
            self.expirations_by_tick[fault.end_tick] = [
                u for u in self.expirations_by_tick[fault.end_tick] if u != fault.uuid
            ]
            if not self.expirations_by_tick[fault.end_tick]:
                del self.expirations_by_tick[fault.end_tick]
        registry.mark_inactive(fault.uuid, FaultStatus.CANCELLED)

    def process_tick(
        self, current_tick: int, sim_time_ms: int, registry: FaultRegistry
    ) -> FaultTransitionBatch:
        expired_list: list[FaultInstance] = []
        activated_list: list[FaultInstance] = []

        # 1. Process expirations at or before current_tick first
        for t in sorted(list(self.expirations_by_tick.keys())):
            if t > current_tick:
                break
            uuids = self.expirations_by_tick.pop(t)
            faults = [
                registry.faults_by_uuid[u]
                for u in uuids
                if u in registry.faults_by_uuid
            ]
            faults.sort(key=lambda f: f.fault_id)
            for f in faults:
                if f.status == FaultStatus.ACTIVE:
                    registry.mark_inactive(f.uuid, FaultStatus.EXPIRED)
                    expired_list.append(f)

        # 2. Process activations at or before current_tick
        for t in sorted(list(self.activations_by_tick.keys())):
            if t > current_tick:
                break
            uuids = self.activations_by_tick.pop(t)
            faults = [
                registry.faults_by_uuid[u]
                for u in uuids
                if u in registry.faults_by_uuid
            ]
            faults.sort(key=lambda f: f.fault_id)
            for f in faults:
                if f.status == FaultStatus.SCHEDULED:
                    if f.end_tick is not None and f.end_tick <= current_tick:
                        registry.mark_inactive(f.uuid, FaultStatus.EXPIRED)
                        expired_list.append(f)
                    else:
                        registry.mark_active(f.uuid, sim_time_ms=sim_time_ms)
                        activated_list.append(f)

        return FaultTransitionBatch(
            expired=tuple(expired_list), activated=tuple(activated_list)
        )

    def serialize_state(self) -> dict[str, Any]:
        return {
            "schema_version": SCHEMA_VERSION,
            "activations_by_tick": {
                str(t): list(u) for t, u in sorted(self.activations_by_tick.items())
            },
            "expirations_by_tick": {
                str(t): list(u) for t, u in sorted(self.expirations_by_tick.items())
            },
        }

    def restore_state(self, state_dict: dict[str, Any]) -> None:
        self.activations_by_tick = {
            int(t): list(u)
            for t, u in state_dict.get("activations_by_tick", {}).items()
        }
        self.expirations_by_tick = {
            int(t): list(u)
            for t, u in state_dict.get("expirations_by_tick", {}).items()
        }
