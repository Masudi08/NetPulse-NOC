import json
from typing import Any

from fastapi import WebSocket, WebSocketDisconnect


class LiveEventBroadcaster:
    def __init__(self) -> None:
        self._connections: set[WebSocket] = set()

    @property
    def active_client_count(self) -> int:
        return len(self._connections)

    async def connect(self, websocket: WebSocket) -> None:
        await websocket.accept()
        self._connections.add(websocket)

    def disconnect(self, websocket: WebSocket) -> None:
        self._connections.discard(websocket)

    async def broadcast(self, event_type: str, payload: dict[str, Any]) -> None:
        if not self._connections:
            return
        message = json.dumps({"event": event_type, "data": payload}, default=str)
        stale: list[WebSocket] = []
        for ws in list(self._connections):
            try:
                await ws.send_text(message)
            except (WebSocketDisconnect, RuntimeError):
                stale.append(ws)
        for ws in stale:
            self._connections.discard(ws)
