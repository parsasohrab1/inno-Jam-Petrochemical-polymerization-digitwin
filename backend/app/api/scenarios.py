"""Scenario batch + history endpoints (FR-7.2 / FR-7.3)."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app.db import Scenario, select, session_scope
from app.schemas import ScenarioBatchRequest
from app.services import scenarios as scenario_service
from app.services.digital_twin import engine

router = APIRouter()


@router.post("/scenarios/batch")
def run_scenarios(req: ScenarioBatchRequest) -> dict:
    try:
        engine.get(req.unit)
    except KeyError:
        raise HTTPException(404, f"Unknown unit '{req.unit}'") from None
    if not req.scenarios:
        raise HTTPException(422, "Provide at least one scenario")
    results = scenario_service.run_batch(req.unit, req.scenarios, req.horizon_min)
    ranked = sorted(
        results,
        key=lambda r: abs(r["delta"].get("mi", 0.0)) + abs(r["delta"].get("density", 0.0)),
        reverse=True,
    )
    return {"unit": req.unit, "horizon_min": req.horizon_min,
            "count": len(results), "results": results, "ranked_by_impact": ranked}


@router.get("/scenarios")
def list_scenarios(unit: str | None = None, limit: int = 50) -> list[dict]:
    stmt = select(Scenario).order_by(Scenario.created_at.desc()).limit(min(limit, 200))
    if unit:
        stmt = stmt.where(Scenario.unit == unit)
    with session_scope() as s:
        rows = s.execute(stmt).scalars().all()
        return [
            {"id": r.id, "created_at": r.created_at, "name": r.name, "unit": r.unit,
             "changes": r.changes, "horizon_min": r.horizon_min, "result": r.result}
            for r in rows
        ]
