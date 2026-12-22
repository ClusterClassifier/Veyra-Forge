"""Electrical graph edges (cables, bus links, and breaker-controlled links)."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Mapping, Optional

from veyra_forge.core.interfaces import (
    SCHEMA_VERSION,
    EntityIdentity,
    ValidationResult,
)
from veyra_forge.infrastructure.nodes import ElectricalNode


class ConnectionType(str, Enum):
    FEEDER_CABLE = "FEEDER_CABLE"
    CIRCUIT_CABLE = "CIRCUIT_CABLE"
    BREAKER_LINK = "BREAKER_LINK"
    BUS_LINK = "BUS_LINK"


@dataclass
class ElectricalConnection:
    identity: EntityIdentity
    from_node_uuid: str
    to_node_uuid: str
    connection_type: ConnectionType
    phase_mapping: dict[str, str]
    resistance_ohm: float = 0.05
    reactance_ohm: float = 0.0
    length_m: Optional[float] = None
    max_current_rating_a: Optional[float] = None
    mcb_uuid: Optional[str] = None
    is_closed: bool = True
    last_solved_current_a: dict[str, float] = field(default_factory=dict)
    last_voltage_drop_v: dict[str, float] = field(default_factory=dict)

    def effective_impedance(
        self, active_faults: list[Any]
    ) -> tuple[float, float]:
        """Compute (effective_r, effective_x) accounting for circuit fault overrides without mutating base config."""
        eff_r = self.resistance_ohm
        eff_x = self.reactance_ohm
        for fault_ctx in active_faults:
            if getattr(fault_ctx, "fault_type", None) == "high_resistance_connection":
                eff_r += float(fault_ctx.parameters.get("added_resistance_ohm", 0.0))
        return max(1e-6, eff_r), max(0.0, eff_x)

    def is_conducting(
        self,
        mcb_lookup: Mapping[str, Any],
        active_faults: list[Any],
    ) -> bool:
        if not self.is_closed:
            return False
        if self.connection_type == ConnectionType.BREAKER_LINK and self.mcb_uuid:
            mcb = mcb_lookup.get(self.mcb_uuid)
            if mcb is not None and not mcb.is_conducting():
                return False
        for fault_ctx in active_faults:
            if getattr(fault_ctx, "fault_type", None) == "open_circuit":
                return False
        return True

    def validate(self, node_lookup: Mapping[str, ElectricalNode]) -> ValidationResult:
        errors: list[str] = []
        if self.from_node_uuid == self.to_node_uuid:
            errors.append(
                f"Connection '{self.identity.human_id}' cannot be a self-loop"
            )
        from_node = node_lookup.get(self.from_node_uuid)
        to_node = node_lookup.get(self.to_node_uuid)
        if from_node is None:
            errors.append(
                f"Connection '{self.identity.human_id}' missing from_node '{self.from_node_uuid}'"
            )
        if to_node is None:
            errors.append(
                f"Connection '{self.identity.human_id}' missing to_node '{self.to_node_uuid}'"
            )
        if self.resistance_ohm < 0.0:
            errors.append(
                f"Connection '{self.identity.human_id}' has negative resistance {self.resistance_ohm}"
            )
        if self.reactance_ohm < 0.0:
            errors.append(
                f"Connection '{self.identity.human_id}' has negative reactance {self.reactance_ohm}"
            )
        if not self.phase_mapping:
            errors.append(
                f"Connection '{self.identity.human_id}' has empty phase_mapping"
            )
        elif from_node is not None and to_node is not None:
            if not from_node.validate_phase_compatibility(to_node):
                errors.append(
                    f"Phase mismatch on '{self.identity.human_id}': "
                    f"{from_node.phase_config.value} -> {to_node.phase_config.value}"
                )
            from_phases = set(from_node.phase_config.active_phases())
            to_phases = set(to_node.phase_config.active_phases())
            seen_to: set[str] = set()
            for p_from, p_to in self.phase_mapping.items():
                if p_from not in from_phases:
                    errors.append(
                        f"Connection '{self.identity.human_id}' maps absent upstream phase {p_from}"
                    )
                if p_to not in to_phases:
                    errors.append(
                        f"Connection '{self.identity.human_id}' maps absent downstream phase {p_to}"
                    )
                if p_to in seen_to:
                    errors.append(
                        f"Connection '{self.identity.human_id}' shorts multiple phases onto {p_to}"
                    )
                seen_to.add(p_to)
        if self.connection_type == ConnectionType.BREAKER_LINK and not self.mcb_uuid:
            errors.append(
                f"BREAKER_LINK '{self.identity.human_id}' must reference an mcb_uuid"
            )
        return ValidationResult.ok() if not errors else ValidationResult.fail(errors)

    def serialize_state(self) -> dict[str, Any]:
        return {
            "schema_version": SCHEMA_VERSION,
            "identity": self.identity.to_dict(),
            "from_node_uuid": self.from_node_uuid,
            "to_node_uuid": self.to_node_uuid,
            "connection_type": self.connection_type.value,
            "phase_mapping": dict(self.phase_mapping),
            "resistance_ohm": self.resistance_ohm,
            "reactance_ohm": self.reactance_ohm,
            "length_m": self.length_m,
            "max_current_rating_a": self.max_current_rating_a,
            "mcb_uuid": self.mcb_uuid,
            "is_closed": self.is_closed,
            "last_solved_current_a": dict(self.last_solved_current_a),
            "last_voltage_drop_v": dict(self.last_voltage_drop_v),
        }

    def restore_state(self, state_dict: dict[str, Any]) -> None:
        self.is_closed = bool(state_dict.get("is_closed", True))
        self.last_solved_current_a = {
            str(k): float(v)
            for k, v in state_dict.get("last_solved_current_a", {}).items()
        }
        self.last_voltage_drop_v = {
            str(k): float(v)
            for k, v in state_dict.get("last_voltage_drop_v", {}).items()
        }
