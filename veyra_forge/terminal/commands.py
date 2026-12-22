"""Authoritative command catalog and grammar definitions for Veyra Forge's live terminal."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


class ExecutionClass(str, Enum):
    READ_ONLY = "READ_ONLY"
    TICK_BOUNDARY_MUTATION = "TICK_BOUNDARY_MUTATION"
    CONTROLLED_RESTART = "CONTROLLED_RESTART"
    PROCESS_LIFECYCLE = "PROCESS_LIFECYCLE"


@dataclass(frozen=True)
class CommandSpec:
    key: str
    usage: str
    summary: str
    execution_class: ExecutionClass
    category: str
    example: str = ""


COMMAND_CATALOG: dict[str, CommandSpec] = {
    # A. Clock & Simulation Lifecycle
    "start": CommandSpec("start", "start", "Start simulation from READY/STOPPED", ExecutionClass.TICK_BOUNDARY_MUTATION, "Clock"),
    "pause": CommandSpec("pause", "pause", "Pause simulation-time progression", ExecutionClass.TICK_BOUNDARY_MUTATION, "Clock"),
    "resume": CommandSpec("resume", "resume", "Resume simulation from PAUSED", ExecutionClass.TICK_BOUNDARY_MUTATION, "Clock"),
    "step": CommandSpec("step", "step [count=1]", "Execute count complete tick transactions while PAUSED", ExecutionClass.TICK_BOUNDARY_MUTATION, "Clock", "step 5"),
    "stop": CommandSpec("stop", "stop", "Stop active simulation run cleanly", ExecutionClass.TICK_BOUNDARY_MUTATION, "Clock"),
    "shutdown": CommandSpec("shutdown", "shutdown [--no-checkpoint]", "Graceful process shutdown", ExecutionClass.PROCESS_LIFECYCLE, "Clock"),
    "speed.set": CommandSpec("speed.set", "speed set <multiplier>", "Set real-time speed multiplier", ExecutionClass.TICK_BOUNDARY_MUTATION, "Clock", "speed set 5.0"),
    "speed.up": CommandSpec("speed.up", "speed up [factor]", "Increase speed multiplier", ExecutionClass.TICK_BOUNDARY_MUTATION, "Clock"),
    "speed.down": CommandSpec("speed.down", "speed down [factor]", "Decrease speed multiplier", ExecutionClass.TICK_BOUNDARY_MUTATION, "Clock"),
    "clock.show": CommandSpec("clock.show", "clock show", "Display clock tick, sim time, duration, speed, state", ExecutionClass.READ_ONLY, "Clock"),
    "clock.set-tick": CommandSpec("clock.set-tick", "clock set-tick <ms>", "Reconfigure base tick duration (requires PAUSED/STOPPED)", ExecutionClass.TICK_BOUNDARY_MUTATION, "Clock", "clock set-tick 200"),
    "status": CommandSpec("status", "status", "High-level simulation status summary", ExecutionClass.READ_ONLY, "Clock"),
    # B. Subsystem Scheduler
    "sched.list": CommandSpec("sched.list", "sched list", "List all scheduled components and intervals", ExecutionClass.READ_ONLY, "Scheduler"),
    "sched.set": CommandSpec("sched.set", "sched set <component_id> <interval_ticks> [--phase <offset>]", "Queue interval change at next tick boundary", ExecutionClass.TICK_BOUNDARY_MUTATION, "Scheduler"),
    "sched.enable": CommandSpec("sched.enable", "sched enable <component_id>", "Enable scheduled component", ExecutionClass.TICK_BOUNDARY_MUTATION, "Scheduler"),
    "sched.disable": CommandSpec("sched.disable", "sched disable <component_id>", "Disable scheduled component", ExecutionClass.TICK_BOUNDARY_MUTATION, "Scheduler"),
    # C. Infrastructure & Controlled Topology Lifecycle
    "infra.list": CommandSpec("infra.list", "infra list [rooms|circuits|dbs|mcbs|nodes|edges|appliances]", "List registered infrastructure objects", ExecutionClass.READ_ONLY, "Infrastructure"),
    "infra.show": CommandSpec("infra.show", "infra show <id_or_uuid|graph>", "Inspect entity or full electrical graph", ExecutionClass.READ_ONLY, "Infrastructure"),
    "infra.validate": CommandSpec("infra.validate", "infra validate", "Run non-mutating topology & registry check", ExecutionClass.READ_ONLY, "Infrastructure"),
    "infra.add_room": CommandSpec("infra.add_room", "infra add room --name <name> [--temp <c>] [--ambient <c>]", "Add room via controlled restart", ExecutionClass.CONTROLLED_RESTART, "Infrastructure"),
    "infra.add_db": CommandSpec("infra.add_db", "infra add db --name <name> --phase <1p|3p> [--parent <db_id>]", "Add distribution board via controlled restart", ExecutionClass.CONTROLLED_RESTART, "Infrastructure"),
    "infra.add_circuit": CommandSpec("infra.add_circuit", "infra add circuit --room <room_id> --db <db_id> --phase <phase> --mcb-rating <amps> [--curve <B|C|D>]", "Add circuit + MCB via controlled restart", ExecutionClass.CONTROLLED_RESTART, "Infrastructure"),
    "infra.add_appliance": CommandSpec("infra.add_appliance", "infra add appliance --type <plugin_type> --circuit <circuit_id> [--params <json>]", "Add appliance via controlled restart", ExecutionClass.CONTROLLED_RESTART, "Infrastructure"),
    "infra.add_sensor": CommandSpec("infra.add_sensor", "infra add sensor --parent <id> --type <sensor_type> --interval <ticks> [--profile <json>]", "Add sensor via controlled restart", ExecutionClass.CONTROLLED_RESTART, "Infrastructure"),
    "infra.add_actuator": CommandSpec("infra.add_actuator", "infra add actuator --parent <appliance_id> --type <actuator_type> [--config <json>]", "Add actuator via controlled restart", ExecutionClass.CONTROLLED_RESTART, "Infrastructure"),
    "infra.remove": CommandSpec("infra.remove", "infra remove <id_or_uuid> [--cascade]", "Remove entity via controlled restart (retires human ID)", ExecutionClass.CONTROLLED_RESTART, "Infrastructure"),
    "infra.move": CommandSpec("infra.move", "infra move <appliance_id> --circuit <new_circuit_id>", "Relocate appliance via controlled restart (preserves UUID)", ExecutionClass.CONTROLLED_RESTART, "Infrastructure"),
    # D. Electrical Network & MCB Protection
    "elec.status": CommandSpec("elec.status", "elec status", "Supply, DB loads, and solver convergence summary", ExecutionClass.READ_ONLY, "Electrical"),
    "elec.supply": CommandSpec("elec.supply", "elec supply", "Inspect effective supply state and active supply faults", ExecutionClass.READ_ONLY, "Electrical"),
    "elec.circuit": CommandSpec("elec.circuit", "elec circuit <circuit_id>", "Detailed circuit RMS currents and power", ExecutionClass.READ_ONLY, "Electrical"),
    "elec.node": CommandSpec("elec.node", "elec node <node_id>", "Detailed node RMS voltages and energization", ExecutionClass.READ_ONLY, "Electrical"),
    "elec.edge": CommandSpec("elec.edge", "elec edge <edge_id>", "Detailed edge RMS currents and drops", ExecutionClass.READ_ONLY, "Electrical"),
    "mcb.list": CommandSpec("mcb.list", "mcb list", "List all MCBs, states, thermal load %, trip counts", ExecutionClass.READ_ONLY, "Protection"),
    "mcb.open": CommandSpec("mcb.open", "mcb open <mcb_id>", "Manually open an MCB at next tick boundary", ExecutionClass.TICK_BOUNDARY_MUTATION, "Protection"),
    "mcb.close": CommandSpec("mcb.close", "mcb close <mcb_id>", "Manually close a MANUALLY_OPEN MCB", ExecutionClass.TICK_BOUNDARY_MUTATION, "Protection"),
    "mcb.reset": CommandSpec("mcb.reset", "mcb reset <mcb_id>", "Reset a TRIPPED MCB after thermal cooldown", ExecutionClass.TICK_BOUNDARY_MUTATION, "Protection"),
    # E. Appliances, Sensors & Actuators
    "appliance.plugins": CommandSpec("appliance.plugins", "appliance plugins", "List registered appliance plugin types and versions", ExecutionClass.READ_ONLY, "Appliances"),
    "appliance.list": CommandSpec("appliance.list", "appliance list [--room <room_id>] [--circuit <circuit_id>]", "List active appliances", ExecutionClass.READ_ONLY, "Appliances"),
    "appliance.inspect": CommandSpec("appliance.inspect", "appliance inspect <appliance_id>", "Inspect appliance state, electricals, sensors, actuators", ExecutionClass.READ_ONLY, "Appliances"),
    "sensor.list": CommandSpec("sensor.list", "sensor list [--parent <id>]", "List registered sensors and latest values", ExecutionClass.READ_ONLY, "Sensors"),
    "sensor.read": CommandSpec("sensor.read", "sensor read <sensor_id>", "Show latest retained measurement and quality", ExecutionClass.READ_ONLY, "Sensors"),
    "actuator.list": CommandSpec("actuator.list", "actuator list [--appliance <appliance_id>]", "List registered actuators and current/target states", ExecutionClass.READ_ONLY, "Actuators"),
    "actuator.set": CommandSpec("actuator.set", "actuator set <appliance_id> <actuator_id> <value> [--unit <u>] [--at-tick <tick>]", "Issue standard ActuatorCommand applied at tick boundary", ExecutionClass.TICK_BOUNDARY_MUTATION, "Actuators", "actuator set R01-C01-A01 heating_element 1.0"),
    # F. Live Manual Interventions
    "intervene.room": CommandSpec("intervene.room", "intervene room <room_id> <param> <value> [--at-tick <tick>]", "Logged manual override of room environment state", ExecutionClass.TICK_BOUNDARY_MUTATION, "Interventions", "intervene room R01 temperature_c 35.0"),
    "intervene.appliance": CommandSpec("intervene.appliance", "intervene appliance <appliance_id> <param> <value> [--at-tick <tick>]", "Logged manual override of appliance internal state", ExecutionClass.TICK_BOUNDARY_MUTATION, "Interventions"),
    "intervene.actuator": CommandSpec("intervene.actuator", "intervene actuator <appliance_id> <actuator_id> <value> [--at-tick <tick>]", "Logged immediate physical actuator override", ExecutionClass.TICK_BOUNDARY_MUTATION, "Interventions"),
    "intervene.supply": CommandSpec("intervene.supply", "intervene supply <param> <value> [--at-tick <tick>]", "Logged supply parameter override", ExecutionClass.TICK_BOUNDARY_MUTATION, "Interventions"),
    # G. Fault Management
    "fault.list": CommandSpec("fault.list", "fault list [--status <s>] [--domain <d>] [--target <id>]", "List faults across all domains", ExecutionClass.READ_ONLY, "Faults"),
    "fault.show": CommandSpec("fault.show", "fault show <fault_id>", "Show full fault metadata and parameters", ExecutionClass.READ_ONLY, "Faults"),
    "fault.create": CommandSpec("fault.create", "fault create <domain> <fault_type> --target <id> [--start-tick <t>] [--duration <n>] [--severity <0..1>] [--params <json>]", "Create and schedule a fault", ExecutionClass.TICK_BOUNDARY_MUTATION, "Faults", "fault create supply voltage_sag --target SUP-01 --duration 50 --params '{\"voltage_multiplier\": 0.8}'"),
    "fault.remove": CommandSpec("fault.remove", "fault remove <fault_id> [--reason <text>]", "Cancel active or scheduled fault", ExecutionClass.TICK_BOUNDARY_MUTATION, "Faults"),
    # H. Room Environmental Inspection
    "room.list": CommandSpec("room.list", "room list", "List rooms and environmental states", ExecutionClass.READ_ONLY, "Rooms"),
    "room.inspect": CommandSpec("room.inspect", "room inspect <room_id>", "Inspect detailed room thermal state", ExecutionClass.READ_ONLY, "Rooms"),
    # I. MQTT Adapter Control & Inspection
    "mqtt.status": CommandSpec("mqtt.status", "mqtt status", "Inspect MQTT broker connection and queue stats", ExecutionClass.READ_ONLY, "MQTT"),
    "mqtt.reconnect": CommandSpec("mqtt.reconnect", "mqtt reconnect", "Trigger controlled broker reconnect", ExecutionClass.PROCESS_LIFECYCLE, "MQTT"),
    "mqtt.topics": CommandSpec("mqtt.topics", "mqtt topics", "List active MQTT topic hierarchy", ExecutionClass.READ_ONLY, "MQTT"),
    # J. Persistence, Checkpoints, Journal & Replay
    "save": CommandSpec("save", "save <path.fhr>", "Save immutable .fhr project archive", ExecutionClass.TICK_BOUNDARY_MUTATION, "Persistence", "save snapshot.fhr"),
    "restore": CommandSpec("restore", "restore <path.fhr>", "Validate and atomically restore a .fhr archive", ExecutionClass.TICK_BOUNDARY_MUTATION, "Persistence"),
    "checkpoint.now": CommandSpec("checkpoint.now", "checkpoint now", "Trigger immediate atomic recovery checkpoint", ExecutionClass.TICK_BOUNDARY_MUTATION, "Persistence"),
    "checkpoint.list": CommandSpec("checkpoint.list", "checkpoint list", "List retained verified checkpoints", ExecutionClass.READ_ONLY, "Persistence"),
    "checkpoint.config": CommandSpec("checkpoint.config", "checkpoint config [--interval-ticks <n>] [--max-retained <n>]", "Update checkpoint interval or retention count", ExecutionClass.TICK_BOUNDARY_MUTATION, "Persistence"),
    "journal.tail": CommandSpec("journal.tail", "journal tail [count=20] [--category <cat>]", "Display recent event journal records", ExecutionClass.READ_ONLY, "Persistence"),
    "replay.verify": CommandSpec("replay.verify", "replay verify <path.fhr> [--until-tick <t>]", "Verify archive integrity and replay compatibility", ExecutionClass.READ_ONLY, "Persistence"),
    # K. Diagnostics, Seeds, Mode & Help
    "health": CommandSpec("health", "health", "Show thread health, tick metrics, and queue depths", ExecutionClass.READ_ONLY, "Diagnostics"),
    "seed.show": CommandSpec("seed.show", "seed show", "Show master seed, RNG algorithm, and active streams", ExecutionClass.READ_ONLY, "Diagnostics"),
    "logs.level": CommandSpec("logs.level", "logs level <DEBUG|INFO|WARNING|ERROR>", "Change runtime logging verbosity", ExecutionClass.PROCESS_LIFECYCLE, "Diagnostics"),
    "logs.tail": CommandSpec("logs.tail", "logs tail [count=20]", "Display recent structured log entries", ExecutionClass.READ_ONLY, "Diagnostics"),
    "events.watch": CommandSpec("events.watch", "events watch [--filter <category>]", "Enable live async event notifications", ExecutionClass.PROCESS_LIFECYCLE, "Diagnostics"),
    "events.unwatch": CommandSpec("events.unwatch", "events unwatch", "Disable live async event notifications", ExecutionClass.PROCESS_LIFECYCLE, "Diagnostics"),
    "mode": CommandSpec("mode", "mode <human|json>", "Switch terminal output between human and JSON-line protocol", ExecutionClass.PROCESS_LIFECYCLE, "Diagnostics"),
    "help": CommandSpec("help", "help [command]", "Display command usage and help", ExecutionClass.PROCESS_LIFECYCLE, "Diagnostics"),
}


def get_command_spec(key: str) -> Optional[CommandSpec]:
    return COMMAND_CATALOG.get(key)
