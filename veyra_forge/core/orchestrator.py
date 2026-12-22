"""Central SimulationOrchestrator implementing the 17-stage atomic tick transaction and controlled restart."""

from __future__ import annotations

import copy
import logging
import threading
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Optional

from veyra_forge.actuators.base import ActuatorConfig, ActuatorType, BaseActuator
from veyra_forge.actuators.commands import ActuatorCommand, CommandStatus
from veyra_forge.actuators.manager import ActuatorManager
from veyra_forge.appliances.registry import AppliancePluginRegistry
from veyra_forge.communication.mqtt_client import MQTTClientAdapter
from veyra_forge.communication.publisher import MQTTPublisher
from veyra_forge.configuration.schemas import RuntimeConfig
from veyra_forge.core.clock import ClockState, MasterClock
from veyra_forge.core.event_bus import EventBus, EventCategory, SimulationEvent
from veyra_forge.core.interfaces import (
    ComponentHealth,
    ElectricalSolverError,
    EntityIdentity,
    EntityType,
    ErrorCategory,
    GraphValidationError,
    HealthStatus,
    SimulationState,
    SubsystemType,
    TickContext,
    VeyraForgeError,
    utc_now_iso,
)
from veyra_forge.core.registry import ObjectRegistry
from veyra_forge.core.rng import RNGManager
from veyra_forge.core.scheduler import ScheduleEntry, TickScheduler
from veyra_forge.electrical.loads import ElectricalLoadDemand
from veyra_forge.electrical.protection import ProtectionEngine
from veyra_forge.electrical.solver import ElectricalSolveResult, ElectricalSolver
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
from veyra_forge.infrastructure.mcb import MCB, MCBConfig, TripCurveType
from veyra_forge.infrastructure.nodes import ElectricalNode, NodeType, PhaseAssignment
from veyra_forge.infrastructure.rooms import Room, RoomEnvironmentConfig, RoomThermalEffect
from veyra_forge.logs.logging_setup import log_event
from veyra_forge.persistence.checkpoint import PersistenceWorker
from veyra_forge.persistence.restore import StagedWorld, stage_restore_from_archive
from veyra_forge.persistence.snapshot import capture_immutable_snapshot
from veyra_forge.sensors.base import BaseSensor
from veyra_forge.sensors.manager import SensorManager
from veyra_forge.sensors.profiles import SensorProfile, SensorProfileConfig

_logger = logging.getLogger("veyra_forge.orchestrator")


def _default_phase_mapping(
    from_phase: PhaseAssignment, to_phase: PhaseAssignment
) -> dict[str, str]:
    to_p = to_phase.active_phases()
    from_p = from_phase.active_phases()
    mapping: dict[str, str] = {}
    for p in to_p:
        if p in from_p:
            mapping[p] = p
        else:
            mapping[from_p[0]] = p
    return mapping


@dataclass(frozen=True)
class ReadOnlySystemView:
    """Atomically swapped immutable inspection snapshot for zero-lock Terminal reads."""

    simulation_id: str
    run_id: str
    simulation_state: str
    clock: dict[str, Any]
    schedules: list[dict[str, Any]]
    hierarchy: dict[str, Any]
    graph: dict[str, Any]
    supply: dict[str, Any]
    rooms: list[dict[str, Any]]
    circuits: list[dict[str, Any]]
    distribution_boards: list[dict[str, Any]]
    mcbs: list[dict[str, Any]]
    appliances: list[dict[str, Any]]
    sensors: list[dict[str, Any]]
    actuators: list[dict[str, Any]]
    faults: list[dict[str, Any]]
    seed_summary: dict[str, Any]
    last_solve_meta: dict[str, Any]
    last_error: Optional[dict[str, Any]] = None


def build_world_from_config(
    config: RuntimeConfig,
    plugin_registry: AppliancePluginRegistry,
) -> StagedWorld:
    """Construct and validate a fresh simulation world from RuntimeConfig."""
    rng_manager = RNGManager(
        master_seed=config.simulation.master_seed,
        algorithm=config.simulation.rng_algorithm,
    )
    registry = ObjectRegistry()
    clock = MasterClock(config.clock)
    scheduler = TickScheduler()
    event_bus = EventBus(max_queue_size=config.mqtt.max_queue_size)
    graph = ElectricalGraph()
    sensor_manager = SensorManager()
    actuator_manager = ActuatorManager()
    fault_manager = FaultManager(registry, rng_manager)
    fault_manager.register_domain(SupplyFaultDomain())
    fault_manager.register_domain(CircuitFaultDomain())
    fault_manager.register_domain(ApplianceFaultDomain())
    fault_manager.register_domain(SensorFaultDomain())

    # Register singleton subsystem schedules
    scheduler.register(
        ScheduleEntry(
            component_id="electrical_solver",
            subsystem_type=SubsystemType.ELECTRICAL_SOLVER,
            interval_ticks=config.scheduler.electrical_solver_interval,
            priority=10,
        )
    )
    scheduler.register(
        ScheduleEntry(
            component_id="mqtt_publisher",
            subsystem_type=SubsystemType.MQTT_PUBLISH,
            interval_ticks=config.scheduler.mqtt_publish_interval,
            priority=90,
        )
    )
    scheduler.register(
        ScheduleEntry(
            component_id="checkpoint_manager",
            subsystem_type=SubsystemType.CHECKPOINT,
            interval_ticks=config.persistence.checkpoint_interval_ticks,
            priority=95,
        )
    )

    # 1. Supply + Supply Source Node
    scfg = config.electrical_network.supply
    sup_ident = registry.allocate_id(
        EntityType.SUPPLY, preferred_human_id=scfg.human_id
    )
    sup_phase_sys = PhaseSystem(scfg.phase_system)
    sup_phase_assign = (
        PhaseAssignment.THREE_PHASE_ABC
        if sup_phase_sys == PhaseSystem.THREE_PHASE
        else PhaseAssignment.SINGLE_PHASE
    )
    sup_node_ident = registry.allocate_id(EntityType.NODE)
    supply_cfg = SupplyConfig(
        identity=sup_ident,
        phase_system=sup_phase_sys,
        nominal_voltage_v=scfg.nominal_voltage_v,
        nominal_frequency_hz=scfg.nominal_frequency_hz,
        phase_sequence=scfg.phase_sequence,
        source_resistance_ohm=scfg.source_resistance_ohm,
        source_reactance_ohm=scfg.source_reactance_ohm,
        min_operating_voltage_v=scfg.min_operating_voltage_v,
        max_operating_voltage_v=scfg.max_operating_voltage_v,
        max_supply_current_a=scfg.max_supply_current_a,
    )
    supply = SupplyModel(supply_cfg, source_node_uuid=sup_node_ident.uuid)
    registry.register(supply, sup_ident)

    sup_node = ElectricalNode(
        identity=sup_node_ident,
        node_type=NodeType.SUPPLY_SOURCE,
        owner_uuid=sup_ident.uuid,
        phase_config=sup_phase_assign,
        nominal_voltage_v=scfg.nominal_voltage_v,
    )
    registry.register(sup_node, sup_node_ident)
    graph.add_node(sup_node)

    # 2. Distribution Boards
    db_by_cfg_id: dict[str, DistributionBoard] = {}
    for db_spec in config.infrastructure.get("distribution_boards", []):
        parent_id = db_spec.get("parent_board_id")
        parent_db = db_by_cfg_id.get(parent_id) if parent_id else None
        db_ident = registry.allocate_id(
            EntityType.DISTRIBUTION_BOARD,
            parent_uuid=parent_db.identity.uuid if parent_db else None,
            preferred_human_id=db_spec.get("id"),
        )
        db_phase = PhaseAssignment(db_spec.get("phase_config", sup_phase_assign.value))
        bus_node_ident = registry.allocate_id(EntityType.NODE)
        db = DistributionBoard(
            identity=db_ident,
            name=str(db_spec.get("name", db_ident.human_id)),
            bus_node_uuid=bus_node_ident.uuid,
            phase_config=db_phase,
            parent_board_uuid=parent_db.identity.uuid if parent_db else None,
        )
        registry.register(db, db_ident)
        if parent_db is not None:
            parent_db.sub_board_uuids.append(db_ident.uuid)

        bus_node = ElectricalNode(
            identity=bus_node_ident,
            node_type=NodeType.DISTRIBUTION_BUS,
            owner_uuid=db_ident.uuid,
            phase_config=db_phase,
            nominal_voltage_v=scfg.nominal_voltage_v,
        )
        registry.register(bus_node, bus_node_ident)
        graph.add_node(bus_node)

        upstream_node = (
            graph.nodes[parent_db.bus_node_uuid] if parent_db is not None else sup_node
        )
        feeder_ident = registry.allocate_id(EntityType.CONNECTION)
        feeder = ElectricalConnection(
            identity=feeder_ident,
            from_node_uuid=upstream_node.identity.uuid,
            to_node_uuid=bus_node_ident.uuid,
            connection_type=ConnectionType.FEEDER_CABLE,
            phase_mapping=_default_phase_mapping(upstream_node.phase_config, db_phase),
            resistance_ohm=float(db_spec.get("feeder_resistance_ohm", 0.05)),
            reactance_ohm=float(db_spec.get("feeder_reactance_ohm", 0.0)),
        )
        registry.register(feeder, feeder_ident)
        graph.add_connection(feeder)
        db_by_cfg_id[db_ident.human_id] = db

    # 3. Rooms
    room_by_cfg_id: dict[str, Room] = {}
    for r_spec in config.infrastructure.get("rooms", []):
        r_ident = registry.allocate_id(
            EntityType.ROOM, preferred_human_id=r_spec.get("id")
        )
        env_raw = config.environmental_models.get(r_ident.human_id, {})
        room = Room(
            identity=r_ident,
            name=str(r_spec.get("name", r_ident.human_id)),
            env_config=RoomEnvironmentConfig.from_dict(env_raw),
        )
        registry.register(room, r_ident)
        scheduler.register(
            ScheduleEntry(
                component_id=r_ident.uuid,
                subsystem_type=SubsystemType.ROOM_ENV,
                interval_ticks=config.scheduler.room_env_interval,
                priority=60,
            )
        )
        room_by_cfg_id[r_ident.human_id] = room

    # 4. Circuits + MCBs + Breaker Links
    circuit_by_cfg_id: dict[str, Circuit] = {}
    for c_spec in config.infrastructure.get("circuits", []):
        room = room_by_cfg_id[c_spec["room_id"]]
        db = db_by_cfg_id[c_spec["distribution_board_id"]]
        c_ident = registry.allocate_id(
            EntityType.CIRCUIT,
            parent_uuid=room.identity.uuid,
            preferred_human_id=c_spec.get("id"),
        )
        c_phase = PhaseAssignment(c_spec.get("phase_config", db.phase_config.value))

        mcb_spec = c_spec.get("mcb", {})
        mcb_ident = registry.allocate_id(
            EntityType.MCB,
            preferred_human_id=mcb_spec.get("id") or f"MCB-{c_ident.human_id}",
        )
        c_node_ident = registry.allocate_id(EntityType.NODE)
        edge_ident = registry.allocate_id(EntityType.CONNECTION)

        circuit = Circuit(
            identity=c_ident,
            room_uuid=room.identity.uuid,
            distribution_board_uuid=db.identity.uuid,
            mcb_uuid=mcb_ident.uuid,
            circuit_node_uuid=c_node_ident.uuid,
            phase_config=c_phase,
            cable_resistance_ohm=float(c_spec.get("cable_resistance_ohm", 0.15)),
            cable_reactance_ohm=float(c_spec.get("cable_reactance_ohm", 0.0)),
        )
        registry.register(circuit, c_ident)
        room.circuit_uuids.append(c_ident.uuid)
        db.circuit_uuids.append(c_ident.uuid)

        mcb_cfg = MCBConfig.from_dict(mcb_spec)
        mcb = MCB(
            identity=mcb_ident,
            config=mcb_cfg,
            circuit_uuid=c_ident.uuid,
            edge_uuid=edge_ident.uuid,
        )
        registry.register(mcb, mcb_ident)

        c_node = ElectricalNode(
            identity=c_node_ident,
            node_type=NodeType.CIRCUIT_BUS,
            owner_uuid=c_ident.uuid,
            phase_config=c_phase,
            nominal_voltage_v=scfg.nominal_voltage_v,
        )
        registry.register(c_node, c_node_ident)
        graph.add_node(c_node)

        db_node = graph.nodes[db.bus_node_uuid]
        breaker_edge = ElectricalConnection(
            identity=edge_ident,
            from_node_uuid=db_node.identity.uuid,
            to_node_uuid=c_node_ident.uuid,
            connection_type=ConnectionType.BREAKER_LINK,
            phase_mapping=_default_phase_mapping(db_node.phase_config, c_phase),
            resistance_ohm=circuit.cable_resistance_ohm,
            reactance_ohm=circuit.cable_reactance_ohm,
            mcb_uuid=mcb_ident.uuid,
        )
        registry.register(breaker_edge, edge_ident)
        graph.add_connection(breaker_edge)
        circuit_by_cfg_id[c_ident.human_id] = circuit

    # 5. Appliances + Actuators + Sensors
    for a_spec in config.appliances:
        circuit = circuit_by_cfg_id[a_spec["circuit_id"]]
        _attach_appliance_to_world(
            registry=registry,
            graph=graph,
            scheduler=scheduler,
            rng_manager=rng_manager,
            plugin_registry=plugin_registry,
            sensor_manager=sensor_manager,
            actuator_manager=actuator_manager,
            circuit=circuit,
            appliance_type=a_spec["type"],
            params=a_spec.get("params", {}),
            phase_config=PhaseAssignment(
                a_spec.get("phase_config", circuit.phase_config.value)
            ),
            preferred_human_id=a_spec.get("id"),
            appliance_interval=config.scheduler.appliances_interval,
            nominal_voltage_v=scfg.nominal_voltage_v,
        )

    # 6. Extra standalone configured sensors (e.g. room or circuit sensors)
    for s_spec in config.sensors:
        parent_rec = registry.get_record(s_spec["parent_id"])
        _attach_sensor_to_entity(
            registry=registry,
            scheduler=scheduler,
            rng_manager=rng_manager,
            sensor_manager=sensor_manager,
            parent_rec=parent_rec,
            measurement_type=s_spec.get("measurement_type", "temperature"),
            measurement_key=s_spec.get("measurement_key", "temperature_c"),
            unit=s_spec.get("unit", "°C"),
            interval_ticks=int(s_spec.get("interval_ticks", 10)),
            profile_cfg=SensorProfileConfig.from_dict(s_spec.get("profile", {})),
        )

    # 7. Validate integrity & graph topology
    reg_res = registry.validate_integrity()
    if not reg_res.valid:
        raise GraphValidationError(
            "Registry integrity validation failed: " + "; ".join(reg_res.errors)
        )
    mcbs_map = {m.identity.uuid: m for m in registry.get_all_by_type(EntityType.MCB)}
    graph_res = graph.validate_topology(mcb_lookup=mcbs_map)
    if not graph_res.valid:
        raise GraphValidationError(
            "Graph topology validation failed: " + "; ".join(graph_res.errors)
        )

    return StagedWorld(
        config=config,
        simulation_id=config.simulation.simulation_id,
        run_id=f"RUN-{uuid.uuid4().hex[:8].upper()}",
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
    )


