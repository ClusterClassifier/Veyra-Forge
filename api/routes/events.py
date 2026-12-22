"""Recent event replay endpoint and /ws/events + /ws/telemetry WebSocket endpoints."""

from __future__ import annotations

import asyncio
from typing import Optional
from fastapi import APIRouter, Depends, Query, WebSocket, WebSocketDisconnect

from api.dependencies import get_event_broadcaster, verify_ws_auth
from api.schemas.event import RecentEventsResponse
from api.websocket.protocol import CLOSE_UNAUTHORIZED, make_hello, make_pong

router = APIRouter(tags=["events"])


@router.get("/api/v1/events/recent", response_model=RecentEventsResponse)
def get_recent_events(
    limit: int = Query(default=100, ge=1, le=1000),
    after_sequence: Optional[int] = Query(default=None),
    category: Optional[str] = Query(default=None),
    broadcaster=Depends(get_event_broadcaster),
) -> RecentEventsResponse:
    return broadcaster.get_recent_events(
        limit=limit,
        after_sequence=after_sequence,
        category=category,
    )


@router.websocket("/ws/events")
async def ws_events(websocket: WebSocket) -> None:
    if not verify_ws_auth(websocket):
        await websocket.close(code=CLOSE_UNAUTHORIZED)
        return

    container = websocket.app.state.container
    ws_manager = container.ws_manager
    broadcaster = container.event_broadcaster

    if not ws_manager.can_accept():
        await websocket.close(code=1013)
        return

    conn = await ws_manager.connect(websocket)
    try:
        view = container.backend_adapter.get_read_view()
        conn.enqueue_nonblocking(
            make_hello(
                client_id=conn.client_id,
                latest_sequence=broadcaster.latest_sequence,
                simulation_id=view.simulation_id,
                run_id=view.run_id,
            )
        )
        while True:
            msg = await websocket.receive_json()
            if not isinstance(msg, dict):
                continue
            mtype = msg.get("type")
            if mtype == "ping":
                conn.enqueue_nonblocking(make_pong(msg.get("ts")))
            elif mtype == "subscribe":
                cats = msg.get("categories")
                if isinstance(cats, list):
                    conn.set_filter([str(c) for c in cats])
                else:
                    conn.set_filter(None)
    except WebSocketDisconnect:
        pass
    except Exception:
        pass
    finally:
        await ws_manager.disconnect(conn.client_id)


@router.websocket("/ws/telemetry")
async def ws_telemetry(websocket: WebSocket, interval_ms: int = 500) -> None:
    if not verify_ws_auth(websocket):
        await websocket.close(code=CLOSE_UNAUTHORIZED)
        return
    await websocket.accept()
    container = websocket.app.state.container
    delay = max(0.1, min(5.0, interval_ms / 1000.0))
    try:
        while True:
            snap = container.state_service.get_summary().model_dump()
            await websocket.send_json({"type": "telemetry_snapshot", "data": snap})
            await asyncio.sleep(delay)
    except WebSocketDisconnect:
        pass
    except Exception:
        pass
