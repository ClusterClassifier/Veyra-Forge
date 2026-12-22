"""ActuatorManager coordinating command validation, tick-boundary target updates, and stepping."""

from __future__ import annotations

from typing import Any, Optional

from veyra_forge.actuators.base import BaseActuator
from veyra_forge.actuators.commands import (
    ActuatorCommand,
    CommandAcknowledgement,
    CommandStatus,
    validate_command,
)
from veyra_forge.core.event_bus import EventCategory, SimulationEvent
from veyra_forge.core.interfaces import SCHEMA_VERSION, SubsystemType, TickContext
from veyra_forge.core.scheduler import ScheduleEntry, TickScheduler


class ActuatorManager:
    """Manages all registered BaseActuator instances on the Simulation Thread."""

    def __init__(self) -> None:
        self._actuators: dict[str, BaseActuator] = {}

    def register_actuator(
        self, actuator: BaseActuator, scheduler: TickScheduler
    ) -> None:
        uid = actuator.identity.uuid
        self._actuators[uid] = actuator
        scheduler.register_or_replace(
            ScheduleEntry(
                component_id=uid,
                subsystem_type=SubsystemType.ACTUATOR,
                interval_ticks=actuator.config.update_interval_ticks,
                phase_offset_ticks=0,
                priority=40,
                enabled=True,
            )
        )

    def unregister_actuator(
        self, actuator_uuid: str, scheduler: TickScheduler
    ) -> None:
        self._actuators.pop(actuator_uuid, None)
        scheduler.unregister(actuator_uuid)

    def get_actuator(self, actuator_uuid: str) -> Optional[BaseActuator]:
        return self._actuators.get(actuator_uuid)

    def resolve_actuator(
        self, appliance_id_or_uuid: str, actuator_id_or_role: str
    ) -> Optional[BaseActuator]:
        # Direct UUID match
        if actuator_id_or_role in self._actuators:
            return self._actuators[actuator_id_or_role]
        # Match by human_id or role_name on matching parent
        for act in self._actuators.values():
            if act.identity.human_id == actuator_id_or_role:
                return act
            if (
                act.parent_id == appliance_id_or_uuid
                or act.parent_uuid == appliance_id_or_uuid
            ) and act.role_name == actuator_id_or_role:
                return act
        return None

    def apply_command(
        self, cmd: ActuatorCommand, tick_ctx: TickContext
    ) -> CommandAcknowledgement:
        act = self.resolve_actuator(cmd.target_appliance_id, cmd.target_actuator_id)
        val = validate_command(cmd, act, tick_ctx.simulation_id, tick_ctx.tick)
        if not val.valid or act is None:
            return CommandAcknowledgement(
                command_id=cmd.command_id,
                status=CommandStatus.REJECTED,
                target_actuator_id=cmd.target_actuator_id,
                reason="; ".join(val.errors),
                applied_tick=tick_ctx.tick,
                sim_time_ms=tick_ctx.sim_time_ms,
            )

        act.set_target(cmd.requested_value, cmd.command_id, tick_ctx.tick)
        return CommandAcknowledgement(
            command_id=cmd.command_id,
            status=CommandStatus.APPLIED,
            target_actuator_id=act.identity.human_id,
            reason=None,
            applied_tick=tick_ctx.tick,
            sim_time_ms=tick_ctx.sim_time_ms,
        )

    def step_due_actuators(
        self,
        due_actuator_uuids: list[str],
        tick_ctx: TickContext,
        registry: Any,
        fault_manager: Any,
    ) -> list[SimulationEvent]:
        events: list[SimulationEvent] = []
        for a_uid in due_actuator_uuids:
            act = self._actuators.get(a_uid)
            if act is None:
                continue
            active_faults = fault_manager.get_target_effects(act.parent_uuid, tick_ctx)
            changed = act.step(tick_ctx.dt_seconds, tick_ctx.tick, active_faults)
            if changed and act.config.allowed_states is not None:
                events.append(
                    SimulationEvent.create(
                        category=EventCategory.COMMAND,
                        event_type="actuator.state_changed",
                        source="actuator_manager",
                        simulation_id=tick_ctx.simulation_id,
                        run_id=tick_ctx.run_id,
                        target_id=act.identity.human_id,
                        target_uuid=act.identity.uuid,
                        tick=tick_ctx.tick,
                        sim_time_ms=tick_ctx.sim_time_ms,
                        payload={
                            "role_name": act.role_name,
                            "current_value": act.state.current_value,
                            "target_value": act.state.target_value,
                        },
                    )
                )
        return events

    def list_actuators(
        self, appliance_filter: Optional[str] = None
    ) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        for act in sorted(self._actuators.values(), key=lambda a: a.identity.human_id):
            if (
                appliance_filter
                and act.parent_id != appliance_filter
                and act.parent_uuid != appliance_filter
            ):
                continue
            rows.append(
                {
                    "actuator_id": act.identity.human_id,
                    "actuator_uuid": act.identity.uuid,
                    "appliance_id": act.parent_id,
                    "role_name": act.role_name,
                    "type": act.config.actuator_type.value,
                    "unit": act.config.unit,
                    "current_value": act.state.current_value,
                    "target_value": act.state.target_value,
                    "is_stuck": act.state.is_stuck,
                    "last_updated_tick": act.state.last_updated_tick,
                }
            )
        return rows

    def serialize_all(self) -> dict[str, Any]:
        return {
            "schema_version": SCHEMA_VERSION,
            "actuators": {
                uid: self._actuators[uid].serialize_state()
                for uid in sorted(self._actuators.keys())
            },
        }

    def restore_all(self, state_dict: dict[str, Any]) -> None:
        for uid, adata in state_dict.get("actuators", {}).items():
            act = self._actuators.get(uid)
            if act is not None:
                act.restore_state(adata)
