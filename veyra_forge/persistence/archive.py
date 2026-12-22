"""Canonical .fhr ZIP archive container writer, SHA-256 integrity verifier, and migration hook."""

from __future__ import annotations

import hashlib
import json
import os
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from veyra_forge.core.interfaces import (
    ARCHIVE_FORMAT_VERSION,
    SCHEMA_VERSION,
    SYSTEM_NAME,
    PersistenceError,
    utc_now_iso,
)

REQUIRED_CONFIG_FILES = (
    "configuration/simulation.json",
    "configuration/infrastructure.json",
    "configuration/appliances.json",
    "configuration/sensors.json",
    "configuration/actuators.json",
    "configuration/environmental_models.json",
    "configuration/electrical_network.json",
)

REQUIRED_STATE_FILES = (
    "state/clock.json",
    "state/scheduler.json",
    "state/infrastructure_state.json",
    "state/appliance_states.json",
    "state/sensor_states.json",
    "state/actuator_states.json",
    "state/environmental_states.json",
    "state/electrical_state.json",
    "state/protection_states.json",
    "state/fault_states.json",
    "state/random_states.json",
    "state/pending_events.json",
)

REQUIRED_EVENT_FILES = (
    "events/commands.jsonl",
    "events/faults.jsonl",
    "events/interventions.jsonl",
    "events/infrastructure_events.jsonl",
    "events/simulation_events.jsonl",
)


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _json_bytes(obj: Any) -> bytes:
    return (json.dumps(obj, indent=2, sort_keys=True, default=str) + "\n").encode("utf-8")


@dataclass(frozen=True)
class LoadedArchive:
    manifest: dict[str, Any]
    versions: dict[str, Any]
    configuration: dict[str, Any]
    state: dict[str, Any]
    events: dict[str, list[dict[str, Any]]]


def migrate_archive_payload(
    archive_data: dict[str, Any], from_version: str, to_version: str
) -> dict[str, Any]:
    """Schema migration hook for future archive format upgrades."""
    if from_version == to_version:
        return archive_data
    raise PersistenceError(
        f"Unsupported .fhr archive migration from {from_version} to {to_version}",
        component_id="archive",
    )


