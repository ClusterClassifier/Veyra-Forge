"""Circuit Fault Domain: short circuit, open circuit, high-resistance connection, overload shunt."""

from __future__ import annotations

import copy
from typing import Any

from veyra_forge.core.interfaces import EntityType, TickContext, ValidationResult
from veyra_forge.core.rng import DeterministicRNGStream
from veyra_forge.faults.base import (
    BaseFaultDomain,
    FaultEffectContext,
    FaultInstance,
    FaultScope,
)


class CircuitFaultDomain(BaseFaultDomain):
    DOMAIN_NAME = "circuit"
    SUPPORTED_FAULT_TYPES = {
        "short_circuit",
        "open_circuit",
        "high_resistance_connection",
        "sustained_overload_shunt",
    }

    def resolve_scope(self, target_entity: Any) -> FaultScope:
        et = target_entity.identity.entity_type
        if et == EntityType.CONNECTION:
            return FaultScope.EDGE
        if et == EntityType.NODE:
            return FaultScope.NODE
        return FaultScope.CIRCUIT

    def validate_fault_spec(
        self,
        fault_type: str,
        target_entity: Any,
        parameters: dict[str, Any],
        severity: float,
    ) -> ValidationResult:
        errors: list[str] = []
        if fault_type not in self.SUPPORTED_FAULT_TYPES:
            errors.append(f"Unsupported circuit fault_type '{fault_type}'")
        et = getattr(target_entity.identity, "entity_type", None)
        if et not in (EntityType.CIRCUIT, EntityType.CONNECTION, EntityType.NODE):
            errors.append(
                f"Circuit fault must target CIRCUIT, CONNECTION, or NODE, got {et}"
            )
        if fault_type == "short_circuit":
            rf = float(parameters.get("fault_resistance_ohm", 0.1))
            if rf <= 0.0:
                errors.append("short_circuit requires fault_resistance_ohm > 0")
        elif fault_type == "high_resistance_connection":
            ar = float(parameters.get("added_resistance_ohm", 2.0))
            if ar <= 0.0:
                errors.append("high_resistance_connection requires added_resistance_ohm > 0")
        return ValidationResult.ok() if not errors else ValidationResult.fail(errors)

    def build_effect_context(
        self,
        fault: FaultInstance,
        tick_ctx: TickContext,
        rng_stream: DeterministicRNGStream,
    ) -> FaultEffectContext:
        return FaultEffectContext(
            fault_id=fault.fault_id,
            fault_uuid=fault.uuid,
            domain=fault.domain,
            fault_type=fault.fault_type,
            scope=fault.scope,
            target_id=fault.target_id,
            target_uuid=fault.target_uuid,
            severity=fault.severity,
            parameters=copy.deepcopy(fault.parameters),
        )
