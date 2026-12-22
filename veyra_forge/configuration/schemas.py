"""Strict configuration schemas and validators for Veyra Forge."""

from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Any, Optional

from veyra_forge.core.interfaces import ConfigurationError


def _require_positive_int(val: Any, path: str) -> int:
    if not isinstance(val, int) or isinstance(val, bool) or val <= 0:
        raise ConfigurationError(f"'{path}' must be a positive integer, got {val!r}")
    return val


def _require_non_negative_int(val: Any, path: str) -> int:
    if not isinstance(val, int) or isinstance(val, bool) or val < 0:
        raise ConfigurationError(f"'{path}' must be a non-negative integer, got {val!r}")
    return val


def _require_positive_float(val: Any, path: str) -> float:
    if not isinstance(val, (int, float)) or isinstance(val, bool) or float(val) <= 0.0:
        raise ConfigurationError(f"'{path}' must be a positive number, got {val!r}")
    return float(val)


def _require_non_negative_float(val: Any, path: str) -> float:
    if not isinstance(val, (int, float)) or isinstance(val, bool) or float(val) < 0.0:
        raise ConfigurationError(f"'{path}' must be a non-negative number, got {val!r}")
    return float(val)


@dataclass(frozen=True)
class SimulationConfig:
    simulation_id: str = "SIM-0001"
    master_seed: int = 42
    rng_algorithm: str = "MT19937"
    restart_state_policy: str = "PRESERVE_UNAFFECTED"
    max_protection_recalculations: int = 5
    strict_persistence_mode: bool = False

    def validate(self) -> None:
        if not self.simulation_id or not isinstance(self.simulation_id, str):
            raise ConfigurationError("'simulation.simulation_id' must be a non-empty string")
        if self.restart_state_policy not in ("PRESERVE_UNAFFECTED", "RESET_ALL"):
            raise ConfigurationError(
                f"Invalid 'simulation.restart_state_policy': {self.restart_state_policy}"
            )
        _require_positive_int(
            self.max_protection_recalculations, "simulation.max_protection_recalculations"
        )


@dataclass(frozen=True)
class ClockConfig:
    tick_duration_ms: int = 100
    speed_multiplier: float = 1.0
    min_speed: float = 0.1
    max_speed: float = 50.0
    initial_tick: int = 0
    initial_sim_time_ms: int = 0
    max_catchup_ticks: int = 5

    def validate(self) -> None:
        _require_positive_int(self.tick_duration_ms, "clock.tick_duration_ms")
        _require_positive_float(self.min_speed, "clock.min_speed")
        _require_positive_float(self.max_speed, "clock.max_speed")
        if self.min_speed > self.max_speed:
            raise ConfigurationError("'clock.min_speed' cannot exceed 'clock.max_speed'")
        if not (self.min_speed <= self.speed_multiplier <= self.max_speed):
            raise ConfigurationError(
                f"'clock.speed_multiplier' ({self.speed_multiplier}) must be within "
                f"[{self.min_speed}, {self.max_speed}]"
            )
        _require_non_negative_int(self.initial_tick, "clock.initial_tick")
        _require_non_negative_int(self.initial_sim_time_ms, "clock.initial_sim_time_ms")
        _require_positive_int(self.max_catchup_ticks, "clock.max_catchup_ticks")


@dataclass(frozen=True)
class SchedulerConfig:
    electrical_solver_interval: int = 1
    appliances_interval: int = 1
    actuators_interval: int = 1
    room_env_interval: int = 1
    mqtt_publish_interval: int = 10
    checkpoint_interval: int = 600

    def validate(self) -> None:
        for attr in (
            "electrical_solver_interval",
            "appliances_interval",
            "actuators_interval",
            "room_env_interval",
            "mqtt_publish_interval",
            "checkpoint_interval",
        ):
            _require_positive_int(getattr(self, attr), f"scheduler.{attr}")


@dataclass(frozen=True)
class SupplySectionConfig:
    human_id: str = "SUP-01"
    phase_system: str = "SINGLE_PHASE"
    nominal_voltage_v: float = 230.0
    nominal_frequency_hz: float = 50.0
    phase_sequence: Optional[str] = None
    source_resistance_ohm: float = 0.05
    source_reactance_ohm: float = 0.0
    min_operating_voltage_v: float = 195.0
    max_operating_voltage_v: float = 253.0
    max_supply_current_a: float = 5000.0

    def validate(self) -> None:
        if self.phase_system not in ("SINGLE_PHASE", "THREE_PHASE"):
            raise ConfigurationError(
                f"'electrical_network.supply.phase_system' invalid: {self.phase_system}"
            )
        _require_positive_float(self.nominal_voltage_v, "electrical_network.supply.nominal_voltage_v")
        _require_positive_float(
            self.nominal_frequency_hz, "electrical_network.supply.nominal_frequency_hz"
        )
        _require_non_negative_float(
            self.source_resistance_ohm, "electrical_network.supply.source_resistance_ohm"
        )
        _require_non_negative_float(
            self.source_reactance_ohm, "electrical_network.supply.source_reactance_ohm"
        )
        _require_positive_float(
            self.max_supply_current_a, "electrical_network.supply.max_supply_current_a"
        )


