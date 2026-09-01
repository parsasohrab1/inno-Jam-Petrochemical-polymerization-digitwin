"""Multi-objective process optimiser (FR-6.2, benchmark: AspenTech / Honeywell RTO).

Objectives (all minimised):
  1. quality error   — normalised distance of MI & density from grade target
  2. energy cost      — USD per tonne of product (utilities proxy)
  3. off-throughput   — negative production rate (i.e. maximise output)
  4. move             — setpoint travel from the current operating point

A random feasible sample (respecting the operating envelope + reactor
coolability) is ranked by non-dominated sorting; the Pareto front is returned
together with a "knee" recommendation (closest to the ideal point) and the
weighted-preference optimum for the caller's weights.
"""
from __future__ import annotations

import numpy as np

from app.models.mechanistic import C_TO_K, _kp, normalize_setpoints, steady_state
from app.plant import Grade, Unit

_UTIL_PRICE = {"power": 0.072, "steam": 21.0, "cooling": 0.16}
OBJECTIVES = [
    {"key": "quality_error", "label_fa": "خطای کیفیت", "unit": "σ", "goal": "min"},
    {"key": "energy_cost", "label_fa": "هزینه انرژی", "unit": "$/t", "goal": "min"},
    {"key": "throughput", "label_fa": "نرخ تولید", "unit": "t/h", "goal": "max"},
    {"key": "move", "label_fa": "جابجایی نقاط تنظیم", "unit": "-", "goal": "min"},
]


def _energy_usd_t(unit: Unit, sp: dict, q) -> float:
    canon = normalize_setpoints(unit, sp)
    T = canon.get("reactor_temp", unit.mv("reactor_temp").default) + C_TO_K
    prod_kg_h = max(q.production_rate_tph * 1000.0, 1.0)
    # reaction heat -> cooling + compression load
    q_rxn_kw = -unit.reactor.dH_rxn * _kp(unit.reactor, T) * unit.reactor.catalyst_conc \
        * unit.reactor.M_feed * unit.reactor.V / 1000.0
    power_kwh_t = (2500.0 + 0.02 * q_rxn_kw + 90.0 / max(q.mi, 0.05)) / (prod_kg_h / 1000.0) \
        if prod_kg_h else 0.0
    power_kwh_t = np.clip(power_kwh_t, 250, 1400)
    steam_t_t = 0.8 + max(0.0, (78.0 - 65.0)) * 0.01
    cooling_m3_t = 35.0 + 0.0008 * q_rxn_kw
    return float(power_kwh_t * _UTIL_PRICE["power"]
                 + steam_t_t * _UTIL_PRICE["steam"]
                 + cooling_m3_t * _UTIL_PRICE["cooling"])


def _coolable(unit: Unit, sp: dict, state_M: float, jacket_min_c: float = 40.0) -> bool:
    p = unit.reactor
    canon = normalize_setpoints(unit, sp)
    T = canon.get("reactor_temp", unit.mv("reactor_temp").default) + C_TO_K
    q_rxn = -p.dH_rxn * _kp(p, T) * p.catalyst_conc * state_M * p.V
    q_cool_max = p.UA * (T - (jacket_min_c + C_TO_K))
    return q_cool_max >= q_rxn


def _non_dominated(F: np.ndarray) -> np.ndarray:
    """Indices of the Pareto-efficient rows (all objectives minimised)."""
    n = F.shape[0]
    keep = np.ones(n, dtype=bool)
    for i in range(n):
        if not keep[i]:
            continue
        # rows that i dominates: i is <= on every objective and < on at least one
        dominated = np.all(F[i] <= F, axis=1) & np.any(F[i] < F, axis=1)
        keep[dominated] = False
        keep[i] = True
    return np.where(keep)[0]


