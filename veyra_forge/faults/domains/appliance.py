"""Appliance Fault Domain: efficiency degradation, stuck actuator, short/open, mechanical jam, insulation leak."""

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


class ApplianceFaultDomain(BaseFaultDomain):
    DOMAIN_NAME = "appliance"
    SUPPORTED_FAULT_TYPES = {
        "efficiency_degradation",
        "stuck_actuator",
        "internal_short",
        "internal_open",
        "mechanical_jam",
        "insulation_leak",
    }

    def resolve_scope(self, target_entity: Any) -> FaultScope:
        return FaultScope.APPLIANCE

    def validate_fault_spec(
        self,
        fault_type: str,
        target_entity: Any,
        parameters: dict[str, Any],
        severity: float,
    ) -> ValidationResult:
        errors: list[str] = []
        if fault_type not in self.SUPPORTED_FAULT_TYPES:
            errors.append(f"Unsupported appliance fault_type '{fault_type}'")
        et = getattr(target_entity.identity, "entity_type", None)
        if et != EntityType.APPLIANCE:
            errors.append(f"Appliance fault must target an APPLIANCE entity, got {et}")
        if fault_type == "efficiency_degradation":
            m = float(parameters.get("efficiency_multiplier", 0.5))
            if not (0.0 < m < 1.0):
                errors.append("efficiency_degradation requires 0.0 < efficiency_multiplier < 1.0")
        elif fault_type == "internal_short":
            rf = float(parameters.get("fault_resistance_ohm", 0.2))
            if rf <= 0.0:
                errors.append("internal_short requires fault_resistance_ohm > 0")
        elif fault_type == "insulation_leak":
            cm = float(parameters.get("conductance_multiplier", 2.0))
            if cm <= 1.0:
                errors.append("insulation_leak requires conductance_multiplier > 1.0")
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
