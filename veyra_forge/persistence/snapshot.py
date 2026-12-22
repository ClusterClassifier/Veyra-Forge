"""Point-in-time immutable snapshot capture and archive writing."""

from __future__ import annotations

import copy
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

from veyra_forge.configuration.loader import export_config_sections
from veyra_forge.core.interfaces import SCHEMA_VERSION, EntityType
from veyra_forge.persistence.archive import write_fhr_archive


@dataclass(frozen=True)
class ImmutableSnapshotBundle:
    manifest: dict[str, Any]
    versions: dict[str, Any]
    configuration_sections: dict[str, Any]
    state_sections: dict[str, Any]


def capture_immutable_snapshot(orchestrator: Any) -> ImmutableSnapshotBundle:
    """Fast deep-copy capture executed on the Simulation Thread at a committed tick boundary."""
    cfg_sections = export_config_sections(orchestrator.config)

    # Infrastructure state: registry metadata + rooms/circuits/dbs/nodes/edges
    infra_state = {
        "schema_version": SCHEMA_VERSION,
        "registry": orchestrator.registry.serialize_metadata(),
        "nodes": {
            uid: n.serialize_state()
            for uid, n in sorted(orchestrator.graph.nodes.items())
        },
        "connections": {
            uid: c.serialize_state()
            for uid, c in sorted(orchestrator.graph.connections.items())
        },
        "distribution_boards": {
            db.identity.uuid: db.serialize_state()
            for db in orchestrator.registry.get_all_by_type(EntityType.DISTRIBUTION_BOARD)
        },
        "circuits": {
            c.identity.uuid: c.serialize_state()
            for c in orchestrator.registry.get_all_by_type(EntityType.CIRCUIT)
        },
    }

    appliances = orchestrator.registry.get_all_by_type(EntityType.APPLIANCE)
    appliance_states = {
        "schema_version": SCHEMA_VERSION,
        "appliances": {
            a.identity.uuid: a.serialize_state()
            for a in sorted(appliances, key=lambda x: x.identity.human_id)
        },
    }
    required_plugins = {a.PLUGIN_TYPE: a.MODEL_VERSION for a in appliances}

    rooms = orchestrator.registry.get_all_by_type(EntityType.ROOM)
    env_states = {
        "schema_version": SCHEMA_VERSION,
        "rooms": {
            r.identity.uuid: r.serialize_state()
            for r in sorted(rooms, key=lambda x: x.identity.human_id)
        },
    }

    mcbs = orchestrator.registry.get_all_by_type(EntityType.MCB)
    protection_states = {
        "schema_version": SCHEMA_VERSION,
        "mcbs": {
            m.identity.uuid: m.serialize_state()
            for m in sorted(mcbs, key=lambda x: x.identity.human_id)
        },
    }

    electrical_state = {
        "schema_version": SCHEMA_VERSION,
        "supply": orchestrator.supply.serialize_state(),
    }

    state_sections = {
        "clock": orchestrator.clock.serialize_state(),
        "scheduler": orchestrator.scheduler.serialize_state(),
        "infrastructure_state": infra_state,
        "appliance_states": appliance_states,
        "sensor_states": orchestrator.sensor_manager.serialize_all(),
        "actuator_states": orchestrator.actuator_manager.serialize_all(),
        "environmental_states": env_states,
        "electrical_state": electrical_state,
        "protection_states": protection_states,
        "fault_states": orchestrator.fault_manager.serialize_state(),
        "random_states": orchestrator.rng_manager.snapshot_all_states(),
        "pending_events": orchestrator.event_bus.serialize_state(),
    }

    manifest = {
        "simulation_id": orchestrator.simulation_id,
        "run_id": orchestrator.run_id,
        "committed_tick": orchestrator.clock.tick,
        "sim_time_ms": orchestrator.clock.sim_time_ms,
        "journal_sequence_number": orchestrator.event_bus.last_sequence_number,
        "master_seed": orchestrator.rng_manager.master_seed,
    }

    versions = {
        "schema_version": SCHEMA_VERSION,
        "rng": orchestrator.rng_manager.metadata.to_dict(),
        "required_plugins": required_plugins,
    }

    return ImmutableSnapshotBundle(
        manifest=copy.deepcopy(manifest),
        versions=copy.deepcopy(versions),
        configuration_sections=copy.deepcopy(cfg_sections),
        state_sections=copy.deepcopy(state_sections),
    )


def write_snapshot_to_archive(
    bundle: ImmutableSnapshotBundle,
    event_streams_text: Optional[dict[str, str]],
    target_path: Path,
) -> Path:
    """Serialize and atomically write an ImmutableSnapshotBundle to a .fhr archive."""
    return write_fhr_archive(
        target_path=target_path,
        manifest=bundle.manifest,
        versions=bundle.versions,
        configuration_sections=bundle.configuration_sections,
        state_sections=bundle.state_sections,
        event_streams_text=event_streams_text or {},
    )
