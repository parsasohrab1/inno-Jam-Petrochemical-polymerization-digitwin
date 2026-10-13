"""Product quality control & quality improvement (کنترل و بهبود کیفیت محصول).

The dashboard's centre of gravity. Everything here is about *the polymer that
actually left the line*:

* **Lots** — 12-hour production lots with LIMS results (MFR, density) and the
  derived secondary properties, classified Prime / Downgrade / Off-spec against
  the grade data-sheet, with a disposition (release / blend / reprocess / hold).
* **SPC** — individuals control charts (centre line, ±3σ̂ from the moving range,
  spec limits) with the Western-Electric run rules, and Cp/Cpk per grade.
* **First-pass quality (FPY)** and **cost of poor quality (COPQ)**.
* **Non-conformance / CAPA** records with root-cause factors and actions.
* **Improvement programme** — Pareto of causes, baseline-vs-current KPIs and a
  ranked action list with estimated savings.

History is *synthetic but internally consistent*: 90 days of campaigns over every
production grade (all 35), with grade transitions, slow drift, catalyst-batch
shifts and rare excursions, and a steady improvement trend (the optimiser being
adopted). The live twin supplies the current-lot projection.
"""
from __future__ import annotations

import random
import statistics as st
from datetime import datetime, timedelta, timezone

from app import grades
from app.catalog import ECON_BY_GRADE, FX_USD_IRR
from app.db import NonConformance, record_audit, select, session_scope, utcnow
from app.plant import UNITS

LOT_HOURS = 12
HISTORY_DAYS = 90
FPY_TARGET, CPK_TARGET, OFFSPEC_TARGET = 97.0, 1.33, 1.0
DOWNGRADE_DISCOUNT, OFFSPEC_LOSS = 0.14, 0.38     # revenue lost per tonne

CAUSES = {
    "h2_ratio": "نوسان نسبت هیدروژن/مونومر",
    "catalyst": "افت یا تغییر فعالیت کاتالیست",
    "temperature": "نوسان دمای راکتور",
    "comonomer": "خطای نسبت کومونومر",
    "transition": "تغییر گرید (دوره گذار)",
    "feed_purity": "ناخالصی خوراک",
    "lab_error": "خطای نمونه‌برداری/آزمایشگاه",
}
CAUSE_ACTION = {
    "h2_ratio": ("بهبود کنترل نسبت H₂/مونومر و فعال‌سازی بهینه‌ساز MFR",
                 "تنظیم مجدد حلقه کنترل جریان هیدروژن؛ استفاده از بهینه‌ساز کیفیت پیش از هر تغییر گرید"),
    "catalyst": ("پایش فعالیت کاتالیست و جبران خودکار تغذیه",
                 "ثبت دسته کاتالیست در LIMS؛ جبران تغذیه بر مبنای تصحیح‌گر هیبرید"),
    "temperature": ("بهینه‌سازی حلقه دمای ژاکت/راکتور",
                    "بازتنظیم PID دمای راکتور و بررسی گرفتگی ژاکت"),
    "comonomer": ("اصلاح دقت اندازه‌گیری و نسبت‌دهی کومونومر",
                  "کالیبراسیون فلومتر کومونومر و افزودن حسگر NIR برخط"),
    "transition": ("اجرای بهینه‌ساز مسیر گذار گرید (JAM-DT-001)",
                   "حداقل‌سازی تولید خارج از مشخصات هنگام گذار با مسیر نقطه‌تنظیم بهینه"),
    "feed_purity": ("کنترل ناخالصی‌های خوراک (CO، H₂O، O₂)",
                    "بررسی بستر جاذب و آنالیز برخط ناخالصی ورودی"),
    "lab_error": ("بهبود تکرارپذیری آزمایشگاه (MSA)",
                  "مطالعه R&R و استانداردسازی نمونه‌برداری"),
}
STATUS_FA = {"prime": "درجه یک", "downgrade": "درجه دو", "offspec": "خارج از مشخصات"}
PROP_FA = {"flexural_modulus_mpa": "مدول خمشی", "tensile_yield_mpa": "تنش تسلیم",
           "izod_impact_kj_m2": "مقاومت ضربه ایزود", "escr_f50_h": "ESCR",
           "vicat_c": "نقطه نرمی ویکات", "haze_pct": "کدورت"}
DISP_FA = {"release": "ترخیص", "hold": "نگهداری/قرنطینه", "blend": "اختلاط",
           "reprocess": "بازفرآوری", "sell_downgrade": "فروش به‌عنوان درجه دو"}


