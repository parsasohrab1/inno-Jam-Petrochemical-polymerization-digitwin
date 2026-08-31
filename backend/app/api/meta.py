"""Unit metadata, live snapshot and setpoint / grade control endpoints."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app.db import record_audit, utcnow
from app.plant import UNITS
from app.schemas import (
    GradeModel,
    ManipulatedVarModel,
    SetpointUpdateRequest,
    SnapshotResponse,
    UnitModel,
)
from app.services.digital_twin import engine

router = APIRouter()


def _unit_model(key: str) -> UnitModel:
    unit = UNITS[key]
    twin = engine.get(key)
    return UnitModel(
        key=unit.key, label=unit.label, process=unit.process, catalyst=unit.catalyst,
        manipulated=[ManipulatedVarModel(**vars(m)) for m in unit.manipulated],
        grades=[GradeModel(**vars(g)) for g in unit.grades],
        current_setpoints=twin.setpoints,
        active_grade=twin.active_grade,
    )


@router.get("/units", response_model=list[UnitModel])
def list_units() -> list[UnitModel]:
    return [_unit_model(k) for k in UNITS]


@router.get("/units/{unit}", response_model=UnitModel)
def get_unit_meta(unit: str) -> UnitModel:
    if unit not in UNITS:
        raise HTTPException(404, f"Unknown unit '{unit}'")
    return _unit_model(unit)


@router.get("/units/{unit}/snapshot", response_model=SnapshotResponse)
def get_snapshot(unit: str) -> SnapshotResponse:
    try:
        twin = engine.get(unit)
    except KeyError:
        raise HTTPException(404, f"Unknown unit '{unit}'") from None
    snap = dict(twin.snapshot)
    snap["ts"] = snap.get("ts") or utcnow()
    return SnapshotResponse(**snap)


@router.put("/units/{unit}/setpoints", response_model=UnitModel)
def update_setpoints(unit: str, req: SetpointUpdateRequest) -> UnitModel:
    try:
        twin = engine.get(unit)
    except KeyError:
        raise HTTPException(404, f"Unknown unit '{unit}'") from None
    unknown = set(req.setpoints) - {m.key for m in twin.unit.manipulated}
    if unknown:
        raise HTTPException(422, f"Unknown setpoints: {sorted(unknown)}")
    twin.set_setpoints(req.setpoints)
    record_audit(req.actor, "setpoint_update",
                 {"unit": unit, "setpoints": req.setpoints, "reason": req.reason})
    return _unit_model(unit)


@router.put("/units/{unit}/grade/{grade}", response_model=UnitModel)
def set_grade(unit: str, grade: str) -> UnitModel:
    try:
        twin = engine.get(unit)
        twin.set_active_grade(grade)
    except KeyError:
        raise HTTPException(404, f"Unknown unit/grade '{unit}/{grade}'") from None
    record_audit("production_manager", "grade_change", {"unit": unit, "grade": grade})
    return _unit_model(unit)


@router.post("/units/{unit}/disturbance")
def inject_disturbance(unit: str, payload: dict) -> dict:
    """Test hook (scenario T-1/T-2): inject a jacket-temp bias or catalyst fouling."""
    try:
        twin = engine.get(unit)
    except KeyError:
        raise HTTPException(404, f"Unknown unit '{unit}'") from None
    allowed = {"jacket_temp_bias", "catalyst_activity_factor", "monomer_feed_factor"}
    kw = {k: float(v) for k, v in payload.items() if k in allowed}
    if not kw:
        raise HTTPException(422, f"Provide one of {sorted(allowed)}")
    state = twin.inject_disturbance(**kw)
    record_audit("test", "disturbance_injected", {"unit": unit, **kw})
    return {"unit": unit, "disturbances": state}


@router.delete("/units/{unit}/disturbance")
def clear_disturbance(unit: str) -> dict:
    try:
        twin = engine.get(unit)
    except KeyError:
        raise HTTPException(404, f"Unknown unit '{unit}'") from None
    twin.clear_disturbances()
    return {"unit": unit, "disturbances": {}}