def optimize(
    unit: Unit,
    grade: Grade,
    current_setpoints: dict[str, float],
    weights: dict[str, float] | None = None,
    n_samples: int = 600,
    seed: int = 2024,
) -> dict:
    mvs = unit.manipulated
    keys = [m.key for m in mvs]
    lo = np.array([m.lo for m in mvs])
    hi = np.array([m.hi for m in mvs])
    span = np.maximum(hi - lo, 1e-9)
    u0 = np.array([float(np.clip(current_setpoints.get(k, unit.mv(k).default),
                                 unit.mv(k).lo, unit.mv(k).hi)) for k in keys])

    w = {"quality_error": 1.0, "energy_cost": 1.0, "throughput": 1.0, "move": 0.3}
    w.update(weights or {})

    rng = np.random.default_rng(seed)
    samples = np.vstack([u0, rng.uniform(lo, hi, size=(n_samples, len(keys)))])

    rows = []
    for x in samples:
        sp = {k: float(v) for k, v in zip(keys, x, strict=False)}
        try:
            state, q = steady_state(unit, sp, fast=True)
        except Exception:
            continue
        if not _coolable(unit, sp, state.M):
            continue
        z_mi = (q.mi - grade.target_mi) / max(grade.mi_tol, 1e-6)
        z_rho = (q.density - grade.target_density) / max(grade.density_tol, 1e-6)
        qerr = float(np.hypot(z_mi, z_rho))
        ecost = _energy_usd_t(unit, sp, q)
        thru = q.production_rate_tph
        move = float(np.sum(((x - u0) / span) ** 2))
        rows.append({
            "setpoints": {k: round(sp[k], 5) for k in keys},
            "quality_error": round(qerr, 4),
            "energy_cost": round(ecost, 2),
            "throughput": round(thru, 4),
            "move": round(move, 4),
            "mi": round(q.mi, 4), "density": round(q.density, 2),
            "within_spec": bool(abs(z_mi) <= 1 and abs(z_rho) <= 1),
        })

    if not rows:
        return {"error": "no feasible sample", "objectives": OBJECTIVES}

    # minimisation matrix (throughput -> negative)
    F = np.array([[r["quality_error"], r["energy_cost"], -r["throughput"], r["move"]]
                  for r in rows])
    front_idx = _non_dominated(F)
    front = [rows[i] for i in front_idx]

    # prefer the knee among on-spec Pareto points when any exist
    knee_pool = [i for i in front_idx if rows[i]["within_spec"]] or list(front_idx)
    Fp = F[knee_pool]
    fmin, fmax = Fp.min(axis=0), Fp.max(axis=0)
    norm = (Fp - fmin) / np.maximum(fmax - fmin, 1e-9)
    knee = rows[knee_pool[int(np.argmin(np.linalg.norm(norm, axis=1)))]]

    wv = np.array([w["quality_error"], w["energy_cost"], w["throughput"], w["move"]])
    all_norm = (F - F.min(axis=0)) / np.maximum(F.max(axis=0) - F.min(axis=0), 1e-9)
    weighted_idx = int(np.argmin(all_norm @ wv))
    weighted = rows[weighted_idx]

    base = rows[0]  # u0 row
    front_sorted = sorted(front, key=lambda r: r["quality_error"])
    if len(front_sorted) > 48:
        step = len(front_sorted) / 48.0
        front_sorted = [front_sorted[int(i * step)] for i in range(48)]

    return {
        "unit": unit.key, "grade": grade.key,
        "objectives": OBJECTIVES,
        "weights": w,
        "n_feasible": len(rows),
        "pareto_front": front_sorted,
        "knee": knee,
        "weighted_optimum": weighted,
        "current": base,
        "improvement_vs_current": {
            "quality_error": round(base["quality_error"] - knee["quality_error"], 4),
            "energy_cost_usd_t": round(base["energy_cost"] - knee["energy_cost"], 2),
            "throughput_tph": round(knee["throughput"] - base["throughput"], 4),
        },
    }