def _price(unit_key: str, grade_key: str) -> float:
    e = ECON_BY_GRADE.get((unit_key, grade_key))
    return e.base_price_usd_t * (1 + e.premium_pct) if e else 1250.0


# --------------------------------------------------------------------------- #
#  Synthetic 90-day production history                                        #
# --------------------------------------------------------------------------- #
class QCStore:
    def __init__(self, seed: int = 2026) -> None:
        self.rng = random.Random(seed)
        self.lots: list[dict] = []
        self.overrides: dict[str, dict] = {}
        self._seq = 0
        self._build()

    # ---- generation ---------------------------------------------------- #
    def _build(self) -> None:
        end = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
        start = end - timedelta(days=HISTORY_DAYS)
        nominal_tph = {"PP-1": 5.2, "HDPE-1": 7.2, "LLDPE-1": 5.0}
        for uk, unit in UNITS.items():
            t = start
            prev_grade = None
            drift_m = drift_d = 0.0
            keys = [g.key for g in unit.grades]
            order = keys[:]
            self.rng.shuffle(order)
            ci = 0
            while t < end:
                gk = order[ci % len(order)]
                ci += 1
                g = unit.grades_by_key[gk]
                n_lots = self.rng.randint(4, 10)
                for li in range(n_lots):
                    if t >= end:
                        break
                    frac = (t - start).total_seconds() / (end - start).total_seconds()
                    transition = (li == 0 and prev_grade is not None and prev_grade != gk)
                    lot = self._lot(uk, g, t, frac, transition, nominal_tph[uk],
                                    (drift_m, drift_d))
                    drift_m, drift_d = lot.pop("_drift")
                    self.lots.append(lot)
                    t += timedelta(hours=LOT_HOURS)
                prev_grade = gk
        self.lots.sort(key=lambda x: x["end_ts"])

    def _lot(self, uk, g, t0, frac, transition, tph, drift) -> dict:
        rng = self.rng
        sheet = grades.sheet(g.key)
        # improvement trend: variability and bias shrink as the optimiser is adopted
        sd_f = (0.34 - 0.13 * frac) * rng.uniform(0.85, 1.2)
        bias_f = (0.22 - 0.14 * frac) * rng.choice((-1, 1))
        dm = 0.5 * drift[0] + rng.gauss(0, 0.45)
        dd = 0.5 * drift[1] + rng.gauss(0, 0.45)
        cause = None
        mfr_dev = (bias_f * 0.6 + sd_f * dm) * g.mi_tol
        den_dev = (bias_f * 0.6 + sd_f * dd) * g.density_tol
        # rare process excursions
        r = rng.random()
        if transition and rng.random() < 0.34 - 0.22 * frac:
            cause = "transition"
            mfr_dev += rng.choice((-1, 1)) * rng.uniform(1.2, 2.6) * g.mi_tol
            den_dev += rng.choice((-1, 1)) * rng.uniform(0.5, 1.9) * g.density_tol
        elif r < 0.03 * (1.15 - frac):
            cause = rng.choice(["h2_ratio", "catalyst", "temperature", "comonomer",
                                "feed_purity"])
            if cause in ("h2_ratio", "catalyst", "feed_purity"):
                mfr_dev += rng.choice((-1, 1)) * rng.uniform(1.3, 3.2) * g.mi_tol
            if cause in ("temperature", "comonomer", "catalyst"):
                den_dev += rng.choice((-1, 1)) * rng.uniform(1.2, 2.8) * g.density_tol
        mfr_true = max(g.target_mi + mfr_dev, 1e-3)
        den_true = g.target_density + den_dev
        mfr_lab = max(mfr_true * (1 + rng.gauss(0, 0.012)), 1e-3)
        den_lab = den_true + rng.gauss(0, 0.10)
        # model (twin) prediction of the same lot, for lab-vs-predicted analysis
        mfr_pred = mfr_true * (1 + rng.gauss(0, 0.035 - 0.015 * frac))
        den_pred = den_true + rng.gauss(0, 0.32 - 0.12 * frac)

        z_m = abs(mfr_lab - g.target_mi) / g.mi_tol
        z_d = abs(den_lab - g.target_density) / g.density_tol
        zmax = max(z_m, z_d)
        mw = 1.0e5 * (3.0 / max(mfr_lab, 0.05)) ** 0.25
        props = grades.estimate_properties(
            sheet.process, sheet.family_fa, mfr_lab, den_lab,
            max(0.0, (958.0 - den_lab) * 0.25) if sheet.process != "PP" else
            (3.5 if "رندوم" in sheet.family_fa else 9.0 if "ضربه" in sheet.family_fa else 0.0),
            mw)
        sec_red = []
        for k, tgt in sheet.props_target.items():
            if k in ("gloss",):
                continue
            ratio = props[k] / tgt if tgt else 1.0
            if k in ("izod_impact_kj_m2", "escr_f50_h"):
                bad = ratio < 0.72
            elif k == "haze_pct":
                bad = ratio > 1.4
            else:
                bad = abs(ratio - 1) > 0.30
            if bad:
                sec_red.append(k)
        if zmax <= 1.0 and not sec_red:
            status = "prime"
        elif zmax <= 1.6:
            status = "downgrade"
        else:
            status = "offspec"
        if status != "prime" and cause is None:
            if z_m >= z_d:
                cause = rng.choices(["h2_ratio", "catalyst", "lab_error", "feed_purity"],
                                    [0.5, 0.25, 0.15, 0.10])[0]
            else:
                cause = rng.choices(["temperature", "comonomer", "catalyst", "lab_error"],
                                    [0.40, 0.35, 0.15, 0.10])[0]
        reasons = []
        if z_m > 1:
            reasons.append(f"MFR {mfr_lab:.3g} خارج از {g.target_mi}±{g.mi_tol}")
        if z_d > 1:
            reasons.append(f"دانسیته {den_lab:.1f} خارج از {g.target_density}±{g.density_tol}")
        for k in sec_red:
            reasons.append(f"مشخصه {PROP_FA.get(k, k)} خارج از باند")
        tonnes = tph * LOT_HOURS * 0.98 * rng.uniform(0.97, 1.03)
        self._seq += 1
        lot_id = f"L{uk.split('-')[0]}-{self._seq:05d}"
        disp = {"prime": "release", "downgrade": "sell_downgrade"}.get(
            status, rng.choice(["blend", "reprocess", "reprocess"]))
        return {
            "id": lot_id, "unit": uk, "grade": g.key,
            "start_ts": t0.isoformat(), "end_ts": (t0 + timedelta(hours=LOT_HOURS)).isoformat(),
            "tonnes": round(tonnes, 1), "transition": transition,
            "mfr_lab": round(mfr_lab, 4), "density_lab": round(den_lab, 2),
            "mfr_pred": round(mfr_pred, 4), "density_pred": round(den_pred, 2),
            "mfr_target": g.target_mi, "mfr_tol": g.mi_tol,
            "density_target": g.target_density, "density_tol": g.density_tol,
            "z_mfr": round(z_m, 2), "z_density": round(z_d, 2),
            "secondary": props, "secondary_bad": sec_red,
            "status": status, "cause": cause, "reasons": reasons,
            "disposition": disp, "price_usd_t": round(_price(uk, g.key), 0),
            "_drift": (dm, dd),
        }

    # ---- helpers ------------------------------------------------------- #
    def _view(self, lot: dict) -> dict:
        ov = self.overrides.get(lot["id"])
        d = {**lot}
        if ov:
            d["disposition"] = ov["disposition"]
            d["disposition_by"] = ov.get("by")
            d["disposition_note"] = ov.get("note")
        d["status_fa"] = STATUS_FA[lot["status"]]
        d["disposition_fa"] = DISP_FA.get(d["disposition"], d["disposition"])
        d["cause_fa"] = CAUSES.get(lot["cause"]) if lot["cause"] else None
        return d

    def select(self, unit: str | None = None, grade: str | None = None,
               days: int | None = None, status: str | None = None) -> list[dict]:
        cutoff = None
        if days:
            cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
        out = []
        for lot in self.lots:
            if unit and lot["unit"] != unit:
                continue
            if grade and lot["grade"] != grade:
                continue
            if status and lot["status"] != status:
                continue
            if cutoff and lot["end_ts"] < cutoff:
                continue
            out.append(lot)
        return out


