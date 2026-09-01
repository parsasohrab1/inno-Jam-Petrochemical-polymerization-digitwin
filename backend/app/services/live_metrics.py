"""Smart-instrumentation layer.

Turns the mechanistic/hybrid twin snapshot into everything the dashboard needs
that is *not* a primary reactor state variable:

* virtual readings for every catalogued sensor (gauge value + green/orange/red)
* live energy-carrier consumption and the Rial/USD/% saving vs. the unit baseline
* an in-the-moment product-quality index and off-spec risk
* per-equipment health rollup for the 3D view

Everything is derived deterministically from the twin state (the simulator has
already added measurement noise to the primary tags) so REST and WebSocket
consumers see identical numbers.
"""
from __future__ import annotations

import math

from app import catalog
from app.catalog import ENERGY_CARRIERS, FX_USD_IRR, SENSORS, SENSORS_BY_KEY
from app.models.mechanistic import steady_state
from app.plant import UNITS

# nominal per-unit production used to normalise loads (t/h), set near the
# mechanistic model's default-setpoint output so load ~ 1.0 at nominal operation
_NOMINAL_TPH = {"PP-1": 5.2, "HDPE-1": 7.2, "LLDPE-1": 5.0}

# cached baseline (default-setpoint) energy intensity per carrier, per unit
_baseline_intensity: dict[str, dict[str, float]] = {}


def _dig(snap: dict, path: str, default: float = 0.0) -> float:
    cur: object = snap
    for part in path.split("."):
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        else:
            return default
    try:
        return float(cur)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return default


# --------------------------------------------------------------------------- #
#  Synthetic sensor values                                                     #
# --------------------------------------------------------------------------- #
def _synthetic_values(unit_key: str, snap: dict) -> dict[str, float]:
    t = snap.get("tags", {})
    hy = snap.get("hybrid", {})
    qn = snap.get("quality_now", {})
    sev = snap.get("anomaly", {}).get("severity", "ok")
    sev_k = {"ok": 0.0, "info": 0.35, "warning": 1.0, "critical": 2.2}.get(sev, 0.0)

    temp = _dig(snap, "tags.reactor_temp_c", 80.0)
    press = _dig(snap, "tags.reactor_pressure_bar", 20.0)
    prod = _dig(snap, "tags.production_rate_tph", _NOMINAL_TPH.get(unit_key, 14.0))
    nom = _NOMINAL_TPH.get(unit_key, 14.0)
    load = prod / nom
    mi = max(_dig(snap, "hybrid.mi", 1.0), 1e-3)
    density = _dig(snap, "hybrid.density", 940.0)
    conv = _dig(snap, "tags.conversion", 0.97)
    jacket = _dig(snap, "tags.jacket_temp_c", 65.0)

    dev_t = abs(temp - UNITS[unit_key].mv("reactor_temp").default)

    v = {
        "bulk_density": _clip(360.0 + (density - 900.0) * 1.3 + (conv - 0.95) * 120.0, 300, 520),
        "xrf_ash": _clip(14.0 + max(0.0, 1.0 - conv) * 900.0 + sev_k * 6.0, 0, 120),
        "gel_count": _clip(8.0 + dev_t * 9.0 + sev_k * 28.0, 0, 200),
        "k301_vibration": _clip(2.2 + load * 2.6 + sev_k * 2.0, 0, 18),
        "ex601_motor_current": _clip(240.0 + load * 380.0 + (1.0 / mi) * 22.0, 0, 900),
        "k301_bearing_temp": _clip(46.0 + load * 26.0 + sev_k * 6.0, 20, 130),
        "p701_seal_pressure": _clip(6.0 + (load - 1.0) * 2.0 + 0.4 * math.sin(prod), 0, 12),
        "d501_outlet_moisture": _clip(28.0 + load * 90.0 + sev_k * 40.0, 0, 400),
        "hc_gas_detector": _clip(1.5 + abs(press - 20.0) * 0.4 + sev_k * 5.0, 0, 100),
        "h2_area": _clip(120.0 + sev_k * 350.0, 0, 4000),
        "flare_stack": _clip(0.05 + max(0.0, sev_k - 0.5) * 1.6, 0, 10),
        "stack_nox": _clip(90.0 + load * 45.0, 0, 250),
        "power_draw": _clip(3.6 + load * 8.4 + (1.0 / mi) * 0.35, 0, 20),
        "hp_steam": _clip(7.0 + max(0.0, 78.0 - jacket) * 0.18 + load * 6.0, 0, 40),
        "cooling_water_dt": _clip(4.5 + load * 5.5 + (temp - jacket) * 0.05, 0, 20),
        "fuel_gas": _clip(2.4 + load * 3.2, 0, 12),
        "nitrogen": _clip(1.1 + load * 1.6, 0, 6),
        "specific_energy": 0.0,  # filled after energy calc
    }
    _ = (hy, qn)
    return v


