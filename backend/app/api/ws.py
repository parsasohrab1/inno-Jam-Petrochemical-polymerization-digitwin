"""Real-time WebSocket channel (section 6.2).

Clients connect to /api/v1/ws/stream and receive JSON frames:
  {"type": "snapshot", "unit": "...", "data": {...}}
  {"type": "alert", "unit": "...", "severity": "...", "message": "..."}
On connect the current snapshot of every unit is replayed.
"""
from __future__ import annotations

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.db import utcnow
from app.services.digital_twin import engine
from app.services.realtime import manager

router = APIRouter()


@router.websocket("/ws/stream")
async def stream(ws: WebSocket) -> None:
    await manager.connect(ws)
    try:
        from app.services import live_metrics
        for key, twin in engine.twins.items():
            snap = dict(twin.snapshot)
            snap["ts"] = snap.get("ts") or utcnow()
            try:
                snap = live_metrics.enrich(key, snap)
            except Exception:
                pass
            await ws.send_json({"type": "snapshot", "unit": key, "data": _jsonable(snap)})
        while True:
            # keep the socket open; ignore client chatter (ping/pong handled by lib)
            await ws.receive_text()
    except WebSocketDisconnect:
        await manager.disconnect(ws)
    except Exception:
        await manager.disconnect(ws)


def _jsonable(obj):
    from datetime import datetime
    if isinstance(obj, dict):
        return {k: _jsonable(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_jsonable(v) for v in obj]
    if isinstance(obj, datetime):
        return obj.isoformat()
    return obj