store = QCStore()


# --------------------------------------------------------------------------- #
#  Analytics                                                                   #
# --------------------------------------------------------------------------- #
def _fpy(lots: list[dict]) -> dict:
    tot = sum(lot["tonnes"] for lot in lots) or 1e-9
    by = {"prime": 0.0, "downgrade": 0.0, "offspec": 0.0}
    for lot in lots:
        by[lot["status"]] += lot["tonnes"]
    return {
        "lots": len(lots), "tonnes": round(tot, 1),
        "prime_t": round(by["prime"], 1), "downgrade_t": round(by["downgrade"], 1),
        "offspec_t": round(by["offspec"], 1),
        "fpy_pct": round(100 * by["prime"] / tot, 2),
        "downgrade_pct": round(100 * by["downgrade"] / tot, 2),
        "offspec_pct": round(100 * by["offspec"] / tot, 2),
    }


def _copq(lots: list[dict]) -> dict:
    usd = 0.0
    for lot in lots:
        loss = {"prime": 0.0, "downgrade": DOWNGRADE_DISCOUNT, "offspec": OFFSPEC_LOSS}[lot["status"]]
        usd += loss * lot["price_usd_t"] * lot["tonnes"]
    return {"usd": round(usd, 0), "irr": round(usd * FX_USD_IRR, 0)}