def _clip(x: float, lo: float, hi: float) -> float:
    return round(float(max(lo, min(hi, x))), 3)


def sensor_readings(unit_key: str, snap: dict) -> list[dict]:
    synth = _synthetic_values(unit_key, snap)
    energy = energy_report(unit_key, snap)
    synth["specific_energy"] = energy["specific_energy_gj_t"]

    out: list[dict] = []
    for s in SENSORS:
        if s.tag.startswith("synth."):
            value = synth.get(s.tag.split(".", 1)[1], 0.0)
        else:
            value = _dig(snap, s.tag, (s.lo + s.hi) / 2)
        if s.key == "conversion":
            value *= 100.0  # snapshot stores a fraction
        elif s.key == "mw_online":
            value /= 1000.0  # g/mol -> kg/mol
        value = round(value, 3)
        out.append({
            "key": s.key,
            "label_fa": s.label_fa,
            "unit": s.unit,
            "category": s.category,
            "category_fa": catalog.SENSOR_CATEGORIES[s.category],
            "value": value,
            "status": s.classify(value),
            "min": s.lo, "max": s.hi,
            "warn_lo": s.warn_lo, "warn_hi": s.warn_hi,
            "alarm_lo": s.alarm_lo, "alarm_hi": s.alarm_hi,
            "recommended": s.recommended,
            "smart": s.smart,
        })
    return out


# --------------------------------------------------------------------------- #
#  Energy                                                                      #
# --------------------------------------------------------------------------- #
def _baseline_for(unit_key: str) -> dict[str, float]:
    if unit_key in _baseline_intensity:
        return _baseline_intensity[unit_key]
    unit = UNITS[unit_key]
    _, q = steady_state(unit, unit.default_setpoints())
    prod = max(q.production_rate_tph, 1e-3)
    # baseline consumption per tonne == catalogue nominal intensity, lightly
    # scaled by how hard the default point pushes the reactor
    base = {c.key: c.base_intensity for c in ENERGY_CARRIERS}
    _baseline_intensity[unit_key] = base
    _ = prod
    return base


def _intensity_factors(unit_key: str, snap: dict) -> dict[str, float]:
    """Per-carrier multiplier on the baseline intensity, driven by how far the
    operating point sits from the efficient default (bounded to a realistic band)."""
    unit = UNITS[unit_key]
    temp = _dig(snap, "tags.reactor_temp_c", unit.mv("reactor_temp").default)
    dev_t = temp - unit.mv("reactor_temp").default
    mi = max(_dig(snap, "hybrid.mi", 1.0), 0.05)
    mi_ref = unit.grades[0].target_mi
    conv = _dig(snap, "tags.conversion", 0.97)
    sev = snap.get("anomaly", {}).get("severity", "ok")
    sev_k = {"ok": 0.0, "info": 0.01, "warning": 0.04, "critical": 0.09}.get(sev, 0.0)

    # lower MI (higher melt viscosity) -> more extruder power; hotter reactor ->
    # more cooling & compression; lower conversion -> more purge / recycle work
    visc = _clip(0.06 * math.log(max(mi_ref, 0.05) / mi), -0.12, 0.18)
    heat = _clip(0.012 * dev_t, -0.08, 0.12)
    purge = _clip(0.9 * (0.985 - conv), -0.03, 0.10)

    return {
        "power": _clip(1.0 + visc + 0.5 * heat + sev_k, 0.8, 1.4),
        "hp_steam": _clip(1.0 + 0.7 * heat + 0.4 * purge, 0.8, 1.35),
        "cooling_water": _clip(1.0 + heat + 0.3 * visc, 0.82, 1.35),
        "fuel_gas": _clip(1.0 + 0.6 * heat + sev_k, 0.85, 1.3),
        "nitrogen": _clip(1.0 + purge + 0.5 * sev_k, 0.85, 1.3),
        "instrument_air": _clip(1.0 + 0.3 * sev_k, 0.95, 1.15),
    }


