"""Physical electrical connectivity graph, validation, and solver topology view."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from typing import Any, Mapping

from veyra_forge.core.interfaces import (
    EntityType,
    GraphValidationError,
    ValidationResult,
)
from veyra_forge.infrastructure.connections import ConnectionType, ElectricalConnection
from veyra_forge.infrastructure.nodes import ElectricalNode, NodeType


@dataclass(frozen=True)
class SolverTopologyView:
    """Immutable conducting network snapshot passed to ElectricalSolver."""

    topology_version: int
    nodes: dict[str, ElectricalNode]
    all_connections: dict[str, ElectricalConnection]
    conducting_connections: dict[str, ElectricalConnection]
    supply_node_uuids: tuple[str, ...]
    reachable_nodes_by_phase: dict[str, frozenset[str]]
    ordered_node_uuids: tuple[str, ...]


class ElectricalGraph:
    """Validated graph of electrical nodes and cable/breaker connections."""

    def __init__(self) -> None:
        self.nodes: dict[str, ElectricalNode] = {}
        self.connections: dict[str, ElectricalConnection] = {}
        self.adjacency: dict[str, list[str]] = {}
        self.supply_node_uuids: set[str] = set()
        self.topology_version: int = 0

    def clear(self) -> None:
        self.nodes.clear()
        self.connections.clear()
        self.adjacency.clear()
        self.supply_node_uuids.clear()

    def add_node(self, node: ElectricalNode) -> None:
        uid = node.identity.uuid
        self.nodes[uid] = node
        self.adjacency.setdefault(uid, [])
        if node.node_type == NodeType.SUPPLY_SOURCE:
            self.supply_node_uuids.add(uid)

    def remove_node(self, node_uuid: str) -> None:
        for edge_uid in list(self.adjacency.get(node_uuid, [])):
            self.remove_connection(edge_uid)
        self.nodes.pop(node_uuid, None)
        self.adjacency.pop(node_uuid, None)
        self.supply_node_uuids.discard(node_uuid)

    def add_connection(self, conn: ElectricalConnection) -> None:
        uid = conn.identity.uuid
        self.connections[uid] = conn
        self.adjacency.setdefault(conn.from_node_uuid, [])
        self.adjacency.setdefault(conn.to_node_uuid, [])
        if uid not in self.adjacency[conn.from_node_uuid]:
            self.adjacency[conn.from_node_uuid].append(uid)
        if uid not in self.adjacency[conn.to_node_uuid]:
            self.adjacency[conn.to_node_uuid].append(uid)

    def remove_connection(self, conn_uuid: str) -> None:
        conn = self.connections.pop(conn_uuid, None)
        if conn is not None:
            if conn.from_node_uuid in self.adjacency:
                self.adjacency[conn.from_node_uuid] = [
                    e for e in self.adjacency[conn.from_node_uuid] if e != conn_uuid
                ]
            if conn.to_node_uuid in self.adjacency:
                self.adjacency[conn.to_node_uuid] = [
                    e for e in self.adjacency[conn.to_node_uuid] if e != conn_uuid
                ]

    def validate_topology(self, mcb_lookup: Mapping[str, Any] | None = None) -> ValidationResult:
        errors: list[str] = []
        warnings: list[str] = []

        if not self.supply_node_uuids:
            errors.append("Electrical graph must contain at least one SUPPLY_SOURCE node")

        for conn in self.connections.values():
            res = conn.validate(self.nodes)
            if not res.valid:
                errors.extend(res.errors)
            if (
                conn.connection_type == ConnectionType.BREAKER_LINK
                and mcb_lookup is not None
                and conn.mcb_uuid not in mcb_lookup
            ):
                errors.append(
                    f"BREAKER_LINK '{conn.identity.human_id}' references unknown MCB '{conn.mcb_uuid}'"
                )

        # Verify structural reachability (ignoring open MCBs) from supply to all appliance terminals
        reachable_structural: set[str] = set()
        q: deque[str] = deque(self.supply_node_uuids)
        reachable_structural.update(self.supply_node_uuids)
        while q:
            curr = q.popleft()
            for edge_uid in self.adjacency.get(curr, []):
                edge = self.connections.get(edge_uid)
                if edge is None:
                    continue
                nxt = (
                    edge.to_node_uuid
                    if edge.from_node_uuid == curr
                    else edge.from_node_uuid
                )
                if nxt not in reachable_structural:
                    reachable_structural.add(nxt)
                    q.append(nxt)

        for uid, node in self.nodes.items():
            if node.node_type == NodeType.APPLIANCE_TERMINAL and uid not in reachable_structural:
                errors.append(
                    f"APPLIANCE_TERMINAL '{node.identity.human_id}' has no electrical path to supply"
                )
            elif uid not in reachable_structural:
                warnings.append(f"Node '{node.identity.human_id}' is disconnected from supply")

        if not errors:
            self.topology_version += 1
            return ValidationResult.ok(warnings=warnings)
        return ValidationResult.fail(errors, warnings=warnings)

    def build_solver_view(
        self,
        mcb_lookup: Mapping[str, Any],
        active_circuit_faults_by_target: Mapping[str, list[Any]],
        energized_supply_phases: Mapping[str, bool],
    ) -> SolverTopologyView:
        conducting: dict[str, ElectricalConnection] = {}
        for uid, conn in self.connections.items():
            faults = list(active_circuit_faults_by_target.get(uid, []))
            if conn.is_conducting(mcb_lookup, faults):
                conducting[uid] = conn

        reachable_by_phase: dict[str, frozenset[str]] = {}
        for phase in ("L1", "L2", "L3"):
            if not energized_supply_phases.get(phase, False):
                reachable_by_phase[phase] = frozenset()
                continue
            visited: set[str] = set()
            q: deque[str] = deque()
            for sup_uid in sorted(self.supply_node_uuids):
                sup_node = self.nodes.get(sup_uid)
                if sup_node and phase in sup_node.phase_config.active_phases():
                    visited.add(sup_uid)
                    q.append(sup_uid)
            while q:
                curr = q.popleft()
                for edge_uid in self.adjacency.get(curr, []):
                    edge = conducting.get(edge_uid)
                    if edge is None:
                        continue
                    if edge.from_node_uuid == curr:
                        if phase in edge.phase_mapping:
                            nxt = edge.to_node_uuid
                            if nxt not in visited:
                                visited.add(nxt)
                                q.append(nxt)
                    elif edge.to_node_uuid == curr:
                        if phase in edge.phase_mapping.values():
                            nxt = edge.from_node_uuid
                            if nxt not in visited:
                                visited.add(nxt)
                                q.append(nxt)
            reachable_by_phase[phase] = frozenset(visited)

        ordered_nodes = tuple(
            sorted(self.nodes.keys(), key=lambda u: self.nodes[u].identity.human_id)
        )
        return SolverTopologyView(
            topology_version=self.topology_version,
            nodes=dict(self.nodes),
            all_connections=dict(self.connections),
            conducting_connections=conducting,
            supply_node_uuids=tuple(sorted(self.supply_node_uuids)),
            reachable_nodes_by_phase=reachable_by_phase,
            ordered_node_uuids=ordered_nodes,
        )

    def get_downstream_nodes(self, edge_uuid: str) -> set[str]:
        """Return nodes unreachable from supply if edge_uuid is opened."""
        before: set[str] = set()
        q: deque[str] = deque(self.supply_node_uuids)
        before.update(self.supply_node_uuids)
        while q:
            curr = q.popleft()
            for e_uid in self.adjacency.get(curr, []):
                edge = self.connections[e_uid]
                nxt = (
                    edge.to_node_uuid
                    if edge.from_node_uuid == curr
                    else edge.from_node_uuid
                )
                if nxt not in before:
                    before.add(nxt)
                    q.append(nxt)

        after: set[str] = set()
        q2: deque[str] = deque(self.supply_node_uuids)
        after.update(self.supply_node_uuids)
        while q2:
            curr = q2.popleft()
            for e_uid in self.adjacency.get(curr, []):
                if e_uid == edge_uuid:
                    continue
                edge = self.connections[e_uid]
                nxt = (
                    edge.to_node_uuid
                    if edge.from_node_uuid == curr
                    else edge.from_node_uuid
                )
                if nxt not in after:
                    after.add(nxt)
                    q2.append(nxt)

        return before - after

    def rebuild_from_registry(self, registry: Any) -> ValidationResult:
        self.clear()
        for node in registry.get_all_by_type(EntityType.NODE):
            self.add_node(node)
        for conn in registry.get_all_by_type(EntityType.CONNECTION):
            if conn.from_node_uuid in self.nodes and conn.to_node_uuid in self.nodes:
                self.add_connection(conn)
        mcbs = {m.identity.uuid: m for m in registry.get_all_by_type(EntityType.MCB)}
        res = self.validate_topology(mcb_lookup=mcbs)
        if not res.valid:
            raise GraphValidationError(
                "Graph rebuild validation failed: " + "; ".join(res.errors),
                component_id="electrical_graph",
                details={"errors": list(res.errors)},
            )
        return res

    def export_summary(self) -> dict[str, Any]:
        return {
            "topology_version": self.topology_version,
            "node_count": len(self.nodes),
            "connection_count": len(self.connections),
            "supply_nodes": [
                self.nodes[u].identity.human_id
                for u in sorted(self.supply_node_uuids)
                if u in self.nodes
            ],
            "nodes": [
                {
                    "id": n.identity.human_id,
                    "uuid": n.identity.uuid,
                    "type": n.node_type.value,
                    "phase": n.phase_config.value,
                    "energized": n.is_energized,
                    "voltages_v": dict(n.last_solved_voltage_v),
                }
                for n in sorted(self.nodes.values(), key=lambda x: x.identity.human_id)
            ],
            "connections": [
                {
                    "id": c.identity.human_id,
                    "uuid": c.identity.uuid,
                    "from": self.nodes[c.from_node_uuid].identity.human_id
                    if c.from_node_uuid in self.nodes
                    else c.from_node_uuid,
                    "to": self.nodes[c.to_node_uuid].identity.human_id
                    if c.to_node_uuid in self.nodes
                    else c.to_node_uuid,
                    "type": c.connection_type.value,
                    "r_ohm": c.resistance_ohm,
                    "closed": c.is_closed,
                    "currents_a": dict(c.last_solved_current_a),
                }
                for c in sorted(
                    self.connections.values(), key=lambda x: x.identity.human_id
                )
            ],
        }