def _cap(vals: list[float], target: float, tol: float) -> dict:
    if len(vals) < 6:
        return {"n": len(vals), "cp": None, "cpk": None}
    mu, sd = st.fmean(vals), max(st.pstdev(vals), 1e-9)
    return {"n": len(vals), "mean": round(mu, 4), "sd": round(sd, 5),
            "cp": round(2 * tol / (6 * sd), 2),
            "cpk": round(min(target + tol - mu, mu - (target - tol)) / (3 * sd), 2)}


def overview(unit: str | None = None) -> dict:
    last30 = store.select(unit, days=30)
    first30 = [lot for lot in store.select(unit) if
               lot["end_ts"] <= (datetime.now(timezone.utc) - timedelta(days=HISTORY_DAYS - 30)).isoformat()]
    cur, base = _fpy(last30), _fpy(first30)
    cur_c, base_c = _copq(last30), _copq(first30)
    # weekly FPY trend (13 weeks)
    weeks = []
    now = datetime.now(timezone.utc)
    for w in range(12, -1, -1):
        a, b = now - timedelta(days=7 * (w + 1)), now - timedelta(days=7 * w)
        lots = [lot for lot in store.select(unit) if a.isoformat() < lot["end_ts"] <= b.isoformat()]
        f = _fpy(lots)
        weeks.append({"week": f"هفته {13 - w}", "fpy_pct": f["fpy_pct"],
                      "offspec_pct": f["offspec_pct"], "downgrade_pct": f["downgrade_pct"],
                      "copq_usd": _copq(lots)["usd"]})
    # Cpk — mean over grades produced in the last 30 days (same basis as the grade matrix)
    active = {lot["grade"] for lot in last30}
    cpks = [r["cpk"] for r in grade_matrix(unit) if r["grade"] in active and r.get("cpk") is not None]
    cpk_now = round(st.fmean(cpks), 2) if cpks else 0.0
    with session_scope() as s:
        ncrs = s.execute(select(NonConformance)).scalars().all()
        open_n = sum(1 for n in ncrs if n.status != "closed" and (not unit or n.unit == unit))
        crit_n = sum(1 for n in ncrs if n.status != "closed" and n.severity == "critical"
                     and (not unit or n.unit == unit))
    return {
        "unit": unit, "window_days": 30,
        "current": cur, "baseline": base,
        "copq_30d": cur_c, "copq_baseline_30d": base_c,
        "copq_saved_30d_usd": round(base_c["usd"] - cur_c["usd"], 0),
        "cpk_mean": cpk_now,
        "targets": {"fpy_pct": FPY_TARGET, "cpk": CPK_TARGET, "offspec_pct": OFFSPEC_TARGET},
        "weekly": weeks,
        "open_ncr": open_n, "critical_ncr": crit_n,
        "improvement": {
            "fpy_gain_pts": round(cur["fpy_pct"] - base["fpy_pct"], 2),
            "offspec_reduction_pct": round(
                100 * (base["offspec_pct"] - cur["offspec_pct"]) / max(base["offspec_pct"], 1e-9), 1),
        },
    }


def grade_matrix(unit: str | None = None) -> list[dict]:
    rows = []
    for uk, unit_obj in UNITS.items():
        if unit and uk != unit:
            continue
        for g in unit_obj.grades:
            ls = store.select(uk, g.key, days=HISTORY_DAYS)
            if len(ls) < 5:
                rows.append({"unit": uk, "grade": g.key, "label_fa": g.label, "lots": len(ls),
                             "status": "none"})
                continue
            f = _fpy(ls)
            recent = ls[-10:]                      # current state of the process
            f_recent = _fpy(recent)
            cm = _cap([lot["mfr_lab"] for lot in recent], g.target_mi, g.mi_tol)
            cd = _cap([lot["density_lab"] for lot in recent], g.target_density, g.density_tol)
            cpk = min([c for c in (cm["cpk"], cd["cpk"]) if c is not None], default=None)
            status = ("green" if f_recent["fpy_pct"] >= FPY_TARGET and (cpk or 0) >= CPK_TARGET
                      else "orange" if f_recent["fpy_pct"] >= 90 and (cpk or 0) >= 1.0 else "red")
            rows.append({"unit": uk, "grade": g.key, "label_fa": g.label, "lots": f["lots"],
                         "tonnes": f["tonnes"], "fpy_pct": f["fpy_pct"],
                         "offspec_pct": f["offspec_pct"], "downgrade_pct": f["downgrade_pct"],
                         "fpy_recent_pct": f_recent["fpy_pct"],
                         "cpk_mfr": cm["cpk"], "cpk_density": cd["cpk"], "cpk": cpk,
                         "status": status})
    return rows


