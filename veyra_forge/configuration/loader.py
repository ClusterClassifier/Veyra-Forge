"""Layered configuration loader producing an immutable RuntimeConfig."""

from __future__ import annotations

import copy
import json
import os
from pathlib import Path
from typing import Any, Optional

from veyra_forge.configuration.schemas import (
    ClockConfig,
    ElectricalNetworkConfig,
    LoggingConfig,
    MQTTConfig,
    PersistenceConfig,
    RuntimeConfig,
    SchedulerConfig,
    SimulationConfig,
    SolverSectionConfig,
    SupplySectionConfig,
    TerminalConfig,
)
from veyra_forge.core.interfaces import ConfigurationError

try:
    import yaml  # type: ignore
except ImportError:
    yaml = None


DEFAULT_CONFIG_PATH = Path(__file__).resolve().parent / "defaults.json"


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    merged = copy.deepcopy(base)
    for k, v in override.items():
        if isinstance(v, dict) and isinstance(merged.get(k), dict):
            merged[k] = _deep_merge(merged[k], v)
        else:
            merged[k] = copy.deepcopy(v)
    return merged


def _read_config_file(path: Path) -> dict[str, Any]:
    if not path.exists():
        raise ConfigurationError(f"Configuration file not found: {path}")
    raw = path.read_text(encoding="utf-8")
    suffix = path.suffix.lower()
    try:
        if suffix in (".yaml", ".yml"):
            if yaml is None:
                raise ConfigurationError(
                    "PyYAML is not installed; cannot read YAML configuration file."
                )
            data = yaml.safe_load(raw)
        else:
            data = json.loads(raw)
    except Exception as exc:
        raise ConfigurationError(f"Failed to parse configuration file {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ConfigurationError(f"Configuration root in {path} must be a JSON/YAML object")
    return data


def _read_config_dir(dir_path: Path) -> dict[str, Any]:
    merged: dict[str, Any] = {}
    for file_path in sorted(dir_path.iterdir()):
        if file_path.is_file() and file_path.suffix.lower() in (".json", ".yaml", ".yml"):
            section = file_path.stem
            content = _read_config_file(file_path)
            if section in (
                "simulation",
                "clock",
                "scheduler",
                "electrical_network",
                "infrastructure",
                "environmental_models",
                "appliances",
                "sensors",
                "actuators",
                "mqtt",
                "persistence",
                "terminal",
                "logging",
            ):
                merged[section] = content
            else:
                merged = _deep_merge(merged, content)
    return merged


def _apply_env_overrides(cfg: dict[str, Any]) -> dict[str, Any]:
    out = copy.deepcopy(cfg)
    env_map: dict[str, tuple[str, str, Any]] = {
        "VEYRA_SIMULATION_ID": ("simulation", "simulation_id", str),
        "VEYRA_MASTER_SEED": ("simulation", "master_seed", int),
        "VEYRA_LOG_LEVEL": ("logging", "level", str),
        "VEYRA_MQTT_ENABLED": ("mqtt", "enabled", lambda s: s.lower() in ("1", "true", "yes")),
        "VEYRA_MQTT_HOST": ("mqtt", "broker_host", str),
        "VEYRA_MQTT_PORT": ("mqtt", "broker_port", int),
        "VEYRA_TERMINAL_MODE": ("terminal", "default_mode", str),
    }
    for env_key, (section, field_name, caster) in env_map.items():
        if env_key in os.environ:
            try:
                out.setdefault(section, {})[field_name] = caster(os.environ[env_key])
            except Exception as exc:
                raise ConfigurationError(
                    f"Invalid environment override {env_key}={os.environ[env_key]!r}: {exc}"
                ) from exc
    return out


def _build_runtime_config(merged: dict[str, Any]) -> RuntimeConfig:
    try:
        elec = merged.get("electrical_network", {})
        supply_cfg = SupplySectionConfig(**elec.get("supply", {}))
        solver_cfg = SolverSectionConfig(**elec.get("solver", {}))

        cfg = RuntimeConfig(
            simulation=SimulationConfig(**merged.get("simulation", {})),
            clock=ClockConfig(**merged.get("clock", {})),
            scheduler=SchedulerConfig(**merged.get("scheduler", {})),
            electrical_network=ElectricalNetworkConfig(supply=supply_cfg, solver=solver_cfg),
            infrastructure=copy.deepcopy(merged.get("infrastructure", {})),
            environmental_models=copy.deepcopy(merged.get("environmental_models", {})),
            appliances=copy.deepcopy(merged.get("appliances", [])),
            sensors=copy.deepcopy(merged.get("sensors", [])),
            actuators=copy.deepcopy(merged.get("actuators", [])),
            mqtt=MQTTConfig(**merged.get("mqtt", {})),
            persistence=PersistenceConfig(**merged.get("persistence", {})),
            terminal=TerminalConfig(**merged.get("terminal", {})),
            logging=LoggingConfig(**merged.get("logging", {})),
        )
    except TypeError as exc:
        raise ConfigurationError(f"Unknown or invalid configuration field: {exc}") from exc
    cfg.validate()
    return cfg


def load_config(
    config_path: Optional[Path] = None,
    cli_overrides: Optional[dict[str, Any]] = None,
) -> RuntimeConfig:
    """Load and validate configuration with precedence: defaults < file/dir < env < CLI."""
    merged = _read_config_file(DEFAULT_CONFIG_PATH)
    if config_path is not None:
        path = Path(config_path)
        user_data = _read_config_dir(path) if path.is_dir() else _read_config_file(path)
        merged = _deep_merge(merged, user_data)
    merged = _apply_env_overrides(merged)
    if cli_overrides:
        merged = _deep_merge(merged, cli_overrides)
    return _build_runtime_config(merged)


def load_config_from_dict(config_dict: dict[str, Any]) -> RuntimeConfig:
    """Build a validated RuntimeConfig directly from a dictionary (e.g., archive restore)."""
    base = _read_config_file(DEFAULT_CONFIG_PATH)
    merged = _deep_merge(base, config_dict)
    return _build_runtime_config(merged)


def export_config_sections(runtime_config: RuntimeConfig) -> dict[str, Any]:
    """Export the 7 canonical configuration/*.json sections required inside .fhr archives."""
    full = runtime_config.to_dict()
    return {
        "simulation": {
            "simulation": full["simulation"],
            "clock": full["clock"],
            "scheduler": full["scheduler"],
            "mqtt": full["mqtt"],
            "persistence": full["persistence"],
            "terminal": full["terminal"],
            "logging": full["logging"],
        },
        "infrastructure": full["infrastructure"],
        "appliances": full["appliances"],
        "sensors": full["sensors"],
        "actuators": full["actuators"],
        "environmental_models": full["environmental_models"],
        "electrical_network": full["electrical_network"],
    }
