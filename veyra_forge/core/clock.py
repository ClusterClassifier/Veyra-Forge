"""Authoritative Master Simulation Clock for Veyra Forge."""

from __future__ import annotations

import time
from dataclasses import dataclass
from enum import Enum
from typing import Any, Optional

from veyra_forge.configuration.schemas import ClockConfig
from veyra_forge.core.interfaces import (
    SCHEMA_VERSION,
    SchedulingTimingError,
    TickContext,
    utc_now_iso,
)


class ClockState(str, Enum):
    STOPPED = "STOPPED"
    RUNNING = "RUNNING"
    PAUSED = "PAUSED"
    STEPPING = "STEPPING"


@dataclass(frozen=True)
class ClockSnapshot:
    state: ClockState
    tick: int
    sim_time_ms: int
    tick_duration_ms: int
    speed_multiplier: float
    wall_time_iso: str
    missed_deadlines_count: int
    last_tick_duration_real_ms: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "state": self.state.value,
            "tick": self.tick,
            "sim_time_ms": self.sim_time_ms,
            "tick_duration_ms": self.tick_duration_ms,
            "speed_multiplier": self.speed_multiplier,
            "wall_time_iso": self.wall_time_iso,
            "missed_deadlines_count": self.missed_deadlines_count,
            "last_tick_duration_real_ms": round(self.last_tick_duration_real_ms, 4),
        }


