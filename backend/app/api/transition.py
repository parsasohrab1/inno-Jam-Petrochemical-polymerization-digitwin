"""Grade-transition optimization endpoint (protected IP zone, disclosure JAM-DT-001).

Returns HTTP 403 when the protected capability is not loaded (no DT_IPVAULT_KEY).
"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app import proprietary
from app.db import record_audit
from app.services.digital_twin import engine

router = APIRouter()


class TransitionRequest(BaseModel):
    unit: str
    from_grade: str | None = None
    to_grade: str
    window_min: int = Field(180, ge=30, le=480)
    apply: bool = False


@router.get("/transition/status")
def transition_status() -> dict:
    return proprietary.status()


@router.post("/transition/optimize")
def optimize_transition(req: TransitionRequest) -> dict:
    if not proprietary.AVAILABLE:
        raise HTTPException(
            403,
            detail={
                "error": "protected_capability_locked",
                "message": "Grade-transition optimizer (JAM-DT-001) is not loaded. "
                           "Set DT_IPVAULT_KEY with an authorised passphrase.",
                "status": proprietary.status(),
            },
        )
    try:
        twin = engine.get(req.unit)
    except KeyError:
        raise HTTPException(404, f"Unknown unit '{req.unit}'") from None

    unit = twin.unit
    from_key = req.from_grade or twin.active_grade
    if from_key not in unit.grades_by_key:
        raise HTTPException(422, f"Unknown grade '{from_key}'")
    if req.to_grade not in unit.grades_by_key:
        raise HTTPException(422, f"Unknown grade '{req.to_grade}'")
    from_grade = unit.grades_by_key[from_key]
    to_grade = unit.grades_by_key[req.to_grade]

    residual_std = {
        t: max(c.status["residual_std"], 1e-6)
        for t, c in twin.hybrid.correctors.items()
    }
    result = proprietary.optimize_grade_transition(
        unit, from_grade, to_grade,
        state0=twin.state, start_setpoints=twin.setpoints,
        window_min=req.window_min, hybrid=twin.hybrid, residual_std=residual_std,
    )
    out = result.as_dict()

    applied = False
    if req.apply and out["dispatch"]["auto_dispatchable"]:
        twin.set_setpoints(result.final_setpoints)
        twin.set_active_grade(req.to_grade)
        record_audit("apc", "transition_apply",
                     {"unit": unit.key, "to_grade": req.to_grade,
                      "setpoints": result.final_setpoints})
        applied = True
    out["applied"] = applied
    return out
