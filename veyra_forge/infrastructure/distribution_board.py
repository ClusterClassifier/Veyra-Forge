"""Main and sub-distribution board infrastructure entity."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional

from veyra_forge.core.interfaces import (
    SCHEMA_VERSION,
    EntityIdentity,
    ValidationResult,
)
from veyra_forge.infrastructure.nodes import PhaseAssignment


@dataclass
class DistributionBoard:
    identity: EntityIdentity
    name: str
    bus_node_uuid: str
    phase_config: PhaseAssignment
    parent_board_uuid: Optional[str] = None
    main_mcb_uuid: Optional[str] = None
    circuit_uuids: list[str] = field(default_factory=list)
    sub_board_uuids: list[str] = field(default_factory=list)
    last_phase_currents_a: dict[str, float] = field(default_factory=dict)
    last_total_power_w: float = 0.0

    def update_solved_metrics(
        self, phase_currents_a: dict[str, float], total_power_w: float
    ) -> None:
        self.last_phase_currents_a = dict(phase_currents_a)
        self.last_total_power_w = float(total_power_w)

    def validate(self, registry: Any) -> ValidationResult:
        errors: list[str] = []
        # Check for circular parent hierarchy
        visited: set[str] = {self.identity.uuid}
        curr_parent = self.parent_board_uuid
        while curr_parent is not None:
            if curr_parent in visited:
                errors.append(
                    f"Circular distribution board hierarchy detected involving '{self.identity.human_id}'"
                )
                break
            visited.add(curr_parent)
            try:
                parent_db = registry.get_by_uuid(curr_parent)
                curr_parent = parent_db.parent_board_uuid
            except Exception:
                errors.append(
                    f"Distribution board '{self.identity.human_id}' references missing parent '{curr_parent}'"
                )
                break

        try:
            registry.get_by_uuid(self.bus_node_uuid)
        except Exception:
            errors.append(
                f"Distribution board '{self.identity.human_id}' missing bus node '{self.bus_node_uuid}'"
            )

        for cid in self.circuit_uuids:
            try:
                c = registry.get_by_uuid(cid)
                if not self.phase_config.can_feed(c.phase_config):
                    errors.append(
                        f"DB '{self.identity.human_id}' cannot feed circuit '{c.identity.human_id}'"
                    )
            except Exception:
                errors.append(
                    f"DB '{self.identity.human_id}' references missing circuit '{cid}'"
                )

        return ValidationResult.ok() if not errors else ValidationResult.fail(errors)

    def read_measurable_value(self, measurement_key: str) -> Any:
        if measurement_key == "total_power_w":
            return self.last_total_power_w
        if measurement_key == "current_a":
            return max(self.last_phase_currents_a.values(), default=0.0)
        return self.last_phase_currents_a.get(measurement_key, 0.0)

    def serialize_state(self) -> dict[str, Any]:
        return {
            "schema_version": SCHEMA_VERSION,
            "identity": self.identity.to_dict(),
            "name": self.name,
            "parent_board_uuid": self.parent_board_uuid,
            "bus_node_uuid": self.bus_node_uuid,
            "main_mcb_uuid": self.main_mcb_uuid,
            "phase_config": self.phase_config.value,
            "circuit_uuids": list(self.circuit_uuids),
            "sub_board_uuids": list(self.sub_board_uuids),
            "last_phase_currents_a": dict(self.last_phase_currents_a),
            "last_total_power_w": self.last_total_power_w,
        }

    def restore_state(self, state_dict: dict[str, Any]) -> None:
        self.last_phase_currents_a = {
            str(k): float(v)
            for k, v in state_dict.get("last_phase_currents_a", {}).items()
        }
        self.last_total_power_w = float(state_dict.get("last_total_power_w", 0.0))
