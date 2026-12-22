"""Room organizational entity and independent thermal/humidity environmental model."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional

from veyra_forge.core.interfaces import SCHEMA_VERSION, EntityIdentity


@dataclass(frozen=True)
class RoomThermalEffect:
    """Explicit physical effect contributed by an appliance to its parent room."""

    thermal_power_w: float = 0.0
    moisture_rate_pct_per_s: float = 0.0


@dataclass(frozen=True)
class RoomEnvironmentReadView:
    """Immutable read-only view of a room's physical environment for appliances & sensors."""

    room_id: str
    room_uuid: str
    temperature_c: float
    humidity_pct: Optional[float]
    ambient_temperature_c: float
    door_open: bool


@dataclass(frozen=True)
class RoomEnvironmentConfig:
    initial_temperature_c: float = 22.0
    initial_humidity_pct: Optional[float] = 50.0
    ambient_temperature_c: float = 20.0
    thermal_capacity_j_per_k: float = 50000.0
    thermal_conductance_w_per_k: float = 25.0
    base_internal_heat_gain_w: float = 0.0
    door_open_conductance_bonus_w_per_k: float = 40.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "initial_temperature_c": self.initial_temperature_c,
            "initial_humidity_pct": self.initial_humidity_pct,
            "ambient_temperature_c": self.ambient_temperature_c,
            "thermal_capacity_j_per_k": self.thermal_capacity_j_per_k,
            "thermal_conductance_w_per_k": self.thermal_conductance_w_per_k,
            "base_internal_heat_gain_w": self.base_internal_heat_gain_w,
            "door_open_conductance_bonus_w_per_k": self.door_open_conductance_bonus_w_per_k,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "RoomEnvironmentConfig":
        return cls(
            initial_temperature_c=float(data.get("initial_temperature_c", 22.0)),
            initial_humidity_pct=(
                float(data["initial_humidity_pct"])
                if data.get("initial_humidity_pct") is not None
                else None
            ),
            ambient_temperature_c=float(data.get("ambient_temperature_c", 20.0)),
            thermal_capacity_j_per_k=float(data.get("thermal_capacity_j_per_k", 50000.0)),
            thermal_conductance_w_per_k=float(data.get("thermal_conductance_w_per_k", 25.0)),
            base_internal_heat_gain_w=float(data.get("base_internal_heat_gain_w", 0.0)),
            door_open_conductance_bonus_w_per_k=float(
                data.get("door_open_conductance_bonus_w_per_k", 40.0)
            ),
        )


@dataclass
class RoomEnvironmentState:
    temperature_c: float = 22.0
    humidity_pct: Optional[float] = 50.0
    ambient_temperature_c: float = 20.0
    door_open: bool = False
    occupancy_heat_gain_w: float = 0.0
    last_net_thermal_power_w: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "temperature_c": self.temperature_c,
            "humidity_pct": self.humidity_pct,
            "ambient_temperature_c": self.ambient_temperature_c,
            "door_open": self.door_open,
            "occupancy_heat_gain_w": self.occupancy_heat_gain_w,
            "last_net_thermal_power_w": self.last_net_thermal_power_w,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "RoomEnvironmentState":
        return cls(
            temperature_c=float(data.get("temperature_c", 22.0)),
            humidity_pct=(
                float(data["humidity_pct"])
                if data.get("humidity_pct") is not None
                else None
            ),
            ambient_temperature_c=float(data.get("ambient_temperature_c", 20.0)),
            door_open=bool(data.get("door_open", False)),
            occupancy_heat_gain_w=float(data.get("occupancy_heat_gain_w", 0.0)),
            last_net_thermal_power_w=float(data.get("last_net_thermal_power_w", 0.0)),
        )


