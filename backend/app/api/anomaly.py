"""Anomaly detection status + event feed (FR-8)."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app.db import AnomalyEvent, select, session_scope
from app.schemas import AnomalyEventModel
from app.services.digital_twin import engine

router = APIRouter()


@router.get("/anomaly/{unit}/status")
def anomaly_status(unit: str) -> dict:
    try:
        twin = engine.get(unit)
    except KeyError:
        raise HTTPException(404, f"Unknown unit '{unit}'") from None
    return {
        "unit": unit,
        "detector_ready": twin.anomaly.model is not None,
        "current": twin.snapshot.get("anomaly", {}),
        "hybrid_corrector": twin.hybrid.status,
    }


@router.get("/anomaly/events", response_model=list[AnomalyEventModel])
def anomaly_events(unit: str | None = None, limit: int = 50) -> list[AnomalyEventModel]:
    stmt = select(AnomalyEvent).order_by(AnomalyEvent.ts.desc()).limit(min(limit, 200))
    if unit:
        stmt = stmt.where(AnomalyEvent.unit == unit)
    with session_scope() as s:
        rows = s.execute(stmt).scalars().all()
        return [
            AnomalyEventModel(
                id=r.id, ts=r.ts, unit=r.unit, severity=r.severity, score=r.score,
                message=r.message, contributions=r.contributions,
                acknowledged=bool(r.acknowledged),
            )
            for r in rows
        ]


@router.post("/anomaly/events/{event_id}/ack")
def ack_event(event_id: int) -> dict:
    with session_scope() as s:
        ev = s.get(AnomalyEvent, event_id)
        if ev is None:
            raise HTTPException(404, "event not found")
        ev.acknowledged = 1
        return {"id": event_id, "acknowledged": True}
