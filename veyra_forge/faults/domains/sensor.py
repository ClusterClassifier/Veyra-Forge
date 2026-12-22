"""Sensor Fault Domain: stuck_at, bias_offset, drift, noise_spike, dropout, scale_error."""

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


class SensorFaultDomain(BaseFaultDomain):
    DOMAIN_NAME = "sensor"
    SUPPORTED_FAULT_TYPES = {
        "stuck_at",
        "bias_offset",
        "drift",
        "noise_spike",
        "dropout",
        "scale_error",
    }

    def resolve_scope(self, target_entity: Any) -> FaultScope:
        return FaultScope.SENSOR

    def validate_fault_spec(
        self,
        fault_type: str,
        target_entity: Any,
        parameters: dict[str, Any],
        severity: float,
    ) -> ValidationResult:
        errors: list[str] = []
        if fault_type not in self.SUPPORTED_FAULT_TYPES:
            errors.append(f"Unsupported sensor fault_type '{fault_type}'")
        et = getattr(target_entity.identity, "entity_type", None)
        if et != EntityType.SENSOR:
            errors.append(f"Sensor fault must target a SENSOR entity, got {et}")
        return ValidationResult.ok() if not errors else ValidationResult.fail(errors)

    def build_effect_context(
        self,
        fault: FaultInstance,
        tick_ctx: TickContext,
        rng_stream: DeterministicRNGStream,
    ) -> FaultEffectContext:
        params = copy.deepcopy(fault.parameters)
        if fault.fault_type == "drift":
            rate = float(params.get("drift_per_second", 0.05))
            act_ms = (
                fault.activated_sim_time_ms
                if fault.activated_sim_time_ms is not None
                else tick_ctx.sim_time_ms
            )
            elapsed_s = max(0.0, (tick_ctx.sim_time_ms - act_ms) / 1000.0)
            params["effective_drift"] = rate * elapsed_s
        elif fault.fault_type == "noise_spike":
            spike_prob = float(params.get("spike_probability", 0.25))
            spike_mag = float(params.get("spike_magnitude", 5.0))
            extra_std = float(params.get("extra_std_dev", 0.0))
            delta = rng_stream.gauss(0.0, extra_std) if extra_std > 0.0 else 0.0
            if rng_stream.random() < spike_prob:
                sign = 1.0 if rng_stream.random() >= 0.5 else -1.0
                delta += sign * spike_mag
            params["effective_spike"] = delta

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
