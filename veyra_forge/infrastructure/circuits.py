"""Electrical Circuit entity linking rooms, distribution boards, MCBs, and appliances."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from veyra_forge.core.interfaces import (
    SCHEMA_VERSION,
    EntityIdentity,
    ValidationResult,
)
from veyra_forge.infrastructure.nodes import PhaseAssignment


@dataclass
class Circuit:
    identity: EntityIdentity
    room_uuid: str
    distribution_board_uuid: str
    mcb_uuid: str
    circuit_node_uuid: str
    phase_config: PhaseAssignment
    cable_resistance_ohm: float = 0.15
    cable_reactance_ohm: float = 0.0
    appliance_uuids: list[str] = field(default_factory=list)
    last_current_a: dict[str, float] = field(default_factory=dict)
    last_active_power_w: float = 0.0
    is_energized: bool = False

    def add_appliance_ref(self, appliance_uuid: str) -> None:
        if appliance_uuid not in self.appliance_uuids:
            self.appliance_uuids.append(appliance_uuid)

    def remove_appliance_ref(self, appliance_uuid: str) -> None:
        if appliance_uuid in self.appliance_uuids:
            self.appliance_uuids.remove(appliance_uuid)

    def update_solved_metrics(
        self,
        current_a: dict[str, float],
        active_power_w: float,
        is_energized: bool,
    ) -> None:
        self.last_current_a = dict(current_a)
        self.last_active_power_w = float(active_power_w)
        self.is_energized = bool(is_energized)

    def validate(self, registry: Any) -> ValidationResult:
        errors: list[str] = []
        try:
            registry.get_by_uuid(self.room_uuid)
        except Exception:
            errors.append(f"Circuit '{self.identity.human_id}' missing room '{self.room_uuid}'")
        try:
            db = registry.get_by_uuid(self.distribution_board_uuid)
            if not db.phase_config.can_feed(self.phase_config):
                errors.append(
                    f"Circuit '{self.identity.human_id}' phase {self.phase_config.value} "
                    f"incompatible with DB '{db.identity.human_id}' phase {db.phase_config.value}"
                )
        except Exception:
            errors.append(
                f"Circuit '{self.identity.human_id}' missing distribution board '{self.distribution_board_uuid}'"
            )
        try:
            registry.get_by_uuid(self.mcb_uuid)
        except Exception:
            errors.append(f"Circuit '{self.identity.human_id}' missing MCB '{self.mcb_uuid}'")
        try:
            registry.get_by_uuid(self.circuit_node_uuid)
        except Exception:
            errors.append(
                f"Circuit '{self.identity.human_id}' missing node '{self.circuit_node_uuid}'"
            )
        for app_uid in self.appliance_uuids:
            try:
                app = registry.get_by_uuid(app_uid)
                if not self.phase_config.can_feed(app.phase_config):
                    errors.append(
                        f"Appliance '{app.identity.human_id}' phase {app.phase_config.value} "
                        f"incompatible with circuit '{self.identity.human_id}' phase {self.phase_config.value}"
                    )
            except Exception:
                errors.append(
                    f"Circuit '{self.identity.human_id}' references missing appliance '{app_uid}'"
                )
        return ValidationResult.ok() if not errors else ValidationResult.fail(errors)

    def read_measurable_value(self, measurement_key: str) -> Any:
        if measurement_key == "current_a":
            return max(self.last_current_a.values(), default=0.0)
        if measurement_key == "active_power_w":
            return self.last_active_power_w
        if measurement_key == "is_energized":
            return self.is_energized
        return self.last_current_a.get(measurement_key, 0.0)

    def serialize_state(self) -> dict[str, Any]:
        return {
            "schema_version": SCHEMA_VERSION,
            "identity": self.identity.to_dict(),
            "room_uuid": self.room_uuid,
            "distribution_board_uuid": self.distribution_board_uuid,
            "mcb_uuid": self.mcb_uuid,
            "circuit_node_uuid": self.circuit_node_uuid,
            "phase_config": self.phase_config.value,
            "cable_resistance_ohm": self.cable_resistance_ohm,
            "cable_reactance_ohm": self.cable_reactance_ohm,
            "appliance_uuids": list(self.appliance_uuids),
            "last_current_a": dict(self.last_current_a),
            "last_active_power_w": self.last_active_power_w,
            "is_energized": self.is_energized,
        }

    def restore_state(self, state_dict: dict[str, Any]) -> None:
        self.last_current_a = {
            str(k): float(v) for k, v in state_dict.get("last_current_a", {}).items()
        }
        self.last_active_power_w = float(state_dict.get("last_active_power_w", 0.0))
        self.is_energized = bool(state_dict.get("is_energized", False))