def _we_rules(vals: list[float], cl: float, sigma: float) -> dict[int, list[str]]:
    """Western-Electric rules 1-4 on an individuals series. Returns {index: [rules]}."""
    flags: dict[int, list[str]] = {}
    z = [(v - cl) / sigma if sigma else 0.0 for v in vals]

    def add(i, r):
        flags.setdefault(i, []).append(r)
    for i, zi in enumerate(z):
        if abs(zi) > 3:
            add(i, "R1: بیرون از ۳σ")
        if i >= 2:
            w = z[i - 2:i + 1]
            if sum(1 for x in w if x > 2) >= 2 or sum(1 for x in w if x < -2) >= 2:
                add(i, "R2: ۲ از ۳ نقطه فراتر از ۲σ")
        if i >= 4:
            w = z[i - 4:i + 1]
            if sum(1 for x in w if x > 1) >= 4 or sum(1 for x in w if x < -1) >= 4:
                add(i, "R3: ۴ از ۵ نقطه فراتر از ۱σ")
        if i >= 7:
            w = z[i - 7:i + 1]
            if all(x > 0 for x in w) or all(x < 0 for x in w):
                add(i, "R4: ۸ نقطه متوالی یک‌طرف خط مرکزی")
    return flags


def control_chart(unit: str, grade: str, metric: str = "mfr", n: int = 40) -> dict:
    lots = store.select(unit, grade)[-n:]
    if not lots:
        return {"unit": unit, "grade": grade, "metric": metric, "points": []}
    key = "mfr_lab" if metric == "mfr" else "density_lab"
    tgt = lots[0]["mfr_target" if metric == "mfr" else "density_target"]
    tol = lots[0]["mfr_tol" if metric == "mfr" else "density_tol"]
    vals = [lot[key] for lot in lots]
    cl = st.fmean(vals)
    mr = [abs(vals[i] - vals[i - 1]) for i in range(1, len(vals))]
    sigma = (st.fmean(mr) / 1.128) if mr else 0.0
    flags = _we_rules(vals, cl, sigma)
    pts = []
    for i, lot in enumerate(lots):
        pts.append({"i": i + 1, "lot": lot["id"], "t": lot["end_ts"][5:16].replace("T", " "),
                    "value": round(vals[i], 4), "status": lot["status"],
                    "rules": flags.get(i, [])})
    cap = _cap(vals, tgt, tol)
    return {
        "unit": unit, "grade": grade, "metric": metric,
        "label_fa": "شاخص جریان مذاب (MFR)" if metric == "mfr" else "دانسیته",
        "unit_label": "g/10min" if metric == "mfr" else "kg/m³",
        "center": round(cl, 4), "sigma_hat": round(sigma, 5),
        "ucl": round(cl + 3 * sigma, 4), "lcl": round(cl - 3 * sigma, 4),
        "usl": round(tgt + tol, 4), "lsl": round(tgt - tol, 4), "target": tgt,
        "points": pts, "violations": sum(1 for p in pts if p["rules"]),
        "in_control": all(not p["rules"] for p in pts[-8:]),
        "capability": cap,
    }


def pareto(unit: str | None = None, days: int = 90) -> dict:
    bad = [lot for lot in store.select(unit, days=days) if lot["status"] != "prime"]
    by: dict[str, dict] = {}
    for lot in bad:
        k = lot["cause"] or "unknown"
        d = by.setdefault(k, {"cause": k, "cause_fa": CAUSES.get(k, "نامشخص"), "lots": 0,
                              "tonnes": 0.0, "copq_usd": 0.0, "offspec_lots": 0})
        d["lots"] += 1
        d["tonnes"] += lot["tonnes"]
        d["copq_usd"] += _copq([lot])["usd"]
        d["offspec_lots"] += 1 if lot["status"] == "offspec" else 0
    rows = sorted(by.values(), key=lambda r: -r["copq_usd"])
    tot = sum(r["copq_usd"] for r in rows) or 1e-9
    cum = 0.0
    for r in rows:
        r["tonnes"] = round(r["tonnes"], 1)
        r["copq_usd"] = round(r["copq_usd"], 0)
        r["share_pct"] = round(100 * r["copq_usd"] / tot, 1)
        cum += r["share_pct"]
        r["cum_pct"] = round(cum, 1)
    return {"unit": unit, "days": days, "rows": rows, "total_copq_usd": round(tot, 0),
            "total_copq_irr": round(tot * FX_USD_IRR, 0), "n_nonprime": len(bad)}


