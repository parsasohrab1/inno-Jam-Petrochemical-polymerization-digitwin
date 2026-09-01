"""Extended monitoring API: sensors (gauges), 3D machinery, energy, process data,
live quality index and quality forecast."""
from __future__ import annotations

from datetime import timedelta

from fastapi import APIRouter, HTTPException, Query

from app.catalog import SENSOR_CATEGORIES
from app.db import AuditLog, ProcessData, select, session_scope, utcnow
from app.plant import UNITS
from app.services import live_metrics
from app.services.digital_twin import engine

router = APIRouter()


def _twin_or_404(unit: str):
    try:
        return engine.get(unit)
    except KeyError:
        raise HTTPException(404, f"Unknown unit '{unit}'") from None


@router.get("/audit")
def audit_log(limit: int = Query(100, ge=1, le=1000)) -> dict:
    with session_scope() as s:
        rows = s.execute(
            select(AuditLog).order_by(AuditLog.ts.desc()).limit(limit)
        ).scalars().all()
        return {"entries": [
            {"ts": r.ts, "actor": r.actor, "action": r.action, "detail": r.detail}
            for r in rows
        ]}


@router.get("/sensors/catalog")
def sensor_catalog() -> dict:
    return {"categories": SENSOR_CATEGORIES}


@router.get("/sensors")
def all_sensors() -> dict:
    data = {}
    for key in UNITS:
        twin = engine.get(key)
        data[key] = live_metrics.sensor_readings(key, twin.snapshot)
    return {"categories": SENSOR_CATEGORIES, "units": data}


@router.get("/units/{unit}/sensors")
def unit_sensors(unit: str, category: str | None = None) -> dict:
    twin = _twin_or_404(unit)
    rows = live_metrics.sensor_readings(unit, twin.snapshot)
    if category:
        rows = [r for r in rows if r["category"] == category]
    counts = {"green": 0, "orange": 0, "red": 0}
    for r in rows:
        counts[r["status"]] += 1
    return {"unit": unit, "categories": SENSOR_CATEGORIES, "counts": counts, "sensors": rows}


@router.get("/equipment")
def equipment_all() -> dict:
    out = {}
    for key in UNITS:
        twin = engine.get(key)
        out[key] = live_metrics.equipment_health(key, twin.snapshot)
    return {"units": out}


@router.get("/units/{unit}/equipment")
def unit_equipment(unit: str) -> dict:
    twin = _twin_or_404(unit)
    return {"unit": unit, "equipment": live_metrics.equipment_health(unit, twin.snapshot)}


@router.get("/units/{unit}/energy")
def unit_energy(unit: str) -> dict:
    twin = _twin_or_404(unit)
    return live_metrics.energy_report(unit, twin.snapshot)


@router.get("/energy")
def plant_energy() -> dict:
    units = []
    tot_usd = tot_base = tot_co2 = 0.0
    for key in UNITS:
        twin = engine.get(key)
        r = live_metrics.energy_report(key, twin.snapshot)
        units.append(r)
        tot_usd += r["total_cost_usd_per_hour"]
        tot_base += r["baseline_cost_usd_per_hour"]
        tot_co2 += r["co2_kg_per_hour"]
    saving = live_metrics._saving_block(tot_base - tot_usd, tot_base)
    return {
        "units": units,
        "plant": {
            "total_cost_usd_per_hour": round(tot_usd, 2),
            "baseline_cost_usd_per_hour": round(tot_base, 2),
            "co2_kg_per_hour": round(tot_co2, 1),
            "co2_t_per_year": round(tot_co2 * 8760 / 1000, 0),
            "saving": saving,
        },
    }


@router.get("/units/{unit}/quality-index")
def quality_index(unit: str) -> dict:
    twin = _twin_or_404(unit)
    return live_metrics.quality_index(unit, twin.snapshot)


