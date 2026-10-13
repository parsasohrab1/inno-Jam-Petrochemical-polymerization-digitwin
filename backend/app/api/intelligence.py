"""Process-intelligence API: real-time monitoring & optimisation overviews,
multi-objective optimiser, operational advisor and pre-execution scenario guard.
"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.db import record_audit
from app.plant import UNITS
from app.services import advisor, live_metrics
from app.services._cache import cached
from app.services.advisor import cheap_setpoint_opt
from app.services.digital_twin import engine
from app.services.moo import optimize as moo_optimize
from app.services.optimizer import optimize_setpoints

router = APIRouter()


def _twin_or_404(unit: str):
    try:
        return engine.get(unit)
    except KeyError:
        raise HTTPException(404, f"Unknown unit '{unit}'") from None


# --------------------------------------------------------------------------- #
#  Real-time monitoring overview                                               #
# --------------------------------------------------------------------------- #
@router.get("/units/{unit}/monitoring")
def monitoring(unit: str) -> dict:
    twin = _twin_or_404(unit)
    snap = twin.snapshot
    sensors = live_metrics.sensor_readings(unit, snap)
    counts = {"green": 0, "orange": 0, "red": 0}
    for s in sensors:
        counts[s["status"]] += 1
    qi = live_metrics.quality_index(unit, snap)
    energy = live_metrics.energy_report(unit, snap)
    tags = snap.get("tags", {})
    return {
        "unit": unit, "grade": twin.active_grade,
        "updated": snap.get("ts"),
        "headline_kpis": [
            {"key": "quality_index", "label_fa": "شاخص کیفیت لحظه‌ای", "value": qi["index"],
             "unit": "", "status": qi["status"]},
            {"key": "off_spec_risk", "label_fa": "ریسک خارج از مشخصات", "value": qi["off_spec_risk_pct"],
             "unit": "%", "status": "red" if qi["off_spec_risk_pct"] > 25 else
             "orange" if qi["off_spec_risk_pct"] > 12 else "green"},
            {"key": "production", "label_fa": "نرخ تولید", "value": round(tags.get("production_rate_tph", 0), 2),
             "unit": "t/h", "status": "green"},
            {"key": "energy_dev", "label_fa": "انحراف هزینه انرژی", "value": energy["saving"]["pct"],
             "unit": "%", "status": "green" if energy["saving"]["pct"] > -3 else
             "orange" if energy["saving"]["pct"] > -8 else "red"},
            {"key": "reactor_temp", "label_fa": "دمای راکتور", "value": round(tags.get("reactor_temp_c", 0), 1),
             "unit": "°C", "status": "green"},
        ],
        "sensor_health": counts,
        "anomaly": snap.get("anomaly", {}),
        "quality_index": qi,
        "recommendation_count": (
            counts["red"] + counts["orange"]
            + (1 if snap.get("anomaly", {}).get("severity") in ("warning", "critical") else 0)
            + (1 if energy["saving"]["pct"] < -3 else 0)
        ),
        "guidance_fa": [
            "پایش پیوسته وضعیت سه‌رنگ سنسورها و شاخص کیفیت لحظه‌ای",
            "بررسی روند ۳۰ دقیقه‌ای پیش‌بینی کیفیت پیش از هر تغییر عملیاتی",
            "در صورت نارنجی شدن هر شاخص، اجرای توصیه‌گر عملیاتی و ثبت اقدام",
        ],
    }


# --------------------------------------------------------------------------- #
#  Real-time optimisation (RTO) overview                                       #
# --------------------------------------------------------------------------- #
@router.get("/units/{unit}/rto")
def rto_overview(unit: str) -> dict:
    twin = _twin_or_404(unit)
    unit_obj = UNITS[unit]
    grade = unit_obj.grades_by_key[twin.active_grade]
    opt = cheap_setpoint_opt(unit_obj, grade, twin.setpoints, twin.corrector(), twin.lab_samples())
    moves = []
    for mv in unit_obj.manipulated:
        cur = twin.setpoints.get(mv.key, mv.default)
        new = opt.setpoints.get(mv.key, cur)
        moves.append({"key": mv.key, "label": mv.label, "unit": mv.unit,
                      "current": round(cur, 5), "recommended": round(new, 5),
                      "delta": round(new - cur, 5)})
    energy = live_metrics.energy_report(unit, twin.snapshot)
    return {
        "unit": unit, "grade": twin.active_grade,
        "status": "advisory",  # advisory | closed-loop
        "cycle_seconds": 60,
        "objective_fa": "کمینه‌سازی خطای کیفیت با حداقل جابجایی و بیشینه حاشیه اقتصادی",
        "within_spec": opt.within_spec,
        "moves": moves,
        "economic_margin_delta_usd_h": opt.economic_margin_delta_usd_h,
        "energy_saving": energy["saving"],
        "predicted_quality": opt.predicted_quality,
        "baseline_quality": opt.baseline_quality,
        "apply_action": {"type": "apply_setpoints", "unit": unit, "setpoints": opt.setpoints},
        "suggestions_fa": [
            "اجرای حلقه بهینه‌سازی هر ۶۰ ثانیه در حالت مشاوره‌ای و ثبت پذیرش اپراتور",
            "فعال‌سازی تدریجی حالت حلقه‌بسته (ارسال مستقیم به APC) پس از دو هفته اعتبارسنجی",
            "استفاده از بهینه‌ساز چندهدفه برای تعادل کیفیت/انرژی/تولید هنگام تغییر شرایط بازار",
            "کالیبراسیون هفتگی مدل با داده LIMS برای کاهش خطای پیش‌بینی",
        ],
    }


# --------------------------------------------------------------------------- #
#  Multi-objective optimiser                                                   #
# --------------------------------------------------------------------------- #
class MooRequest(BaseModel):
    unit: str
    grade: str | None = None
    weights: dict[str, float] | None = None
    n_samples: int = Field(280, ge=100, le=600)
    apply: bool = False


@router.post("/optimize/multiobjective")
def multiobjective(req: MooRequest) -> dict:
    twin = _twin_or_404(req.unit)
    unit_obj = UNITS[req.unit]
    grade_key = req.grade or twin.active_grade
    if grade_key not in unit_obj.grades_by_key:
        raise HTTPException(422, f"Unknown grade '{grade_key}'")
    grade = unit_obj.grades_by_key[grade_key]
    wkey = ":".join(f"{k}={v}" for k, v in sorted((req.weights or {}).items()))
    result = cached(
        f"moo:{req.unit}:{grade_key}:{req.n_samples}:{wkey}", 20.0,
        lambda: moo_optimize(unit_obj, grade, twin.setpoints, weights=req.weights,
                             n_samples=req.n_samples))
    if req.apply and "knee" in result:
        twin.set_setpoints(result["knee"]["setpoints"])
        record_audit("operator", "moo_apply",
                     {"unit": req.unit, "setpoints": result["knee"]["setpoints"]})
        result["applied"] = True
    return result


# --------------------------------------------------------------------------- #
#  Operational advisor / decision support                                      #
# --------------------------------------------------------------------------- #
@router.get("/units/{unit}/advisor")
def get_advisor(unit: str) -> dict:
    _twin_or_404(unit)
    return advisor.recommendations(unit)


class ScenarioGuardRequest(BaseModel):
    changes: dict[str, float]
    horizon_min: int = Field(120, ge=5, le=240)


@router.post("/units/{unit}/scenario-guard")
def scenario_guard(unit: str, req: ScenarioGuardRequest) -> dict:
    _twin_or_404(unit)
    unknown = set(req.changes) - {m.key for m in UNITS[unit].manipulated}
    if unknown:
        raise HTTPException(422, f"Unknown setpoints: {sorted(unknown)}")
    return advisor.scenario_guard(unit, req.changes, req.horizon_min)


class ApplyRecommendationRequest(BaseModel):
    action: dict
    actor: str = "operator"


@router.post("/units/{unit}/apply-recommendation")
def apply_recommendation(unit: str, req: ApplyRecommendationRequest) -> dict:
    twin = _twin_or_404(unit)
    action = req.action
    kind = action.get("type")
    if kind == "apply_setpoints":
        sp = action.get("setpoints", {})
        twin.set_setpoints(sp)
        record_audit(req.actor, "advisor_apply_setpoints", {"unit": unit, "setpoints": sp})
        return {"applied": True, "setpoints": twin.setpoints}
    if kind == "run_optimizer":
        grade = twin.unit.grades_by_key[twin.active_grade]
        res = optimize_setpoints(twin.unit, grade, baseline_setpoints=twin.setpoints,
                                 corrector=twin.corrector())
        return {"applied": False, "optimizer": res.as_dict()}
    if kind == "run_multiobjective":
        grade = twin.unit.grades_by_key[twin.active_grade]
        return {"applied": False,
                "multiobjective": moo_optimize(twin.unit, grade, twin.setpoints,
                                               weights=action.get("weights"))}
    if kind in ("plan_transition", "dispatch_notification"):
        return {"applied": False, "note": "handled by the dedicated endpoint",
                "action": action}
    raise HTTPException(422, f"Unknown action type '{kind}'")
