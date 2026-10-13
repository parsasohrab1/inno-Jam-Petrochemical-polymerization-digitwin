"""Operational decision-support / recommendation engine (تصمیم‌یار و توصیه‌گر).

Fuses the live quality index, anomaly state, energy position and market margin
into a ranked list of operational recommendations, each with an expected impact,
a confidence, and a machine-actionable payload (apply setpoints / run optimiser /
dispatch notification). Also provides a pre-execution "scenario guard" that
simulates a proposed move on the twin before it is applied to the real plant.
"""
from __future__ import annotations

from app.plant import UNITS
from app.services import live_metrics
from app.services._cache import cached
from app.services.digital_twin import engine
from app.services.optimizer import optimize_setpoints


def _fa_dir(delta: float) -> str:
    return "افزایش" if delta > 0 else "کاهش"


def cheap_setpoint_opt(unit, grade, setpoints: dict, corrector=None, n_lab: int = 0):
    """Fast (2-start) setpoint optimum, memoised ~25 s — used by the advisor,
    the RTO overview and the monitoring rollup so they stay interactive.
    ``corrector`` is the LIMS-calibrated hybrid correction (see UnitTwin.corrector)."""
    key = (f"opt:{unit.key}:{grade.key}:{n_lab}:"
           + ":".join(f"{k}={round(v, 4)}" for k, v in sorted(setpoints.items())))
    return cached(key, 25.0, lambda: optimize_setpoints(
        unit, grade, baseline_setpoints=setpoints, multistart=2, maxiter=50,
        corrector=corrector))


def recommendations(unit_key: str) -> dict:
    return cached(f"advisor:{unit_key}", 15.0, lambda: _recommendations(unit_key))


def _recommendations(unit_key: str) -> dict:
    twin = engine.get(unit_key)
    unit = UNITS[unit_key]
    snap = twin.snapshot
    qi = live_metrics.quality_index(unit_key, snap)
    energy = live_metrics.energy_report(unit_key, snap)
    an = snap.get("anomaly", {})
    grade = unit.grades_by_key[twin.active_grade]

    recs: list[dict] = []

    # 1) quality correction via the setpoint optimiser
    opt = cheap_setpoint_opt(unit, grade, twin.setpoints, twin.corrector(), twin.lab_samples())
    moves = []
    for mv in unit.manipulated:
        cur = twin.setpoints.get(mv.key, mv.default)
        new = opt.setpoints.get(mv.key, cur)
        if abs(new - cur) > 1e-4 * max(abs(cur), 1.0):
            moves.append({
                "key": mv.key, "label": mv.label, "unit": mv.unit,
                "from": round(cur, 5), "to": round(new, 5),
                "direction_fa": _fa_dir(new - cur),
                "text_fa": f"{_fa_dir(new - cur)} «{mv.label}» از {cur:.4g} به {new:.4g} {mv.unit}",
            })
    if moves and (qi["status"] != "green" or opt.economic_margin_delta_usd_h > 5):
        recs.append({
            "id": "quality_setpoints",
            "priority": 1 if qi["status"] == "red" else 2,
            "category": "quality",
            "title_fa": "اصلاح نقاط تنظیم برای بازگردانی کیفیت به هدف",
            "detail_fa": "؛ ".join(m["text_fa"] for m in moves),
            "expected_impact_fa": (
                f"کاهش خطای کیفیت به کمتر از تلورانس؛ اثر اقتصادی حدود "
                f"{opt.economic_margin_delta_usd_h:+.0f} دلار بر ساعت"),
            "confidence": 0.8 if opt.within_spec else 0.55,
            "action": {"type": "apply_setpoints", "unit": unit_key, "setpoints": opt.setpoints},
            "moves": moves,
        })

    # 2) anomaly stabilisation
    if an.get("severity") in ("warning", "critical"):
        contrib = an.get("contributions", {})
        top = max(contrib, key=contrib.get) if contrib else "-"
        recs.append({
            "id": "stabilise",
            "priority": 0,
            "category": "process",
            "title_fa": "تثبیت فرایند پیش از هرگونه تغییر گرید یا نرخ",
            "detail_fa": f"بیشترین سهم انحراف مربوط به «{top}» است؛ ابتدا این متغیر را پایدار کنید.",
            "expected_impact_fa": "کاهش ریسک تولید خارج از مشخصات و تریپ راکتور",
            "confidence": 0.7,
            "action": {"type": "run_optimizer", "unit": unit_key},
        })

    # 3) energy efficiency
    if energy["saving"]["pct"] < -3:
        recs.append({
            "id": "energy",
            "priority": 3,
            "category": "energy",
            "title_fa": "کاهش شدت انرژی با اجرای بهینه‌ساز بلادرنگ",
            "detail_fa": (
                f"هزینه انرژی {abs(energy['saving']['pct']):.1f}٪ بالاتر از خط پایه است "
                f"({abs(energy['saving']['irr_per_day']):,.0f} ریال در روز)."),
            "expected_impact_fa": f"صرفه‌جویی بالقوه تا {abs(energy['saving']['usd_per_day']):.0f} دلار در روز",
            "confidence": 0.6,
            "action": {"type": "run_multiobjective", "unit": unit_key,
                       "weights": {"energy_cost": 2.0}},
        })

    # 4) market / campaign
    try:
        from app.services.market import market
        mk = market.snapshot()
        mine = next((m for m in mk["margins"] if m["unit"] == unit_key), None)
        best = max(mk["margins"], key=lambda m: m["margin_usd_t"], default=None)
        if mine and best and best["unit"] == unit_key and best["grade"] != twin.active_grade:
            recs.append({
                "id": "campaign",
                "priority": 4,
                "category": "market",
                "title_fa": f"بررسی تغییر کمپین به گرید پرحاشیه {best['grade']}",
                "detail_fa": (
                    f"حاشیه گرید فعلی {mine['margin_usd_t']:.0f} و گرید {best['grade']} "
                    f"{best['margin_usd_t']:.0f} دلار بر تن."),
                "expected_impact_fa": (
                    f"افزایش حاشیه تا {best['margin_usd_t'] - mine['margin_usd_t']:.0f} دلار بر تن"),
                "confidence": 0.45,
                "action": {"type": "plan_transition", "unit": unit_key, "to_grade": best["grade"]},
            })
    except Exception:
        pass

    recs.sort(key=lambda r: (r["priority"], -r["confidence"]))

    return {
        "unit": unit_key,
        "grade": twin.active_grade,
        "quality_index": qi,
        "context_fa": _context_line(qi, an, energy),
        "recommendations": recs,
        "data_driven_decisions": _decisions(unit_key, qi, energy, recs),
    }