@router.get("/units/{unit}/quality-forecast")
def quality_forecast(unit: str, horizon: int = Query(60, ge=5, le=240)) -> dict:
    """Real-time forward prediction of polymer quality specs + off-spec risk."""
    twin = _twin_or_404(unit)
    pred = twin.predict(horizon)
    grade = twin.unit.grades_by_key[twin.active_grade]
    qf = pred["hybrid_quality_final"]
    mi = qf.get("mi", pred["quality_final"]["mi"])
    density = qf.get("density", pred["quality_final"]["density"])
    z_mi = abs(mi - grade.target_mi) / max(grade.mi_tol, 1e-6)
    z_rho = abs(density - grade.target_density) / max(grade.density_tol, 1e-6)
    risk = 1 - (1 - live_metrics._tail_prob((mi - grade.target_mi) / max(grade.mi_tol, 1e-6), 0.3)) * \
        (1 - live_metrics._tail_prob((density - grade.target_density) / max(grade.density_tol, 1e-6), 0.3))
    return {
        "unit": unit, "grade": twin.active_grade, "horizon_min": horizon,
        "now": live_metrics.quality_index(unit, twin.snapshot),
        "forecast": {
            "mi": round(mi, 3), "density": round(density, 2),
            "mw": pred["quality_final"]["mw"], "pdi": pred["quality_final"]["pdi"],
            "within_spec": z_mi <= 1 and z_rho <= 1,
            "off_spec_risk_pct": round(100 * risk, 1),
        },
        "trajectory": [
            {"t_min": p["t_min"], "mi": p.get("mi_hybrid", p["mi"]),
             "density": p.get("density_hybrid", p["density"])}
            for p in pred["trajectory"]
        ],
        "targets": {"mi": grade.target_mi, "mi_tol": grade.mi_tol,
                    "density": grade.target_density, "density_tol": grade.density_tol},
        "model_version": pred["model_version"],
    }


_PROCESS_GROUPS = {
    "reactor": ("راکتور پلیمریزاسیون", ["reactor_temp", "reactor_pressure", "bed_level",
                                        "jacket_temp", "monomer_conc", "conversion",
                                        "space_time_yield"]),
    "quality": ("کیفیت برخط", ["mi_online", "density_online", "mw_online", "pdi_online",
                               "comonomer_online", "bulk_density", "xrf_ash"]),
    "rotating": ("تجهیزات دوار", ["k301_vibration", "k301_bearing_temp",
                                  "ex601_motor_current", "p701_seal_pressure"]),
    "utilities": ("یوتیلیتی و انرژی", ["power_draw", "hp_steam", "cooling_water_dt",
                                       "fuel_gas", "nitrogen", "specific_energy"]),
    "safety": ("ایمنی", ["hc_gas_detector", "h2_area", "flare_stack", "stack_nox"]),
}


@router.get("/units/{unit}/process-data")
def process_data(unit: str) -> dict:
    twin = _twin_or_404(unit)
    readings = {r["key"]: r for r in live_metrics.sensor_readings(unit, twin.snapshot)}
    groups = []
    for gk, (label, keys) in _PROCESS_GROUPS.items():
        groups.append({
            "key": gk, "label_fa": label,
            "tags": [readings[k] for k in keys if k in readings],
        })
    sp = {mv.key: {"label": mv.label, "unit": mv.unit,
                   "value": twin.setpoints.get(mv.key, mv.default),
                   "lo": mv.lo, "hi": mv.hi}
          for mv in twin.unit.manipulated}
    return {"unit": unit, "groups": groups, "setpoints": sp,
            "model_version": twin.snapshot.get("model_version")}


_TS_TAGS = ["reactor_temp_c", "reactor_pressure_bar", "jacket_temp_c", "monomer_conc",
            "production_rate_tph", "conversion", "bed_level_pct", "space_time_yield",
            "quality.mi", "quality.density"]
