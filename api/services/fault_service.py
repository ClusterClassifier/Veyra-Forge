"""Fault catalog, inspection, creation, and removal service."""

from __future__ import annotations

from typing import Optional

from api.schemas.common import CommandExecutionResponse
from api.schemas.fault import (
    CreateFaultRequest,
    FaultCatalogResponse,
    FaultResponse,
    FaultTypeDescriptor,
    RemoveFaultRequest,
)
from api.services.command_service import CommandService
from api.services.state_service import StateService

FAULT_CATALOG = FaultCatalogResponse(
    domains={
        "supply": [
            FaultTypeDescriptor(fault_type="total_outage", description="Complete loss of utility supply voltage", parameters={}),
            FaultTypeDescriptor(fault_type="voltage_sag", description="Temporary voltage drop across supply phases", parameters={"voltage_multiplier": {"type": "float", "default": 0.8, "min": 0.1, "max": 0.99}}),
            FaultTypeDescriptor(fault_type="voltage_swell", description="Temporary overvoltage surge", parameters={"voltage_multiplier": {"type": "float", "default": 1.15, "min": 1.01, "max": 1.5}}),
            FaultTypeDescriptor(fault_type="phase_loss", description="Single phase dropout on 3-phase supply", parameters={"phase": {"type": "str", "default": "L1"}}),
            FaultTypeDescriptor(fault_type="intermittent_flicker", description="Periodic supply voltage fluctuation", parameters={"amplitude_v": {"type": "float", "default": 15.0}}),
            FaultTypeDescriptor(fault_type="frequency_drift", description="Supply frequency deviation in Hz", parameters={"delta_hz": {"type": "float", "default": 1.5}}),
        ],
        "circuit": [
            FaultTypeDescriptor(fault_type="open_circuit", description="Open conductor interrupting circuit current", parameters={}),
            FaultTypeDescriptor(fault_type="short_circuit", description="Low-impedance short circuit triggering magnetic MCB trip", parameters={"fault_resistance_ohm": {"type": "float", "default": 0.2, "min": 0.01}}),
            FaultTypeDescriptor(fault_type="high_resistance_connection", description="Degraded high-resistance joint causing voltage drop", parameters={"added_resistance_ohm": {"type": "float", "default": 5.0}}),
            FaultTypeDescriptor(fault_type="sustained_overload_shunt", description="Extra shunt load driving thermal MCB overload", parameters={"shunt_power_w": {"type": "float", "default": 4500.0}}),
        ],
        "appliance": [
            FaultTypeDescriptor(fault_type="internal_open", description="Internal open circuit inside appliance", parameters={}),
            FaultTypeDescriptor(fault_type="stuck_actuator", description="Locks actuator at its current physical position", parameters={"actuator_id": {"type": "str", "default": ""}}),
            FaultTypeDescriptor(fault_type="mechanical_jam", description="Mechanical jam increasing current draw", parameters={"current_multiplier": {"type": "float", "default": 2.0}}),
            FaultTypeDescriptor(fault_type="insulation_leak", description="Earth leakage current fault", parameters={"leak_current_a": {"type": "float", "default": 0.05}}),
            FaultTypeDescriptor(fault_type="internal_short", description="Internal short circuit inside appliance", parameters={"fault_resistance_ohm": {"type": "float", "default": 0.5}}),
            FaultTypeDescriptor(fault_type="efficiency_degradation", description="Reduced thermal/mechanical efficiency", parameters={"efficiency_factor": {"type": "float", "default": 0.5}}),
        ],
        "sensor": [
            FaultTypeDescriptor(fault_type="drift", description="Accelerated sensor drift over time", parameters={"drift_rate_per_hour": {"type": "float", "default": 5.0}}),
            FaultTypeDescriptor(fault_type="noise_spike", description="Injects high-variance measurement noise", parameters={"noise_std_dev": {"type": "float", "default": 10.0}}),
            FaultTypeDescriptor(fault_type="stuck_at", description="Freezes sensor output at a constant value", parameters={"stuck_value": {"type": "float", "default": 25.0}}),
            FaultTypeDescriptor(fault_type="scale_error", description="Multiplies sensor output by a scale factor", parameters={"scale_factor": {"type": "float", "default": 1.25}}),
            FaultTypeDescriptor(fault_type="bias_offset", description="Adds a constant bias offset to readings", parameters={"offset": {"type": "float", "default": 5.0}}),
            FaultTypeDescriptor(fault_type="dropout", description="Marks sensor readings UNAVAILABLE", parameters={}),
        ],
    }
)


class FaultService:
    def __init__(self, command_service: CommandService, state_service: StateService) -> None:
        self._commands = command_service
        self._state = state_service

    def get_catalog(self) -> FaultCatalogResponse:
        return FAULT_CATALOG

    def list_faults(
        self,
        status: Optional[str] = None,
        domain: Optional[str] = None,
        target_id: Optional[str] = None,
    ) -> list[FaultResponse]:
        return self._state.get_faults(status=status, domain=domain, target_id=target_id)

    async def create_fault(
        self, body: CreateFaultRequest, request_id: Optional[str] = None
    ) -> CommandExecutionResponse:
        args = {
            "domain": body.domain.value,
            "fault_type": body.fault_type,
            "target": body.target_id,
            "severity": body.severity,
            "params": body.parameters,
        }
        if body.start_tick is not None:
            args["start_tick"] = body.start_tick
        if body.duration_ticks is not None:
            args["duration"] = body.duration_ticks
        return await self._commands.execute("fault.create", args, request_id)

    async def remove_fault(
        self, fault_id: str, body: Optional[RemoveFaultRequest] = None, request_id: Optional[str] = None
    ) -> CommandExecutionResponse:
        args = {"fault_id": fault_id}
        if body and body.reason:
            args["reason"] = body.reason
        return await self._commands.execute("fault.remove", args, request_id)
