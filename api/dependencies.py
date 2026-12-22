"""FastAPI dependency injection providers and optional LAN bearer token guard."""

from __future__ import annotations

import secrets
import uuid
from fastapi import Depends, Request, WebSocket

from api.exceptions import APIServiceError


def get_container(request: Request):
    return request.app.state.container


def get_request_id(request: Request) -> str:
    rid = getattr(request.state, "request_id", None) or request.headers.get("X-Request-ID")
    return rid or str(uuid.uuid4())


def require_lan_auth(request: Request) -> None:
    container = request.app.state.container
    if not container.config.lan_auth_enabled:
        return
    auth = request.headers.get("Authorization", "")
    token = auth[7:].strip() if auth.startswith("Bearer ") else request.headers.get("X-API-Token", "")
    expected = container.config.api_token or ""
    if not token or not expected or not secrets.compare_digest(token, expected):
        raise APIServiceError(
            "Valid Bearer token required for mutating requests in LAN mode",
            status_code=401,
            error_category="AUTH_ERROR",
            error_code="UNAUTHORIZED",
        )


def verify_ws_auth(websocket: WebSocket) -> bool:
    container = websocket.app.state.container
    if not container.config.lan_auth_enabled:
        return True
    token = websocket.query_params.get("token", "")
    if not token:
        auth = websocket.headers.get("Authorization", "")
        if auth.startswith("Bearer "):
            token = auth[7:].strip()
    expected = container.config.api_token or ""
    return bool(token and expected and secrets.compare_digest(token, expected))


def get_simulation_service(container=Depends(get_container)):
    return container.simulation_service


def get_state_service(container=Depends(get_container)):
    return container.state_service


def get_command_service(container=Depends(get_container)):
    return container.command_service


def get_infrastructure_service(container=Depends(get_container)):
    return container.infrastructure_service


def get_fault_service(container=Depends(get_container)):
    return container.fault_service


def get_persistence_service(container=Depends(get_container)):
    return container.persistence_service


def get_diagnostics_service(container=Depends(get_container)):
    return container.diagnostics_service


def get_backend_adapter(container=Depends(get_container)):
    return container.backend_adapter


def get_event_broadcaster(container=Depends(get_container)):
    return container.event_broadcaster


def get_ws_manager(websocket: WebSocket):
    return websocket.app.state.container.ws_manager
