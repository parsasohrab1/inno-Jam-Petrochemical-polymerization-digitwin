"""Polymer-quality optimisation API — grade catalogue, spec compliance,
process capability, giveaway and optimise-for-grade."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query

from app import grades
from app.db import record_audit
from app.plant import UNITS
from app.services import quality
from app.services.digital_twin import engine

router = APIRouter()


def _twin_or_404(unit: str):
    try:
        return engine.get(unit)
    except KeyError:
        raise HTTPException(404, f"Unknown unit '{unit}'") from None


@router.get("/grades")
def grade_catalog(unit: str | None = None, process: str | None = None,
                  family: str | None = None) -> dict:
    rows = grades.catalog(unit_key=unit, process=process, family=family)
    families = sorted({r["family_fa"] for r in grades.catalog()})
    return {"count": len(rows), "families": families, "grades": rows}


@router.get("/grades/{grade_key}")
def grade_sheet(grade_key: str) -> dict:
    s = grades.sheet(grade_key)
    if s is None:
        raise HTTPException(404, f"Unknown grade '{grade_key}'")
    return s.as_dict()


@router.get("/units/{unit}/quality/workspace")
def quality_workspace(unit: str, grade: str | None = None) -> dict:
    _twin_or_404(unit)
    try:
        return quality.workspace(unit, grade)
    except KeyError as e:
        raise HTTPException(404, f"Unknown grade {e}") from None


@router.get("/units/{unit}/quality/compliance")
def quality_compliance(unit: str, grade: str | None = None) -> dict:
    twin = _twin_or_404(unit)
    try:
        return quality.compliance(unit, grade or twin.active_grade)
    except KeyError as e:
        raise HTTPException(404, f"Unknown grade {e}") from None


@router.get("/units/{unit}/quality/capability")
def quality_capability(unit: str, grade: str | None = None,
                       minutes: int = Query(180, ge=15, le=1440)) -> dict:
    twin = _twin_or_404(unit)
    try:
        return quality.capability(unit, grade or twin.active_grade, minutes)
    except KeyError as e:
        raise HTTPException(404, f"Unknown grade {e}") from None


@router.get("/units/{unit}/quality/giveaway")
def quality_giveaway(unit: str, grade: str | None = None) -> dict:
    twin = _twin_or_404(unit)
    try:
        return quality.giveaway(unit, grade or twin.active_grade)
    except KeyError as e:
        raise HTTPException(404, f"Unknown grade {e}") from None


@router.post("/units/{unit}/quality/optimize")
def quality_optimize(unit: str, payload: dict | None = None) -> dict:
    twin = _twin_or_404(unit)
    payload = payload or {}
    grade = payload.get("grade") or twin.active_grade
    apply = bool(payload.get("apply"))
    try:
        result = quality.optimize_for_grade(unit, grade)
    except KeyError as e:
        raise HTTPException(404, f"Unknown grade {e}") from None
    if apply:
        twin.set_setpoints(result["apply_action"]["setpoints"])
        record_audit("quality_engineer", "quality_optimize_apply",
                     {"unit": unit, "grade": grade,
                      "setpoints": result["apply_action"]["setpoints"]})
        result["applied"] = True
    return result


@router.put("/units/{unit}/quality/grade/{grade}")
def set_quality_grade(unit: str, grade: str) -> dict:
    twin = _twin_or_404(unit)
    if grade not in UNITS[unit].grades_by_key:
        raise HTTPException(404, f"Unknown grade '{grade}' for {unit}")
    twin.set_active_grade(grade)
    record_audit("production_manager", "grade_change", {"unit": unit, "grade": grade})
    return {"unit": unit, "active_grade": grade, "sheet": grades.sheet(grade).as_dict()}