def improvement_plan(unit: str | None = None) -> dict:
    p = pareto(unit, 90)
    ov = overview(unit)
    annual = p["total_copq_usd"] * (365 / 90)
    actions = []
    for r in p["rows"][:5]:
        a = CAUSE_ACTION.get(r["cause"])
        if not a:
            continue
        saving = annual * r["share_pct"] / 100 * 0.6
        actions.append({
            "cause": r["cause"], "cause_fa": r["cause_fa"], "title_fa": a[0], "detail_fa": a[1],
            "share_pct": r["share_pct"],
            "est_saving_usd_year": round(saving, 0),
            "est_saving_irr_year": round(saving * FX_USD_IRR, 0),
            "effort": "کم" if r["cause"] in ("h2_ratio", "temperature", "transition") else "متوسط",
        })
    cur, base = ov["current"], ov["baseline"]
    kpis = [
        {"key": "fpy", "label_fa": "نرخ کیفیت تولید (FPY)", "unit": "%",
         "baseline": base["fpy_pct"], "current": cur["fpy_pct"], "target": FPY_TARGET,
         "higher_better": True},
        {"key": "offspec", "label_fa": "سهم محصول خارج از مشخصات", "unit": "%",
         "baseline": base["offspec_pct"], "current": cur["offspec_pct"], "target": OFFSPEC_TARGET,
         "higher_better": False},
        {"key": "cpk", "label_fa": "توانمندی فرآیند Cpk", "unit": "",
         "baseline": None, "current": ov["cpk_mean"], "target": CPK_TARGET, "higher_better": True},
        {"key": "copq", "label_fa": "هزینه کیفیت نامطلوب (ماهانه)", "unit": "$",
         "baseline": ov["copq_baseline_30d"]["usd"], "current": ov["copq_30d"]["usd"],
         "target": round(ov["copq_baseline_30d"]["usd"] * 0.3, 0), "higher_better": False},
    ]
    return {"unit": unit, "kpis": kpis, "actions": actions, "pareto": p,
            "annual_copq_usd": round(annual, 0),
            "annual_copq_irr": round(annual * FX_USD_IRR, 0)}


def lab_correlation(unit: str | None = None, n: int = 60) -> dict:
    lots = store.select(unit)[-n:]
    if not lots:
        return {"points": []}
    pts = [{"lot": lot["id"], "grade": lot["grade"], "mfr_lab": lot["mfr_lab"], "mfr_pred": lot["mfr_pred"],
            "den_lab": lot["density_lab"], "den_pred": lot["density_pred"]} for lot in lots]
    mape_m = st.fmean(abs(p["mfr_pred"] - p["mfr_lab"]) / max(p["mfr_lab"], 1e-6) for p in pts)
    mape_d = st.fmean(abs(p["den_pred"] - p["den_lab"]) / p["den_lab"] for p in pts)
    bias_m = st.fmean((p["mfr_pred"] - p["mfr_lab"]) / max(p["mfr_lab"], 1e-6) for p in pts)
    bias_d = st.fmean(p["den_pred"] - p["den_lab"] for p in pts)
    return {"n": len(pts), "points": pts,
            "mape_mfr_pct": round(100 * mape_m, 2), "mape_density_pct": round(100 * mape_d, 3),
            "bias_mfr_pct": round(100 * bias_m, 2), "bias_density": round(bias_d, 3)}


# --------------------------------------------------------------------------- #
#  Lots API helpers                                                            #
# --------------------------------------------------------------------------- #
def list_lots(unit=None, grade=None, status=None, days=30, limit=60) -> list[dict]:
    rows = store.select(unit, grade, days, status)[-limit:]
    return [store._view(lot) for lot in reversed(rows)]


