"""Validated multi-stage .fhr archive restoration into an isolated staging world."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

from veyra_forge.actuators.base import ActuatorConfig, ActuatorType, BaseActuator
from veyra_forge.actuators.manager import ActuatorManager
from veyra_forge.appliances.registry import AppliancePluginRegistry
from veyra_forge.configuration.loader import load_config_from_dict
from veyra_forge.configuration.schemas import RuntimeConfig
from veyra_forge.core.clock import MasterClock
from veyra_forge.core.event_bus import EventBus
from veyra_forge.core.interfaces import (
    EntityIdentity,
    EntityType,
    PersistenceError,
)
from veyra_forge.core.registry import ObjectRegistry
from veyra_forge.core.rng import RNGManager
from veyra_forge.core.scheduler import TickScheduler
from veyra_forge.electrical.supply import PhaseSystem, SupplyConfig, SupplyModel
from veyra_forge.faults.domains.appliance import ApplianceFaultDomain
from veyra_forge.faults.domains.circuit import CircuitFaultDomain
from veyra_forge.faults.domains.sensor import SensorFaultDomain
from veyra_forge.faults.domains.supply import SupplyFaultDomain
from veyra_forge.faults.manager import FaultManager
from veyra_forge.infrastructure.circuits import Circuit
from veyra_forge.infrastructure.connections import ConnectionType, ElectricalConnection
from veyra_forge.infrastructure.distribution_board import DistributionBoard
from veyra_forge.infrastructure.graph import ElectricalGraph
from veyra_forge.infrastructure.mcb import MCB, MCBConfig
from veyra_forge.infrastructure.nodes import ElectricalNode, NodeType, PhaseAssignment
from veyra_forge.infrastructure.rooms import Room, RoomEnvironmentConfig
from veyra_forge.persistence.archive import LoadedArchive, read_fhr_archive
from veyra_forge.sensors.base import BaseSensor
from veyra_forge.sensors.manager import SensorManager
from veyra_forge.sensors.profiles import SensorProfile, SensorProfileConfig


@dataclass(frozen=True)
class StagedWorld:
    config: RuntimeConfig
    simulation_id: str
    run_id: str
    rng_manager: RNGManager
    registry: ObjectRegistry
    clock: MasterClock
    scheduler: TickScheduler
    event_bus: EventBus
    graph: ElectricalGraph
    supply: SupplyModel
    sensor_manager: SensorManager
    actuator_manager: ActuatorManager
    fault_manager: FaultManager
    warnings: tuple[str, ...] = ()
    archive: Optional[LoadedArchive] = None


def verify_archive_for_replay(
    archive_path: Path, plugin_registry: AppliancePluginRegistry
) -> dict[str, Any]:
    """Non-mutating verification of archive integrity, versions, and plugin compatibility."""
    loaded = read_fhr_archive(archive_path)
    required_plugins = loaded.versions.get("required_plugins", {})
    compat = plugin_registry.verify_plugin_compatibility(required_plugins)
    return {
        "valid": compat.compatible,
        "manifest": loaded.manifest,
        "versions": loaded.versions,
        "plugin_errors": list(compat.errors),
        "plugin_warnings": list(compat.warnings),
    }


def stage_restore_from_archive(
    archive_path: Path,
    plugin_registry: AppliancePluginRegistry,
) -> StagedWorld:
    """Validate and reconstruct a complete isolated simulation world from a .fhr archive."""
    loaded = read_fhr_archive(archive_path)
    warnings: list[str] = []

    # 1. Verify appliance plugin compatibility
    req_plugins = loaded.versions.get("required_plugins", {})
    compat = plugin_registry.verify_plugin_compatibility(req_plugins)
    if not compat.compatible:
        raise PersistenceError(
            "Plugin compatibility check failed: " + "; ".join(compat.errors),
            component_id="restore",
            details={"errors": list(compat.errors)},
        )
    warnings.extend(compat.warnings)

    # 2. Rebuild immutable RuntimeConfig
    sim_cfg_section = loaded.configuration.get("simulation", {})
    merged_cfg = {
        **sim_cfg_section,
        "infrastructure": loaded.configuration.get("infrastructure", {}),
        "appliances": loaded.configuration.get("appliances", []),
        "sensors": loaded.configuration.get("sensors", []),
        "actuators": loaded.configuration.get("actuators", []),
        "environmental_models": loaded.configuration.get("environmental_models", {}),
        "electrical_network": loaded.configuration.get("electrical_network", {}),
    }
    runtime_config = load_config_from_dict(merged_cfg)

    # 3. Restore core services into isolated staging instances
    rng_manager = RNGManager(
        master_seed=int(loaded.manifest.get("master_seed", runtime_config.simulation.master_seed)),
        algorithm=runtime_config.simulation.rng_algorithm,
    )
    rng_warnings = rng_manager.restore_all_states(loaded.state.get("random_states", {}))
    warnings.extend(rng_warnings)

    registry = ObjectRegistry()
    infra_state = loaded.state.get("infrastructure_state", {})
    registry.restore_metadata(infra_state.get("registry", {}))

    clock = MasterClock(runtime_config.clock)
    clock.restore_state(loaded.state.get("clock", {}))

    scheduler = TickScheduler()
    scheduler.restore_state(loaded.state.get("scheduler", {}))

    event_bus = EventBus(max_queue_size=runtime_config.mqtt.max_queue_size)
    event_bus.restore_state(loaded.state.get("pending_events", {}))

    # 4. Reconstruct Supply
    elec_state = loaded.state.get("electrical_state", {})
    sup_data = elec_state.get("supply", {})
    sup_cfg_raw = sup_data["config"]
    sup_ident = EntityIdentity.from_dict(sup_cfg_raw["identity"])
    sup_cfg = SupplyConfig(
        identity=sup_ident,
        phase_system=PhaseSystem(sup_cfg_raw["phase_system"]),
        nominal_voltage_v=float(sup_cfg_raw["nominal_voltage_v"]),
        nominal_frequency_hz=float(sup_cfg_raw["nominal_frequency_hz"]),
        phase_sequence=sup_cfg_raw.get("phase_sequence"),
        source_resistance_ohm=float(sup_cfg_raw.get("source_resistance_ohm", 0.05)),
        source_reactance_ohm=float(sup_cfg_raw.get("source_reactance_ohm", 0.0)),
        min_operating_voltage_v=float(sup_cfg_raw.get("min_operating_voltage_v", 195.0)),
        max_operating_voltage_v=float(sup_cfg_raw.get("max_operating_voltage_v", 253.0)),
        max_supply_current_a=float(sup_cfg_raw.get("max_supply_current_a", 5000.0)),
    )
    supply = SupplyModel(sup_cfg, source_node_uuid=sup_data["source_node_uuid"])
    supply.restore_state(sup_data)
    registry.register(supply, sup_ident)

    # 5. Reconstruct Distribution Boards (parents before children)
    dbs_raw = infra_state.get("distribution_boards", {})
    pending_dbs = dict(dbs_raw)
    while pending_dbs:
        progressed = False
        for uid, ddata in list(pending_dbs.items()):
            p_uid = ddata.get("parent_board_uuid")
            if p_uid is not None and p_uid in pending_dbs:
                continue
            ident = EntityIdentity.from_dict(ddata["identity"])
            db = DistributionBoard(
                identity=ident,
                name=str(ddata["name"]),
                bus_node_uuid=str(ddata["bus_node_uuid"]),
                phase_config=PhaseAssignment(ddata["phase_config"]),
                parent_board_uuid=p_uid,
                main_mcb_uuid=ddata.get("main_mcb_uuid"),
                circuit_uuids=list(ddata.get("circuit_uuids", [])),
                sub_board_uuids=list(ddata.get("sub_board_uuids", [])),
            )
            db.restore_state(ddata)
            registry.register(db, ident)
            del pending_dbs[uid]
            progressed = True
        if not progressed:
            raise PersistenceError("Circular distribution board dependency in archive")

    # 6. Reconstruct Rooms
    env_states = loaded.state.get("environmental_states", {}).get("rooms", {})
    for _uid, rdata in sorted(env_states.items()):
        ident = EntityIdentity.from_dict(rdata["identity"])
        room = Room(
            identity=ident,
            name=str(rdata["name"]),
            env_config=RoomEnvironmentConfig.from_dict(rdata["env_config"]),
            circuit_uuids=list(rdata.get("circuit_uuids", [])),
            sensor_uuids=list(rdata.get("sensor_uuids", [])),
        )
        room.restore_state(rdata)
        registry.register(room, ident)

    # 7. Reconstruct Circuits
    for _uid, cdata in sorted(infra_state.get("circuits", {}).items()):
        ident = EntityIdentity.from_dict(cdata["identity"])
        circuit = Circuit(
            identity=ident,
            room_uuid=str(cdata["room_uuid"]),
            distribution_board_uuid=str(cdata["distribution_board_uuid"]),
            mcb_uuid=str(cdata["mcb_uuid"]),
            circuit_node_uuid=str(cdata["circuit_node_uuid"]),
            phase_config=PhaseAssignment(cdata["phase_config"]),
            cable_resistance_ohm=float(cdata.get("cable_resistance_ohm", 0.15)),
            cable_reactance_ohm=float(cdata.get("cable_reactance_ohm", 0.0)),
            appliance_uuids=list(cdata.get("appliance_uuids", [])),
        )
        circuit.restore_state(cdata)
        registry.register(circuit, ident)

    # 8. Reconstruct MCBs
    mcbs_raw = loaded.state.get("protection_states", {}).get("mcbs", {})
    for _uid, mdata in sorted(mcbs_raw.items()):
        ident = EntityIdentity.from_dict(mdata["identity"])
        mcb = MCB(
            identity=ident,
            config=MCBConfig.from_dict(mdata["config"]),
            circuit_uuid=mdata.get("circuit_uuid"),
            edge_uuid=mdata.get("edge_uuid"),
        )
        mcb.restore_state(mdata)
        registry.register(mcb, ident)

    # 9. Reconstruct Appliances
    apps_raw = loaded.state.get("appliance_states", {}).get("appliances", {})
    appliances_by_uuid: dict[str, Any] = {}
    for _uid, adata in sorted(apps_raw.items()):
        ident = EntityIdentity.from_dict(adata["identity"])
        app_type = str(adata["appliance_type"])
        app_stream = rng_manager.get_stream(f"appliance.{ident.human_id}")
        app_obj, _, _ = plugin_registry.create_instance(
            appliance_type=app_type,
            identity=ident,
            room_uuid=str(adata["room_uuid"]),
            circuit_uuid=str(adata["circuit_uuid"]),
            terminal_node_uuid=str(adata["terminal_node_uuid"]),
            phase_config=PhaseAssignment(adata["phase_config"]),
            config=adata.get("operating_params", {}),
            rng_stream=app_stream,
        )
        app_obj.restore_state(adata)
        registry.register(app_obj, ident)
        appliances_by_uuid[ident.uuid] = app_obj

    # 10. Reconstruct Nodes & Connections into ElectricalGraph
    graph = ElectricalGraph()
    for _uid, ndata in sorted(infra_state.get("nodes", {}).items()):
        ident = EntityIdentity.from_dict(ndata["identity"])
        node = ElectricalNode(
            identity=ident,
            node_type=NodeType(ndata["node_type"]),
            owner_uuid=str(ndata["owner_uuid"]),
            phase_config=PhaseAssignment(ndata["phase_config"]),
            nominal_voltage_v=float(ndata.get("nominal_voltage_v", 230.0)),
        )
        node.restore_state(ndata)
        registry.register(node, ident)
        graph.add_node(node)

    for _uid, edata in sorted(infra_state.get("connections", {}).items()):
        ident = EntityIdentity.from_dict(edata["identity"])
        conn = ElectricalConnection(
            identity=ident,
            from_node_uuid=str(edata["from_node_uuid"]),
            to_node_uuid=str(edata["to_node_uuid"]),
            connection_type=ConnectionType(edata["connection_type"]),
            phase_mapping=dict(edata["phase_mapping"]),
            resistance_ohm=float(edata.get("resistance_ohm", 0.05)),
            reactance_ohm=float(edata.get("reactance_ohm", 0.0)),
            length_m=edata.get("length_m"),
            max_current_rating_a=edata.get("max_current_rating_a"),
            mcb_uuid=edata.get("mcb_uuid"),
            is_closed=bool(edata.get("is_closed", True)),
        )
        conn.restore_state(edata)
        registry.register(conn, ident)
        graph.add_connection(conn)

    # 11. Reconstruct Actuators
    actuator_manager = ActuatorManager()
    acts_raw = loaded.state.get("actuator_states", {}).get("actuators", {})
    for _uid, act_data in sorted(acts_raw.items()):
        ident = EntityIdentity.from_dict(act_data["identity"])
        cfg_raw = act_data["config"]
        act_cfg = ActuatorConfig(
            actuator_type=ActuatorType(cfg_raw["actuator_type"]),
            unit=str(cfg_raw.get("unit", "")),
            min_value=cfg_raw.get("min_value"),
            max_value=cfg_raw.get("max_value"),
            allowed_states=(
                tuple(cfg_raw["allowed_states"])
                if cfg_raw.get("allowed_states") is not None
                else None
            ),
            max_ramp_rate_per_sec=cfg_raw.get("max_ramp_rate_per_sec"),
            actuation_delay_ticks=int(cfg_raw.get("actuation_delay_ticks", 0)),
            min_off_time_s=cfg_raw.get("min_off_time_s"),
            update_interval_ticks=int(cfg_raw.get("update_interval_ticks", 1)),
            initial_value=cfg_raw.get("initial_value", 0.0),
        )
        act = BaseActuator(
            identity=ident,
            parent_id=str(act_data["parent_id"]),
            parent_uuid=str(act_data["parent_uuid"]),
            role_name=str(act_data["role_name"]),
            config=act_cfg,
        )
        act.restore_state(act_data)
        registry.register(act, ident)
        actuator_manager._actuators[ident.uuid] = act
        if act.parent_uuid in appliances_by_uuid:
            appliances_by_uuid[act.parent_uuid].actuators[act.role_name] = act

    # 12. Reconstruct Sensors
    sensor_manager = SensorManager()
    sens_raw = loaded.state.get("sensor_states", {}).get("sensors", {})
    for _uid, sdata in sorted(sens_raw.items()):
        ident = EntityIdentity.from_dict(sdata["identity"])
        prof_cfg = SensorProfileConfig.from_dict(sdata.get("profile", {}).get("config", {}))
        prof = SensorProfile(config=prof_cfg)
        stream = rng_manager.get_stream(f"sensor.noise.{ident.human_id}")
        sensor = BaseSensor(
            identity=ident,
            parent_id=str(sdata["parent_id"]),
            parent_uuid=str(sdata["parent_uuid"]),
            measurement_type=str(sdata["measurement_type"]),
            measurement_key=str(sdata["measurement_key"]),
            unit=str(sdata.get("unit", "")),
            sampling_interval_ticks=int(sdata.get("sampling_interval_ticks", 1)),
            profile=prof,
            rng_stream=stream,
            enabled=bool(sdata.get("enabled", True)),
        )
        sensor.restore_state(sdata)
        registry.register(sensor, ident)
        sensor_manager._sensors[ident.uuid] = sensor
        if sensor.parent_uuid in appliances_by_uuid:
            appliances_by_uuid[sensor.parent_uuid].sensors[sensor.measurement_key] = sensor

    # 13. Reconstruct FaultManager & all 4 domains
    fault_manager = FaultManager(registry, rng_manager)
    fault_manager.register_domain(SupplyFaultDomain())
    fault_manager.register_domain(CircuitFaultDomain())
    fault_manager.register_domain(ApplianceFaultDomain())
    fault_manager.register_domain(SensorFaultDomain())
    fault_manager.restore_state(loaded.state.get("fault_states", {}))
    for fault in fault_manager.fault_registry.faults_by_uuid.values():
        f_ident = EntityIdentity(
            human_id=fault.fault_id,
            uuid=fault.uuid,
            entity_type=EntityType.FAULT,
        )
        try:
            registry.register(fault, f_ident)
        except Exception:
            pass

    # 14. Cross-entity integrity & graph validation
    reg_val = registry.validate_integrity()
    if not reg_val.valid:
        raise PersistenceError(
            "Restored registry integrity check failed: " + "; ".join(reg_val.errors),
            component_id="restore",
        )
    mcbs_map = {m.identity.uuid: m for m in registry.get_all_by_type(EntityType.MCB)}
    graph_val = graph.validate_topology(mcb_lookup=mcbs_map)
    if not graph_val.valid:
        raise PersistenceError(
            "Restored graph topology validation failed: " + "; ".join(graph_val.errors),
            component_id="restore",
        )

    return StagedWorld(
        config=runtime_config,
        simulation_id=str(loaded.manifest.get("simulation_id", runtime_config.simulation.simulation_id)),
        run_id=str(loaded.manifest.get("run_id", "RUN-RESTORED")),
        rng_manager=rng_manager,
        registry=registry,
        clock=clock,
        scheduler=scheduler,
        event_bus=event_bus,
        graph=graph,
        supply=supply,
        sensor_manager=sensor_manager,
        actuator_manager=actuator_manager,
        fault_manager=fault_manager,
        warnings=tuple(warnings),
        archive=loaded,
    )
