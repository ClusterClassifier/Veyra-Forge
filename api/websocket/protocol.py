"""JSON wire protocol definitions for /ws/events and /ws/telemetry."""

from __future__ import annotations

from typing import Any, Optional

CLOSE_UNAUTHORIZED = 4001
CLOSE_SLOW_CLIENT = 4008
CLOSE_SERVER_SHUTDOWN = 1001


def make_hello(
    *,
    client_id: str,
    latest_sequence: int,
    simulation_id: str,
    run_id: str,
    heartbeat_interval_s: int = 15,
) -> dict[str, Any]:
    return {
        "type": "hello",
        "client_id": client_id,
        "latest_sequence": latest_sequence,
        "simulation_id": simulation_id,
        "run_id": run_id,
        "heartbeat_interval_s": heartbeat_interval_s,
    }


def make_pong(client_ts: Optional[Any] = None) -> dict[str, Any]:
    return {"type": "pong", "ts": client_ts}


def make_warning(code: str, message: str) -> dict[str, Any]:
    return {"type": "warning", "code": code, "message": message}