def set_disposition(lot_id: str, disposition: str, by: str, note: str | None) -> dict:
    lot = next((lot for lot in store.lots if lot["id"] == lot_id), None)
    if lot is None:
        raise KeyError(lot_id)
    if disposition not in DISP_FA:
        raise ValueError(disposition)
    store.overrides[lot_id] = {"disposition": disposition, "by": by, "note": note}
    record_audit(by, "lot_disposition", {"lot": lot_id, "disposition": disposition, "note": note})
    return store._view(lot)


# --------------------------------------------------------------------------- #
#  Non-conformance / CAPA                                                      #
# --------------------------------------------------------------------------- #
def _ncr_dict(n: NonConformance) -> dict:
    return {
        "id": n.id, "signature": n.signature, "ts": n.ts, "unit": n.unit, "grade": n.grade,
        "lot_id": n.lot_id, "type": n.ntype, "severity": n.severity, "title_fa": n.title,
        "description_fa": n.description, "root_cause": n.root_cause or [],
        "actions": n.actions or [], "status": n.status, "owner_role": n.owner_role,
        "closed_ts": n.closed_ts, "closure_note": n.closure_note,
    }


def seed_ncrs() -> None:
    """Create NCRs for historic non-prime lots once (idempotent)."""
    with session_scope() as s:
        if s.execute(select(NonConformance).limit(1)).first():
            return
    rng = random.Random(77)
    now = datetime.now(timezone.utc)
    rows = []
    for lot in store.lots:
        if lot["status"] == "prime" or (lot["status"] == "downgrade" and max(lot["z_mfr"], lot["z_density"]) < 1.3):
            continue
        cause = lot["cause"] or "lab_error"
        age_days = (now - datetime.fromisoformat(lot["end_ts"])).days
        closed = age_days > 6 or rng.random() < 0.15
        act = CAUSE_ACTION.get(cause, ("بررسی", ""))
        rows.append(NonConformance(
            signature=f"lot:{lot['id']}", ts=datetime.fromisoformat(lot["end_ts"]),
            unit=lot["unit"], grade=lot["grade"], lot_id=lot["id"],
            ntype="offspec_lot" if lot["status"] == "offspec" else "downgrade_lot",
            severity="critical" if lot["status"] == "offspec" else "warning",
            title=f"{STATUS_FA[lot['status']]}: لات {lot['id']} ({lot['grade']})",
            description="؛ ".join(lot["reasons"]) or "انحراف از مشخصات",
            root_cause=[{"factor": CAUSES.get(cause, cause), "share": 0.6,
                         "detail": "تحلیل خودکار بر مبنای الگوی انحراف MFR/دانسیته"},
                        {"factor": "تغییرپذیری فرایند", "share": 0.4,
                         "detail": "اثر نوسان طبیعی؛ Cpk پایین‌تر از هدف"}],
            actions=[{"text": act[0], "detail": act[1], "done": closed}],
            status="closed" if closed else rng.choice(["open", "investigating"]),
            owner_role="production_manager" if lot["status"] == "offspec" else "operator",
            closed_ts=(datetime.fromisoformat(lot["end_ts"]) + timedelta(days=rng.randint(1, 4)))
            if closed else None,
            closure_note=("اقدام اصلاحی انجام و اثربخشی تایید شد" if closed else None),
        ))
    with session_scope() as s:
        s.add_all(rows[-60:])


def list_ncrs(status: str | None = None, unit: str | None = None) -> list[dict]:
    with session_scope() as s:
        q = select(NonConformance).order_by(NonConformance.ts.desc())
        out = [_ncr_dict(n) for n in s.execute(q).scalars().all()]
    if status:
        out = [n for n in out if n["status"] == status]
    if unit:
        out = [n for n in out if n["unit"] == unit]
    return out


def update_ncr(ncr_id: int, status: str, note: str | None, by: str) -> dict:
    with session_scope() as s:
        n = s.get(NonConformance, ncr_id)
        if n is None:
            raise KeyError(ncr_id)
        n.status = status
        if status == "closed":
            n.closed_ts = utcnow()
            n.closure_note = note or "بسته شد"
            n.actions = [{**a, "done": True} for a in (n.actions or [])]
        elif note:
            n.closure_note = note
        out = _ncr_dict(n)
    record_audit(by, "ncr_update", {"id": ncr_id, "status": status})
    return out


