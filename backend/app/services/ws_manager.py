from __future__ import annotations

import asyncio
from collections import defaultdict
from datetime import UTC, datetime
from typing import Any

from fastapi import WebSocket


class WebSocketManager:
    """Manages active WebSocket subscribers per workflow execution."""

    def __init__(self) -> None:
        self._connections: dict[str, set[WebSocket]] = defaultdict(set)
        self._lock = asyncio.Lock()

    async def connect(self, execution_id: str, websocket: WebSocket) -> None:
        await websocket.accept()
        async with self._lock:
            self._connections[execution_id].add(websocket)

    async def disconnect(self, execution_id: str, websocket: WebSocket) -> None:
        async with self._lock:
            conns = self._connections.get(execution_id)
            if conns:
                conns.discard(websocket)
                if not conns:
                    self._connections.pop(execution_id, None)

    async def broadcast(self, execution_id: str, event_type: str, data: dict[str, Any]) -> None:
        async with self._lock:
            targets = list(self._connections.get(execution_id, set()))

        if not targets:
            return

        payload = {
            "event": event_type,
            "timestamp": datetime.now(UTC).isoformat(),
            "data": data,
        }
        dead: list[WebSocket] = []
        for ws in targets:
            try:
                await ws.send_json(payload)
            except Exception:
                dead.append(ws)

        if dead:
            async with self._lock:
                conns = self._connections.get(execution_id)
                if conns:
                    for ws in dead:
                        conns.discard(ws)


ws_manager = WebSocketManager()