def _attach_appliance_to_world(
    *,
    registry: ObjectRegistry,
    graph: ElectricalGraph,
    scheduler: TickScheduler,
    rng_manager: RNGManager,
    plugin_registry: AppliancePluginRegistry,
    sensor_manager: SensorManager,
    actuator_manager: ActuatorManager,
    circuit: Circuit,
    appliance_type: str,
    params: dict[str, Any],
    phase_config: PhaseAssignment,
    preferred_human_id: Optional[str] = None,
    appliance_interval: int = 1,
    nominal_voltage_v: float = 230.0,
) -> Any:
    plugin_cls = plugin_registry.get_plugin_class(appliance_type)
    app_ident = registry.allocate_id(
        EntityType.APPLIANCE,
        parent_uuid=circuit.identity.uuid,
        preferred_human_id=preferred_human_id,
        model_version=plugin_cls.MODEL_VERSION,
    )
    term_node_ident = registry.allocate_id(EntityType.NODE)
    app_stream = rng_manager.get_stream(f"appliance.{app_ident.human_id}")

    app_obj, act_specs, sens_specs = plugin_registry.create_instance(
        appliance_type=appliance_type,
        identity=app_ident,
        room_uuid=circuit.room_uuid,
        circuit_uuid=circuit.identity.uuid,
        terminal_node_uuid=term_node_ident.uuid,
        phase_config=phase_config,
        config=params,
        rng_stream=app_stream,
    )
    registry.register(app_obj, app_ident)
    circuit.add_appliance_ref(app_ident.uuid)

    term_node = ElectricalNode(
        identity=term_node_ident,
        node_type=NodeType.APPLIANCE_TERMINAL,
        owner_uuid=app_ident.uuid,
        phase_config=phase_config,
        nominal_voltage_v=nominal_voltage_v,
    )
    registry.register(term_node, term_node_ident)
    graph.add_node(term_node)

    c_node = graph.nodes[circuit.circuit_node_uuid]
    drop_ident = registry.allocate_id(EntityType.CONNECTION)
    drop_conn = ElectricalConnection(
        identity=drop_ident,
        from_node_uuid=c_node.identity.uuid,
        to_node_uuid=term_node_ident.uuid,
        connection_type=ConnectionType.CIRCUIT_CABLE,
        phase_mapping=_default_phase_mapping(c_node.phase_config, phase_config),
        resistance_ohm=0.02,
        reactance_ohm=0.0,
    )
    registry.register(drop_conn, drop_ident)
    graph.add_connection(drop_conn)

    scheduler.register_or_replace(
        ScheduleEntry(
            component_id=app_ident.uuid,
            subsystem_type=SubsystemType.APPLIANCE,
            interval_ticks=appliance_interval,
            priority=50,
        )
    )

    for aspec in act_specs:
        act_ident = registry.allocate_id(
            EntityType.ACTUATOR, parent_uuid=app_ident.uuid
        )
        act = BaseActuator(
            identity=act_ident,
            parent_id=app_ident.human_id,
            parent_uuid=app_ident.uuid,
            role_name=aspec.role_name,
            config=aspec.config,
        )
        registry.register(act, act_ident)
        actuator_manager.register_actuator(act, scheduler)
        app_obj.actuators[aspec.role_name] = act
        # Auto-start newly attached actuators (skip SETPOINT so targets stay sensible)
        if aspec.config.actuator_type.value != "SETPOINT":
            if aspec.config.allowed_states:
                on_val = aspec.config.allowed_states[-1]
            elif aspec.config.max_value is not None:
                on_val = aspec.config.max_value
            else:
                on_val = 1.0
            act.state.current_value = on_val
            act.state.target_value = on_val

    for sspec in sens_specs:
        s_ident = registry.allocate_id(
            EntityType.SENSOR, parent_uuid=app_ident.uuid
        )
        s_stream = rng_manager.get_stream(f"sensor.noise.{s_ident.human_id}")
        sensor = BaseSensor(
            identity=s_ident,
            parent_id=app_ident.human_id,
            parent_uuid=app_ident.uuid,
            measurement_type=sspec.measurement_type,
            measurement_key=sspec.measurement_key,
            unit=sspec.unit,
            sampling_interval_ticks=sspec.sampling_interval_ticks,
            profile=SensorProfile(config=sspec.profile_config),
            rng_stream=s_stream,
        )
        registry.register(sensor, s_ident)
        sensor_manager.register_sensor(sensor, scheduler)
        app_obj.sensors[sspec.role_name] = sensor

    return app_obj


