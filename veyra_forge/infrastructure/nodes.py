"""Electrical graph vertices (nodes) and phase assignment rules."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from veyra_forge.core.interfaces import SCHEMA_VERSION, EntityIdentity


class NodeType(str, Enum):
    SUPPLY_SOURCE = "SUPPLY_SOURCE"
    DISTRIBUTION_BUS = "DISTRIBUTION_BUS"
    MCB_LINE = "MCB_LINE"
    MCB_LOAD = "MCB_LOAD"
    CIRCUIT_BUS = "CIRCUIT_BUS"
    APPLIANCE_TERMINAL = "APPLIANCE_TERMINAL"


class PhaseAssignment(str, Enum):
    SINGLE_PHASE = "SINGLE_PHASE"
    THREE_PHASE_L1 = "THREE_PHASE_L1"
    THREE_PHASE_L2 = "THREE_PHASE_L2"
    THREE_PHASE_L3 = "THREE_PHASE_L3"
    THREE_PHASE_ABC = "THREE_PHASE_ABC"

    def active_phases(self) -> tuple[str, ...]:
        if self == PhaseAssignment.SINGLE_PHASE:
            return ("L1",)
        if self == PhaseAssignment.THREE_PHASE_L1:
            return ("L1",)
        if self == PhaseAssignment.THREE_PHASE_L2:
            return ("L2",)
        if self == PhaseAssignment.THREE_PHASE_L3:
            return ("L3",)
        return ("L1", "L2", "L3")

    def can_feed(self, downstream: "PhaseAssignment") -> bool:
        """Check whether an upstream node with this phase config can feed a downstream node."""
        if self == PhaseAssignment.THREE_PHASE_ABC:
            return True
        if self == PhaseAssignment.SINGLE_PHASE:
            return downstream in (
                PhaseAssignment.SINGLE_PHASE,
                PhaseAssignment.THREE_PHASE_L1,
            )
        # Single tapped phase from 3-phase can only feed the same single phase or SINGLE_PHASE
        if downstream == PhaseAssignment.THREE_PHASE_ABC:
            return False
        if downstream == PhaseAssignment.SINGLE_PHASE:
            return True
        return self == downstream


@dataclass
class ElectricalNode:
    identity: EntityIdentity
    node_type: NodeType
    owner_uuid: str
    phase_config: PhaseAssignment
    nominal_voltage_v: float = 230.0
    is_energized: bool = False
    last_solved_voltage_v: dict[str, float] = field(default_factory=dict)

    def validate_phase_compatibility(self, downstream_node: "ElectricalNode") -> bool:
        return self.phase_config.can_feed(downstream_node.phase_config)

    def serialize_state(self) -> dict[str, Any]:
        return {
            "schema_version": SCHEMA_VERSION,
            "identity": self.identity.to_dict(),
            "node_type": self.node_type.value,
            "owner_uuid": self.owner_uuid,
            "phase_config": self.phase_config.value,
            "nominal_voltage_v": self.nominal_voltage_v,
            "is_energized": self.is_energized,
            "last_solved_voltage_v": dict(self.last_solved_voltage_v),
        }

    def restore_state(self, state_dict: dict[str, Any]) -> None:
        self.is_energized = bool(state_dict.get("is_energized", False))
        self.last_solved_voltage_v = {
            str(k): float(v)
            for k, v in state_dict.get("last_solved_voltage_v", {}).items()
        }
