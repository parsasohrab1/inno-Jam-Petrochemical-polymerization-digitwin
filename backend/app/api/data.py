"""Historian-style time-series queries, LIMS ingestion, model metrics, reports."""
from __future__ import annotations

from datetime import timedelta

from fastapi import APIRouter, HTTPException, Query

from app.db import (
    LabResult,
    ProcessData,
    QualityPrediction,
    record_audit,
    select,
    session_scope,
    utcnow,
)
from app.schemas import LabResultRequest
from app.services.digital_twin import engine

router = APIRouter()


@router.get("/data/{unit}/history")
def history(
    unit: str,
    tag: str = Query(..., description="e.g. reactor_temp_c, quality.mi"),
    minutes: int = Query(30, ge=1, le=1440),
) -> dict:
    since = utcnow() - timedelta(minutes=minutes)
    stmt = (
        select(ProcessData.ts, ProcessData.value)
        .where(ProcessData.unit == unit, ProcessData.tag == tag, ProcessData.ts >= since)
        .order_by(ProcessData.ts.asc())
    )
    with session_scope() as s:
        rows = s.execute(stmt).all()
    return {"unit": unit, "tag": tag, "minutes": minutes,
            "points": [{"ts": r[0], "value": r[1]} for r in rows]}


@router.get("/data/{unit}/predictions")
def predictions(unit: str, limit: int = Query(60, ge=1, le=500)) -> dict:
    stmt = (
        select(QualityPrediction)
        .where(QualityPrediction.unit == unit)
        .order_by(QualityPrediction.ts.desc())
        .limit(limit)
    )
    with session_scope() as s:
        rows = s.execute(stmt).scalars().all()
        return {
            "unit": unit,
            "points": [
                {"ts": r.ts, "horizon_min": r.horizon_min, "grade": r.product_grade,
                 "predicted_mi": r.predicted_mi, "predicted_density": r.predicted_density,
                 "predicted_mw": r.predicted_mw, "model_version": r.model_version}
                for r in reversed(rows)
            ],
        }


@router.post("/data/lab")
def ingest_lab(req: LabResultRequest) -> dict:
    try:
        twin = engine.get(req.unit)
    except KeyError:
        raise HTTPException(404, f"Unknown unit '{req.unit}'") from None
    if req.mi is None and req.density is None:
        raise HTTPException(422, "Provide mi and/or density")
    ts = req.ts or utcnow()
    with session_scope() as s:
        s.add(LabResult(ts=ts, unit=req.unit, mi=req.mi, density=req.density,
                        source=req.source))
    status = twin.observe_lab(req.mi, req.density)
    record_audit("lims", "lab_result", {"unit": req.unit, "mi": req.mi,
                                        "density": req.density})
    return {"unit": req.unit, "accepted": True, "hybrid_corrector": status}


@router.get("/models/{unit}/soft-sensor")
def soft_sensor_metrics(unit: str) -> dict:
    try:
        twin = engine.get(unit)
    except KeyError:
        raise HTTPException(404, f"Unknown unit '{unit}'") from None
    ss = twin.soft_sensor
    return {
        "unit": unit,
        "n_components": ss.n_components,
        "features": ["reactor_temp", "h2_ratio", "comonomer_ratio",
                     "catalyst_feed", "monomer_conc"],
        "metrics": ss.metrics.as_dict() if ss.metrics else None,
        "hybrid": twin.hybrid.status,
    }


@router.get("/reports/{unit}/quality")
def quality_report(
    unit: str,
    period: str = Query("daily", pattern="^(daily|weekly|monthly)$"),
) -> dict:
    try:
        twin = engine.get(unit)
    except KeyError:
        raise HTTPException(404, f"Unknown unit '{unit}'") from None
    minutes = {"daily": 1440, "weekly": 10080, "monthly": 43200}[period]
    since = utcnow() - timedelta(minutes=minutes)
    with session_scope() as s:
        mi_rows = s.execute(
            select(ProcessData.value).where(
                ProcessData.unit == unit, ProcessData.tag == "quality.mi",
                ProcessData.ts >= since)
        ).scalars().all()
        dens_rows = s.execute(
            select(ProcessData.value).where(
                ProcessData.unit == unit, ProcessData.tag == "quality.density",
                ProcessData.ts >= since)
        ).scalars().all()

    def _stats(vals: list[float]) -> dict:
        if not vals:
            return {"n": 0}
        import statistics as st
        return {"n": len(vals), "mean": round(st.fmean(vals), 4),
                "min": round(min(vals), 4), "max": round(max(vals), 4),
                "stdev": round(st.pstdev(vals), 4) if len(vals) > 1 else 0.0}

    grade = twin.unit.grades_by_key[twin.active_grade]
    mi_stats = _stats(list(mi_rows))
    off_spec = sum(1 for v in mi_rows if abs(v - grade.target_mi) > grade.mi_tol)
    return {
        "unit": unit, "period": period, "grade": twin.active_grade,
        "generated_at": utcnow(),
        "targets": {"mi": grade.target_mi, "density": grade.target_density},
        "mi": mi_stats, "density": _stats(list(dens_rows)),
        "off_spec_samples": off_spec,
        "on_spec_pct": round(100.0 * (1 - off_spec / max(len(mi_rows), 1)), 2),
    }