_TS_LABEL = {
    "reactor_temp_c": "دمای راکتور (°C)", "reactor_pressure_bar": "فشار راکتور (bar)",
    "jacket_temp_c": "دمای ژاکت (°C)", "monomer_conc": "غلظت مونومر (mol/m³)",
    "production_rate_tph": "نرخ تولید (t/h)", "conversion": "تبدیل",
    "bed_level_pct": "سطح بستر (%)", "space_time_yield": "بازده فضایی-زمانی",
    "quality.mi": "MI (g/10min)", "quality.density": "دانسیته (kg/m³)",
}


@router.get("/units/{unit}/process-timeseries")
def process_timeseries(unit: str, minutes: int = Query(60, ge=5, le=1440)) -> dict:
    """Merged, minute-bucketed history of the core process tags + per-tag stats."""
    _twin_or_404(unit)
    since = utcnow() - timedelta(minutes=minutes)
    with session_scope() as s:
        rows = s.execute(
            select(ProcessData.ts, ProcessData.tag, ProcessData.value)
            .where(ProcessData.unit == unit, ProcessData.ts >= since,
                   ProcessData.tag.in_(_TS_TAGS))
            .order_by(ProcessData.ts.asc())
        ).all()

    buckets: dict[str, dict] = {}
    raw: dict[str, list[float]] = {t: [] for t in _TS_TAGS}
    for ts, tag, val in rows:
        key = ts.replace(second=0, microsecond=0).isoformat()
        b = buckets.setdefault(key, {"t": ts.strftime("%H:%M")})
        b.setdefault(tag, []).append(val)
        raw[tag].append(val)
    series = []
    for _, b in sorted(buckets.items()):
        pt = {"t": b["t"]}
        for tag in _TS_TAGS:
            if tag in b and b[tag]:
                pt[tag] = round(sum(b[tag]) / len(b[tag]), 4)
        series.append(pt)

    import statistics as st
    stats = []
    for tag in _TS_TAGS:
        v = raw[tag]
        if not v:
            continue
        stats.append({
            "tag": tag, "label_fa": _TS_LABEL.get(tag, tag), "n": len(v),
            "last": round(v[-1], 4), "mean": round(st.fmean(v), 4),
            "min": round(min(v), 4), "max": round(max(v), 4),
            "stdev": round(st.pstdev(v), 5) if len(v) > 1 else 0.0,
        })
    return {"unit": unit, "minutes": minutes, "tags": _TS_TAGS, "labels": _TS_LABEL,
            "series": series, "stats": stats}


@router.get("/units/{unit}/data-catalog")
def data_catalog(unit: str, minutes: int = Query(60, ge=5, le=1440)) -> dict:
    """'تب داده' — inventory of everything the platform stores for this unit."""
    _twin_or_404(unit)
    since = utcnow() - timedelta(minutes=minutes)
    with session_scope() as s:
        tags = s.execute(
            select(ProcessData.tag).where(ProcessData.unit == unit,
                                          ProcessData.ts >= since).distinct()
        ).scalars().all()
        n_rows = s.execute(
            select(ProcessData.id).where(ProcessData.unit == unit, ProcessData.ts >= since)
        ).scalars().all()
    return {
        "unit": unit, "window_minutes": minutes,
        "datasets": [
            {"name": "process_data", "label_fa": "سری‌زمانی فرایندی", "tags": sorted(tags),
             "rows_in_window": len(n_rows)},
            {"name": "quality_predictions", "label_fa": "پیش‌بینی‌های کیفیت", "endpoint":
             f"/api/v1/data/{unit}/predictions"},
            {"name": "lab_results", "label_fa": "نتایج آزمایشگاه (LIMS)", "endpoint":
             "/api/v1/data/lab"},
            {"name": "anomaly_events", "label_fa": "رویدادهای ناهنجاری", "endpoint":
             f"/api/v1/anomaly/events?unit={unit}"},
            {"name": "notifications", "label_fa": "اعلان‌ها", "endpoint": "/api/v1/notifications"},
            {"name": "audit_log", "label_fa": "گزارش ممیزی", "endpoint": "/api/v1/audit"},
        ],
    }
