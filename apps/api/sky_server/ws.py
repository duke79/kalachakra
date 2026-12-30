"""WebSocket connection manager for pushing live view commands from MCP to browser tabs."""

from __future__ import annotations

import json
from typing import Any

from fastapi import WebSocket


class ConnectionManager:
    def __init__(self) -> None:
        self._connections: set[WebSocket] = set()

    async def connect(self, ws: WebSocket) -> None:
        await ws.accept()
        self._connections.add(ws)

    def disconnect(self, ws: WebSocket) -> None:
        self._connections.discard(ws)

    async def broadcast(self, message: dict[str, Any]) -> int:
        payload = json.dumps(message)
        dead: list[WebSocket] = []
        sent = 0
        for ws in list(self._connections):
            try:
                await ws.send_text(payload)
                sent += 1
            except Exception:
                dead.append(ws)
        for ws in dead:
            self._connections.discard(ws)
        return sent

    @property
    def active_count(self) -> int:
        return len(self._connections)


ws_manager = ConnectionManager()
