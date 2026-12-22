"""Indexed FaultRegistry providing O(1) active fault lookup by target, domain, and scope."""

from __future__ import annotations

from typing import Any, Optional

from veyra_forge.core.interfaces import SCHEMA_VERSION, FaultEngineError
from veyra_forge.faults.base import FaultInstance, FaultScope, FaultStatus


class FaultRegistry:
    """Maintains indexed collections of scheduled, active, expired, and cancelled faults."""

    def __init__(self) -> None:
        self.faults_by_id: dict[str, FaultInstance] = {}
        self.faults_by_uuid: dict[str, FaultInstance] = {}
        self.active_faults: set[str] = set()
        self.active_by_target_uuid: dict[str, list[str]] = {}
        self.active_by_domain: dict[str, set[str]] = {}
        self.active_by_scope: dict[FaultScope, set[str]] = {s: set() for s in FaultScope}

    def add_fault(self, fault: FaultInstance) -> None:
        self.faults_by_id[fault.fault_id] = fault
        self.faults_by_uuid[fault.uuid] = fault

    def get_fault(self, fault_id_or_uuid: str) -> FaultInstance:
        if fault_id_or_uuid in self.faults_by_uuid:
            return self.faults_by_uuid[fault_id_or_uuid]
        if fault_id_or_uuid in self.faults_by_id:
            return self.faults_by_id[fault_id_or_uuid]
        raise FaultEngineError(
            f"Unknown fault '{fault_id_or_uuid}'", component_id=fault_id_or_uuid
        )

    def mark_active(self, fault_uuid: str, sim_time_ms: Optional[int] = None) -> None:
        fault = self.faults_by_uuid.get(fault_uuid)
        if fault is None:
            return
        fault.status = FaultStatus.ACTIVE
        if fault.activated_sim_time_ms is None and sim_time_ms is not None:
            fault.activated_sim_time_ms = sim_time_ms
        self.active_faults.add(fault_uuid)
        t_list = self.active_by_target_uuid.setdefault(fault.target_uuid, [])
        if fault_uuid not in t_list:
            t_list.append(fault_uuid)
        self.active_by_domain.setdefault(fault.domain, set()).add(fault_uuid)
        self.active_by_scope.setdefault(fault.scope, set()).add(fault_uuid)

    def mark_inactive(self, fault_uuid: str, new_status: FaultStatus) -> None:
        fault = self.faults_by_uuid.get(fault_uuid)
        if fault is None:
            return
        fault.status = new_status
        self.active_faults.discard(fault_uuid)
        if fault.target_uuid in self.active_by_target_uuid:
            self.active_by_target_uuid[fault.target_uuid] = [
                u for u in self.active_by_target_uuid[fault.target_uuid] if u != fault_uuid
            ]
            if not self.active_by_target_uuid[fault.target_uuid]:
                del self.active_by_target_uuid[fault.target_uuid]
        if fault.domain in self.active_by_domain:
            self.active_by_domain[fault.domain].discard(fault_uuid)
        if fault.scope in self.active_by_scope:
            self.active_by_scope[fault.scope].discard(fault_uuid)

    def get_active_for_target(self, target_uuid: str) -> list[FaultInstance]:
        uuids = self.active_by_target_uuid.get(target_uuid, [])
        faults = [self.faults_by_uuid[u] for u in uuids if u in self.faults_by_uuid]
        faults.sort(key=lambda f: (f.start_tick, f.fault_id))
        return faults

    def get_active_by_domain(self, domain: str) -> list[FaultInstance]:
        uuids = self.active_by_domain.get(domain, set())
        faults = [self.faults_by_uuid[u] for u in uuids if u in self.faults_by_uuid]
        faults.sort(key=lambda f: (f.start_tick, f.fault_id))
        return faults

    def list_faults(
        self,
        status_filter: Optional[str] = None,
        domain_filter: Optional[str] = None,
        target_filter: Optional[str] = None,
    ) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for f in sorted(self.faults_by_id.values(), key=lambda x: x.fault_id):
            if status_filter and f.status.value.lower() != status_filter.lower():
                continue
            if domain_filter and f.domain.lower() != domain_filter.lower():
                continue
            if (
                target_filter
                and f.target_id != target_filter
                and f.target_uuid != target_filter
            ):
                continue
            out.append(f.serialize_state())
        return out

    def serialize_state(self) -> dict[str, Any]:
        return {
            "schema_version": SCHEMA_VERSION,
            "faults": [
                self.faults_by_id[fid].serialize_state()
                for fid in sorted(self.faults_by_id.keys())
            ],
        }

    def restore_state(self, state_dict: dict[str, Any]) -> None:
        self.faults_by_id.clear()
        self.faults_by_uuid.clear()
        self.active_faults.clear()
        self.active_by_target_uuid.clear()
        self.active_by_domain.clear()
        self.active_by_scope = {s: set() for s in FaultScope}

        for fdata in state_dict.get("faults", []):
            fault = FaultInstance.from_dict(fdata)
            self.add_fault(fault)
            if fault.status == FaultStatus.ACTIVE:
                self.mark_active(fault.uuid, sim_time_ms=fault.activated_sim_time_ms)
