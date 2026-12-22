"""Infrastructure queries and controlled-restart mutation service."""

from __future__ import annotations

from typing import Optional

from api.schemas.actuator import CreateActuatorRequest, SetActuatorRequest
from api.schemas.appliance import ApplianceInterventionRequest, CreateApplianceRequest
from api.schemas.common import CommandExecutionResponse
from api.schemas.infrastructure import (
    CreateCircuitRequest,
    CreateDistributionBoardRequest,
    CreateRoomRequest,
    InfrastructureSummaryResponse,
    MoveApplianceRequest,
    RoomInterventionRequest,
)
from api.schemas.sensor import CreateSensorRequest
from api.services.command_service import CommandService
from api.services.state_service import StateService


class InfrastructureService:
    def __init__(self, command_service: CommandService, state_service: StateService) -> None:
        self._commands = command_service
        self._state = state_service

    def get_infrastructure(self) -> InfrastructureSummaryResponse:
        return self._state.get_infrastructure()

    async def validate(self, request_id: Optional[str] = None) -> CommandExecutionResponse:
        return await self._commands.execute("infra.validate", {}, request_id)

    async def add_room(self, body: CreateRoomRequest, request_id: Optional[str] = None) -> CommandExecutionResponse:
        return await self._commands.execute(
            "infra.add_room",
            {
                "name": body.name,
                "temp": str(body.temperature_c),
                "ambient": str(body.ambient_temperature_c),
            },
            request_id,
        )

    async def add_db(self, body: CreateDistributionBoardRequest, request_id: Optional[str] = None) -> CommandExecutionResponse:
        args = {"name": body.name, "phase": body.phase}
        if body.parent_board_id:
            args["parent"] = body.parent_board_id
        return await self._commands.execute("infra.add_db", args, request_id)

    async def add_circuit(self, body: CreateCircuitRequest, request_id: Optional[str] = None) -> CommandExecutionResponse:
        curve = body.curve_type.replace("TYPE_", "")
        return await self._commands.execute(
            "infra.add_circuit",
            {
                "room": body.room_id,
                "db": body.distribution_board_id,
                "phase": body.phase,
                "mcb_rating": str(body.mcb_rating_a),
                "curve": curve,
            },
            request_id,
        )

    async def remove_entity(
        self, entity_id: str, cascade: bool = False, request_id: Optional[str] = None
    ) -> CommandExecutionResponse:
        return await self._commands.execute(
            "infra.remove",
            {"target": entity_id, "cascade": cascade},
            request_id,
        )

    async def intervene_room(
        self, room_id: str, body: RoomInterventionRequest, request_id: Optional[str] = None
    ) -> CommandExecutionResponse:
        args = {"target_id": room_id, "param": body.param, "value": body.value}
        if body.apply_at_tick is not None:
            args["at_tick"] = body.apply_at_tick
        return await self._commands.execute("intervene.room", args, request_id)

    async def mcb_action(
        self, mcb_id: str, action: str, request_id: Optional[str] = None
    ) -> CommandExecutionResponse:
        return await self._commands.execute(f"mcb.{action}", {"mcb_id": mcb_id}, request_id)

    async def add_appliance(self, body: CreateApplianceRequest, request_id: Optional[str] = None) -> CommandExecutionResponse:
        return await self._commands.execute(
            "infra.add_appliance",
            {"type": body.appliance_type, "circuit": body.circuit_id, "params": body.params},
            request_id,
        )

    async def move_appliance(
        self, appliance_id: str, body: MoveApplianceRequest, request_id: Optional[str] = None
    ) -> CommandExecutionResponse:
        return await self._commands.execute(
            "infra.move",
            {"appliance_id": appliance_id, "circuit": body.target_circuit_id},
            request_id,
        )

    async def intervene_appliance(
        self, appliance_id: str, body: ApplianceInterventionRequest, request_id: Optional[str] = None
    ) -> CommandExecutionResponse:
        args = {"target_id": appliance_id, "param": body.param, "value": body.value}
        if body.apply_at_tick is not None:
            args["at_tick"] = body.apply_at_tick
        return await self._commands.execute("intervene.appliance", args, request_id)

    async def add_sensor(self, body: CreateSensorRequest, request_id: Optional[str] = None) -> CommandExecutionResponse:
        return await self._commands.execute(
            "infra.add_sensor",
            {
                "parent": body.parent_id,
                "type": body.measurement_type,
                "interval": str(body.sampling_interval_ticks),
                "profile": body.profile,
            },
            request_id,
        )

    async def add_actuator(self, body: CreateActuatorRequest, request_id: Optional[str] = None) -> CommandExecutionResponse:
        return await self._commands.execute(
            "infra.add_actuator",
            {"parent": body.appliance_id, "type": body.actuator_type, "config": body.config},
            request_id,
        )

    async def set_actuator(
        self, actuator_id: str, body: SetActuatorRequest, request_id: Optional[str] = None
    ) -> CommandExecutionResponse:
        # Resolve parent appliance_id from current snapshot
        actuators = self._state.get_actuators()
        match = next((x for x in actuators if x.id == actuator_id or x.uuid == actuator_id), None)
        appliance_id = match.appliance_id if match else ""
        args = {
            "appliance_id": appliance_id,
            "actuator_id": actuator_id,
            "requested_value": body.requested_value,
        }
        if body.unit is not None:
            args["unit"] = body.unit
        if body.apply_at_tick is not None:
            args["at_tick"] = body.apply_at_tick
        return await self._commands.execute("actuator.set", args, body.request_id or request_id)
