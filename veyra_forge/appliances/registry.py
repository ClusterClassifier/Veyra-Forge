"""Plugin discovery, schema validation, instantiation, and archive compatibility checks."""

from __future__ import annotations

import importlib
import inspect
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

from veyra_forge.appliances.base import ActuatorSpec, BaseAppliance, SensorSpec
from veyra_forge.core.interfaces import ApplianceModelError, EntityIdentity
from veyra_forge.core.rng import DeterministicRNGStream
from veyra_forge.infrastructure.nodes import PhaseAssignment


@dataclass(frozen=True)
class PluginCompatibilityEntry:
    plugin_type: str
    required_version: str
    installed_version: Optional[str]
    status: str  # COMPATIBLE, VERSION_MISMATCH_WARNING, INCOMPATIBLE, MISSING_PLUGIN


@dataclass(frozen=True)
class CompatibilityReport:
    compatible: bool
    entries: tuple[PluginCompatibilityEntry, ...]
    errors: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()


class AppliancePluginRegistry:
    """Discovers and manages BaseAppliance plugin classes."""

    def __init__(self) -> None:
        self._plugins: dict[str, type[BaseAppliance]] = {}

    def register_plugin(self, plugin_cls: type[BaseAppliance]) -> None:
        if not inspect.isclass(plugin_cls) or not issubclass(plugin_cls, BaseAppliance):
            raise ApplianceModelError(
                f"Plugin {plugin_cls!r} must inherit from BaseAppliance"
            )
        ptype = getattr(plugin_cls, "PLUGIN_TYPE", "").strip()
        mver = getattr(plugin_cls, "MODEL_VERSION", "").strip()
        if not ptype:
            raise ApplianceModelError(
                f"Plugin class {plugin_cls.__name__} must define non-empty PLUGIN_TYPE"
            )
        if not mver or len(mver.split(".")) < 2:
            raise ApplianceModelError(
                f"Plugin '{ptype}' has invalid MODEL_VERSION '{mver}'"
            )
        if ptype in self._plugins and self._plugins[ptype] is not plugin_cls:
            raise ApplianceModelError(f"Duplicate appliance plugin type '{ptype}'")
        self._plugins[ptype] = plugin_cls

    def discover_builtin_plugins(
        self, appliances_package_path: Optional[Path] = None
    ) -> list[str]:
        base_dir = (
            Path(appliances_package_path)
            if appliances_package_path is not None
            else Path(__file__).resolve().parent
        )
        discovered: list[str] = []
        for sub in sorted(base_dir.iterdir()):
            if not sub.is_dir() or sub.name.startswith("_"):
                continue
            model_file = sub / "model.py"
            if not model_file.exists():
                continue
            mod_name = f"veyra_forge.appliances.{sub.name}.model"
            module = importlib.import_module(mod_name)
            for _name, obj in inspect.getmembers(module, inspect.isclass):
                if (
                    issubclass(obj, BaseAppliance)
                    and obj is not BaseAppliance
                    and obj.__module__ == mod_name
                ):
                    self.register_plugin(obj)
                    discovered.append(obj.PLUGIN_TYPE)
        return discovered

    def get_plugin_class(self, appliance_type: str) -> type[BaseAppliance]:
        cls = self._plugins.get(appliance_type)
        if cls is None:
            raise ApplianceModelError(
                f"Unknown appliance plugin type '{appliance_type}'",
                component_id=appliance_type,
            )
        return cls

    def validate_and_merge_params(
        self, plugin_cls: type[BaseAppliance], raw_params: dict[str, Any]
    ) -> dict[str, Any]:
        schema = plugin_cls.get_config_schema()
        merged: dict[str, Any] = {}
        for key, spec in schema.items():
            if key in raw_params:
                val = raw_params[key]
            elif "default" in spec:
                val = spec["default"]
            elif spec.get("required", False):
                raise ApplianceModelError(
                    f"Missing required parameter '{key}' for plugin '{plugin_cls.PLUGIN_TYPE}'"
                )
            else:
                continue

            expected_type = spec.get("type")
            if expected_type == "float":
                val = float(val)
            elif expected_type == "int":
                val = int(val)
            elif expected_type == "bool":
                val = bool(val)
            elif expected_type == "str":
                val = str(val)

            if "min" in spec and isinstance(val, (int, float)) and val < spec["min"]:
                raise ApplianceModelError(
                    f"Parameter '{key}'={val} < min {spec['min']} for plugin '{plugin_cls.PLUGIN_TYPE}'"
                )
            if "max" in spec and isinstance(val, (int, float)) and val > spec["max"]:
                raise ApplianceModelError(
                    f"Parameter '{key}'={val} > max {spec['max']} for plugin '{plugin_cls.PLUGIN_TYPE}'"
                )
            merged[key] = val
        return merged

    def create_instance(
        self,
        *,
        appliance_type: str,
        identity: EntityIdentity,
        room_uuid: str,
        circuit_uuid: str,
        terminal_node_uuid: str,
        phase_config: PhaseAssignment,
        config: dict[str, Any],
        rng_stream: Optional[DeterministicRNGStream] = None,
    ) -> tuple[BaseAppliance, list[ActuatorSpec], list[SensorSpec]]:
        plugin_cls = self.get_plugin_class(appliance_type)
        validated = self.validate_and_merge_params(plugin_cls, config or {})
        instance = plugin_cls(
            identity=identity,
            room_uuid=room_uuid,
            circuit_uuid=circuit_uuid,
            terminal_node_uuid=terminal_node_uuid,
            phase_config=phase_config,
            operating_params=validated,
            rng_stream=rng_stream,
        )
        return (
            instance,
            plugin_cls.get_actuator_definitions(),
            plugin_cls.get_sensor_definitions(),
        )

    def verify_plugin_compatibility(
        self, required_plugins: dict[str, str]
    ) -> CompatibilityReport:
        entries: list[PluginCompatibilityEntry] = []
        errors: list[str] = []
        warnings: list[str] = []

        for ptype, req_ver in sorted(required_plugins.items()):
            cls = self._plugins.get(ptype)
            if cls is None:
                entries.append(
                    PluginCompatibilityEntry(
                        plugin_type=ptype,
                        required_version=req_ver,
                        installed_version=None,
                        status="MISSING_PLUGIN",
                    )
                )
                errors.append(
                    f"Missing required appliance plugin '{ptype}' (version {req_ver})"
                )
                continue

            inst_ver = cls.MODEL_VERSION
            if inst_ver == req_ver:
                status = "COMPATIBLE"
            elif inst_ver.split(".")[0] == req_ver.split(".")[0]:
                status = "VERSION_MISMATCH_WARNING"
                warnings.append(
                    f"Minor version difference for plugin '{ptype}': archive={req_ver}, installed={inst_ver}"
                )
            else:
                status = "INCOMPATIBLE"
                errors.append(
                    f"Incompatible major version for plugin '{ptype}': archive={req_ver}, installed={inst_ver}"
                )
            entries.append(
                PluginCompatibilityEntry(
                    plugin_type=ptype,
                    required_version=req_ver,
                    installed_version=inst_ver,
                    status=status,
                )
            )

        return CompatibilityReport(
            compatible=len(errors) == 0,
            entries=tuple(entries),
            errors=tuple(errors),
            warnings=tuple(warnings),
        )

    def list_plugins(self) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for ptype in sorted(self._plugins.keys()):
            cls = self._plugins[ptype]
            out.append(
                {
                    "type": cls.PLUGIN_TYPE,
                    "version": cls.MODEL_VERSION,
                    "actuators": [a.role_name for a in cls.get_actuator_definitions()],
                    "sensors": [s.role_name for s in cls.get_sensor_definitions()],
                    "config_schema": cls.get_config_schema(),
                }
            )
        return out
