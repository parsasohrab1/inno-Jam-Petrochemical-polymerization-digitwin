"""WebSocket fan-out for real-time twin snapshots and alerts (section 6.2)."""
from __future__ import annotations

import asyncio
import contextlib
import json
from datetime import datetime

from fastapi import WebSocket


def _json_default(o: object) -> str:
    if isinstance(o, datetime):
        return o.isoformat()
    raise TypeError(f"not serializable: {type(o)}")


class ConnectionManager:
    def __init__(self) -> None:
        self._active: set[WebSocket] = set()
        self._lock = asyncio.Lock()

    async def connect(self, ws: WebSocket) -> None:
        await ws.accept()
        async with self._lock:
            self._active.add(ws)

    async def disconnect(self, ws: WebSocket) -> None:
        async with self._lock:
            self._active.discard(ws)

    async def broadcast(self, message: dict) -> None:
        payload = json.dumps(message, default=_json_default)
        async with self._lock:
            targets = list(self._active)
        dead: list[WebSocket] = []
        for ws in targets:
            try:
                await ws.send_text(payload)
            except Exception:
                dead.append(ws)
        if dead:
            async with self._lock:
                for ws in dead:
                    self._active.discard(ws)
                    with contextlib.suppress(Exception):
                        await ws.close()

    @property
    def count(self) -> int:
        return len(self._active)


manager = ConnectionManager()