def write_fhr_archive(
    target_path: Path,
    *,
    manifest: dict[str, Any],
    versions: dict[str, Any],
    configuration_sections: dict[str, Any],
    state_sections: dict[str, Any],
    event_streams_text: dict[str, str],
) -> Path:
    """Atomically write a verified .fhr ZIP archive with SHA-256 checksums."""
    target = Path(target_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = target.with_suffix(target.suffix + ".tmp")

    manifest_full = {
        "archive_format_version": ARCHIVE_FORMAT_VERSION,
        "system_name": SYSTEM_NAME,
        "created_wall_time_iso": utc_now_iso(),
        **manifest,
    }

    members: dict[str, bytes] = {
        "manifest.json": _json_bytes(manifest_full),
        "metadata/versions.json": _json_bytes(versions),
    }

    for section_key in (
        "simulation",
        "infrastructure",
        "appliances",
        "sensors",
        "actuators",
        "environmental_models",
        "electrical_network",
    ):
        members[f"configuration/{section_key}.json"] = _json_bytes(
            configuration_sections.get(section_key, {})
        )

    for state_key in (
        "clock",
        "scheduler",
        "infrastructure_state",
        "appliance_states",
        "sensor_states",
        "actuator_states",
        "environmental_states",
        "electrical_state",
        "protection_states",
        "fault_states",
        "random_states",
        "pending_events",
    ):
        members[f"state/{state_key}.json"] = _json_bytes(
            state_sections.get(state_key, {})
        )

    for ev_key in (
        "commands",
        "faults",
        "interventions",
        "infrastructure_events",
        "simulation_events",
    ):
        text = event_streams_text.get(ev_key, "")
        members[f"events/{ev_key}.jsonl"] = text.encode("utf-8")

    checksums = {name: _sha256_bytes(blob) for name, blob in sorted(members.items())}
    members["metadata/checksums.json"] = _json_bytes(
        {"schema_version": SCHEMA_VERSION, "sha256": checksums}
    )

    try:
        with open(tmp_path, "wb") as f:
            with zipfile.ZipFile(f, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
                for name in sorted(members.keys()):
                    zf.writestr(name, members[name])
            f.flush()
            os.fsync(f.fileno())

        # Verify integrity before atomic replace
        verify_fhr_archive(tmp_path)
        os.replace(tmp_path, target)
        return target
    except Exception as exc:
        try:
            if tmp_path.exists():
                tmp_path.unlink()
        except Exception:
            pass
        if isinstance(exc, PersistenceError):
            raise
        raise PersistenceError(
            f"Atomic .fhr write failed for {target}: {exc}",
            component_id="archive",
        ) from exc


def verify_fhr_archive(archive_path: Path) -> dict[str, Any]:
    """Verify ZIP structure, required members, and SHA-256 checksums. Returns manifest."""
    path = Path(archive_path)
    if not path.exists():
        raise PersistenceError(f"Archive not found: {path}", component_id="archive")

    try:
        with zipfile.ZipFile(path, mode="r") as zf:
            names = set(zf.namelist())
            required = (
                {"manifest.json", "metadata/versions.json", "metadata/checksums.json"}
                | set(REQUIRED_CONFIG_FILES)
                | set(REQUIRED_STATE_FILES)
                | set(REQUIRED_EVENT_FILES)
            )
            missing = sorted(required - names)
            if missing:
                raise PersistenceError(
                    f"Archive {path.name} missing required members: {', '.join(missing)}",
                    component_id="archive",
                )

            checksums_doc = json.loads(
                zf.read("metadata/checksums.json").decode("utf-8")
            )
            expected_hashes: dict[str, str] = checksums_doc.get("sha256", {})
            for member_name, expected_hex in expected_hashes.items():
                if member_name not in names:
                    raise PersistenceError(
                        f"Checksum references missing member '{member_name}'",
                        component_id="archive",
                    )
                actual_hex = _sha256_bytes(zf.read(member_name))
                if actual_hex != expected_hex:
                    raise PersistenceError(
                        f"SHA-256 checksum mismatch for '{member_name}' in {path.name}",
                        component_id="archive",
                        details={
                            "member": member_name,
                            "expected": expected_hex,
                            "actual": actual_hex,
                        },
                    )
            manifest = json.loads(zf.read("manifest.json").decode("utf-8"))
            return manifest
    except PersistenceError:
        raise
    except Exception as exc:
        raise PersistenceError(
            f"Corrupt or unreadable .fhr archive {path}: {exc}",
            component_id="archive",
        ) from exc


def read_fhr_archive(archive_path: Path) -> LoadedArchive:
    """Verify and load all sections from a .fhr archive."""
    manifest = verify_fhr_archive(archive_path)
    fmt_ver = str(manifest.get("archive_format_version", ""))
    if fmt_ver != ARCHIVE_FORMAT_VERSION:
        migrate_archive_payload(manifest, fmt_ver, ARCHIVE_FORMAT_VERSION)

    with zipfile.ZipFile(archive_path, mode="r") as zf:
        versions = json.loads(zf.read("metadata/versions.json").decode("utf-8"))
        configuration: dict[str, Any] = {}
        for member in REQUIRED_CONFIG_FILES:
            key = Path(member).stem
            configuration[key] = json.loads(zf.read(member).decode("utf-8"))

        state: dict[str, Any] = {}
        for member in REQUIRED_STATE_FILES:
            key = Path(member).stem
            state[key] = json.loads(zf.read(member).decode("utf-8"))

        events: dict[str, list[dict[str, Any]]] = {}
        for member in REQUIRED_EVENT_FILES:
            key = Path(member).stem
            raw_lines = zf.read(member).decode("utf-8").splitlines()
            events[key] = [json.loads(line) for line in raw_lines if line.strip()]

    return LoadedArchive(
        manifest=manifest,
        versions=versions,
        configuration=configuration,
        state=state,
        events=events,
    )
