"""Polymer-quality optimisation workspace.

Everything the quality-focused dashboard needs for a chosen grade:

* spec-sheet compliance — primary (MFR, density) + secondary (flex modulus,
  tensile, Izod, ESCR, Vicat, haze) attributes scored against the data-sheet
* process capability — Cp / Cpk and predicted off-spec fraction from the recent
  MFR / density history
* quality giveaway — the $ value of running away from the spec centre
* optimise-for-grade — setpoint moves that pull every attribute into spec, with
  the predicted post-move compliance
"""
from __future__ import annotations

import math
import statistics
from datetime import timedelta

from app import grades
from app.catalog import ECON_BY_GRADE, FX_USD_IRR
from app.db import ProcessData, select, session_scope, utcnow
from app.plant import UNITS
from app.services import live_metrics
from app.services._cache import cached
from app.services.digital_twin import engine
from app.services.optimizer import optimize_setpoints

_SECONDARY = [
    ("flexural_modulus_mpa", "مدول خمشی", "MPa", "band"),
    ("tensile_yield_mpa", "تنش تسلیم کششی", "MPa", "band"),
    ("izod_impact_kj_m2", "مقاومت ضربه ایزود", "kJ/m²", "min"),
    ("escr_f50_h", "مقاومت ترک تنشی (ESCR F50)", "h", "min"),
    ("vicat_c", "نقطه نرمی ویکات", "°C", "band"),
    ("haze_pct", "کدورت فیلم", "%", "max"),
]


def _live_quality(unit_key: str) -> dict:
    twin = engine.get(unit_key)
    snap = twin.snapshot
    hy = snap.get("hybrid", {})
    qn = snap.get("quality_now", {})
    return {
        "mfr": hy.get("mi", qn.get("mi", 0.0)),
        "density": hy.get("density", qn.get("density", 0.0)),
        "mw": qn.get("mw", 1.0e5),
        "pdi": qn.get("pdi", UNITS[unit_key].reactor.base_pdi),
        "comonomer_wt": qn.get("comonomer_wt_pct", 0.0),
    }


def _score_primary(name, label, unit, value, target, tol) -> dict:
    dev = value - target
    z = dev / tol if tol else 0.0
    status = "green" if abs(z) <= 1 else "orange" if abs(z) <= 1.6 else "red"
    return {"key": name, "label_fa": label, "unit": unit, "value": round(value, 3),
            "target": target, "tol": tol, "low": round(target - tol, 3),
            "high": round(target + tol, 3), "deviation": round(dev, 3),
            "sigma": round(z, 2), "status": status, "kind": "band"}


def _score_secondary(key, label, unit, kind, value, target) -> dict:
    if kind == "min":
        ratio = value / target if target else 1.0
        status = "green" if ratio >= 0.97 else "orange" if ratio >= 0.85 else "red"
    elif kind == "max":
        ratio = value / target if target else 1.0
        status = "green" if ratio <= 1.05 else "orange" if ratio <= 1.2 else "red"
    else:  # band +/-15%
        ratio = value / target if target else 1.0
        status = "green" if abs(ratio - 1) <= 0.12 else "orange" if abs(ratio - 1) <= 0.22 else "red"
    return {"key": key, "label_fa": label, "unit": unit, "value": round(value, 1),
            "target": round(target, 1), "ratio": round(ratio, 3), "status": status,
            "kind": kind}


def _compliance_from_quality(sheet, q: dict) -> dict:
    props = grades.estimate_properties(sheet.process, sheet.family_fa, q["mfr"],
                                       q["density"], q["comonomer_wt"], q["mw"])
    attrs = [
        _score_primary("mfr", "شاخص جریان مذاب (MFR)", "g/10min", q["mfr"],
                       sheet.mfr_target, sheet.mfr_tol),
        _score_primary("density", "دانسیته", "kg/m³", q["density"],
                       sheet.density_target, sheet.density_tol),
    ]
    for key, label, unit, kind in _SECONDARY:
        attrs.append(_score_secondary(key, label, unit, kind, props[key],
                                      sheet.props_target[key]))
    rank = {"green": 0, "orange": 1, "red": 2}
    worst = max(rank[a["status"]] for a in attrs)
    n_ok = sum(1 for a in attrs if a["status"] == "green")
    index = round(100.0 * (n_ok + 0.5 * sum(1 for a in attrs if a["status"] == "orange"))
                  / len(attrs), 1)
    return {
        "attributes": attrs,
        "props": props,
        "in_spec": worst == 0,
        "overall_status": {0: "green", 1: "orange", 2: "red"}[worst],
        "compliance_index": index,
        "n_attributes": len(attrs),
        "n_in_spec": n_ok,
    }


