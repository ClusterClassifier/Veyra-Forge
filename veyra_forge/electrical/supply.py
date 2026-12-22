"""Shared main electrical supply model supporting single-phase and three-phase systems."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Optional

from veyra_forge.core.interfaces import SCHEMA_VERSION, EntityIdentity


class PhaseSystem(str, Enum):
    SINGLE_PHASE = "SINGLE_PHASE"
    THREE_PHASE = "THREE_PHASE"


@dataclass(frozen=True)
class SupplyConfig:
    identity: EntityIdentity
    phase_system: PhaseSystem = PhaseSystem.SINGLE_PHASE
    nominal_voltage_v: float = 230.0
    nominal_frequency_hz: float = 50.0
    phase_sequence: Optional[str] = None
    source_resistance_ohm: float = 0.05
    source_reactance_ohm: float = 0.0
    min_operating_voltage_v: float = 195.0
    max_operating_voltage_v: float = 253.0
    max_supply_current_a: float = 5000.0

    def active_phases(self) -> tuple[str, ...]:
        return ("L1",) if self.phase_system == PhaseSystem.SINGLE_PHASE else ("L1", "L2", "L3")

    def to_dict(self) -> dict[str, Any]:
        return {
            "identity": self.identity.to_dict(),
            "phase_system": self.phase_system.value,
            "nominal_voltage_v": self.nominal_voltage_v,
            "nominal_frequency_hz": self.nominal_frequency_hz,
            "phase_sequence": self.phase_sequence,
            "source_resistance_ohm": self.source_resistance_ohm,
            "source_reactance_ohm": self.source_reactance_ohm,
            "min_operating_voltage_v": self.min_operating_voltage_v,
            "max_operating_voltage_v": self.max_operating_voltage_v,
            "max_supply_current_a": self.max_supply_current_a,
        }


@dataclass(frozen=True)
class EffectiveSupplyState:
    phase_voltages_v: dict[str, float]
    phase_energized: dict[str, bool]
    frequency_hz: float
    active_supply_fault_ids: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "phase_voltages_v": dict(self.phase_voltages_v),
            "phase_energized": dict(self.phase_energized),
            "frequency_hz": self.frequency_hz,
            "active_supply_fault_ids": list(self.active_supply_fault_ids),
        }


class SupplyModel:
    """Computes effective per-phase source voltages under active supply faults and interventions."""

    def __init__(self, config: SupplyConfig, source_node_uuid: str) -> None:
        self.config = config
        self.identity = config.identity
        self.source_node_uuid = source_node_uuid
        self.manual_overrides: dict[str, Any] = {}
        self.last_effective_state: EffectiveSupplyState = self.compute_effective_supply([], {})
        self.last_phase_currents_a: dict[str, float] = {p: 0.0 for p in config.active_phases()}
        self.last_total_power_w: float = 0.0

    def apply_manual_intervention(self, param: str, value: Any) -> None:
        if param in ("nominal_voltage_v", "voltage_v", "frequency_hz"):
            self.manual_overrides[param] = float(value)
        elif param == "clear_overrides":
            self.manual_overrides.clear()
        elif param in ("L1_voltage_v", "L2_voltage_v", "L3_voltage_v"):
            self.manual_overrides[param] = float(value)
        else:
            raise ValueError(f"Unsupported supply intervention parameter '{param}'")

    def compute_effective_supply(
        self,
        active_supply_faults: list[Any],
        extra_overrides: Optional[dict[str, Any]] = None,
    ) -> EffectiveSupplyState:
        phases = self.config.active_phases()
        overrides = dict(self.manual_overrides)
        if extra_overrides:
            overrides.update(extra_overrides)

        base_v = float(
            overrides.get(
                "voltage_v",
                overrides.get("nominal_voltage_v", self.config.nominal_voltage_v),
            )
        )
        phase_v = {
            p: float(overrides.get(f"{p}_voltage_v", base_v)) for p in phases
        }
        phase_en = {p: True for p in phases}
        freq = float(overrides.get("frequency_hz", self.config.nominal_frequency_hz))
        fault_ids: list[str] = []

        # Deterministic composition: multipliers compose, outages/phase_loss zero phases
        total_outage = False
        for fctx in active_supply_faults:
            fault_ids.append(fctx.fault_id)
            ftype = fctx.fault_type
            params = fctx.parameters
            target_phases = params.get("phases") or list(phases)

            if ftype == "total_outage":
                total_outage = True
            elif ftype == "phase_loss":
                for p in target_phases:
                    if p in phase_en:
                        phase_en[p] = False
                        phase_v[p] = 0.0
            elif ftype in ("voltage_sag", "voltage_swell"):
                mult = float(params.get("voltage_multiplier", 1.0))
                for p in target_phases:
                    if p in phase_v and phase_en[p]:
                        phase_v[p] = max(0.0, phase_v[p] * mult)
            elif ftype == "intermittent_flicker":
                mult = float(params.get("effective_multiplier", 1.0))
                for p in target_phases:
                    if p in phase_v and phase_en[p]:
                        phase_v[p] = max(0.0, phase_v[p] * mult)
            elif ftype == "frequency_drift":
                freq += float(params.get("frequency_offset_hz", 0.0))

        if total_outage:
            for p in phases:
                phase_en[p] = False
                phase_v[p] = 0.0

        state = EffectiveSupplyState(
            phase_voltages_v=phase_v,
            phase_energized=phase_en,
            frequency_hz=max(0.0, freq),
            active_supply_fault_ids=tuple(fault_ids),
        )
        self.last_effective_state = state
        return state

    def read_measurable_value(self, measurement_key: str) -> Any:
        if measurement_key in ("voltage", "voltage_v", "supply_voltage"):
            vals = list(self.last_effective_state.phase_voltages_v.values())
            return vals[0] if vals else 0.0
        if measurement_key == "frequency_hz":
            return self.last_effective_state.frequency_hz
        if measurement_key == "current_a":
            return max(self.last_phase_currents_a.values(), default=0.0)
        if measurement_key == "total_power_w":
            return self.last_total_power_w
        if measurement_key in self.last_effective_state.phase_voltages_v:
            return self.last_effective_state.phase_voltages_v[measurement_key]
        return 0.0

    def serialize_state(self) -> dict[str, Any]:
        return {
            "schema_version": SCHEMA_VERSION,
            "config": self.config.to_dict(),
            "source_node_uuid": self.source_node_uuid,
            "manual_overrides": dict(self.manual_overrides),
            "last_effective_state": self.last_effective_state.to_dict(),
            "last_phase_currents_a": dict(self.last_phase_currents_a),
            "last_total_power_w": self.last_total_power_w,
        }

    def restore_state(self, state_dict: dict[str, Any]) -> None:
        self.manual_overrides = dict(state_dict.get("manual_overrides", {}))
        self.last_phase_currents_a = {
            str(k): float(v)
            for k, v in state_dict.get("last_phase_currents_a", {}).items()
        }
        self.last_total_power_w = float(state_dict.get("last_total_power_w", 0.0))
        eff = state_dict.get("last_effective_state")
        if eff:
            self.last_effective_state = EffectiveSupplyState(
                phase_voltages_v={
                    str(k): float(v) for k, v in eff.get("phase_voltages_v", {}).items()
                },
                phase_energized={
                    str(k): bool(v) for k, v in eff.get("phase_energized", {}).items()
                },
                frequency_hz=float(eff.get("frequency_hz", self.config.nominal_frequency_hz)),
                active_supply_fault_ids=tuple(eff.get("active_supply_fault_ids", [])),
            )
