"""FastAPI lifespan supervising VeyraForgeApp workers, EventBroadcaster, and telemetry sampler."""

from __future__ import annotations

import asyncio
import json
import os
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from fastapi import FastAPI

from api.adapters.backend_adapter import BackendAdapter
from api.adapters.command_adapter import CommandAdapter
from api.adapters.event_adapter import EventAdapter
from api.adapters.state_adapter import StateAdapter
from api.services.command_service import CommandService
from api.services.diagnostics_service import DiagnosticsService
from api.services.fault_service import FaultService
from api.services.infrastructure_service import InfrastructureService
from api.services.persistence_service import PersistenceService
from api.services.simulation_service import SimulationService
from api.services.state_service import StateService
from api.websocket.broadcaster import EventBroadcaster
from api.websocket.manager import WebSocketManager
from veyra_forge.main import VeyraForgeApp


@dataclass
class APIConfig:
    host: str = "127.0.0.1"
    port: int = 8000
    cors_origins: list[str] = field(default_factory=lambda: ["http://localhost:5173", "http://127.0.0.1:5173"])
    serve_frontend: bool = False
    frontend_dist_dir: str = "frontend/dist"
    lan_auth_enabled: bool = False
    api_token: str = "change-me-on-lan"
    max_ws_clients: int = 50
    ws_client_queue_size: int = 256
    event_replay_buffer_size: int = 1000
    telemetry_sample_interval_ms: int = 500
    telemetry_history_max_points: int = 3600
    command_rate_limit_per_sec: int = 20
    command_timeout_s: float = 10.0
    data_dir: str = "data"
    max_upload_mb: int = 100
    sim_config_path: Optional[str] = None
    restore_path: Optional[str] = None
    auto_start: bool = False

    @classmethod
    def load(cls, config_path: Optional[Path] = None) -> "APIConfig":
        data: dict = {}
        default_file = config_path or Path("config/api.json")
        if default_file.exists():
            data = json.loads(default_file.read_text(encoding="utf-8"))

        def _env_bool(key: str, default: bool) -> bool:
            val = os.getenv(key)
            if val is None:
                return default
            return val.strip().lower() in ("1", "true", "yes", "on")

        cors_env = os.getenv("VEYRA_CORS_ORIGINS")
        cors_origins = (
            [o.strip() for o in cors_env.split(",") if o.strip()]
            if cors_env
            else list(data.get("cors_origins", ["http://localhost:5173", "http://127.0.0.1:5173"]))
        )

        return cls(
            host=os.getenv("VEYRA_API_HOST", data.get("host", "127.0.0.1")),
            port=int(os.getenv("VEYRA_API_PORT", data.get("port", 8000))),
            cors_origins=cors_origins,
            serve_frontend=_env_bool("VEYRA_SERVE_FRONTEND", bool(data.get("serve_frontend", False))),
            frontend_dist_dir=os.getenv("VEYRA_FRONTEND_DIST_DIR", data.get("frontend_dist_dir", "frontend/dist")),
            lan_auth_enabled=_env_bool("VEYRA_LAN_AUTH_ENABLED", bool(data.get("lan_auth_enabled", False))),
            api_token=os.getenv("VEYRA_API_TOKEN", data.get("api_token", "change-me-on-lan")),
            max_ws_clients=int(os.getenv("VEYRA_MAX_WS_CLIENTS", data.get("max_ws_clients", 50))),
            ws_client_queue_size=int(data.get("ws_client_queue_size", 256)),
            event_replay_buffer_size=int(data.get("event_replay_buffer_size", 1000)),
            telemetry_sample_interval_ms=int(
                os.getenv("VEYRA_STATE_POLL_INTERVAL_MS", data.get("telemetry_sample_interval_ms", 500))
            ),
            telemetry_history_max_points=int(data.get("telemetry_history_max_points", 3600)),
            command_rate_limit_per_sec=int(
                os.getenv("VEYRA_COMMAND_RATE_LIMIT_PER_SEC", data.get("command_rate_limit_per_sec", 20))
            ),
            command_timeout_s=float(data.get("command_timeout_s", 10.0)),
            data_dir=os.getenv("VEYRA_DATA_DIR", data.get("data_dir", "data")),
            max_upload_mb=int(data.get("max_upload_mb", 100)),
            sim_config_path=os.getenv("VEYRA_SIM_CONFIG_PATH") or None,
        )