def compliance(unit_key: str, grade_key: str) -> dict:
    sheet = grades.sheet(grade_key)
    if sheet is None:
        raise KeyError(grade_key)
    q = _live_quality(unit_key)
    body = _compliance_from_quality(sheet, q)
    return {"unit": unit_key, "grade": grade_key, "sheet": sheet.as_dict(),
            "live_quality": {k: round(v, 3) for k, v in q.items()}, **body}


# --------------------------------------------------------------------------- #
#  Process capability (Cp / Cpk)                                               #
# --------------------------------------------------------------------------- #
def capability(unit_key: str, grade_key: str, minutes: int = 180) -> dict:
    sheet = grades.sheet(grade_key)
    if sheet is None:
        raise KeyError(grade_key)
    since = utcnow() - timedelta(minutes=minutes)
    with session_scope() as s:
        mi = list(s.execute(select(ProcessData.value).where(
            ProcessData.unit == unit_key, ProcessData.tag == "quality.mi",
            ProcessData.ts >= since)).scalars())
        dn = list(s.execute(select(ProcessData.value).where(
            ProcessData.unit == unit_key, ProcessData.tag == "quality.density",
            ProcessData.ts >= since)).scalars())

    def _cap(vals, target, tol):
        if len(vals) < 8:
            return {"n": len(vals), "cp": None, "cpk": None, "off_spec_pct": None}
        mu, sd = statistics.fmean(vals), statistics.pstdev(vals)
        sd = max(sd, 1e-9)
        usl, lsl = target + tol, target - tol
        cp = (usl - lsl) / (6 * sd)
        cpk = min(usl - mu, mu - lsl) / (3 * sd)
        # normal-tail off-spec estimate
        off = (1 - 0.5 * (1 + math.erf((usl - mu) / (sd * math.sqrt(2))))) \
            + 0.5 * (1 + math.erf((lsl - mu) / (sd * math.sqrt(2))))
        return {"n": len(vals), "mean": round(mu, 4), "stdev": round(sd, 4),
                "cp": round(cp, 2), "cpk": round(cpk, 2),
                "off_spec_pct": round(max(off, 0) * 100, 2)}

    cap_mfr = _cap(mi, sheet.mfr_target, sheet.mfr_tol)
    cap_dn = _cap(dn, sheet.density_target, sheet.density_tol)
    active = engine.get(unit_key).active_grade
    mismatch = active != grade_key
    return {
        "unit": unit_key, "grade": grade_key, "window_min": minutes,
        "active_grade": active,
        "grade_mismatch": mismatch,
        "mfr": cap_mfr,
        "density": cap_dn,
        "verdict_fa": (
            f"داده‌های تاریخی مربوط به تولید گرید «{active}» است؛ برای سنجش توانمندی فرآیند، "
            "ابتدا این گرید را فعال و بهینه‌سازی کنید."
            if mismatch else _cpk_verdict(cap_mfr.get("cpk"), cap_dn.get("cpk"))),
    }


def _cpk_verdict(a, b) -> str:
    vals = [v for v in (a, b) if v is not None]
    if not vals:
        return "داده کافی برای محاسبه توانمندی فرآیند وجود ندارد"
    m = min(vals)
    if m >= 1.33:
        return "فرآیند توانمند (Cpk ≥ ۱٫۳۳)"
    if m >= 1.0:
        return "فرآیند مرزی؛ نیازمند پایش نزدیک (۱ ≤ Cpk < ۱٫۳۳)"
    return "فرآیند ناتوان؛ ریسک بالای تولید خارج از مشخصات (Cpk < ۱)"


