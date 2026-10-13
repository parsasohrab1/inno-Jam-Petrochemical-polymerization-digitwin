"""Setpoint optimization endpoint (FR-6)."""
from __future__ import annotations

from dataclasses import replace

from fastapi import APIRouter, HTTPException

from app.db import record_audit
from app.schemas import OptimizeRequest
from app.services.digital_twin import engine
from app.services.optimizer import optimize_setpoints

router = APIRouter()


@router.post("/optimize")
def optimize(req: OptimizeRequest) -> dict:
    try:
        twin = engine.get(req.unit)
    except KeyError:
        raise HTTPException(404, f"Unknown unit '{req.unit}'") from None

    unit = twin.unit
    grade_key = req.grade or twin.active_grade
    if grade_key not in unit.grades_by_key:
        raise HTTPException(422, f"Unknown grade '{grade_key}' for {unit.key}")
    grade = unit.grades_by_key[grade_key]
    if req.target_mi is not None:
        grade = replace(grade, target_mi=req.target_mi)
    if req.target_density is not None:
        grade = replace(grade, target_density=req.target_density)

    frozen = None
    if req.freeze:
        frozen = {k: twin.setpoints[k] for k in req.freeze if k in twin.setpoints}

    result = optimize_setpoints(unit, grade, baseline_setpoints=twin.setpoints,
                                weights=req.weights, frozen=frozen,
                                corrector=twin.corrector())

    applied = False
    if req.apply and result.within_spec:
        twin.set_setpoints(result.setpoints)
        record_audit("apc", "optimize_apply", {"unit": unit.key, "grade": grade_key,
                                               "setpoints": result.setpoints})
        applied = True

    out = result.as_dict()
    out["applied"] = applied
    return out