def _context_line(qi: dict, an: dict, energy: dict) -> str:
    parts = [f"شاخص کیفیت {qi['index']} ({qi['status']})",
             f"ریسک خارج از مشخصات {qi['off_spec_risk_pct']}٪"]
    if an.get("severity") not in (None, "ok"):
        parts.append(f"ناهنجاری: {an.get('severity')}")
    parts.append(f"انحراف هزینه انرژی {energy['saving']['pct']:+.1f}٪")
    return " · ".join(parts)


def _decisions(unit_key: str, qi: dict, energy: dict, recs: list[dict]) -> list[dict]:
    out = []
    if qi["off_spec_risk_pct"] >= 25:
        out.append({
            "question_fa": "آیا محصول جاری را درجه‌یک اعلام کنیم؟",
            "recommendation_fa": "خیر — تا کاهش ریسک به زیر ۱۵٪، محصول به انبار درجه‌دو هدایت شود",
            "basis_fa": f"ریسک آماری خارج از مشخصات {qi['off_spec_risk_pct']}٪ بر پایه مدل هیبریدی",
        })
    if energy["saving"]["pct"] < -6:
        out.append({
            "question_fa": "کاهش نرخ تولید برای صرفه‌جویی انرژی توجیه دارد؟",
            "recommendation_fa": "اجرای بهینه‌ساز چندهدفه پیش از هر تصمیم؛ کاهش نرخ تنها اگر حاشیه سود منفی شود",
            "basis_fa": f"هزینه انرژی {abs(energy['saving']['usd_per_day']):.0f} دلار در روز بالاتر از هدف",
        })
    if not recs:
        out.append({
            "question_fa": "وضعیت فعلی نیازمند اقدام است؟",
            "recommendation_fa": "خیر — تمام شاخص‌ها در محدوده هدف؛ ادامه پایش",
            "basis_fa": "شاخص کیفیت سبز، بدون ناهنجاری فعال، هزینه انرژی نزدیک خط پایه",
        })
    return out


def scenario_guard(unit_key: str, changes: dict[str, float], horizon_min: int = 120) -> dict:
    """Pre-execution simulation of a proposed operating move (T-3 style)."""
    twin = engine.get(unit_key)
    unit = UNITS[unit_key]
    grade = unit.grades_by_key[twin.active_grade]
    wi = twin.what_if(changes, horizon_min)
    new_q = wi["new_quality"]

    z_mi = abs(new_q["mi"] - grade.target_mi) / max(grade.mi_tol, 1e-6)
    z_rho = abs(new_q["density"] - grade.target_density) / max(grade.density_tol, 1e-6)
    from app.services.optimizer import _coolable
    coolable = _coolable(unit, {**twin.setpoints, **changes},
                         wi["trajectory"][-1].get("monomer_conc", unit.reactor.M_feed))

    checks = [
        {"name_fa": "کیفیت MI در تلورانس", "ok": bool(z_mi <= 1),
         "detail_fa": f"{new_q['mi']:.3g} در برابر هدف {grade.target_mi}±{grade.mi_tol}"},
        {"name_fa": "دانسیته در تلورانس", "ok": bool(z_rho <= 1),
         "detail_fa": f"{new_q['density']:.4g} در برابر هدف {grade.target_density}±{grade.density_tol}"},
        {"name_fa": "قابلیت خنک‌کاری راکتور", "ok": bool(coolable > 0),
         "detail_fa": "ظرفیت خنک‌کاری ژاکت کافی است" if coolable > 0 else "ریسک عدم کنترل دما"},
        {"name_fa": "تغییر نرخ تولید", "ok": bool(abs(wi["delta"]["production_rate_tph"]) < 2.0),
         "detail_fa": f"Δ {wi['delta']['production_rate_tph']:+.2f} تن بر ساعت"},
    ]
    n_fail = sum(1 for c in checks if not c["ok"])
    verdict = "GO" if n_fail == 0 else "CAUTION" if n_fail == 1 else "NO-GO"
    verdict_fa = {"GO": "مجاز به اجرا", "CAUTION": "اجرا با احتیاط",
                  "NO-GO": "اجرا مجاز نیست"}[verdict]
    return {
        "unit": unit_key, "changes": changes, "horizon_min": horizon_min,
        "verdict": verdict, "verdict_fa": verdict_fa,
        "checks": checks,
        "base_quality": wi["base_quality"], "new_quality": new_q,
        "delta": wi["delta"], "trajectory": wi["trajectory"],
    }