def energy_report(unit_key: str, snap: dict) -> dict:
    prod = max(_dig(snap, "tags.production_rate_tph", _NOMINAL_TPH.get(unit_key, 14.0)), 1e-3)
    baseline = _baseline_for(unit_key)
    factors = _intensity_factors(unit_key, snap)

    # live consumption per hour = baseline intensity * factor * production
    live_hourly = {
        c.key: baseline[c.key] * factors[c.key] * prod for c in ENERGY_CARRIERS
    }

    carriers = []
    total_live_usd_h = 0.0
    total_base_usd_h = 0.0
    total_co2 = 0.0
    total_gj_h = 0.0
    # GJ per carrier unit (steam counted via its fuel-gas source to avoid double counting)
    _GJ = {"power": 0.0036, "hp_steam": 0.0, "cooling_water": 0.0,
           "fuel_gas": 0.0374, "nitrogen": 0.0006, "instrument_air": 0.0004}
    for c in ENERGY_CARRIERS:
        live = live_hourly[c.key]
        live_per_t = live / prod
        base_per_t = baseline[c.key]
        base_h = base_per_t * prod
        cost_live = live * c.price_usd
        cost_base = base_h * c.price_usd
        total_live_usd_h += cost_live
        total_base_usd_h += cost_base
        total_co2 += live * c.co2_kg_per_unit
        total_gj_h += live * _GJ.get(c.key, 0.0)
        carriers.append({
            "key": c.key, "label_fa": c.label_fa, "unit": c.unit,
            "consumption_per_hour": round(live, 1),
            "intensity_per_tonne": round(live_per_t, 3),
            "baseline_intensity_per_tonne": round(base_per_t, 3),
            "cost_usd_per_hour": round(cost_live, 2),
            "delta_vs_baseline_pct": round(100.0 * (live_per_t - base_per_t) / base_per_t, 2),
            "co2_kg_per_hour": round(live * c.co2_kg_per_unit, 1),
        })

    saving_usd_h = total_base_usd_h - total_live_usd_h
    return {
        "unit": unit_key,
        "production_tph": round(prod, 3),
        "carriers": carriers,
        "total_cost_usd_per_hour": round(total_live_usd_h, 2),
        "baseline_cost_usd_per_hour": round(total_base_usd_h, 2),
        "specific_energy_gj_t": round(total_gj_h / prod, 3),
        "co2_kg_per_hour": round(total_co2, 1),
        "saving": _saving_block(saving_usd_h, total_base_usd_h),
    }


def _saving_block(usd_per_hour: float, base_usd_per_hour: float) -> dict:
    pct = 100.0 * usd_per_hour / base_usd_per_hour if base_usd_per_hour else 0.0
    return {
        "usd_per_hour": round(usd_per_hour, 2),
        "usd_per_day": round(usd_per_hour * 24, 1),
        "usd_per_year": round(usd_per_hour * 8760, 0),
        "irr_per_hour": round(usd_per_hour * FX_USD_IRR, 0),
        "irr_per_day": round(usd_per_hour * 24 * FX_USD_IRR, 0),
        "irr_per_year": round(usd_per_hour * 8760 * FX_USD_IRR, 0),
        "pct": round(pct, 2),
        "fx_usd_irr": FX_USD_IRR,
    }


