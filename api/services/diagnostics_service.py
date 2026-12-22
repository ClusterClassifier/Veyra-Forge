"""System health, worker status, queue depths, command history, and structured log tailing."""

from __future__ import annotations

import json
from typing import Optional

from api.adapters.backend_adapter import BackendAdapter
from api.schemas.common import APIVersionInfo
from api.schemas.diagnostics import (
    DiagnosticsOverviewResponse,
    HealthResponse,
    LogEntryResponse,
)
from api.services.command_service import CommandService
from api.services.state_service import StateService


class DiagnosticsService:
    def __init__(
        self,
        backend: BackendAdapter,
        state_service: StateService,
        command_service: CommandService,
    ) -> None:
        self._backend = backend
        self._state = state_service
        self._commands = command_service

    def get_health(self) -> HealthResponse:
        view = self._backend.get_read_view()
        status = "ERROR" if view.simulation_state == "ERROR" else "ONLINE"
        return HealthResponse(
            status=status,
            simulation_state=view.simulation_state,
            tick=int(view.clock.get("tick", 0)),
            uptime_seconds=self._backend.get_uptime_seconds(),
            versions=APIVersionInfo(**self._backend.get_versions()),
        )

    def get_logs(
        self,
        *,
        limit: int = 100,
        level: Optional[str] = None,
        component: Optional[str] = None,
    ) -> list[LogEntryResponse]:
        log_dir = self._backend.get_log_dir()
        if not log_dir.exists():
            return []
        files = sorted(log_dir.glob("*.log*"), key=lambda p: p.stat().st_mtime, reverse=True)
        entries: list[LogEntryResponse] = []
        for f in files[:2]:
            try:
                lines = f.read_text(encoding="utf-8", errors="replace").splitlines()
            except Exception:
                continue
            for line in reversed(lines):
                if len(entries) >= limit:
                    break
                try:
                    obj = json.loads(line)
                except Exception:
                    obj = {"message": line, "level": "INFO"}
                lvl = str(obj.get("level", "INFO")).upper()
                comp = str(obj.get("component_id") or obj.get("logger") or "")
                if level and lvl != level.upper():
                    continue
                if component and component.lower() not in comp.lower():
                    continue
                entries.append(
                    LogEntryResponse(
                        timestamp=str(obj.get("timestamp", "")),
                        level=lvl,
                        component=comp,
                        message=str(obj.get("message", "")),
                        tick=obj.get("tick"),
                        raw=obj,
                    )
                )
            if len(entries) >= limit:
                break
        return entries

    def get_overview(self) -> DiagnosticsOverviewResponse:
        base = self._state.get_full_state().diagnostics
        base.command_history = self._commands.get_history(limit=50)
        base.recent_logs = self.get_logs(limit=50)
        return base
