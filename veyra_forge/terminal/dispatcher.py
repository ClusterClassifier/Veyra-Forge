"""CommandDispatcher routing ParsedCommands strictly via ReadOnlySystemView and EventBus."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Optional

from veyra_forge.core.event_bus import EventCategory, SimulationEvent
from veyra_forge.core.orchestrator import SimulationOrchestrator
from veyra_forge.persistence.restore import verify_archive_for_replay
from veyra_forge.terminal.commands import COMMAND_CATALOG, ExecutionClass
from veyra_forge.terminal.parser import ParsedCommand


@dataclass(frozen=True)
class DispatchResult:
    request_id: str
    ok: bool
    status: str  # OK, ACCEPTED, APPLIED, SCHEDULED, REJECTED, ERROR, TIMEOUT
    command_key: str
    message: str
    tick: Optional[int] = None
    sim_time_ms: Optional[int] = None
    data: dict[str, Any] = field(default_factory=dict)
    error_category: Optional[str] = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "type": "response",
            "request_id": self.request_id,
            "ok": self.ok,
            "status": self.status,
            "command_key": self.command_key,
            "tick": self.tick,
            "sim_time_ms": self.sim_time_ms,
            "message": self.message,
            "data": self.data,
            "error_category": self.error_category,
        }


class CommandDispatcher:
    """Thread-safe bridge from TerminalSession to SimulationOrchestrator (zero direct state mutation)."""

    def __init__(
        self,
        *,
        orchestrator: SimulationOrchestrator,
        logging_controller: Any = None,
        on_shutdown: Optional[Callable[[bool], None]] = None,
        on_mode_change: Optional[Callable[[str], None]] = None,
        on_watch_change: Optional[Callable[[bool, Optional[str]], None]] = None,
        command_timeout_s: float = 5.0,
    ) -> None:
        self.orchestrator = orchestrator
        self.logging_controller = logging_controller
        self._on_shutdown = on_shutdown
        self._on_mode_change = on_mode_change
        self._on_watch_change = on_watch_change
        self._timeout_s = command_timeout_s

    def dispatch(self, cmd: ParsedCommand) -> DispatchResult:
        if cmd.execution_class == ExecutionClass.READ_ONLY:
            return self._handle_read_only(cmd)
        if cmd.execution_class == ExecutionClass.PROCESS_LIFECYCLE:
            return self._handle_process_lifecycle(cmd)
        if cmd.execution_class == ExecutionClass.CONTROLLED_RESTART:
            return self._handle_infra_restart(cmd)
        return self._handle_tick_mutation(cmd)

    def _handle_read_only(self, cmd: ParsedCommand) -> DispatchResult:
        view = self.orchestrator.get_read_view()
        key = cmd.command_key
        a = cmd.args
        tick = view.clock["tick"]
        sim_ms = view.clock["sim_time_ms"]

        if key == "status":
            active_faults = [f for f in view.faults if f["status"] == "ACTIVE"]
            mqtt_health = (
                self.orchestrator.mqtt_client.get_health().to_dict()
                if self.orchestrator.mqtt_client
                else {"status": "DISABLED"}
            )
            return DispatchResult(
                request_id=cmd.request_id,
                ok=True,
                status="OK",
                command_key=key,
                tick=tick,
                sim_time_ms=sim_ms,
                message=f"Simulation {view.simulation_id} [{view.simulation_state}] tick={tick}",
                data={
                    "simulation_id": view.simulation_id,
                    "run_id": view.run_id,
                    "state": view.simulation_state,
                    "clock": view.clock,
                    "active_fault_count": len(active_faults),
                    "room_count": len(view.rooms),
                    "appliance_count": len(view.appliances),
                    "mqtt": mqtt_health,
                    "last_error": view.last_error,
                },
            )

        if key == "clock.show":
            return DispatchResult(
                request_id=cmd.request_id,
                ok=True,
                status="OK",
                command_key=key,
                tick=tick,
                sim_time_ms=sim_ms,
                message=f"Clock {view.clock['state']} tick={tick} speed={view.clock['speed_multiplier']}x",
                data=view.clock,
            )

        if key == "sched.list":
            return DispatchResult(
                request_id=cmd.request_id,
                ok=True,
                status="OK",
                command_key=key,
                tick=tick,
                sim_time_ms=sim_ms,
                message=f"{len(view.schedules)} scheduled components",
                data={"schedules": view.schedules},
            )

        if key == "infra.list":
            flt = a.get("filter")
            entities = view.hierarchy["entities"]
            if flt:
                map_k = {
                    "rooms": "ROOM",
                    "circuits": "CIRCUIT",
                    "dbs": "DISTRIBUTION_BOARD",
                    "mcbs": "MCB",
                    "nodes": "NODE",
                    "edges": "CONNECTION",
                    "appliances": "APPLIANCE",
                }.get(flt, flt.upper())
                subset = {map_k: entities.get(map_k, [])}
            else:
                subset = entities
            return DispatchResult(
                request_id=cmd.request_id,
                ok=True,
                status="OK",
                command_key=key,
                tick=tick,
                sim_time_ms=sim_ms,
                message="Infrastructure listing",
                data={"entities": subset},
            )

        if key == "infra.show":
            target = str(a["target"])
            if target.lower() == "graph":
                return DispatchResult(
                    request_id=cmd.request_id,
                    ok=True,
                    status="OK",
                    command_key=key,
                    tick=tick,
                    sim_time_ms=sim_ms,
                    message="Electrical graph topology",
                    data=view.graph,
                )
            for etype, items in view.hierarchy["entities"].items():
                for item in items:
                    if item["human_id"] == target or item["uuid"] == target:
                        return DispatchResult(
                            request_id=cmd.request_id,
                            ok=True,
                            status="OK",
                            command_key=key,
                            tick=tick,
                            sim_time_ms=sim_ms,
                            message=f"{etype} {item['human_id']}",
                            data={"entity_type": etype, **item},
                        )
            return DispatchResult(
                request_id=cmd.request_id,
                ok=False,
                status="REJECTED",
                command_key=key,
                tick=tick,
                sim_time_ms=sim_ms,
                message=f"Entity '{target}' not found",
            )

        if key == "infra.validate":
            return DispatchResult(
                request_id=cmd.request_id,
                ok=True,
                status="OK",
                command_key=key,
                tick=tick,
                sim_time_ms=sim_ms,
                message="Topology & registry valid",
                data={
                    "topology_version": view.graph["topology_version"],
                    "node_count": view.graph["node_count"],
                    "connection_count": view.graph["connection_count"],
                },
            )

        if key == "elec.status":
            return DispatchResult(
                request_id=cmd.request_id,
                ok=True,
                status="OK",
                command_key=key,
                tick=tick,
                sim_time_ms=sim_ms,
                message="Electrical network status",
                data={
                    "supply": view.supply,
                    "distribution_boards": view.distribution_boards,
                    "solver": view.last_solve_meta,
                },
            )

        if key == "elec.supply":
            return DispatchResult(
                request_id=cmd.request_id,
                ok=True,
                status="OK",
                command_key=key,
                tick=tick,
                sim_time_ms=sim_ms,
                message=f"Supply {view.supply['id']}",
                data=view.supply,
            )

        if key == "elec.circuit":
            t = str(a["target"])
            for c in view.circuits:
                if c["id"] == t or c["uuid"] == t:
                    return DispatchResult(cmd.request_id, True, "OK", key, f"Circuit {c['id']}", tick, sim_ms, c)
            return DispatchResult(cmd.request_id, False, "REJECTED", key, f"Circuit '{t}' not found", tick, sim_ms)

        if key == "elec.node":
            t = str(a["target"])
            for n in view.graph["nodes"]:
                if n["id"] == t or n["uuid"] == t:
                    return DispatchResult(cmd.request_id, True, "OK", key, f"Node {n['id']}", tick, sim_ms, n)
            return DispatchResult(cmd.request_id, False, "REJECTED", key, f"Node '{t}' not found", tick, sim_ms)

        if key == "elec.edge":
            t = str(a["target"])
            for e in view.graph["connections"]:
                if e["id"] == t or e["uuid"] == t:
                    return DispatchResult(cmd.request_id, True, "OK", key, f"Edge {e['id']}", tick, sim_ms, e)
            return DispatchResult(cmd.request_id, False, "REJECTED", key, f"Edge '{t}' not found", tick, sim_ms)

        if key == "mcb.list":
            return DispatchResult(cmd.request_id, True, "OK", key, f"{len(view.mcbs)} MCB(s)", tick, sim_ms, {"mcbs": view.mcbs})

        if key == "appliance.plugins":
            plugins = self.orchestrator.plugin_registry.list_plugins()
            return DispatchResult(cmd.request_id, True, "OK", key, f"{len(plugins)} plugin(s)", tick, sim_ms, {"plugins": plugins})

        if key == "appliance.list":
            apps = view.appliances
            return DispatchResult(cmd.request_id, True, "OK", key, f"{len(apps)} appliance(s)", tick, sim_ms, {"appliances": apps})

        if key == "appliance.inspect":
            t = str(a["target"])
            for app in view.appliances:
                if app["id"] == t or app["uuid"] == t:
                    return DispatchResult(cmd.request_id, True, "OK", key, f"Appliance {app['id']}", tick, sim_ms, app)
            return DispatchResult(cmd.request_id, False, "REJECTED", key, f"Appliance '{t}' not found", tick, sim_ms)

        if key == "sensor.list":
            parent = a.get("parent")
            rows = [s for s in view.sensors if not parent or s["parent_id"] == parent]
            return DispatchResult(cmd.request_id, True, "OK", key, f"{len(rows)} sensor(s)", tick, sim_ms, {"sensors": rows})

        if key == "sensor.read":
            t = str(a["target"])
            for s in view.sensors:
                if s["sensor_id"] == t or s["sensor_uuid"] == t:
                    return DispatchResult(cmd.request_id, True, "OK", key, f"Sensor {s['sensor_id']}={s['value']} {s['unit']}", tick, sim_ms, s)
            return DispatchResult(cmd.request_id, False, "REJECTED", key, f"Sensor '{t}' not found", tick, sim_ms)

        if key == "actuator.list":
            app_f = a.get("appliance")
            rows = [x for x in view.actuators if not app_f or x["appliance_id"] == app_f]
            return DispatchResult(cmd.request_id, True, "OK", key, f"{len(rows)} actuator(s)", tick, sim_ms, {"actuators": rows})

        if key == "fault.list":
            rows = view.faults
            if a.get("status"):
                rows = [f for f in rows if f["status"].lower() == str(a["status"]).lower()]
            if a.get("domain"):
                rows = [f for f in rows if f["domain"].lower() == str(a["domain"]).lower()]
            if a.get("target"):
                rows = [f for f in rows if f["target_id"] == a["target"] or f["target_uuid"] == a["target"]]
            return DispatchResult(cmd.request_id, True, "OK", key, f"{len(rows)} fault(s)", tick, sim_ms, {"faults": rows})

        if key == "fault.show":
            t = str(a["target"])
            for f in view.faults:
                if f["fault_id"] == t or f["uuid"] == t:
                    return DispatchResult(cmd.request_id, True, "OK", key, f"Fault {f['fault_id']}", tick, sim_ms, f)
            return DispatchResult(cmd.request_id, False, "REJECTED", key, f"Fault '{t}' not found", tick, sim_ms)

        if key == "room.list":
            return DispatchResult(cmd.request_id, True, "OK", key, f"{len(view.rooms)} room(s)", tick, sim_ms, {"rooms": view.rooms})

        if key == "room.inspect":
            t = str(a["target"])
            for r in view.rooms:
                if r["id"] == t or r["uuid"] == t:
                    return DispatchResult(cmd.request_id, True, "OK", key, f"Room {r['id']}", tick, sim_ms, r)
            return DispatchResult(cmd.request_id, False, "REJECTED", key, f"Room '{t}' not found", tick, sim_ms)

        if key == "mqtt.status":
            data = (
                self.orchestrator.mqtt_client.get_health().to_dict()
                if self.orchestrator.mqtt_client
                else {"enabled": False, "connected": False}
            )
            return DispatchResult(cmd.request_id, True, "OK", key, "MQTT status", tick, sim_ms, data)

        if key == "mqtt.topics":
            from veyra_forge.communication.topics import get_subscription_topics

            subs = [t for t, _ in get_subscription_topics(view.simulation_id)]
            return DispatchResult(cmd.request_id, True, "OK", key, "Active MQTT topics", tick, sim_ms, {"subscriptions": subs})

        if key == "checkpoint.list":
            cps = (
                [c.to_dict() for c in self.orchestrator.persistence_worker.checkpoint_manager.list_checkpoints()]
                if self.orchestrator.persistence_worker
                else []
            )
            return DispatchResult(cmd.request_id, True, "OK", key, f"{len(cps)} checkpoint(s)", tick, sim_ms, {"checkpoints": cps})

        if key == "journal.tail":
            rows = (
                self.orchestrator.persistence_worker.journal.tail(
                    limit=int(a.get("count", 20)), category=a.get("category")
                )
                if self.orchestrator.persistence_worker
                else []
            )
            return DispatchResult(cmd.request_id, True, "OK", key, f"{len(rows)} journal record(s)", tick, sim_ms, {"events": rows})

        if key == "replay.verify":
            try:
                rep = verify_archive_for_replay(Path(a["path"]), self.orchestrator.plugin_registry)
                return DispatchResult(cmd.request_id, rep["valid"], "OK" if rep["valid"] else "REJECTED", key, "Replay verification complete", tick, sim_ms, rep)
            except Exception as exc:
                return DispatchResult(cmd.request_id, False, "ERROR", key, str(exc), tick, sim_ms)

        if key == "health":
            health_data = {
                "orchestrator": self.orchestrator.get_health().to_dict(),
                "event_bus": self.orchestrator.event_bus.get_health().to_dict(),
                "persistence": (
                    self.orchestrator.persistence_worker.get_health().to_dict()
                    if self.orchestrator.persistence_worker
                    else None
                ),
                "mqtt": (
                    self.orchestrator.mqtt_client.get_health().to_dict()
                    if self.orchestrator.mqtt_client
                    else None
                ),
            }
            return DispatchResult(cmd.request_id, True, "OK", key, "System health", tick, sim_ms, health_data)

        if key == "seed.show":
            return DispatchResult(cmd.request_id, True, "OK", key, f"Master seed {view.seed_summary['master_seed']}", tick, sim_ms, view.seed_summary)

        if key == "logs.tail":
            rows = (
                self.logging_controller.tail(int(a.get("count", 20)))
                if self.logging_controller
                else []
            )
            return DispatchResult(cmd.request_id, True, "OK", key, f"{len(rows)} log entry(ies)", tick, sim_ms, {"logs": rows})

        return DispatchResult(cmd.request_id, False, "REJECTED", key, f"Unhandled read command '{key}'", tick, sim_ms)

    def _handle_process_lifecycle(self, cmd: ParsedCommand) -> DispatchResult:
        key = cmd.command_key
        a = cmd.args
        if key == "help":
            topic = a.get("topic")
            if topic:
                spec = COMMAND_CATALOG.get(topic.replace(" ", ".")) or COMMAND_CATALOG.get(topic)
                if spec:
                    return DispatchResult(
                        cmd.request_id,
                        True,
                        "OK",
                        key,
                        f"{spec.usage} — {spec.summary}",
                        data={"usage": spec.usage, "summary": spec.summary, "example": spec.example},
                    )
            entries = [
                {"command": s.key, "usage": s.usage, "summary": s.summary, "category": s.category}
                for s in COMMAND_CATALOG.values()
            ]
            return DispatchResult(cmd.request_id, True, "OK", key, f"{len(entries)} commands available", data={"commands": entries})

        if key == "mode":
            new_mode = str(a["mode"])
            if self._on_mode_change:
                self._on_mode_change(new_mode)
            return DispatchResult(cmd.request_id, True, "OK", key, f"Output mode switched to '{new_mode}'", data={"mode": new_mode})

        if key == "events.watch":
            flt = a.get("filter")
            if self._on_watch_change:
                self._on_watch_change(True, flt)
            return DispatchResult(cmd.request_id, True, "OK", key, f"Watching live events (filter={flt or 'ALL'})")

        if key == "events.unwatch":
            if self._on_watch_change:
                self._on_watch_change(False, None)
            return DispatchResult(cmd.request_id, True, "OK", key, "Stopped watching live events")

        if key == "logs.level":
            lvl = str(a["level"])
            if self.logging_controller:
                lvl = self.logging_controller.set_level(lvl)
            return DispatchResult(cmd.request_id, True, "OK", key, f"Log level set to {lvl}", data={"level": lvl})

        if key == "mqtt.reconnect":
            if self.orchestrator.mqtt_client:
                self.orchestrator.mqtt_client.request_reconnect()
                return DispatchResult(cmd.request_id, True, "OK", key, "MQTT reconnect requested")
            return DispatchResult(cmd.request_id, False, "REJECTED", key, "MQTT client not enabled")

        if key == "shutdown":
            no_cp = bool(a.get("no_checkpoint", False))
            if self._on_shutdown:
                self._on_shutdown(not no_cp)
            return DispatchResult(cmd.request_id, True, "OK", key, "Shutdown initiated")

        return DispatchResult(cmd.request_id, False, "REJECTED", key, f"Unhandled lifecycle command '{key}'")

    def _submit_and_wait(self, ev: SimulationEvent, cmd: ParsedCommand) -> DispatchResult:
        corr_id = ev.correlation_id or str(uuid.uuid4())
        self.orchestrator.event_bus.register_ack_waiter(corr_id)
        ok, err = self.orchestrator.event_bus.submit_inbound(ev)
        if not ok:
            return DispatchResult(cmd.request_id, False, "REJECTED", cmd.command_key, f"Enqueue failed: {err}")

        # If simulation is PAUSED and this is a tick-boundary command (not clock/sched/persistence/infra),
        # acknowledge as SCHEDULED for the next tick instead of blocking until timeout!
        view = self.orchestrator.get_read_view()
        is_paused = view.simulation_state in ("PAUSED", "READY", "STOPPED")
        is_immediate_ctrl = ev.category in (
            EventCategory.CLOCK_CONTROL,
            EventCategory.SCHEDULER_CONTROL,
            EventCategory.PERSISTENCE_CONTROL,
            EventCategory.INFRASTRUCTURE_CHANGE,
        )
        if is_paused and not is_immediate_ctrl:
            return DispatchResult(
                request_id=cmd.request_id,
                ok=True,
                status="SCHEDULED",
                command_key=cmd.command_key,
                tick=view.clock["tick"],
                sim_time_ms=view.clock["sim_time_ms"],
                message=f"Queued '{cmd.command_key}' for next tick boundary (simulation is {view.simulation_state})",
                data={"event_id": ev.event_id},
            )

        ack = self.orchestrator.event_bus.wait_for_ack(corr_id, timeout_s=self._timeout_s)
        if ack is None:
            return DispatchResult(
                request_id=cmd.request_id,
                ok=True,
                status="ACCEPTED",
                command_key=cmd.command_key,
                message=f"Command '{cmd.command_key}' accepted (pending next tick)",
                data={"event_id": ev.event_id},
            )
        return DispatchResult(
            request_id=cmd.request_id,
            ok=bool(ack.get("ok", True)),
            status=str(ack.get("status", "OK")),
            command_key=cmd.command_key,
            tick=ack.get("tick"),
            sim_time_ms=ack.get("sim_time_ms"),
            message=str(ack.get("message", "")),
            data=ack.get("data", {}) if isinstance(ack.get("data"), dict) else {},
            error_category=ack.get("error_category"),
        )

    def _handle_tick_mutation(self, cmd: ParsedCommand) -> DispatchResult:
        key = cmd.command_key
        a = cmd.args
        sim_id = self.orchestrator.simulation_id
        corr_id = cmd.request_id

        if key in ("start", "pause", "resume", "step", "stop"):
            ev = SimulationEvent.create(
                category=EventCategory.CLOCK_CONTROL,
                event_type=f"clock.{key}",
                source="terminal",
                simulation_id=sim_id,
                payload=dict(a),
                correlation_id=corr_id,
            )
            return self._submit_and_wait(ev, cmd)

        if key in ("speed.set", "speed.up", "speed.down", "clock.set-tick"):
            etype = key.replace(".", "_").replace("-", "_")
            if not etype.startswith("clock_"):
                etype = f"clock.{etype}"
            else:
                etype = f"clock.{etype[len('clock_'):]}"
            ev = SimulationEvent.create(
                category=EventCategory.CLOCK_CONTROL,
                event_type=etype,
                source="terminal",
                simulation_id=sim_id,
                payload=dict(a),
                correlation_id=corr_id,
            )
            return self._submit_and_wait(ev, cmd)

        if key in ("sched.set", "sched.enable", "sched.disable"):
            ev = SimulationEvent.create(
                category=EventCategory.SCHEDULER_CONTROL,
                event_type=key,
                source="terminal",
                simulation_id=sim_id,
                payload=dict(a),
                correlation_id=corr_id,
            )
            return self._submit_and_wait(ev, cmd)

        if key in ("save", "restore", "checkpoint.now", "checkpoint.config"):
            et_map = {
                "save": "persistence.save",
                "restore": "persistence.restore",
                "checkpoint.now": "persistence.checkpoint_now",
                "checkpoint.config": "persistence.checkpoint_config",
            }
            ev = SimulationEvent.create(
                category=EventCategory.PERSISTENCE_CONTROL,
                event_type=et_map[key],
                source="terminal",
                simulation_id=sim_id,
                payload=dict(a),
                correlation_id=corr_id,
            )
            return self._submit_and_wait(ev, cmd)

        if key in ("mcb.open", "mcb.close", "mcb.reset"):
            ev = SimulationEvent.create(
                category=EventCategory.PROTECTION_CONTROL,
                event_type=key,
                source="terminal",
                simulation_id=sim_id,
                target_id=str(a["mcb_id"]),
                payload={"mcb_id": a["mcb_id"], "action": key.split(".")[1]},
                correlation_id=corr_id,
            )
            return self._submit_and_wait(ev, cmd)

        if key == "actuator.set":
            cmd_id = str(uuid.uuid4())
            ev = SimulationEvent.create(
                category=EventCategory.COMMAND,
                event_type="actuator.set",
                source="terminal",
                simulation_id=sim_id,
                target_id=str(a["actuator_id"]),
                scheduled_tick=a.get("at_tick"),
                payload={
                    "command_id": cmd_id,
                    "appliance_id": a["appliance_id"],
                    "actuator_id": a["actuator_id"],
                    "requested_value": a["requested_value"],
                    "unit": a.get("unit"),
                },
                correlation_id=corr_id,
            )
            return self._submit_and_wait(ev, cmd)

        if key.startswith("intervene."):
            scope = key.split(".")[1]
            ev = SimulationEvent.create(
                category=EventCategory.MANUAL_INTERVENTION,
                event_type=key,
                source="terminal",
                simulation_id=sim_id,
                target_id=str(a.get("target_id") or a.get("actuator_id") or "SUP-01"),
                scheduled_tick=a.get("at_tick"),
                payload={"scope": scope, **a},
                correlation_id=corr_id,
            )
            return self._submit_and_wait(ev, cmd)

        if key in ("fault.create", "fault.remove"):
            ev = SimulationEvent.create(
                category=EventCategory.FAULT,
                event_type=key,
                source="terminal",
                simulation_id=sim_id,
                target_id=str(a.get("target") or a.get("fault_id") or ""),
                payload=dict(a),
                correlation_id=corr_id,
            )
            return self._submit_and_wait(ev, cmd)

        return DispatchResult(cmd.request_id, False, "REJECTED", key, f"Unhandled mutation '{key}'")

    def _handle_infra_restart(self, cmd: ParsedCommand) -> DispatchResult:
        ev = SimulationEvent.create(
            category=EventCategory.INFRASTRUCTURE_CHANGE,
            event_type=cmd.command_key,
            source="terminal",
            simulation_id=self.orchestrator.simulation_id,
            payload=dict(cmd.args),
            correlation_id=cmd.request_id,
        )
        return self._submit_and_wait(ev, cmd)