# --------------------------------------------------------------------------- #
#  In-the-moment quality index                                                 #
# --------------------------------------------------------------------------- #
def quality_index(unit_key: str, snap: dict) -> dict:
    unit = UNITS[unit_key]
    grade = unit.grades_by_key.get(snap.get("active_grade") or unit.grades[0].key)
    mi = _dig(snap, "hybrid.mi", grade.target_mi)
    density = _dig(snap, "hybrid.density", grade.target_density)
    pdi = _dig(snap, "quality_now.pdi", unit.reactor.base_pdi)

    z_mi = (mi - grade.target_mi) / max(grade.mi_tol, 1e-6)
    z_rho = (density - grade.target_density) / max(grade.density_tol, 1e-6)
    # closeness score 0..1 per property (1.0 == on target, ~0.4 at tolerance edge)
    s_mi = math.exp(-0.5 * z_mi ** 2)
    s_rho = math.exp(-0.5 * z_rho ** 2)
    index = 100.0 * (0.55 * s_mi + 0.45 * s_rho)

    # off-spec risk: prob that the true value is outside tolerance given
    # measurement + model noise (sd ~ 25% of tolerance)
    sd = 0.25
    risk_mi = _tail_prob(z_mi, sd)
    risk_rho = _tail_prob(z_rho, sd)
    risk = 1.0 - (1.0 - risk_mi) * (1.0 - risk_rho)

    status = "green" if index >= 85 else "orange" if index >= 65 else "red"
    return {
        "unit": unit_key,
        "grade": grade.key,
        "grade_label": grade.label,
        "index": round(index, 1),
        "status": status,
        "mi": round(mi, 3), "mi_target": grade.target_mi, "mi_tol": grade.mi_tol,
        "density": round(density, 2), "density_target": grade.target_density,
        "density_tol": grade.density_tol,
        "pdi": round(pdi, 2),
        "off_spec_risk_pct": round(100.0 * risk, 1),
        "off_spec_risk_mi_pct": round(100.0 * risk_mi, 1),
        "off_spec_risk_density_pct": round(100.0 * risk_rho, 1),
        "deviation": {"mi_sigma": round(z_mi, 2), "density_sigma": round(z_rho, 2)},
    }


def _tail_prob(z: float, sd: float) -> float:
    """P(|N(z, sd)| > 1) — probability the property is outside +/-1 tolerance."""
    hi = _norm_cdf((1.0 - z) / sd)
    lo = _norm_cdf((-1.0 - z) / sd)
    return max(0.0, min(1.0, 1.0 - (hi - lo)))


def _norm_cdf(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


# --------------------------------------------------------------------------- #
#  Equipment health rollup                                                     #
# --------------------------------------------------------------------------- #
_RANK = {"green": 0, "orange": 1, "red": 2}
_RANK_INV = {v: k for k, v in _RANK.items()}


def equipment_health(unit_key: str, snap: dict) -> list[dict]:
    readings = {r["key"]: r for r in sensor_readings(unit_key, snap)}
    out = []
    for e in catalog.EQUIPMENT:
        statuses = [readings[k]["status"] for k in e.sensors if k in readings]
        worst = max((_RANK[s] for s in statuses), default=0)
        out.append({
            "key": e.key, "label_fa": e.label_fa, "kind": e.kind,
            "duty_fa": e.duty_fa,
            "position": [e.x, e.y, e.z], "height": e.h, "radius": e.r,
            "status": _RANK_INV[worst],
            "sensors": [readings[k] for k in e.sensors if k in readings],
        })
    return out


# --------------------------------------------------------------------------- #
#  Snapshot enrichment (used by the simulator broadcast)                       #
# --------------------------------------------------------------------------- #
def enrich(unit_key: str, snap: dict) -> dict:
    snap["sensors"] = sensor_readings(unit_key, snap)
    snap["energy"] = energy_report(unit_key, snap)
    snap["quality_index"] = quality_index(unit_key, snap)
    return snap