@dataclass
class AppContainer:
    config: APIConfig
    vf_app: VeyraForgeApp
    backend_adapter: BackendAdapter
    state_adapter: StateAdapter
    command_adapter: CommandAdapter
    event_adapter: EventAdapter
    ws_manager: WebSocketManager
    event_broadcaster: EventBroadcaster
    command_service: CommandService
    state_service: StateService
    simulation_service: SimulationService
    infrastructure_service: InfrastructureService
    fault_service: FaultService
    persistence_service: PersistenceService
    diagnostics_service: DiagnosticsService


def build_lifespan(config: APIConfig):
    @asynccontextmanager
    async def app_lifespan(fastapi_app: FastAPI):
        data_root = Path(config.data_dir)
        for sub in ("archives", "checkpoints", "journals", "logs"):
            (data_root / sub).mkdir(parents=True, exist_ok=True)

        cli_overrides = {
            "persistence": {
                "archive_dir": str(data_root / "archives"),
                "checkpoint_dir": str(data_root / "checkpoints"),
                "journal_dir": str(data_root / "journals"),
            },
            "logging": {
                "log_dir": str(data_root / "logs"),
            },
            "terminal": {
                "command_timeout_s": config.command_timeout_s,
            },
        }

        vf_app = VeyraForgeApp(
            config_path=Path(config.sim_config_path) if config.sim_config_path else None,
            restore_path=Path(config.restore_path) if config.restore_path else None,
            cli_overrides=cli_overrides,
            auto_start=config.auto_start,
            terminal_mode="json",
        )
        # Start ONLY background workers (NOT terminal_session.run()) so EventBroadcaster is sole consumer
        vf_app.start_background_workers()

        backend_adapter = BackendAdapter(vf_app)
        state_adapter = StateAdapter(backend_adapter)
        command_adapter = CommandAdapter(backend_adapter, rate_limit_per_sec=config.command_rate_limit_per_sec)
        event_adapter = EventAdapter(backend_adapter)
        ws_manager = WebSocketManager(
            max_clients=config.max_ws_clients,
            client_queue_size=config.ws_client_queue_size,
        )
        event_broadcaster = EventBroadcaster(
            event_adapter=event_adapter,
            ws_manager=ws_manager,
            replay_buffer_size=config.event_replay_buffer_size,
        )
        command_service = CommandService(command_adapter)
        state_service = StateService(
            state_adapter=state_adapter,
            ws_manager=ws_manager,
            history_max_points=config.telemetry_history_max_points,
        )
        simulation_service = SimulationService(command_service, state_service)
        infrastructure_service = InfrastructureService(command_service, state_service)
        fault_service = FaultService(command_service, state_service)
        persistence_service = PersistenceService(
            backend=backend_adapter,
            command_service=command_service,
            data_dir=data_root,
            max_upload_mb=config.max_upload_mb,
        )
        diagnostics_service = DiagnosticsService(backend_adapter, state_service, command_service)

        fastapi_app.state.container = AppContainer(
            config=config,
            vf_app=vf_app,
            backend_adapter=backend_adapter,
            state_adapter=state_adapter,
            command_adapter=command_adapter,
            event_adapter=event_adapter,
            ws_manager=ws_manager,
            event_broadcaster=event_broadcaster,
            command_service=command_service,
            state_service=state_service,
            simulation_service=simulation_service,
            infrastructure_service=infrastructure_service,
            fault_service=fault_service,
            persistence_service=persistence_service,
            diagnostics_service=diagnostics_service,
        )

        event_broadcaster.start()

        sampler_stop = asyncio.Event()

        async def _telemetry_sampler() -> None:
            interval_s = max(0.1, config.telemetry_sample_interval_ms / 1000.0)
            while not sampler_stop.is_set():
                try:
                    state_service.record_telemetry_sample()
                except Exception:
                    pass
                try:
                    await asyncio.wait_for(sampler_stop.wait(), timeout=interval_s)
                except asyncio.TimeoutError:
                    continue

        sampler_task = asyncio.create_task(_telemetry_sampler())

        try:
            yield
        finally:
            sampler_stop.set()
            sampler_task.cancel()
            try:
                await sampler_task
            except (asyncio.CancelledError, Exception):
                pass
            await ws_manager.shutdown()
            await event_broadcaster.stop()
            await asyncio.to_thread(vf_app.shutdown)

    return app_lifespan
