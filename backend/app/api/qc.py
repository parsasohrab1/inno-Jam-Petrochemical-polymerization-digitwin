"""Quality control & improvement API (کنترل و بهبود کیفیت محصول)."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from app.plant import UNITS
from app.services import qc

router = APIRouter(prefix="/qc")


def _unit(unit: str | None) -> str | None:
    if unit and unit not in UNITS:
        raise HTTPException(404, f"Unknown unit '{unit}'")
    return unit


@router.get("/overview")
def overview(unit: str | None = None) -> dict:
    unit = _unit(unit)
    out = qc.overview(unit)
    out["grade_matrix"] = qc.grade_matrix(unit)
    out["current_lots"] = [qc.current_lot(u) for u in ([unit] if unit else UNITS)]
    return out


@router.get("/grade-matrix")
def grade_matrix(unit: str | None = None) -> dict:
    return {"rows": qc.grade_matrix(_unit(unit))}


@router.get("/control-chart")
def control_chart(unit: str, grade: str, metric: str = Query("mfr", pattern="^(mfr|density)$"),
                  n: int = Query(40, ge=10, le=120)) -> dict:
    _unit(unit)
    if grade not in UNITS[unit].grades_by_key:
        raise HTTPException(404, f"Unknown grade '{grade}' for {unit}")
    return qc.control_chart(unit, grade, metric, n)


@router.get("/lots")
def lots(unit: str | None = None, grade: str | None = None, status: str | None = None,
         days: int = Query(30, ge=1, le=120), limit: int = Query(60, ge=1, le=300)) -> dict:
    rows = qc.list_lots(_unit(unit), grade, status, days, limit)
    return {"count": len(rows), "lots": rows,
            "summary": qc._fpy(qc.store.select(unit, grade, days, status))}


class Disposition(BaseModel):
    disposition: str
    by: str = "quality_manager"
    note: str | None = None


@router.put("/lots/{lot_id}/disposition")
def disposition(lot_id: str, req: Disposition) -> dict:
    try:
        return qc.set_disposition(lot_id, req.disposition, req.by, req.note)
    except KeyError:
        raise HTTPException(404, f"Unknown lot '{lot_id}'") from None
    except ValueError:
        raise HTTPException(422, f"Unknown disposition '{req.disposition}'") from None


@router.get("/pareto")
def pareto(unit: str | None = None, days: int = Query(90, ge=7, le=120)) -> dict:
    return qc.pareto(_unit(unit), days)


@router.get("/improvement")
def improvement(unit: str | None = None) -> dict:
    return qc.improvement_plan(_unit(unit))


@router.get("/lab-correlation")
def lab_correlation(unit: str | None = None, n: int = Query(60, ge=10, le=200)) -> dict:
    return qc.lab_correlation(_unit(unit), n)


@router.get("/ncr")
def ncr_list(status: str | None = None, unit: str | None = None) -> dict:
    rows = qc.list_ncrs(status, _unit(unit))
    by = {"open": 0, "investigating": 0, "closed": 0}
    for r in rows:
        by[r["status"]] = by.get(r["status"], 0) + 1
    return {"count": len(rows), "by_status": by, "ncrs": rows}


class NcrUpdate(BaseModel):
    status: str
    note: str | None = None
    by: str = "quality_engineer"


@router.patch("/ncr/{ncr_id}")
def ncr_update(ncr_id: int, req: NcrUpdate) -> dict:
    if req.status not in ("open", "investigating", "closed"):
        raise HTTPException(422, "status must be open|investigating|closed")
    try:
        return qc.update_ncr(ncr_id, req.status, req.note, req.by)
    except KeyError:
        raise HTTPException(404, f"NCR {ncr_id} not found") from None


class NcrCreate(BaseModel):
    unit: str
    grade: str = "-"
    title_fa: str
    description_fa: str = ""
    severity: str = "warning"
    owner_role: str = "operator"
    lot_id: str | None = None


@router.post("/ncr")
def ncr_create(req: NcrCreate) -> dict:
    _unit(req.unit)
    return qc.create_ncr(req.model_dump())


@router.post("/scan")
def scan() -> dict:
    return {"created": qc.scan_live()}
