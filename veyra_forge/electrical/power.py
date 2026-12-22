"""Pure RMS steady-state power, power-factor, cable loss, and three-phase aggregation helpers."""

from __future__ import annotations

import cmath
import math
from dataclasses import dataclass
from typing import Mapping


@dataclass(frozen=True)
class PowerSummary:
    active_power_w: float
    reactive_power_var: float
    apparent_power_va: float
    power_factor: float
    neutral_current_a: float = 0.0

    def to_dict(self) -> dict[str, float]:
        return {
            "active_power_w": self.active_power_w,
            "reactive_power_var": self.reactive_power_var,
            "apparent_power_va": self.apparent_power_va,
            "power_factor": self.power_factor,
            "neutral_current_a": self.neutral_current_a,
        }


def compute_single_phase_power(
    v_rms: float,
    i_rms: float,
    power_factor: float = 1.0,
    lagging: bool = True,
) -> PowerSummary:
    s_va = max(0.0, v_rms * i_rms)
    pf = max(0.0, min(1.0, power_factor))
    p_w = s_va * pf
    sin_phi = math.sqrt(max(0.0, 1.0 - pf * pf))
    q_var = s_va * sin_phi * (1.0 if lagging else -1.0)
    eff_pf = p_w / s_va if s_va > 1e-9 else 1.0
    return PowerSummary(
        active_power_w=p_w,
        reactive_power_var=q_var,
        apparent_power_va=s_va,
        power_factor=eff_pf,
        neutral_current_a=i_rms,
    )


def compute_neutral_current_3p(phase_currents_a: Mapping[str, float]) -> float:
    """Vector sum of L1 (0 deg), L2 (-120 deg), L3 (+120 deg) currents in a 3-phase 4-wire wye system."""
    i1 = float(phase_currents_a.get("L1", 0.0))
    i2 = float(phase_currents_a.get("L2", 0.0))
    i3 = float(phase_currents_a.get("L3", 0.0))
    v1 = cmath.rect(i1, 0.0)
    v2 = cmath.rect(i2, math.radians(-120.0))
    v3 = cmath.rect(i3, math.radians(120.0))
    return abs(v1 + v2 + v3)


def aggregate_phase_powers(
    per_phase_p: Mapping[str, float],
    per_phase_q: Mapping[str, float],
    phase_currents_a: Mapping[str, float],
) -> PowerSummary:
    p_total = sum(float(v) for v in per_phase_p.values())
    q_total = sum(float(v) for v in per_phase_q.values())
    s_total = math.hypot(p_total, q_total)
    eff_pf = p_total / s_total if s_total > 1e-9 else 1.0
    neutral_a = (
        compute_neutral_current_3p(phase_currents_a)
        if len(phase_currents_a) > 1
        else float(phase_currents_a.get("L1", 0.0))
    )
    return PowerSummary(
        active_power_w=p_total,
        reactive_power_var=q_total,
        apparent_power_va=s_total,
        power_factor=eff_pf,
        neutral_current_a=neutral_a,
    )


def compute_cable_power_loss(current_a: float, resistance_ohm: float) -> float:
    return (current_a * current_a) * max(0.0, resistance_ohm)
