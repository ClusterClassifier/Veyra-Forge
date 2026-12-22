"""Supply Fault Domain: voltage sag/swell, outage, phase loss, frequency drift, flicker."""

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


class SupplyFaultDomain(BaseFaultDomain):
    DOMAIN_NAME = "supply"
    SUPPORTED_FAULT_TYPES = {
        "voltage_sag",
        "voltage_swell",
        "total_outage",
        "phase_loss",
        "frequency_drift",
        "intermittent_flicker",
    }

    def resolve_scope(self, target_entity: Any) -> FaultScope:
        return FaultScope.SUPPLY

    def validate_fault_spec(
        self,
        fault_type: str,
        target_entity: Any,
        parameters: dict[str, Any],
        severity: float,
    ) -> ValidationResult:
        errors: list[str] = []
        if fault_type not in self.SUPPORTED_FAULT_TYPES:
            errors.append(f"Unsupported supply fault_type '{fault_type}'")
        if getattr(target_entity.identity, "entity_type", None) != EntityType.SUPPLY:
            errors.append(
                f"Supply fault must target a SUPPLY entity, got {target_entity.identity.entity_type.value}"
            )
            return ValidationResult.fail(errors)

        valid_phases = set(target_entity.config.active_phases())
        req_phases = parameters.get("phases")
        if req_phases is not None:
            for p in req_phases:
                if p not in valid_phases:
                    errors.append(
                        f"Phase '{p}' not available on supply '{target_entity.identity.human_id}' "
                        f"(valid: {sorted(valid_phases)})"
                    )

        if fault_type == "voltage_sag":
            m = float(parameters.get("voltage_multiplier", 0.8))
            if not (0.0 < m < 1.0):
                errors.append(f"voltage_sag requires 0.0 < voltage_multiplier < 1.0, got {m}")
        elif fault_type == "voltage_swell":
            m = float(parameters.get("voltage_multiplier", 1.15))
            if not (1.0 < m <= 1.5):
                errors.append(f"voltage_swell requires 1.0 < voltage_multiplier <= 1.5, got {m}")
        elif fault_type == "phase_loss":
            if not req_phases:
                errors.append("phase_loss requires 'phases' list (e.g. ['L2'])")

        return ValidationResult.ok() if not errors else ValidationResult.fail(errors)

    def build_effect_context(
        self,
        fault: FaultInstance,
        tick_ctx: TickContext,
        rng_stream: DeterministicRNGStream,
    ) -> FaultEffectContext:
        params = copy.deepcopy(fault.parameters)
        if fault.fault_type == "intermittent_flicker":
            prob = float(params.get("flicker_prob", 0.3))
            min_m = float(params.get("min_multiplier", 0.75))
            max_m = float(params.get("max_multiplier", 0.95))
            if rng_stream.random() < prob:
                params["effective_multiplier"] = rng_stream.uniform(min_m, max_m)
            else:
                params["effective_multiplier"] = 1.0
        return FaultEffectContext(
            fault_id=fault.fault_id,
            fault_uuid=fault.uuid,
            domain=fault.domain,
            fault_type=fault.fault_type,
            scope=fault.scope,
            target_id=fault.target_id,
            target_uuid=fault.target_uuid,
            severity=fault.severity,
            parameters=params,
        )