def _attach_sensor_to_entity(
    *,
    registry: ObjectRegistry,
    scheduler: TickScheduler,
    rng_manager: RNGManager,
    sensor_manager: SensorManager,
    parent_rec: Any,
    measurement_type: str,
    measurement_key: str,
    unit: str,
    interval_ticks: int,
    profile_cfg: SensorProfileConfig,
) -> BaseSensor:
    s_ident = registry.allocate_id(
        EntityType.SENSOR, parent_uuid=parent_rec.identity.uuid
    )
    s_stream = rng_manager.get_stream(f"sensor.noise.{s_ident.human_id}")
    sensor = BaseSensor(
        identity=s_ident,
        parent_id=parent_rec.identity.human_id,
        parent_uuid=parent_rec.identity.uuid,
        measurement_type=measurement_type,
        measurement_key=measurement_key,
        unit=unit,
        sampling_interval_ticks=interval_ticks,
        profile=SensorProfile(config=profile_cfg),
        rng_stream=s_stream,
    )
    registry.register(sensor, s_ident)
    sensor_manager.register_sensor(sensor, scheduler)
    if hasattr(parent_rec.obj, "sensor_uuids"):
        parent_rec.obj.sensor_uuids.append(s_ident.uuid)
    return sensor


class SimulationOrchestrator:
    """Owns the Simulation Thread, 17-stage tick transaction, rollback, and controlled restart."""

    def __init__(
        self,
        *,
        world: StagedWorld,
        plugin_registry: AppliancePluginRegistry,
        persistence_worker: Optional[PersistenceWorker] = None,
        mqtt_client: Optional[MQTTClientAdapter] = None,
        stage_trace_hook: Optional[Callable[[int, int], None]] = None,
    ) -> None:
        self.plugin_registry = plugin_registry
        self.persistence_worker = persistence_worker
        self.mqtt_client = mqtt_client
        self._stage_trace_hook = stage_trace_hook

        self._apply_staged_world(world)
        self.solver = ElectricalSolver(self.config.electrical_network.solver)
        self.protection_engine = ProtectionEngine()
        self.mqtt_publisher = MQTTPublisher(self.config.mqtt, self.simulation_id)

        self._sim_state = SimulationState.READY
        self._last_error: Optional[dict[str, Any]] = None
        self._last_solve_meta: dict[str, Any] = {
            "iterations_used": 0,
            "recalculations": 0,
            "converged": True,
        }
        self._stop_requested = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._tick_count_executed = 0
        self._last_heartbeat = utc_now_iso()
        self._read_view: ReadOnlySystemView = self._build_read_view()

    def _apply_staged_world(self, world: StagedWorld) -> None:
        self.config = world.config
        self.simulation_id = world.simulation_id
        self.run_id = world.run_id
        self.rng_manager = world.rng_manager
        self.registry = world.registry
        self.clock = world.clock
        self.scheduler = world.scheduler
        self.event_bus = world.event_bus
        self.graph = world.graph
        self.supply = world.supply
        self.sensor_manager = world.sensor_manager
        self.actuator_manager = world.actuator_manager
        self.fault_manager = world.fault_manager

    @property
    def simulation_state(self) -> SimulationState:
        return self._sim_state

    def get_read_view(self) -> ReadOnlySystemView:
        return self._read_view

    def _trace(self, stage: int, tick: int) -> None:
        if self._stage_trace_hook is not None:
            self._stage_trace_hook(stage, tick)

    def start_thread(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_requested.clear()
        self._thread = threading.Thread(
            target=self.run_loop, name="SimulationThread", daemon=True
        )
        self._thread.start()

    def stop_thread(self, timeout_s: float = 5.0) -> None:
        self._stop_requested.set()
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=timeout_s)

    def run_loop(self) -> None:
        """Main loop executed exclusively on the Simulation Thread."""
        while not self._stop_requested.is_set():
            self._last_heartbeat = utc_now_iso()
            self._process_control_events()
            self._process_infra_events()

            if self._sim_state in (SimulationState.RUNNING, SimulationState.STEPPING):
                wait_s = self.clock.compute_next_tick_wait_seconds()
                if wait_s is None:
                    if self.clock.state == ClockState.PAUSED:
                        self._sim_state = SimulationState.PAUSED
                    elif self.clock.state == ClockState.STOPPED:
                        self._sim_state = SimulationState.STOPPED
                    self._read_view = self._build_read_view()
                    time.sleep(0.01)
                elif wait_s <= 0.0:
                    self.execute_one_tick()
                else:
                    time.sleep(min(0.02, wait_s))
            else:
                time.sleep(0.01)

    def step_sync(self, count: int = 1) -> bool:
        """Synchronous stepping helper for deterministic tests (runs on caller thread when thread not started)."""
        if self._sim_state == SimulationState.ERROR:
            return False
        if self.clock.state not in (ClockState.PAUSED, ClockState.STOPPED):
            self.clock.pause()
        self.clock.request_single_step(count)
        self._sim_state = SimulationState.STEPPING
        ok_all = True
        for _ in range(count):
            self._process_control_events()
            self._process_infra_events()
            if not self.execute_one_tick():
                ok_all = False
                break
        if self._sim_state != SimulationState.ERROR:
            self._sim_state = SimulationState.PAUSED
        self._read_view = self._build_read_view()
        return ok_all

    def _capture_rollback_state(self) -> dict[str, Any]:
        return {
            "rng": self.rng_manager.capture_rollback_checkpoint(),
            "scheduler": self.scheduler.clone_state(),
            "supply": copy.deepcopy(self.supply.serialize_state()),
            "rooms": {
                r.identity.uuid: copy.deepcopy(r.serialize_state())
                for r in self.registry.get_all_by_type(EntityType.ROOM)
            },
            "mcbs": {
                m.identity.uuid: copy.deepcopy(m.serialize_state())
                for m in self.registry.get_all_by_type(EntityType.MCB)
            },
            "appliances": {
                a.identity.uuid: copy.deepcopy(a.serialize_state())
                for a in self.registry.get_all_by_type(EntityType.APPLIANCE)
            },
            "actuators": copy.deepcopy(self.actuator_manager.serialize_all()),
            "sensors": copy.deepcopy(self.sensor_manager.serialize_all()),
            "faults": copy.deepcopy(self.fault_manager.serialize_state()),
        }

    def _restore_rollback_state(self, rb: dict[str, Any]) -> None:
        self.rng_manager.restore_rollback_checkpoint(rb["rng"])
        self.scheduler.restore_state(rb["scheduler"])
        self.supply.restore_state(rb["supply"])
        for r in self.registry.get_all_by_type(EntityType.ROOM):
            if r.identity.uuid in rb["rooms"]:
                r.restore_state(rb["rooms"][r.identity.uuid])
        for m in self.registry.get_all_by_type(EntityType.MCB):
            if m.identity.uuid in rb["mcbs"]:
                m.restore_state(rb["mcbs"][m.identity.uuid])
        for a in self.registry.get_all_by_type(EntityType.APPLIANCE):
            if a.identity.uuid in rb["appliances"]:
                a.restore_state(rb["appliances"][a.identity.uuid])
        self.actuator_manager.restore_all(rb["actuators"])
        self.sensor_manager.restore_all(rb["sensors"])
        self.fault_manager.restore_state(rb["faults"])

    def execute_one_tick(self) -> bool:
        """Execute the deterministic 17-stage atomic tick transaction."""
        start_mono = time.monotonic()
        rollback_state = self._capture_rollback_state()
        staged_mqtt_outbox: list[Any] = []
        staged_journal_events: list[SimulationEvent] = []
        staged_terminal_acks: list[tuple[Optional[str], dict[str, Any]]] = []

        # Stage 1: Begin Tick
        tick_ctx = self.clock.prepare_next_tick(self.simulation_id, self.run_id)
        self._trace(1, tick_ctx.tick)

        try:
            # Stage 2: Collect Queued Inputs & apply pending scheduler updates
            self._trace(2, tick_ctx.tick)
            sched_applied = self.scheduler.apply_pending_updates(tick_ctx.tick)
            for upd in sched_applied:
                staged_journal_events.append(
                    SimulationEvent.create(
                        category=EventCategory.SCHEDULER_CONTROL,
                        event_type="scheduler.updated",
                        source="scheduler",
                        simulation_id=tick_ctx.simulation_id,
                        run_id=tick_ctx.run_id,
                        target_id=upd["component_id"],
                        tick=tick_ctx.tick,
                        sim_time_ms=tick_ctx.sim_time_ms,
                        sequence_number=self.event_bus.next_sequence_number(),
                        payload=upd,
                    )
                )

            due_events, rejected_events = self.event_bus.collect_due_events(
                tick_ctx.tick, self.clock.tick
            )
            for rej_ev, reason in rejected_events:
                rej_record = SimulationEvent.create(
                    category=rej_ev.category,
                    event_type=f"{rej_ev.event_type}.rejected",
                    source=rej_ev.source,
                    simulation_id=tick_ctx.simulation_id,
                    run_id=tick_ctx.run_id,
                    target_id=rej_ev.target_id,
                    tick=tick_ctx.tick,
                    sim_time_ms=tick_ctx.sim_time_ms,
                    sequence_number=self.event_bus.next_sequence_number(),
                    payload={"reason": reason, "original_event_id": rej_ev.event_id},
                )
                staged_journal_events.append(rej_record)
                staged_terminal_acks.append(
                    (
                        rej_ev.correlation_id,
                        {
                            "ok": False,
                            "status": "REJECTED",
                            "message": reason,
                            "tick": tick_ctx.tick,
                            "sim_time_ms": tick_ctx.sim_time_ms,
                        },
                    )
                )

            # Stage 3: Validate & Apply Scheduled Commands / Protection / Interventions / Fault Ops
            self._trace(3, tick_ctx.tick)
            self._apply_tick_events(
                due_events,
                tick_ctx,
                staged_journal_events,
                staged_mqtt_outbox,
                staged_terminal_acks,
            )

            # Stage 4: Fault Scheduling & Lifecycle
            self._trace(4, tick_ctx.tick)
            fault_transitions = self.fault_manager.advance_tick(tick_ctx)
            for fev in fault_transitions:
                staged_journal_events.append(
                    fev.with_sequence(self.event_bus.next_sequence_number())
                )

            # Stage 5: Update Actuators
            self._trace(5, tick_ctx.tick)
            due_actuators = self.scheduler.get_due_components(
                SubsystemType.ACTUATOR, tick_ctx.tick
            )
            act_events = self.actuator_manager.step_due_actuators(
                due_actuators, tick_ctx, self.registry, self.fault_manager
            )
            for aev in act_events:
                staged_journal_events.append(
                    aev.with_sequence(self.event_bus.next_sequence_number())
                )

            # Stage 6: Calculate Appliance Load Demands
            self._trace(6, tick_ctx.tick)
            appliances = self.registry.get_all_by_type(EntityType.APPLIANCE)
            load_demands: list[ElectricalLoadDemand] = []
            for app in appliances:
                app_faults = self.fault_manager.get_target_effects(
                    app.identity.uuid, tick_ctx
                )
                load_demands.append(app.compute_electrical_load(app_faults))

            # Stage 7: Apply Supply & Circuit Faults
            self._trace(7, tick_ctx.tick)
            supply_faults = self.fault_manager.get_domain_effects("supply", tick_ctx)
            circuit_faults = self.fault_manager.get_domain_effects("circuit", tick_ctx)
            effective_supply = self.supply.compute_effective_supply(supply_faults)

            # Index circuit faults by target for topology view
            circuit_faults_by_target: dict[str, list[Any]] = {}
            for cf in circuit_faults:
                circuit_faults_by_target.setdefault(cf.target_uuid, []).append(cf)
                if "edge_uuid" in cf.parameters:
                    circuit_faults_by_target.setdefault(
                        cf.parameters["edge_uuid"], []
                    ).append(cf)

            mcbs = self.registry.get_all_by_type(EntityType.MCB)
            mcb_map = {m.identity.uuid: m for m in mcbs}

            # Stage 8: Solve Electrical Network
            self._trace(8, tick_ctx.tick)
            topo_view = self.graph.build_solver_view(
                mcb_map, circuit_faults_by_target, effective_supply.phase_energized
            )
            solve_result = self.solver.solve(
                topo_view,
                self.supply.config,
                effective_supply,
                load_demands,
                circuit_faults,
                tick=tick_ctx.tick,
            )

            # Stage 10, 11, 12: Evaluate Protection & Recalculation Loop (before final appliance physics or after)
            # We follow the spec: Stage 9 appliance/room -> Stage 10 protection -> Stage 11/12 recalc
            # However, if an MCB trips instantaneously on short-circuit, we recalculate so appliances & sensors see de-energized state cleanly.
            self._trace(9, tick_ctx.tick)
            self._trace(10, tick_ctx.tick)
            recalc_count = 0
            max_recalc = self.config.simulation.max_protection_recalculations
            while True:
                prot_res = self.protection_engine.evaluate_all(
                    mcbs, solve_result.edge_currents, tick_ctx
                )
                for pev in prot_res.events_to_journal:
                    staged_journal_events.append(
                        pev.with_sequence(self.event_bus.next_sequence_number())
                    )
                if not prot_res.network_topology_changed:
                    break

                # Stage 11: Recalculate on protection trip
                self._trace(11, tick_ctx.tick)
                recalc_count += 1
                # Stage 12: Enforce max recalculation guard
                self._trace(12, tick_ctx.tick)
                if recalc_count > max_recalc:
                    raise ElectricalSolverError(
                        f"Exceeded max_protection_recalculations ({max_recalc}) at tick {tick_ctx.tick}",
                        component_id="protection_engine",
                        tick=tick_ctx.tick,
                    )
                topo_view = self.graph.build_solver_view(
                    mcb_map, circuit_faults_by_target, effective_supply.phase_energized
                )
                solve_result = self.solver.solve(
                    topo_view,
                    self.supply.config,
                    effective_supply,
                    load_demands,
                    circuit_faults,
                    tick=tick_ctx.tick,
                )

            if recalc_count == 0:
                self._trace(11, tick_ctx.tick)
                self._trace(12, tick_ctx.tick)

            # Write solved electrical metrics back to nodes, connections, circuits, DBs, supply
            self._commit_electrical_metrics(solve_result)

            # Advance Appliance & Room Physical States (Stage 9 physics using final post-protection electrical state)
            due_appliances = set(
                self.scheduler.get_due_components(SubsystemType.APPLIANCE, tick_ctx.tick)
            )
            room_effects: dict[str, list[RoomThermalEffect]] = {}
            for app in appliances:
                room = self.registry.get_by_uuid(app.room_uuid)
                tcond = solve_result.terminal_conditions_by_appliance.get(app.identity.uuid)
                if tcond is None:
                    continue
                if app.identity.uuid in due_appliances:
                    app_faults = self.fault_manager.get_target_effects(
                        app.identity.uuid, tick_ctx
                    )
                    eff = app.step_physics(
                        tick_ctx.dt_seconds,
                        tcond,
                        room.get_environmental_inputs(),
                        app_faults,
                    )
                    room_effects.setdefault(app.room_uuid, []).append(eff)

            due_rooms = self.scheduler.get_due_components(
                SubsystemType.ROOM_ENV, tick_ctx.tick
            )
            for r_uid in due_rooms:
                room = self.registry.get_by_uuid(r_uid)
                room.step_environment(
                    tick_ctx.dt_seconds, room_effects.get(r_uid, [])
                )

            # Stage 13 & 14: Execute Scheduled Sensors & Apply Sensor Fault Effects
            self._trace(13, tick_ctx.tick)
            self._trace(14, tick_ctx.tick)
            due_sensors = self.scheduler.get_due_components(
                SubsystemType.SENSOR, tick_ctx.tick
            )
            self.sensor_manager.execute_due_sensors(
                due_sensors, tick_ctx, self.registry, self.fault_manager
            )

            # Stage 15: Queue Scheduled Telemetry & Status into staged outbox
            self._trace(15, tick_ctx.tick)
            if self.scheduler.is_due("mqtt_publisher", tick_ctx.tick):
                latest_meas = self.sensor_manager.get_latest_measurements()
                staged_mqtt_outbox.extend(
                    self.mqtt_publisher.prepare_telemetry_batch(latest_meas, tick_ctx)
                )

            # Stage 16: Record Events & State Changes
            self._trace(16, tick_ctx.tick)
            if staged_journal_events:
                staged_mqtt_outbox.extend(
                    self.mqtt_publisher.prepare_event_messages(staged_journal_events)
                )

            # Stage 17: Commit Tick
            self._trace(17, tick_ctx.tick)
            real_elapsed_ms = (time.monotonic() - start_mono) * 1000.0
            self.clock.commit_tick(tick_ctx.tick, real_elapsed_ms)

            # Mark scheduled components executed
            self.scheduler.mark_executed("electrical_solver", tick_ctx.tick)
            for uid in due_actuators:
                self.scheduler.mark_executed(uid, tick_ctx.tick)
            for uid in due_appliances:
                self.scheduler.mark_executed(uid, tick_ctx.tick)
            for uid in due_rooms:
                self.scheduler.mark_executed(uid, tick_ctx.tick)
            for uid in due_sensors:
                self.scheduler.mark_executed(uid, tick_ctx.tick)
            if self.scheduler.is_due("mqtt_publisher", tick_ctx.tick):
                self.scheduler.mark_executed("mqtt_publisher", tick_ctx.tick)

            self._last_solve_meta = {
                "iterations_used": solve_result.iterations_used,
                "recalculations": recalc_count,
                "converged": solve_result.converged,
                "tick_duration_real_ms": round(real_elapsed_ms, 4),
            }
            self._tick_count_executed += 1

            # Publish staged MQTT outbox ONLY after commit
            for msg in staged_mqtt_outbox:
                self.event_bus.publish_mqtt_message(
                    msg, is_telemetry=getattr(msg, "is_telemetry", False)
                )

            # Publish terminal acks and live event notifications
            for corr_id, ack_data in staged_terminal_acks:
                self.event_bus.publish_terminal_ack(corr_id, ack_data)
            for ev in staged_journal_events:
                self.event_bus.publish_terminal_event(ev)

            # Dispatch journal batch to PersistenceWorker
            if staged_journal_events and self.persistence_worker is not None:
                self.event_bus.publish_persistence_job(
                    {"type": "journal_batch", "events": staged_journal_events}
                )

            # Scheduled automatic checkpoint
            if self.scheduler.is_due("checkpoint_manager", tick_ctx.tick):
                self.scheduler.mark_executed("checkpoint_manager", tick_ctx.tick)
                if self.persistence_worker is not None:
                    snap = capture_immutable_snapshot(self)
                    self.event_bus.publish_persistence_job(
                        {"type": "checkpoint", "snapshot": snap, "reason": "scheduled"}
                    )

            if self.clock.state == ClockState.PAUSED:
                self._sim_state = SimulationState.PAUSED
            self._read_view = self._build_read_view()
            return True

        except Exception as exc:
            # Rollback uncommitted state & discard staged outbox
            self.clock.abort_candidate_tick()
            self._restore_rollback_state(rollback_state)
            self._sim_state = SimulationState.ERROR
            err_cat = (
                exc.error_category.value
                if isinstance(exc, VeyraForgeError)
                else ErrorCategory.ELECTRICAL_SOLVER.value
            )
            self._last_error = {
                "error_type": exc.__class__.__name__,
                "error_category": err_cat,
                "message": str(exc),
                "tick": tick_ctx.tick,
                "sim_time_ms": tick_ctx.sim_time_ms,
                "wall_time_iso": utc_now_iso(),
            }
            log_event(
                _logger,
                logging.ERROR,
                f"Tick {tick_ctx.tick} rolled back due to {exc.__class__.__name__}: {exc}",
                component_id="orchestrator",
                tick=tick_ctx.tick,
                sim_time_ms=tick_ctx.sim_time_ms,
                error_category=err_cat,
            )
            err_ev = SimulationEvent.create(
                category=EventCategory.LIFECYCLE,
                event_type="simulation.error",
                source="orchestrator",
                simulation_id=self.simulation_id,
                run_id=self.run_id,
                tick=self.clock.tick,
                sim_time_ms=self.clock.sim_time_ms,
                payload=self._last_error,
            )
            self.event_bus.publish_terminal_event(err_ev)
            for corr_id, _ in staged_terminal_acks:
                self.event_bus.publish_terminal_ack(
                    corr_id,
                    {"ok": False, "status": "ERROR", "message": str(exc)},
                )
            self._read_view = self._build_read_view()
            return False

    def _apply_tick_events(
        self,
        due_events: list[SimulationEvent],
        tick_ctx: TickContext,
        staged_journal: list[SimulationEvent],
        staged_mqtt: list[Any],
        staged_acks: list[tuple[Optional[str], dict[str, Any]]],
    ) -> None:
        # Track last-accepted command per actuator on the same tick for conflict note
        applied_actuator_cmds: dict[str, str] = {}

        for ev in due_events:
            if ev.category == EventCategory.COMMAND and ev.event_type == "actuator.set":
                p = ev.payload
                cmd = ActuatorCommand(
                    command_id=str(p.get("command_id") or ev.event_id),
                    simulation_id=tick_ctx.simulation_id,
                    target_appliance_id=str(p.get("appliance_id", "")),
                    target_actuator_id=str(p.get("actuator_id", "")),
                    requested_value=p.get("requested_value"),
                    issued_by=ev.source,
                    unit=p.get("unit"),
                    apply_at_tick=ev.scheduled_tick,
                )
                ack = self.actuator_manager.apply_command(cmd, tick_ctx)
                superseded_prev = None
                if ack.status == CommandStatus.APPLIED:
                    if ack.target_actuator_id in applied_actuator_cmds:
                        superseded_prev = applied_actuator_cmds[ack.target_actuator_id]
                    applied_actuator_cmds[ack.target_actuator_id] = cmd.command_id

                staged_mqtt.append(self.mqtt_publisher.prepare_ack_message(ack))
                j_payload = ack.to_dict()
                j_payload["requested_value"] = cmd.requested_value
                if superseded_prev:
                    j_payload["superseded_command_id"] = superseded_prev
                staged_journal.append(
                    SimulationEvent.create(
                        category=EventCategory.COMMAND,
                        event_type="actuator.command_applied"
                        if ack.status == CommandStatus.APPLIED
                        else "actuator.command_rejected",
                        source=ev.source,
                        simulation_id=tick_ctx.simulation_id,
                        run_id=tick_ctx.run_id,
                        target_id=ack.target_actuator_id,
                        tick=tick_ctx.tick,
                        sim_time_ms=tick_ctx.sim_time_ms,
                        sequence_number=ev.sequence_number,
                        payload=j_payload,
                    )
                )
                staged_acks.append(
                    (
                        ev.correlation_id,
                        {
                            "ok": ack.status == CommandStatus.APPLIED,
                            "status": ack.status.value,
                            "message": ack.reason or f"Command applied to {ack.target_actuator_id}",
                            "data": ack.to_dict(),
                            "tick": tick_ctx.tick,
                            "sim_time_ms": tick_ctx.sim_time_ms,
                        },
                    )
                )

            elif ev.category == EventCategory.PROTECTION_CONTROL:
                mcb_id = str(ev.payload.get("mcb_id") or ev.target_id or "")
                action = str(ev.payload.get("action") or ev.event_type.split(".")[-1])
                try:
                    mcb = self.registry.get_record(mcb_id).obj
                    res = self.protection_engine.handle_manual_command(
                        mcb, action, tick_ctx, source=ev.source
                    )
                    if res.event is not None:
                        staged_journal.append(
                            res.event.with_sequence(ev.sequence_number)
                        )
                    staged_acks.append(
                        (
                            ev.correlation_id,
                            {
                                "ok": res.ok,
                                "status": "APPLIED" if res.ok else "REJECTED",
                                "message": res.message,
                                "data": {
                                    "mcb_id": res.mcb_id,
                                    "state": mcb.runtime_state.state.value,
                                },
                                "tick": tick_ctx.tick,
                                "sim_time_ms": tick_ctx.sim_time_ms,
                            },
                        )
                    )
                except Exception as exc:
                    staged_acks.append(
                        (
                            ev.correlation_id,
                            {
                                "ok": False,
                                "status": "REJECTED",
                                "message": str(exc),
                                "tick": tick_ctx.tick,
                                "sim_time_ms": tick_ctx.sim_time_ms,
                            },
                        )
                    )

            elif ev.category == EventCategory.FAULT:
                try:
                    if ev.event_type == "fault.create":
                        p = ev.payload
                        fault, fev = self.fault_manager.create_fault(
                            domain=str(p["domain"]),
                            fault_type=str(p["fault_type"]),
                            target_id_or_uuid=str(p["target"]),
                            start_tick=p.get("start_tick"),
                            duration_ticks=p.get("duration"),
                            severity=float(p.get("severity", 1.0)),
                            parameters=p.get("params") or {},
                            source_event_id=ev.event_id,
                            current_tick=tick_ctx.tick,
                            simulation_id=tick_ctx.simulation_id,
                            run_id=tick_ctx.run_id,
                            sim_time_ms=tick_ctx.sim_time_ms,
                        )
                        staged_journal.append(fev.with_sequence(ev.sequence_number))
                        staged_acks.append(
                            (
                                ev.correlation_id,
                                {
                                    "ok": True,
                                    "status": "APPLIED",
                                    "message": f"Created fault {fault.fault_id} ({fault.domain}.{fault.fault_type})",
                                    "data": fault.serialize_state(),
                                    "tick": tick_ctx.tick,
                                    "sim_time_ms": tick_ctx.sim_time_ms,
                                },
                            )
                        )
                    elif ev.event_type == "fault.remove":
                        fid = str(ev.payload.get("fault_id") or ev.target_id or "")
                        reason = str(ev.payload.get("reason", "operator_cancelled"))
                        fault, fev = self.fault_manager.remove_fault(
                            fid,
                            tick_ctx.tick,
                            reason=reason,
                            simulation_id=tick_ctx.simulation_id,
                            run_id=tick_ctx.run_id,
                            sim_time_ms=tick_ctx.sim_time_ms,
                        )
                        staged_journal.append(fev.with_sequence(ev.sequence_number))
                        staged_acks.append(
                            (
                                ev.correlation_id,
                                {
                                    "ok": True,
                                    "status": "APPLIED",
                                    "message": f"Removed fault {fault.fault_id}",
                                    "data": {"fault_id": fault.fault_id, "status": fault.status.value},
                                    "tick": tick_ctx.tick,
                                    "sim_time_ms": tick_ctx.sim_time_ms,
                                },
                            )
                        )
                except Exception as exc:
                    staged_journal.append(
                        SimulationEvent.create(
                            category=EventCategory.FAULT,
                            event_type="fault.rejected",
                            source=ev.source,
                            simulation_id=tick_ctx.simulation_id,
                            run_id=tick_ctx.run_id,
                            tick=tick_ctx.tick,
                            sim_time_ms=tick_ctx.sim_time_ms,
                            sequence_number=ev.sequence_number,
                            payload={"error": str(exc), "request": ev.payload},
                        )
                    )
                    staged_acks.append(
                        (
                            ev.correlation_id,
                            {
                                "ok": False,
                                "status": "REJECTED",
                                "message": str(exc),
                                "error_category": ErrorCategory.FAULT_ENGINE.value,
                                "tick": tick_ctx.tick,
                                "sim_time_ms": tick_ctx.sim_time_ms,
                            },
                        )
                    )

            elif ev.category == EventCategory.MANUAL_INTERVENTION:
                self._apply_manual_intervention(
                    ev, tick_ctx, staged_journal, staged_acks
                )

    def _apply_manual_intervention(
        self,
        ev: SimulationEvent,
        tick_ctx: TickContext,
        staged_journal: list[SimulationEvent],
        staged_acks: list[tuple[Optional[str], dict[str, Any]]],
    ) -> None:
        p = ev.payload
        scope = str(p.get("scope", ""))
        param = str(p.get("param", ""))
        value = p.get("value")
        target_id = str(p.get("target_id") or ev.target_id or "")

        try:
            if scope == "room":
                room = self.registry.get_record(target_id).obj
                room.apply_manual_intervention(param, value)
                t_human = room.identity.human_id
                t_uuid = room.identity.uuid
            elif scope == "appliance":
                app = self.registry.get_record(target_id).obj
                app.apply_manual_intervention(param, value)
                t_human = app.identity.human_id
                t_uuid = app.identity.uuid
            elif scope == "actuator":
                app_id = str(p.get("appliance_id", ""))
                act_id = str(p.get("actuator_id", target_id))
                act = self.actuator_manager.resolve_actuator(app_id, act_id)
                if act is None:
                    raise ValueError(f"Unknown actuator '{act_id}' on '{app_id}'")
                act.force_state_override(value, tick_ctx.tick)
                t_human = act.identity.human_id
                t_uuid = act.identity.uuid
            elif scope == "supply":
                self.supply.apply_manual_intervention(param, value)
                t_human = self.supply.identity.human_id
                t_uuid = self.supply.identity.uuid
            else:
                raise ValueError(f"Unsupported manual intervention scope '{scope}'")

            staged_journal.append(
                SimulationEvent.create(
                    category=EventCategory.MANUAL_INTERVENTION,
                    event_type=f"intervene.{scope}",
                    source=ev.source,
                    simulation_id=tick_ctx.simulation_id,
                    run_id=tick_ctx.run_id,
                    target_id=t_human,
                    target_uuid=t_uuid,
                    tick=tick_ctx.tick,
                    sim_time_ms=tick_ctx.sim_time_ms,
                    sequence_number=ev.sequence_number,
                    payload={"scope": scope, "param": param, "value": value, "bypass_normal_physics": True},
                )
            )
            staged_acks.append(
                (
                    ev.correlation_id,
                    {
                        "ok": True,
                        "status": "APPLIED",
                        "message": f"Manual intervention applied to {t_human}: {param}={value}",
                        "data": {"target": t_human, "param": param, "value": value},
                        "tick": tick_ctx.tick,
                        "sim_time_ms": tick_ctx.sim_time_ms,
                    },
                )
            )
        except Exception as exc:
            staged_acks.append(
                (
                    ev.correlation_id,
                    {
                        "ok": False,
                        "status": "REJECTED",
                        "message": str(exc),
                        "tick": tick_ctx.tick,
                        "sim_time_ms": tick_ctx.sim_time_ms,
                    },
                )
            )

    def _commit_electrical_metrics(self, solve_result: ElectricalSolveResult) -> None:
        for uid, node in self.graph.nodes.items():
            node.last_solved_voltage_v = dict(solve_result.node_voltages.get(uid, {}))
            node.is_energized = bool(solve_result.node_energized.get(uid, False))

        for uid, conn in self.graph.connections.items():
            conn.last_solved_current_a = dict(solve_result.edge_currents.get(uid, {}))
            conn.last_voltage_drop_v = dict(
                solve_result.edge_voltage_drops.get(uid, {})
            )

        self.supply.last_phase_currents_a = dict(solve_result.supply_currents_a)
        self.supply.last_total_power_w = solve_result.supply_power.active_power_w

        for circuit in self.registry.get_all_by_type(EntityType.CIRCUIT):
            c_node = self.graph.nodes.get(circuit.circuit_node_uuid)
            mcb = self.registry.get_by_uuid(circuit.mcb_uuid)
            edge_i = (
                solve_result.edge_currents.get(mcb.edge_uuid, {})
                if mcb.edge_uuid
                else {}
            )
            p_sum = 0.0
            for app_uid in circuit.appliance_uuids:
                tc = solve_result.terminal_conditions_by_appliance.get(app_uid)
                if tc is not None:
                    p_sum += tc.active_power_w
            circuit.update_solved_metrics(
                current_a=edge_i,
                active_power_w=p_sum,
                is_energized=bool(c_node.is_energized) if c_node else False,
            )

        for db in self.registry.get_all_by_type(EntityType.DISTRIBUTION_BOARD):
            phase_i: dict[str, float] = {}
            p_tot = 0.0
            for cid in db.circuit_uuids:
                try:
                    c = self.registry.get_by_uuid(cid)
                    p_tot += c.last_active_power_w
                    for ph, val in c.last_current_a.items():
                        phase_i[ph] = phase_i.get(ph, 0.0) + val
                except Exception:
                    pass
            db.update_solved_metrics(phase_i, p_tot)

    def _process_control_events(self) -> None:
        for ev in self.event_bus.drain_control_queue():
            try:
                res = self._handle_single_control_event(ev)
                self.event_bus.publish_terminal_ack(ev.correlation_id, res)
            except Exception as exc:
                self.event_bus.publish_terminal_ack(
                    ev.correlation_id,
                    {
                        "ok": False,
                        "status": "ERROR",
                        "message": str(exc),
                        "tick": self.clock.tick,
                        "sim_time_ms": self.clock.sim_time_ms,
                    },
                )
        self._read_view = self._build_read_view()

    def _handle_single_control_event(self, ev: SimulationEvent) -> dict[str, Any]:
        et = ev.event_type
        p = ev.payload

        if ev.category == EventCategory.CLOCK_CONTROL:
            if et == "clock.start":
                self.clock.start()
                self._sim_state = SimulationState.RUNNING
                return {"ok": True, "status": "OK", "message": "Simulation started", "tick": self.clock.tick, "sim_time_ms": self.clock.sim_time_ms}
            if et == "clock.pause":
                self.clock.pause()
                self._sim_state = SimulationState.PAUSED
                return {"ok": True, "status": "OK", "message": "Simulation paused", "tick": self.clock.tick, "sim_time_ms": self.clock.sim_time_ms}
            if et == "clock.resume":
                self.clock.resume()
                self._sim_state = SimulationState.RUNNING
                return {"ok": True, "status": "OK", "message": "Simulation resumed", "tick": self.clock.tick, "sim_time_ms": self.clock.sim_time_ms}
            if et == "clock.step":
                count = int(p.get("count", 1))
                self.clock.request_single_step(count)
                self._sim_state = SimulationState.STEPPING
                # Execute synchronously here if called from SimulationThread so terminal gets post-step ack
                ok = True
                for _ in range(count):
                    if not self.execute_one_tick():
                        ok = False
                        break
                if ok and self._sim_state != SimulationState.ERROR:
                    self._sim_state = SimulationState.PAUSED
                return {
                    "ok": ok,
                    "status": "OK" if ok else "ERROR",
                    "message": f"Executed {count} tick(s), now at tick {self.clock.tick}" if ok else "Step failed",
                    "tick": self.clock.tick,
                    "sim_time_ms": self.clock.sim_time_ms,
                }
            if et == "clock.stop":
                self.clock.stop()
                self._sim_state = SimulationState.STOPPED
                return {"ok": True, "status": "OK", "message": "Simulation stopped", "tick": self.clock.tick, "sim_time_ms": self.clock.sim_time_ms}
            if et == "clock.speed_set":
                spd = self.clock.set_speed(float(p["multiplier"]))
                return {"ok": True, "status": "OK", "message": f"Speed set to {spd}x", "data": {"speed_multiplier": spd}, "tick": self.clock.tick, "sim_time_ms": self.clock.sim_time_ms}
            if et == "clock.speed_up":
                spd = self.clock.increase_speed(float(p.get("factor", 2.0)))
                return {"ok": True, "status": "OK", "message": f"Speed increased to {spd}x", "data": {"speed_multiplier": spd}, "tick": self.clock.tick, "sim_time_ms": self.clock.sim_time_ms}
            if et == "clock.speed_down":
                spd = self.clock.decrease_speed(float(p.get("factor", 2.0)))
                return {"ok": True, "status": "OK", "message": f"Speed decreased to {spd}x", "data": {"speed_multiplier": spd}, "tick": self.clock.tick, "sim_time_ms": self.clock.sim_time_ms}
            if et == "clock.set_tick":
                old_ms, new_ms = self.clock.reconfigure_tick_duration(int(p["ms"]))
                self.scheduler.reconfigure_for_new_tick_duration(old_ms, new_ms)
                return {"ok": True, "status": "OK", "message": f"Tick duration reconfigured {old_ms}ms -> {new_ms}ms", "tick": self.clock.tick, "sim_time_ms": self.clock.sim_time_ms}

        if ev.category == EventCategory.SCHEDULER_CONTROL:
            comp_id = str(p["component_id"])
            if et == "sched.set":
                self.scheduler.queue_interval_change(
                    comp_id,
                    interval_ticks=int(p["interval_ticks"]),
                    phase_offset=p.get("phase"),
                )
                return {"ok": True, "status": "SCHEDULED", "message": f"Queued interval update for {comp_id}", "tick": self.clock.tick, "sim_time_ms": self.clock.sim_time_ms}
            if et == "sched.enable":
                self.scheduler.queue_interval_change(comp_id, enabled=True)
                return {"ok": True, "status": "SCHEDULED", "message": f"Queued enable for {comp_id}", "tick": self.clock.tick, "sim_time_ms": self.clock.sim_time_ms}
            if et == "sched.disable":
                self.scheduler.queue_interval_change(comp_id, enabled=False)
                return {"ok": True, "status": "SCHEDULED", "message": f"Queued disable for {comp_id}", "tick": self.clock.tick, "sim_time_ms": self.clock.sim_time_ms}

        if ev.category == EventCategory.PERSISTENCE_CONTROL:
            if et == "persistence.save":
                target = Path(p["path"])
                snap = capture_immutable_snapshot(self)
                res = self._run_sync_persistence_job(
                    {"type": "save_archive", "snapshot": snap, "target_path": str(target)}
                )
                return {
                    "ok": bool(res.get("ok")),
                    "status": "OK" if res.get("ok") else "ERROR",
                    "message": f"Saved archive to {target}" if res.get("ok") else str(res.get("error")),
                    "data": res,
                    "tick": self.clock.tick,
                    "sim_time_ms": self.clock.sim_time_ms,
                }
            if et == "persistence.checkpoint_now":
                snap = capture_immutable_snapshot(self)
                res = self._run_sync_persistence_job(
                    {"type": "checkpoint", "snapshot": snap, "reason": "manual"}
                )
                return {
                    "ok": bool(res.get("ok")),
                    "status": "OK" if res.get("ok") else "ERROR",
                    "message": "Checkpoint created" if res.get("ok") else str(res.get("error")),
                    "data": res,
                    "tick": self.clock.tick,
                    "sim_time_ms": self.clock.sim_time_ms,
                }
            if et == "persistence.checkpoint_config":
                if p.get("interval_ticks") is not None:
                    self.scheduler.queue_interval_change(
                        "checkpoint_manager", interval_ticks=int(p["interval_ticks"])
                    )
                if p.get("max_retained") is not None and self.persistence_worker is not None:
                    self.persistence_worker.checkpoint_manager.update_config(
                        max_retained=int(p["max_retained"])
                    )
                return {"ok": True, "status": "OK", "message": "Checkpoint config updated", "tick": self.clock.tick, "sim_time_ms": self.clock.sim_time_ms}
            if et == "persistence.restore":
                archive_path = Path(p["path"])
                staged = stage_restore_from_archive(archive_path, self.plugin_registry)
                self._apply_staged_world(staged)
                self.solver = ElectricalSolver(self.config.electrical_network.solver)
                self.mqtt_publisher = MQTTPublisher(self.config.mqtt, self.simulation_id)
                self._sim_state = SimulationState.PAUSED
                self._last_error = None
                return {
                    "ok": True,
                    "status": "OK",
                    "message": f"Restored from {archive_path} at tick {self.clock.tick} (PAUSED)",
                    "data": {
                        "tick": self.clock.tick,
                        "run_id": self.run_id,
                        "warnings": list(staged.warnings),
                    },
                    "tick": self.clock.tick,
                    "sim_time_ms": self.clock.sim_time_ms,
                }

        return {"ok": False, "status": "REJECTED", "message": f"Unhandled control event '{et}'"}

    def _run_sync_persistence_job(self, job: dict[str, Any]) -> dict[str, Any]:
        if self.persistence_worker is None:
            from veyra_forge.persistence.snapshot import write_snapshot_to_archive

            if job["type"] == "save_archive":
                p = write_snapshot_to_archive(job["snapshot"], {}, Path(job["target_path"]))
                return {"ok": True, "path": str(p)}
            return {"ok": False, "error": "PersistenceWorker not attached"}

        done = threading.Event()
        result_box: list[Any] = []
        job["done_event"] = done
        job["result_box"] = result_box
        self.event_bus.publish_persistence_job(job)
        done.wait(timeout=10.0)
        return result_box[0] if result_box else {"ok": False, "error": "Persistence timeout"}

    def _process_infra_events(self) -> None:
        for ev in self.event_bus.drain_infra_queue():
            res = self._execute_controlled_restart(ev)
            self.event_bus.publish_terminal_ack(ev.correlation_id, res)
            self._read_view = self._build_read_view()

    def _execute_controlled_restart(self, ev: SimulationEvent) -> dict[str, Any]:
        """Section 18 Controlled Restart: pause -> checkpoint -> stop -> mutate -> rebuild -> validate -> new run_id."""
        was_running = self._sim_state == SimulationState.RUNNING
        if was_running:
            self.clock.pause()

        # Synchronous recovery checkpoint before mutating topology
        recovery_snap = capture_immutable_snapshot(self)
        if self.persistence_worker is not None:
            cp_res = self._run_sync_persistence_job(
                {
                    "type": "checkpoint",
                    "snapshot": recovery_snap,
                    "reason": "pre_infra_restart",
                }
            )
            if not cp_res.get("ok"):
                return {
                    "ok": False,
                    "status": "ERROR",
                    "message": f"Pre-restart checkpoint failed: {cp_res.get('error')}",
                    "tick": self.clock.tick,
                    "sim_time_ms": self.clock.sim_time_ms,
                }

        self._sim_state = SimulationState.RESTARTING
        p = ev.payload
        op = ev.event_type

        try:
            result_data: dict[str, Any] = {}
            if op == "infra.add_room":
                r_ident = self.registry.allocate_id(EntityType.ROOM)
                env_cfg = RoomEnvironmentConfig(
                    initial_temperature_c=float(p.get("temp", 22.0)),
                    ambient_temperature_c=float(p.get("ambient", 20.0)),
                )
                room = Room(
                    identity=r_ident,
                    name=str(p.get("name", r_ident.human_id)),
                    env_config=env_cfg,
                )
                self.registry.register(room, r_ident)
                self.scheduler.register(
                    ScheduleEntry(
                        component_id=r_ident.uuid,
                        subsystem_type=SubsystemType.ROOM_ENV,
                        interval_ticks=self.config.scheduler.room_env_interval,
                        priority=60,
                    )
                )
                result_data = {"human_id": r_ident.human_id, "uuid": r_ident.uuid}

            elif op == "infra.add_db":
                parent_id = p.get("parent")
                parent_db = (
                    self.registry.get_record(parent_id).obj if parent_id else None
                )
                phase_raw = str(p.get("phase", "1p")).lower()
                db_phase = (
                    PhaseAssignment.THREE_PHASE_ABC
                    if phase_raw in ("3p", "three_phase", "three_phase_abc")
                    else PhaseAssignment.SINGLE_PHASE
                )
                db_ident = self.registry.allocate_id(
                    EntityType.DISTRIBUTION_BOARD,
                    parent_uuid=parent_db.identity.uuid if parent_db else None,
                )
                bus_ident = self.registry.allocate_id(EntityType.NODE)
                db = DistributionBoard(
                    identity=db_ident,
                    name=str(p.get("name", db_ident.human_id)),
                    bus_node_uuid=bus_ident.uuid,
                    phase_config=db_phase,
                    parent_board_uuid=parent_db.identity.uuid if parent_db else None,
                )
                self.registry.register(db, db_ident)
                if parent_db:
                    parent_db.sub_board_uuids.append(db_ident.uuid)
                bus_node = ElectricalNode(
                    identity=bus_ident,
                    node_type=NodeType.DISTRIBUTION_BUS,
                    owner_uuid=db_ident.uuid,
                    phase_config=db_phase,
                    nominal_voltage_v=self.supply.config.nominal_voltage_v,
                )
                self.registry.register(bus_node, bus_ident)
                up_node = (
                    self.graph.nodes[parent_db.bus_node_uuid]
                    if parent_db
                    else self.graph.nodes[self.supply.source_node_uuid]
                )
                conn_ident = self.registry.allocate_id(EntityType.CONNECTION)
                conn = ElectricalConnection(
                    identity=conn_ident,
                    from_node_uuid=up_node.identity.uuid,
                    to_node_uuid=bus_ident.uuid,
                    connection_type=ConnectionType.FEEDER_CABLE,
                    phase_mapping=_default_phase_mapping(up_node.phase_config, db_phase),
                    resistance_ohm=0.05,
                )
                self.registry.register(conn, conn_ident)
                result_data = {"human_id": db_ident.human_id, "uuid": db_ident.uuid}

            elif op == "infra.add_circuit":
                room = self.registry.get_record(str(p["room"])).obj
                db = self.registry.get_record(str(p["db"])).obj
                phase_str = str(p.get("phase", db.phase_config.value))
                c_phase = PhaseAssignment(phase_str)
                c_ident = self.registry.allocate_id(
                    EntityType.CIRCUIT, parent_uuid=room.identity.uuid
                )
                mcb_ident = self.registry.allocate_id(
                    EntityType.MCB, preferred_human_id=f"MCB-{c_ident.human_id}"
                )
                c_node_ident = self.registry.allocate_id(EntityType.NODE)
                edge_ident = self.registry.allocate_id(EntityType.CONNECTION)

                circuit = Circuit(
                    identity=c_ident,
                    room_uuid=room.identity.uuid,
                    distribution_board_uuid=db.identity.uuid,
                    mcb_uuid=mcb_ident.uuid,
                    circuit_node_uuid=c_node_ident.uuid,
                    phase_config=c_phase,
                )
                self.registry.register(circuit, c_ident)
                room.circuit_uuids.append(c_ident.uuid)
                db.circuit_uuids.append(c_ident.uuid)

                curve_str = str(p.get("curve", "B")).upper()
                if not curve_str.startswith("TYPE_"):
                    curve_str = f"TYPE_{curve_str}"
                mcb_cfg = MCBConfig.from_dict(
                    {
                        "rated_current_a": float(p.get("mcb_rating", 16.0)),
                        "poles": 3 if c_phase == PhaseAssignment.THREE_PHASE_ABC else 1,
                        "curve_type": curve_str,
                    }
                )
                mcb = MCB(
                    identity=mcb_ident,
                    config=mcb_cfg,
                    circuit_uuid=c_ident.uuid,
                    edge_uuid=edge_ident.uuid,
                )
                self.registry.register(mcb, mcb_ident)

                c_node = ElectricalNode(
                    identity=c_node_ident,
                    node_type=NodeType.CIRCUIT_BUS,
                    owner_uuid=c_ident.uuid,
                    phase_config=c_phase,
                    nominal_voltage_v=self.supply.config.nominal_voltage_v,
                )
                self.registry.register(c_node, c_node_ident)
                db_node = self.graph.nodes[db.bus_node_uuid]
                edge = ElectricalConnection(
                    identity=edge_ident,
                    from_node_uuid=db_node.identity.uuid,
                    to_node_uuid=c_node_ident.uuid,
                    connection_type=ConnectionType.BREAKER_LINK,
                    phase_mapping=_default_phase_mapping(db_node.phase_config, c_phase),
                    resistance_ohm=circuit.cable_resistance_ohm,
                    mcb_uuid=mcb_ident.uuid,
                )
                self.registry.register(edge, edge_ident)
                result_data = {
                    "human_id": c_ident.human_id,
                    "uuid": c_ident.uuid,
                    "mcb_id": mcb_ident.human_id,
                }

            elif op == "infra.add_appliance":
                circuit = self.registry.get_record(str(p["circuit"])).obj
                app_obj = _attach_appliance_to_world(
                    registry=self.registry,
                    graph=self.graph,
                    scheduler=self.scheduler,
                    rng_manager=self.rng_manager,
                    plugin_registry=self.plugin_registry,
                    sensor_manager=self.sensor_manager,
                    actuator_manager=self.actuator_manager,
                    circuit=circuit,
                    appliance_type=str(p["type"]),
                    params=p.get("params") or {},
                    phase_config=circuit.phase_config,
                    appliance_interval=self.config.scheduler.appliances_interval,
                    nominal_voltage_v=self.supply.config.nominal_voltage_v,
                )
                result_data = {
                    "human_id": app_obj.identity.human_id,
                    "uuid": app_obj.identity.uuid,
                    "type": app_obj.PLUGIN_TYPE,
                }

            elif op == "infra.add_sensor":
                parent_rec = self.registry.get_record(str(p["parent"]))
                sensor = _attach_sensor_to_entity(
                    registry=self.registry,
                    scheduler=self.scheduler,
                    rng_manager=self.rng_manager,
                    sensor_manager=self.sensor_manager,
                    parent_rec=parent_rec,
                    measurement_type=str(p.get("type", "temperature")),
                    measurement_key=str(p.get("key") or p.get("type", "temperature_c")),
                    unit=str(p.get("unit", "")),
                    interval_ticks=int(p.get("interval", 10)),
                    profile_cfg=SensorProfileConfig.from_dict(p.get("profile") or {}),
                )
                result_data = {
                    "human_id": sensor.identity.human_id,
                    "uuid": sensor.identity.uuid,
                }

            elif op == "infra.add_actuator":
                parent_rec = self.registry.get_record(str(p["parent"]))
                act_ident = self.registry.allocate_id(
                    EntityType.ACTUATOR, parent_uuid=parent_rec.identity.uuid
                )
                cfg_dict = p.get("config") or {}
                act_cfg = ActuatorConfig(
                    actuator_type=ActuatorType(str(p.get("type", "CONTINUOUS_LEVEL")).upper()),
                    unit=str(cfg_dict.get("unit", "")),
                    min_value=cfg_dict.get("min_value", 0.0),
                    max_value=cfg_dict.get("max_value", 1.0),
                )
                act = BaseActuator(
                    identity=act_ident,
                    parent_id=parent_rec.identity.human_id,
                    parent_uuid=parent_rec.identity.uuid,
                    role_name=str(cfg_dict.get("role_name", act_ident.human_id)),
                    config=act_cfg,
                )
                self.registry.register(act, act_ident)
                self.actuator_manager.register_actuator(act, self.scheduler)
                if hasattr(parent_rec.obj, "actuators"):
                    parent_rec.obj.actuators[act.role_name] = act
                result_data = {
                    "human_id": act_ident.human_id,
                    "uuid": act_ident.uuid,
                }

            elif op == "infra.remove":
                target_rec = self.registry.get_record(str(p["target"]))
                cascade = bool(p.get("cascade", False))
                target_obj = target_rec.obj
                removed = self.registry.remove(
                    target_rec.identity.uuid, cascade=cascade, tick=self.clock.tick
                )
                for uid in removed:
                    self.scheduler.unregister(uid)
                    self.sensor_manager.unregister_sensor(uid, self.scheduler)
                    self.actuator_manager.unregister_actuator(uid, self.scheduler)
                # Clean up terminal node / circuit refs for removed appliance
                if target_rec.identity.entity_type == EntityType.APPLIANCE:
                    try:
                        c = self.registry.get_by_uuid(target_obj.circuit_uuid)
                        c.remove_appliance_ref(target_rec.identity.uuid)
                    except Exception:
                        pass
                    # Remove terminal node & drop cable
                    for conn in list(self.graph.connections.values()):
                        if conn.to_node_uuid == target_obj.terminal_node_uuid:
                            try:
                                self.registry.remove(
                                    conn.identity.uuid, cascade=True, tick=self.clock.tick
                                )
                            except Exception:
                                pass
                    try:
                        self.registry.remove(
                            target_obj.terminal_node_uuid,
                            cascade=True,
                            tick=self.clock.tick,
                        )
                    except Exception:
                        pass
                result_data = {"removed_uuids": removed}

            elif op == "infra.move":
                app_rec = self.registry.get_record(str(p["appliance_id"]))
                new_circuit = self.registry.get_record(str(p["circuit"])).obj
                old_circuit = self.registry.get_by_uuid(app_rec.obj.circuit_uuid)
                old_circuit.remove_appliance_ref(app_rec.identity.uuid)
                new_circuit.add_appliance_ref(app_rec.identity.uuid)

                # Rewire drop cable from old circuit node to new circuit node
                for conn in list(self.graph.connections.values()):
                    if conn.to_node_uuid == app_rec.obj.terminal_node_uuid:
                        conn.from_node_uuid = new_circuit.circuit_node_uuid
                        conn.phase_mapping = _default_phase_mapping(
                            self.graph.nodes[new_circuit.circuit_node_uuid].phase_config,
                            app_rec.obj.phase_config,
                        )

                reloc = self.registry.relocate_appliance(
                    app_rec.identity.uuid,
                    new_circuit.identity.uuid,
                    app_rec.obj.terminal_node_uuid,
                    tick=self.clock.tick,
                )
                result_data = {
                    "appliance_uuid": reloc.appliance_uuid,
                    "old_human_id": reloc.old_human_id,
                    "new_human_id": reloc.new_human_id,
                    "child_renames": {
                        k: {"old": v[0], "new": v[1]}
                        for k, v in reloc.child_renames.items()
                    },
                }
            else:
                raise ValueError(f"Unsupported infrastructure operation '{op}'")

            # Rebuild and validate graph + registry
            self.graph.rebuild_from_registry(self.registry)
            reg_val = self.registry.validate_integrity()
            if not reg_val.valid:
                raise GraphValidationError("; ".join(reg_val.errors))

            # Allocate new run_id while preserving simulation_id
            old_run_id = self.run_id
            self.run_id = f"RUN-{uuid.uuid4().hex[:8].upper()}"
            result_data["old_run_id"] = old_run_id
            result_data["new_run_id"] = self.run_id

            infra_ev = SimulationEvent.create(
                category=EventCategory.INFRASTRUCTURE_CHANGE,
                event_type=op,
                source=ev.source,
                simulation_id=self.simulation_id,
                run_id=self.run_id,
                tick=self.clock.tick,
                sim_time_ms=self.clock.sim_time_ms,
                sequence_number=self.event_bus.next_sequence_number(),
                payload=result_data,
            )
            if self.persistence_worker is not None:
                self.event_bus.publish_persistence_job(
                    {"type": "journal_batch", "events": [infra_ev]}
                )
            self.event_bus.publish_terminal_event(infra_ev)

            if was_running:
                self.clock.resume()
                self._sim_state = SimulationState.RUNNING
            else:
                self._sim_state = SimulationState.PAUSED

            return {
                "ok": True,
                "status": "APPLIED",
                "message": f"Controlled restart complete for {op} (new run_id={self.run_id})",
                "data": result_data,
                "tick": self.clock.tick,
                "sim_time_ms": self.clock.sim_time_ms,
            }

        except Exception as exc:
            self._sim_state = SimulationState.PAUSED
            log_event(
                _logger,
                logging.ERROR,
                f"Controlled restart failed for {op}: {exc}",
                component_id="orchestrator",
                tick=self.clock.tick,
                error_category=ErrorCategory.GRAPH_VALIDATION.value,
            )
            return {
                "ok": False,
                "status": "ERROR",
                "message": f"Infrastructure change aborted: {exc}",
                "error_category": ErrorCategory.GRAPH_VALIDATION.value,
                "tick": self.clock.tick,
                "sim_time_ms": self.clock.sim_time_ms,
            }

    def get_health(self) -> ComponentHealth:
        status = (
            HealthStatus.FAILED
            if self._sim_state == SimulationState.ERROR
            else HealthStatus.HEALTHY
        )
        return ComponentHealth(
            component_name="orchestrator",
            status=status,
            last_heartbeat_wall_time=self._last_heartbeat,
            queue_depth=0,
            error_count=1 if self._last_error else 0,
            details={
                "simulation_state": self._sim_state.value,
                "ticks_executed": self._tick_count_executed,
                "last_solve": dict(self._last_solve_meta),
            },
        )

    def _build_read_view(self) -> ReadOnlySystemView:
        rooms_view = [
            {
                "id": r.identity.human_id,
                "uuid": r.identity.uuid,
                "name": r.name,
                "temperature_c": round(r.env_state.temperature_c, 3),
                "humidity_pct": (
                    round(r.env_state.humidity_pct, 2)
                    if r.env_state.humidity_pct is not None
                    else None
                ),
                "ambient_temperature_c": r.env_state.ambient_temperature_c,
                "door_open": r.env_state.door_open,
                "net_thermal_power_w": round(r.env_state.last_net_thermal_power_w, 2),
                "circuit_count": len(r.circuit_uuids),
            }
            for r in self.registry.get_all_by_type(EntityType.ROOM)
        ]

        circuits_view = [
            {
                "id": c.identity.human_id,
                "uuid": c.identity.uuid,
                "phase": c.phase_config.value,
                "energized": c.is_energized,
                "currents_a": {k: round(v, 3) for k, v in c.last_current_a.items()},
                "active_power_w": round(c.last_active_power_w, 2),
                "appliance_count": len(c.appliance_uuids),
            }
            for c in self.registry.get_all_by_type(EntityType.CIRCUIT)
        ]

        dbs_view = [
            {
                "id": db.identity.human_id,
                "uuid": db.identity.uuid,
                "name": db.name,
                "phase": db.phase_config.value,
                "phase_currents_a": {
                    k: round(v, 3) for k, v in db.last_phase_currents_a.items()
                },
                "total_power_w": round(db.last_total_power_w, 2),
                "circuit_count": len(db.circuit_uuids),
            }
            for db in self.registry.get_all_by_type(EntityType.DISTRIBUTION_BOARD)
        ]

        mcbs_view = [
            {
                "id": m.identity.human_id,
                "uuid": m.identity.uuid,
                "rated_current_a": m.config.rated_current_a,
                "curve": m.config.curve_type.value,
                "state": m.runtime_state.state.value,
                "thermal_load_pct": round(m.runtime_state.thermal_load_fraction * 100.0, 2),
                "trip_count": m.runtime_state.trip_count,
                "last_trip_reason": m.runtime_state.last_trip_reason,
                "can_reset": m.can_reset(),
            }
            for m in self.registry.get_all_by_type(EntityType.MCB)
        ]

        appliances_view = []
        for a in self.registry.get_all_by_type(EntityType.APPLIANCE):
            appliances_view.append(
                {
                    "id": a.identity.human_id,
                    "uuid": a.identity.uuid,
                    "type": a.PLUGIN_TYPE,
                    "model_version": a.MODEL_VERSION,
                    "phase": a.phase_config.value,
                    "room_uuid": a.room_uuid,
                    "circuit_uuid": a.circuit_uuid,
                    "internal_state": copy.deepcopy(a.internal_state),
                    "electrical": (
                        a.last_electrical_condition.to_dict()
                        if a.last_electrical_condition
                        else None
                    ),
                    "actuators": {
                        role: {
                            "id": act.identity.human_id,
                            "current": act.state.current_value,
                            "target": act.state.target_value,
                        }
                        for role, act in a.actuators.items()
                    },
                    "sensors": {
                        role: s.identity.human_id for role, s in a.sensors.items()
                    },
                }
            )

        return ReadOnlySystemView(
            simulation_id=self.simulation_id,
            run_id=self.run_id,
            simulation_state=self._sim_state.value,
            clock=self.clock.get_snapshot().to_dict(),
            schedules=self.scheduler.list_schedules(),
            hierarchy=self.registry.get_hierarchy_snapshot(),
            graph=self.graph.export_summary(),
            supply={
                "id": self.supply.identity.human_id,
                "uuid": self.supply.identity.uuid,
                "phase_system": self.supply.config.phase_system.value,
                "nominal_voltage_v": self.supply.config.nominal_voltage_v,
                "effective": self.supply.last_effective_state.to_dict(),
                "phase_currents_a": {
                    k: round(v, 3) for k, v in self.supply.last_phase_currents_a.items()
                },
                "total_power_w": round(self.supply.last_total_power_w, 2),
            },
            rooms=rooms_view,
            circuits=circuits_view,
            distribution_boards=dbs_view,
            mcbs=mcbs_view,
            appliances=appliances_view,
            sensors=self.sensor_manager.list_sensors(),
            actuators=self.actuator_manager.list_actuators(),
            faults=self.fault_manager.fault_registry.list_faults(),
            seed_summary=self.rng_manager.get_summary(),
            last_solve_meta=dict(self._last_solve_meta),
            last_error=copy.deepcopy(self._last_error),
        )