@dataclass
class Room:
    identity: EntityIdentity
    name: str
    env_config: RoomEnvironmentConfig
    circuit_uuids: list[str] = field(default_factory=list)
    sensor_uuids: list[str] = field(default_factory=list)
    env_state: RoomEnvironmentState = field(init=False)

    def __post_init__(self) -> None:
        self.env_state = RoomEnvironmentState(
            temperature_c=self.env_config.initial_temperature_c,
            humidity_pct=self.env_config.initial_humidity_pct,
            ambient_temperature_c=self.env_config.ambient_temperature_c,
            door_open=False,
            occupancy_heat_gain_w=0.0,
            last_net_thermal_power_w=0.0,
        )

    def get_environmental_inputs(self) -> RoomEnvironmentReadView:
        return RoomEnvironmentReadView(
            room_id=self.identity.human_id,
            room_uuid=self.identity.uuid,
            temperature_c=self.env_state.temperature_c,
            humidity_pct=self.env_state.humidity_pct,
            ambient_temperature_c=self.env_state.ambient_temperature_c,
            door_open=self.env_state.door_open,
        )

    def step_environment(
        self, dt_seconds: float, appliance_effects: list[RoomThermalEffect]
    ) -> None:
        u_eff = self.env_config.thermal_conductance_w_per_k + (
            self.env_config.door_open_conductance_bonus_w_per_k
            if self.env_state.door_open
            else 0.0
        )
        q_boundary = u_eff * (
            self.env_state.ambient_temperature_c - self.env_state.temperature_c
        )
        q_appliances = sum(eff.thermal_power_w for eff in appliance_effects)
        q_net = (
            q_boundary
            + self.env_config.base_internal_heat_gain_w
            + self.env_state.occupancy_heat_gain_w
            + q_appliances
        )
        self.env_state.last_net_thermal_power_w = q_net

        d_temp = (q_net * dt_seconds) / self.env_config.thermal_capacity_j_per_k
        next_temp = self.env_state.temperature_c + d_temp
        self.env_state.temperature_c = max(-50.0, min(120.0, next_temp))

        if self.env_state.humidity_pct is not None:
            moisture_delta = sum(
                eff.moisture_rate_pct_per_s * dt_seconds for eff in appliance_effects
            )
            # Gentle relaxation toward 50% ambient baseline
            relax = (50.0 - self.env_state.humidity_pct) * 0.001 * dt_seconds
            self.env_state.humidity_pct = max(
                0.0, min(100.0, self.env_state.humidity_pct + moisture_delta + relax)
            )

    def apply_manual_intervention(self, param: str, value: Any) -> None:
        if param == "temperature_c":
            self.env_state.temperature_c = max(-50.0, min(120.0, float(value)))
        elif param == "ambient_temperature_c":
            self.env_state.ambient_temperature_c = max(-50.0, min(120.0, float(value)))
        elif param == "humidity_pct":
            self.env_state.humidity_pct = max(0.0, min(100.0, float(value)))
        elif param == "door_open":
            if isinstance(value, str):
                self.env_state.door_open = value.lower() in ("true", "1", "yes", "open")
            else:
                self.env_state.door_open = bool(value)
        elif param == "occupancy_heat_gain_w":
            self.env_state.occupancy_heat_gain_w = float(value)
        else:
            raise ValueError(f"Unsupported room intervention parameter '{param}'")

    def read_measurable_value(self, measurement_key: str) -> Any:
        if measurement_key in ("temperature", "temperature_c", "room_temp"):
            return self.env_state.temperature_c
        if measurement_key in ("humidity", "humidity_pct"):
            return self.env_state.humidity_pct
        if measurement_key == "ambient_temperature_c":
            return self.env_state.ambient_temperature_c
        if measurement_key == "door_open":
            return self.env_state.door_open
        raise KeyError(f"Unknown room measurement key '{measurement_key}'")

    def serialize_state(self) -> dict[str, Any]:
        return {
            "schema_version": SCHEMA_VERSION,
            "identity": self.identity.to_dict(),
            "name": self.name,
            "circuit_uuids": list(self.circuit_uuids),
            "sensor_uuids": list(self.sensor_uuids),
            "env_config": self.env_config.to_dict(),
            "env_state": self.env_state.to_dict(),
        }

    def restore_state(self, state_dict: dict[str, Any]) -> None:
        if "env_state" in state_dict:
            self.env_state = RoomEnvironmentState.from_dict(state_dict["env_state"])