class MasterClock:
    """Single authoritative discrete simulation clock owned by the Simulation Thread."""

    def __init__(self, config: ClockConfig) -> None:
        config.validate()
        self._tick_duration_ms = config.tick_duration_ms
        self._speed_multiplier = config.speed_multiplier
        self._min_speed = config.min_speed
        self._max_speed = config.max_speed
        self._max_catchup_ticks = config.max_catchup_ticks

        self._state = ClockState.STOPPED
        self._tick = config.initial_tick
        self._sim_time_ms = config.initial_sim_time_ms
        self._missed_deadlines_count = 0
        self._last_tick_duration_real_ms = 0.0

        self._last_monotonic: Optional[float] = None
        self._accumulator_s: float = 0.0
        self._pending_step_budget: int = 0
        self._candidate_tick: Optional[int] = None
        self._candidate_sim_time_ms: Optional[int] = None

    @property
    def state(self) -> ClockState:
        return self._state

    @property
    def tick(self) -> int:
        return self._tick

    @property
    def sim_time_ms(self) -> int:
        return self._sim_time_ms

    @property
    def tick_duration_ms(self) -> int:
        return self._tick_duration_ms

    @property
    def speed_multiplier(self) -> float:
        return self._speed_multiplier

    @property
    def target_real_interval_s(self) -> float:
        return (self._tick_duration_ms / 1000.0) / self._speed_multiplier

    def start(self) -> None:
        if self._state not in (ClockState.STOPPED, ClockState.PAUSED):
            return
        self._state = ClockState.RUNNING
        self._last_monotonic = time.monotonic()
        self._accumulator_s = 0.0
        self._pending_step_budget = 0

    def pause(self) -> None:
        if self._state == ClockState.RUNNING:
            self._state = ClockState.PAUSED
            self._last_monotonic = None
            self._accumulator_s = 0.0
        elif self._state == ClockState.STOPPED:
            self._state = ClockState.PAUSED

    def resume(self) -> None:
        if self._state != ClockState.PAUSED:
            raise SchedulingTimingError(
                f"Cannot resume clock from state {self._state.value}",
                component_id="master_clock",
                tick=self._tick,
            )
        self._state = ClockState.RUNNING
        self._last_monotonic = time.monotonic()
        self._accumulator_s = 0.0

    def stop(self) -> None:
        self._state = ClockState.STOPPED
        self._last_monotonic = None
        self._accumulator_s = 0.0
        self._pending_step_budget = 0
        self._candidate_tick = None
        self._candidate_sim_time_ms = None

    def request_single_step(self, count: int = 1) -> None:
        if count < 1:
            raise SchedulingTimingError(
                f"Step count must be >= 1, got {count}",
                component_id="master_clock",
                tick=self._tick,
            )
        if self._state not in (ClockState.PAUSED, ClockState.STOPPED):
            raise SchedulingTimingError(
                f"Single-step is only permitted when PAUSED or STOPPED, current state={self._state.value}",
                component_id="master_clock",
                tick=self._tick,
            )
        self._pending_step_budget += count
        self._state = ClockState.STEPPING

    def set_speed(self, multiplier: float) -> float:
        val = float(multiplier)
        if not (self._min_speed <= val <= self._max_speed):
            raise SchedulingTimingError(
                f"Speed multiplier {val} outside permitted range [{self._min_speed}, {self._max_speed}]",
                component_id="master_clock",
                tick=self._tick,
            )
        self._speed_multiplier = val
        return self._speed_multiplier

    def increase_speed(self, step_factor: float = 2.0) -> float:
        if step_factor <= 1.0:
            step_factor = 2.0
        new_speed = min(self._max_speed, self._speed_multiplier * step_factor)
        self._speed_multiplier = new_speed
        return new_speed

    def decrease_speed(self, step_factor: float = 2.0) -> float:
        if step_factor <= 1.0:
            step_factor = 2.0
        new_speed = max(self._min_speed, self._speed_multiplier / step_factor)
        self._speed_multiplier = new_speed
        return new_speed

    def reconfigure_tick_duration(self, new_tick_duration_ms: int) -> tuple[int, int]:
        if self._state not in (ClockState.PAUSED, ClockState.STOPPED):
            raise SchedulingTimingError(
                "Tick duration can only be reconfigured while PAUSED or STOPPED",
                component_id="master_clock",
                tick=self._tick,
            )
        if not isinstance(new_tick_duration_ms, int) or new_tick_duration_ms <= 0:
            raise SchedulingTimingError(
                f"Tick duration must be a positive integer (ms), got {new_tick_duration_ms!r}",
                component_id="master_clock",
                tick=self._tick,
            )
        old_ms = self._tick_duration_ms
        self._tick_duration_ms = new_tick_duration_ms
        self._accumulator_s = 0.0
        return old_ms, new_tick_duration_ms

    def compute_next_tick_wait_seconds(self) -> Optional[float]:
        """Return 0.0 if a tick is due now, positive wait seconds, or None if idle."""
        if self._state == ClockState.STEPPING:
            if self._pending_step_budget > 0:
                return 0.0
            self._state = ClockState.PAUSED
            return None

        if self._state != ClockState.RUNNING:
            return None

        now = time.monotonic()
        if self._last_monotonic is None:
            self._last_monotonic = now
            return 0.0

        elapsed = max(0.0, now - self._last_monotonic)
        self._last_monotonic = now
        self._accumulator_s += elapsed

        target = self.target_real_interval_s
        max_accum = target * self._max_catchup_ticks
        if self._accumulator_s > max_accum:
            self._accumulator_s = max_accum
            self._missed_deadlines_count += 1

        if self._accumulator_s >= target:
            self._accumulator_s -= target
            return 0.0

        return max(0.0, target - self._accumulator_s)

    def prepare_next_tick(self, simulation_id: str, run_id: str) -> TickContext:
        """Compute candidate next tick without committing."""
        self._candidate_tick = self._tick + 1
        self._candidate_sim_time_ms = self._sim_time_ms + self._tick_duration_ms
        return TickContext(
            simulation_id=simulation_id,
            run_id=run_id,
            tick=self._candidate_tick,
            sim_time_ms=self._candidate_sim_time_ms,
            dt_seconds=self._tick_duration_ms / 1000.0,
            wall_time_iso=utc_now_iso(),
        )

    def abort_candidate_tick(self) -> None:
        """Discard uncommitted candidate tick on rollback."""
        self._candidate_tick = None
        self._candidate_sim_time_ms = None
        if self._state == ClockState.STEPPING:
            self._pending_step_budget = 0
            self._state = ClockState.PAUSED

    def commit_tick(self, candidate_tick: int, real_elapsed_ms: float) -> None:
        if self._candidate_tick is None or candidate_tick != self._candidate_tick:
            raise SchedulingTimingError(
                f"Commit tick mismatch: expected {self._candidate_tick}, got {candidate_tick}",
                component_id="master_clock",
                tick=self._tick,
            )
        self._tick = self._candidate_tick
        self._sim_time_ms = (
            self._candidate_sim_time_ms
            if self._candidate_sim_time_ms is not None
            else self._sim_time_ms + self._tick_duration_ms
        )
        self._last_tick_duration_real_ms = float(real_elapsed_ms)
        self._candidate_tick = None
        self._candidate_sim_time_ms = None

        if self._state == ClockState.STEPPING:
            self._pending_step_budget = max(0, self._pending_step_budget - 1)
            if self._pending_step_budget == 0:
                self._state = ClockState.PAUSED

    def get_snapshot(self) -> ClockSnapshot:
        return ClockSnapshot(
            state=self._state,
            tick=self._tick,
            sim_time_ms=self._sim_time_ms,
            tick_duration_ms=self._tick_duration_ms,
            speed_multiplier=self._speed_multiplier,
            wall_time_iso=utc_now_iso(),
            missed_deadlines_count=self._missed_deadlines_count,
            last_tick_duration_real_ms=self._last_tick_duration_real_ms,
        )

    def serialize_state(self) -> dict[str, Any]:
        return {
            "schema_version": SCHEMA_VERSION,
            "state": self._state.value,
            "tick": self._tick,
            "sim_time_ms": self._sim_time_ms,
            "tick_duration_ms": self._tick_duration_ms,
            "speed_multiplier": self._speed_multiplier,
            "min_speed": self._min_speed,
            "max_speed": self._max_speed,
            "max_catchup_ticks": self._max_catchup_ticks,
            "missed_deadlines_count": self._missed_deadlines_count,
            "last_tick_duration_real_ms": self._last_tick_duration_real_ms,
        }

    def restore_state(self, state_dict: dict[str, Any]) -> None:
        self._tick = int(state_dict["tick"])
        self._sim_time_ms = int(state_dict["sim_time_ms"])
        self._tick_duration_ms = int(state_dict["tick_duration_ms"])
        self._speed_multiplier = float(state_dict["speed_multiplier"])
        self._min_speed = float(state_dict.get("min_speed", self._min_speed))
        self._max_speed = float(state_dict.get("max_speed", self._max_speed))
        self._max_catchup_ticks = int(
            state_dict.get("max_catchup_ticks", self._max_catchup_ticks)
        )
        self._missed_deadlines_count = int(state_dict.get("missed_deadlines_count", 0))
        self._last_tick_duration_real_ms = float(
            state_dict.get("last_tick_duration_real_ms", 0.0)
        )
        # Restore to PAUSED until explicitly resumed
        self._state = ClockState.PAUSED
        self._last_monotonic = None
        self._accumulator_s = 0.0
        self._pending_step_budget = 0
        self._candidate_tick = None
        self._candidate_sim_time_ms = None