# --------------------------------------------------------------------------- #
#  Quality giveaway                                                            #
# --------------------------------------------------------------------------- #
def giveaway(unit_key: str, grade_key: str) -> dict:
    sheet = grades.sheet(grade_key)
    if sheet is None:
        raise KeyError(grade_key)
    q = _live_quality(unit_key)
    twin = engine.get(unit_key)
    prod = float(twin.snapshot.get("tags", {}).get("production_rate_tph", 0.0))
    if twin.active_grade != grade_key:
        return {
            "unit": unit_key, "grade": grade_key, "grade_mismatch": True,
            "density_offset": round(q["density"] - sheet.density_target, 2),
            "mfr_offset": round(q["mfr"] - sheet.mfr_target, 3),
            "value_at_risk_pct": 0.0, "usd_per_hour": 0.0, "usd_per_day": 0.0,
            "irr_per_day": 0.0,
            "note_fa": "این گرید در حال حاضر فعال نیست؛ محاسبه اتلاف ارزش پس از فعال‌سازی و تولید گرید معتبر است.",
        }
    econ = ECON_BY_GRADE.get((unit_key, grade_key))
    price = econ.base_price_usd_t if econ else 1200.0

    # density giveaway: running denser than needed wastes stiffness/no benefit;
    # running lighter risks downgrade. Treat |dev|/tol as fractional value at risk.
    # only deviation *beyond ~40% of tolerance* counts as giveaway/risk
    d_ex = max(0.0, abs(q["density"] - sheet.density_target) - 0.4 * sheet.density_tol)
    m_ex = max(0.0, abs(q["mfr"] - sheet.mfr_target) - 0.4 * sheet.mfr_tol)
    d_gap = d_ex / max(sheet.density_target, 1.0)
    m_gap = m_ex / max(sheet.mfr_target, 1e-3)
    # blended "quality value at risk" — small % of product value
    var_pct = min(0.045, 1.4 * d_gap + 0.05 * m_gap)
    usd_h = var_pct * price * prod
    return {
        "unit": unit_key, "grade": grade_key,
        "density_offset": round(q["density"] - sheet.density_target, 2),
        "mfr_offset": round(q["mfr"] - sheet.mfr_target, 3),
        "value_at_risk_pct": round(var_pct * 100, 2),
        "usd_per_hour": round(usd_h, 1),
        "usd_per_day": round(usd_h * 24, 0),
        "irr_per_day": round(usd_h * 24 * FX_USD_IRR, 0),
        "grade_mismatch": False,
        "note_fa": ("انحراف کیفی ناچیز؛ اتلاف ارزش قابل صرف‌نظر" if var_pct < 0.005
                    else "انحراف از مرکز مشخصات موجب اتلاف ارزش/ریسک درجه‌بندی نزولی است"),
    }


# --------------------------------------------------------------------------- #
#  Optimise for grade                                                          #
# --------------------------------------------------------------------------- #
def optimize_for_grade(unit_key: str, grade_key: str) -> dict:
    unit = UNITS[unit_key]
    if grade_key not in unit.grades_by_key:
        raise KeyError(grade_key)
    grade = unit.grades_by_key[grade_key]
    sheet = grades.sheet(grade_key)
    twin = engine.get(unit_key)

    opt = cached(
        f"qopt:{unit_key}:{grade_key}:{twin.lab_samples()}", 30.0,
        lambda: optimize_setpoints(unit, grade, baseline_setpoints=twin.setpoints,
                                   weights={"move": 0.0, "econ": 0.0},
                                   multistart=4, maxiter=90, corrector=twin.corrector()))
    before = _compliance_from_quality(sheet, _live_quality(unit_key))

    pq = opt.predicted_quality
    after_q = {
        "mfr": pq["mi"], "density": pq["density"], "mw": pq["mw"],
        "pdi": pq.get("pdi", unit.reactor.base_pdi),
        "comonomer_wt": pq.get("comonomer_wt_pct", 0.0),
    }
    after = _compliance_from_quality(sheet, after_q)

    moves = []
    for mv in unit.manipulated:
        cur = twin.setpoints.get(mv.key, mv.default)
        new = opt.setpoints.get(mv.key, cur)
        if abs(new - cur) > 1e-4 * max(abs(cur), 1.0):
            moves.append({
                "key": mv.key, "label": mv.label, "unit": mv.unit,
                "current": round(cur, 5), "recommended": round(new, 5),
                "delta": round(new - cur, 5),
                "direction_fa": "افزایش" if new > cur else "کاهش",
            })
    return {
        "unit": unit_key, "grade": grade_key,
        "within_spec_after": opt.within_spec,
        "economic_margin_delta_usd_h": opt.economic_margin_delta_usd_h,
        "moves": moves,
        "compliance_before": before,
        "compliance_after": after,
        "predicted_quality": {k: round(v, 3) for k, v in after_q.items()},
        "apply_action": {"type": "apply_setpoints", "unit": unit_key,
                         "setpoints": opt.setpoints},
        "recommendation_fa": (
            "نقاط تنظیم پیشنهادی همه مشخصات را در محدوده هدف قرار می‌دهد."
            if after["in_spec"] else
            "بهترین حالت دست‌یافتنی؛ برخی مشخصات ثانویه خارج از محدوده باقی می‌مانند "
            "و ممکن است نیازمند تغییر خوراک کومونومر یا کاتالیست باشد."),
    }


def workspace(unit_key: str, grade_key: str | None = None) -> dict:
    """One call powering the quality-optimisation view."""
    twin = engine.get(unit_key)
    grade_key = grade_key or twin.active_grade
    snap = twin.snapshot
    return cached(
        f"qws:{unit_key}:{grade_key}:{snap.get('ts')}", 8.0,
        lambda: {
            "unit": unit_key,
            "grade": grade_key,
            "grades": [s for s in grades.catalog(unit_key=unit_key)],
            "compliance": compliance(unit_key, grade_key),
            "capability": capability(unit_key, grade_key),
            "giveaway": giveaway(unit_key, grade_key),
            "quality_index": live_metrics.quality_index(unit_key, snap),
        })
