"""Multi-client WebSocket connection manager with fan-out broadcasting."""

from __future__ import annotations

from typing import Any
from fastapi import WebSocket

from api.websocket.connections import ClientConnection
from api.websocket.protocol import CLOSE_SERVER_SHUTDOWN


class WebSocketManager:
    def __init__(self, max_clients: int = 50, client_queue_size: int = 256) -> None:
        self._max_clients = max_clients
        self._client_queue_size = client_queue_size
        self._clients: dict[str, ClientConnection] = {}

    @property
    def active_client_count(self) -> int:
        return len(self._clients)

    def can_accept(self) -> bool:
        return len(self._clients) < self._max_clients

    async def connect(self, websocket: WebSocket) -> ClientConnection:
        await websocket.accept()
        conn = ClientConnection(websocket, max_queue_size=self._client_queue_size)
        self._clients[conn.client_id] = conn
        conn.start_writer()
        return conn

    async def disconnect(self, client_id: str) -> None:
        conn = self._clients.pop(client_id, None)
        if conn is not None:
            await conn.close()

    def broadcast_event(self, event_dict: dict[str, Any]) -> None:
        for conn in list(self._clients.values()):
            if conn.matches(event_dict):
                conn.enqueue_nonblocking(event_dict)

    async def shutdown(self) -> None:
        for conn in list(self._clients.values()):
            await conn.close(code=CLOSE_SERVER_SHUTDOWN)
        self._clients.clear()
