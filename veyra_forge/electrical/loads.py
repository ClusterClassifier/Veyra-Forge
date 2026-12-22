"""Standardized appliance electrical load demand and solved terminal condition contracts."""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import Enum
from typing import Any, Optional

from veyra_forge.infrastructure.nodes import PhaseAssignment


class LoadModelType(str, Enum):
    CONSTANT_IMPEDANCE = "CONSTANT_IMPEDANCE"
    CONSTANT_POWER = "CONSTANT_POWER"
    CONSTANT_CURRENT = "CONSTANT_CURRENT"
    OFF_OPEN = "OFF_OPEN"
    ABNORMAL_SHORT = "ABNORMAL_SHORT"


@dataclass(frozen=True)
class ElectricalLoadDemand:
    appliance_uuid: str
    terminal_node_uuid: str
    phase_config: PhaseAssignment
    load_type: LoadModelType
    active_power_w: float = 0.0
    power_factor: float = 1.0
    equivalent_resistance_ohm: Optional[float] = None
    equivalent_reactance_ohm: float = 0.0
    current_a: Optional[float] = None
    min_operating_voltage_v: float = 10.0
    max_current_limit_a: Optional[float] = None
    lagging: bool = True


@dataclass(frozen=True)
class TerminalElectricalCondition:
    appliance_uuid: str
    is_energized: bool
    terminal_voltage_v: dict[str, float]
    current_a: dict[str, float]
    active_power_w: float
    reactive_power_var: float
    apparent_power_va: float
    power_factor: float
    frequency_hz: float

    @classmethod
    def de_energized(
        cls, appliance_uuid: str, phases: tuple[str, ...], frequency_hz: float = 50.0
    ) -> "TerminalElectricalCondition":
        return cls(
            appliance_uuid=appliance_uuid,
            is_energized=False,
            terminal_voltage_v={p: 0.0 for p in phases},
            current_a={p: 0.0 for p in phases},
            active_power_w=0.0,
            reactive_power_var=0.0,
            apparent_power_va=0.0,
            power_factor=1.0,
            frequency_hz=frequency_hz,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "appliance_uuid": self.appliance_uuid,
            "is_energized": self.is_energized,
            "terminal_voltage_v": dict(self.terminal_voltage_v),
            "current_a": dict(self.current_a),
            "active_power_w": self.active_power_w,
            "reactive_power_var": self.reactive_power_var,
            "apparent_power_va": self.apparent_power_va,
            "power_factor": self.power_factor,
            "frequency_hz": self.frequency_hz,
        }


def evaluate_current_at_voltage(
    demand: ElectricalLoadDemand,
    voltage_v: float,
    num_phases: int = 1,
) -> tuple[float, float, float]:
    """Return per-phase (current_a, active_power_w, reactive_power_var) at given RMS voltage."""
    if voltage_v <= 1e-6 or demand.load_type == LoadModelType.OFF_OPEN:
        return 0.0, 0.0, 0.0

    pf = max(0.05, min(1.0, float(demand.power_factor)))
    sin_phi = math.sqrt(max(0.0, 1.0 - pf * pf))
    q_sign = 1.0 if demand.lagging else -1.0

    if demand.load_type in (
        LoadModelType.CONSTANT_IMPEDANCE,
        LoadModelType.ABNORMAL_SHORT,
    ):
        r = demand.equivalent_resistance_ohm
        x = demand.equivalent_reactance_ohm
        if r is None or r <= 1e-9:
            return 0.0, 0.0, 0.0
        z = math.hypot(r, x)
        if z <= 1e-9:
            return 0.0, 0.0, 0.0
        current = voltage_v / z
        if demand.max_current_limit_a is not None:
            current = min(current, demand.max_current_limit_a)
        p_w = (current * current) * r
        q_var = (current * current) * x * q_sign
        return current, p_w, q_var

    if demand.load_type == LoadModelType.CONSTANT_POWER:
        if voltage_v < demand.min_operating_voltage_v or demand.active_power_w <= 0.0:
            return 0.0, 0.0, 0.0
        p_per_phase = demand.active_power_w / max(1, num_phases)
        current = p_per_phase / (voltage_v * pf)
        if demand.max_current_limit_a is not None and current > demand.max_current_limit_a:
            current = demand.max_current_limit_a
            p_per_phase = voltage_v * current * pf
        s_va = voltage_v * current
        q_var = s_va * sin_phi * q_sign
        return current, p_per_phase, q_var

    if demand.load_type == LoadModelType.CONSTANT_CURRENT:
        if voltage_v < demand.min_operating_voltage_v or not demand.current_a:
            return 0.0, 0.0, 0.0
        current = max(0.0, float(demand.current_a))
        if demand.max_current_limit_a is not None:
            current = min(current, demand.max_current_limit_a)
        s_va = voltage_v * current
        p_w = s_va * pf
        q_var = s_va * sin_phi * q_sign
        return current, p_w, q_var

    return 0.0, 0.0, 0.0