@dataclass(frozen=True)
class SolverSectionConfig:
    max_iterations: int = 50
    voltage_tolerance_v: float = 1e-4
    damping_factor: float = 0.7

    def validate(self) -> None:
        _require_positive_int(self.max_iterations, "electrical_network.solver.max_iterations")
        _require_positive_float(
            self.voltage_tolerance_v, "electrical_network.solver.voltage_tolerance_v"
        )
        if not (0.0 < self.damping_factor <= 1.0):
            raise ConfigurationError(
                "'electrical_network.solver.damping_factor' must be in (0, 1]"
            )


@dataclass(frozen=True)
class ElectricalNetworkConfig:
    supply: SupplySectionConfig = field(default_factory=SupplySectionConfig)
    solver: SolverSectionConfig = field(default_factory=SolverSectionConfig)

    def validate(self) -> None:
        self.supply.validate()
        self.solver.validate()


@dataclass(frozen=True)
class MQTTConfig:
    enabled: bool = False
    broker_host: str = "localhost"
    broker_port: int = 1883
    client_id: str = "veyra-forge-backend"
    qos_telemetry: int = 0
    qos_control: int = 1
    reconnect_backoff_s: float = 2.0
    max_queue_size: int = 1000
    reject_retained_commands: bool = True
    username_env: Optional[str] = None
    password_env: Optional[str] = None

    def validate(self) -> None:
        _require_positive_int(self.broker_port, "mqtt.broker_port")
        if self.qos_telemetry not in (0, 1, 2):
            raise ConfigurationError("'mqtt.qos_telemetry' must be 0, 1, or 2")
        if self.qos_control not in (0, 1, 2):
            raise ConfigurationError("'mqtt.qos_control' must be 0, 1, or 2")
        _require_positive_float(self.reconnect_backoff_s, "mqtt.reconnect_backoff_s")
        _require_positive_int(self.max_queue_size, "mqtt.max_queue_size")


@dataclass(frozen=True)
class PersistenceConfig:
    archive_dir: str = "archives"
    checkpoint_dir: str = "checkpoints"
    journal_dir: str = "journals"
    checkpoint_interval_ticks: int = 600
    max_retained_checkpoints: int = 5
    checkpoint_on_shutdown: bool = True
    journal_max_bytes: int = 50 * 1024 * 1024
    record_full_telemetry_stream: bool = False

    def validate(self) -> None:
        _require_positive_int(
            self.checkpoint_interval_ticks, "persistence.checkpoint_interval_ticks"
        )
        _require_positive_int(
            self.max_retained_checkpoints, "persistence.max_retained_checkpoints"
        )
        _require_positive_int(self.journal_max_bytes, "persistence.journal_max_bytes")


@dataclass(frozen=True)
class TerminalConfig:
    default_mode: str = "human"
    endpoint: str = "stdio"
    command_timeout_s: float = 5.0
    watch_events_default: bool = False

    def validate(self) -> None:
        if self.default_mode not in ("human", "json"):
            raise ConfigurationError("'terminal.default_mode' must be 'human' or 'json'")
        _require_positive_float(self.command_timeout_s, "terminal.command_timeout_s")


@dataclass(frozen=True)
class LoggingConfig:
    level: str = "INFO"
    log_dir: str = "logs"
    max_file_bytes: int = 10 * 1024 * 1024
    backup_count: int = 5
    format: str = "json"

    def validate(self) -> None:
        if self.level.upper() not in ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"):
            raise ConfigurationError(f"Invalid 'logging.level': {self.level}")
        if self.format not in ("json", "text"):
            raise ConfigurationError("'logging.format' must be 'json' or 'text'")
        _require_positive_int(self.max_file_bytes, "logging.max_file_bytes")
        _require_non_negative_int(self.backup_count, "logging.backup_count")


@dataclass(frozen=True)
class RuntimeConfig:
    simulation: SimulationConfig
    clock: ClockConfig
    scheduler: SchedulerConfig
    electrical_network: ElectricalNetworkConfig
    infrastructure: dict[str, Any]
    environmental_models: dict[str, Any]
    appliances: list[dict[str, Any]]
    sensors: list[dict[str, Any]]
    actuators: list[dict[str, Any]]
    mqtt: MQTTConfig
    persistence: PersistenceConfig
    terminal: TerminalConfig
    logging: LoggingConfig

    def validate(self) -> None:
        self.simulation.validate()
        self.clock.validate()
        self.scheduler.validate()
        self.electrical_network.validate()
        self.mqtt.validate()
        self.persistence.validate()
        self.terminal.validate()
        self.logging.validate()

        for room_key, env in self.environmental_models.items():
            cap = env.get("thermal_capacity_j_per_k", 0)
            _require_positive_float(
                cap, f"environmental_models.{room_key}.thermal_capacity_j_per_k"
            )
            cond = env.get("thermal_conductance_w_per_k", 0)
            _require_non_negative_float(
                cond, f"environmental_models.{room_key}.thermal_conductance_w_per_k"
            )

    def to_dict(self) -> dict[str, Any]:
        return {
            "simulation": asdict(self.simulation),
            "clock": asdict(self.clock),
            "scheduler": asdict(self.scheduler),
            "electrical_network": asdict(self.electrical_network),
            "infrastructure": self.infrastructure,
            "environmental_models": self.environmental_models,
            "appliances": self.appliances,
            "sensors": self.sensors,
            "actuators": self.actuators,
            "mqtt": asdict(self.mqtt),
            "persistence": asdict(self.persistence),
            "terminal": asdict(self.terminal),
            "logging": asdict(self.logging),
        }