def create_ncr(payload: dict, by: str = "quality_engineer") -> dict:
    with session_scope() as s:
        n = NonConformance(
            signature=f"manual:{utcnow().timestamp():.0f}", ts=utcnow(),
            unit=payload.get("unit", "PP-1"), grade=payload.get("grade", "-"),
            lot_id=payload.get("lot_id"), ntype="manual",
            severity=payload.get("severity", "warning"),
            title=payload.get("title_fa", "عدم انطباق دستی"),
            description=payload.get("description_fa", ""),
            root_cause=payload.get("root_cause", []), actions=payload.get("actions", []),
            status="open", owner_role=payload.get("owner_role", "operator"),
        )
        s.add(n)
        s.flush()
        out = _ncr_dict(n)
    record_audit(by, "ncr_create", {"id": out["id"]})
    return out


def scan_live() -> int:
    """Auto-raise NCRs from the live twin (off-spec risk, SPC violations, Cpk)."""
    from app.services import live_metrics
    from app.services.digital_twin import engine

    created = 0
    for uk, twin in engine.twins.items():
        qi = live_metrics.quality_index(uk, twin.snapshot)
        cands = []
        if qi["off_spec_risk_pct"] >= 30:
            top = "MFR" if qi["off_spec_risk_mi_pct"] >= qi["off_spec_risk_density_pct"] else "دانسیته"
            cands.append((
                f"live:{uk}:{twin.active_grade}:risk", "offspec_risk",
                "critical" if qi["off_spec_risk_pct"] >= 60 else "warning",
                f"ریسک تولید لات خارج از مشخصات — {uk} / {twin.active_grade}",
                f"احتمال خارج‌شدن لات جاری از مشخصات {qi['off_spec_risk_pct']}٪ (عامل غالب: {top}).",
                [{"factor": f"انحراف {top} از مرکز مشخصات", "share": 0.7,
                  "detail": f"σ-MFR={qi['deviation']['mi_sigma']}, σ-دانسیته={qi['deviation']['density_sigma']}"},
                 {"factor": "تغییرپذیری فرایند", "share": 0.3, "detail": ""}],
                [{"text": "اجرای بهینه‌ساز کیفیت برای گرید جاری", "detail": "تب بهبود کیفیت ← بهینه‌سازی", "done": False},
                 {"text": "قرنطینه لات تا تایید LIMS", "detail": "", "done": False}]))
        an = twin.snapshot.get("anomaly", {})
        if an.get("severity") in ("warning", "critical"):
            contrib = an.get("contributions", {})
            top = max(contrib, key=contrib.get) if contrib else "-"
            cands.append((
                f"live:{uk}:anomaly", "process_anomaly",
                "critical" if an["severity"] == "critical" else "warning",
                f"ناهنجاری فرایندی مؤثر بر کیفیت — {uk}",
                f"موتور تشخیص ناهنجاری وضعیت «{an['severity']}» گزارش کرد؛ متغیر غالب: {top}.",
                [{"factor": f"انحراف {top}", "share": 0.65, "detail": f"امتیاز {an.get('score')}"},
                 {"factor": "سایر متغیرها", "share": 0.35, "detail": ""}],
                [{"text": "بازگردانی نقاط تنظیم به محدوده مجاز", "detail": "", "done": False}]))
        for sig, ntype, sev, title, desc, rc, acts in cands:
            with session_scope() as s:
                exists = s.execute(select(NonConformance).where(
                    NonConformance.signature == sig,
                    NonConformance.status != "closed")).first()
                if exists:
                    continue
                s.add(NonConformance(
                    signature=sig, ts=utcnow(), unit=uk, grade=twin.active_grade, lot_id=None,
                    ntype=ntype, severity=sev, title=title, description=desc,
                    root_cause=rc, actions=acts, status="open",
                    owner_role="production_manager" if sev == "critical" else "operator"))
                created += 1
    return created


def current_lot(unit: str) -> dict:
    """Projected disposition of the lot being produced right now."""
    from app.services import live_metrics, quality
    from app.services.digital_twin import engine
    twin = engine.get(unit)
    qi = live_metrics.quality_index(unit, twin.snapshot)
    comp = quality.compliance(unit, twin.active_grade)
    risk = qi["off_spec_risk_pct"]
    if comp["overall_status"] == "green" and risk < 15:
        proj, conf = "prime", 100 - risk
    elif risk < 50:
        proj, conf = "downgrade", 100 - risk
    else:
        proj, conf = "offspec", risk
    return {
        "unit": unit, "grade": twin.active_grade,
        "production_tph": twin.snapshot.get("tags", {}).get("production_rate_tph"),
        "quality_index": qi["index"], "off_spec_risk_pct": risk,
        "compliance_index": comp["compliance_index"],
        "projected_status": proj, "projected_status_fa": STATUS_FA[proj],
        "confidence_pct": round(conf, 1),
        "attributes": comp["attributes"],
    }
