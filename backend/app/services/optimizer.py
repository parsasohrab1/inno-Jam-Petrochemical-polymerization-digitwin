"""Real-time setpoint optimization (FR-6).

Minimise a weighted objective:

    J(u) = w_mi * ((MI(u) - MI*)/tol_mi)^2
         + w_rho * ((rho(u) - rho*)/tol_rho)^2
         + w_move * sum(((u - u0)/span)^2)        # move suppression
         - w_econ * economic_margin(u)            # $/h, normalised

subject to the operating envelope (box bounds) and a max-cooling constraint
(reactor must stay coolable: q_rxn <= UA * (T - T_jacket_min)).

Primary solver: SLSQP. A coarse random/grid multi-start improves robustness and
provides a fallback that never fails (matches FR-6.2: SQP with operating
constraints, GA/PSO-style global search as backup).
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.optimize import minimize

from app.models.mechanistic import C_TO_K, _kp, normalize_setpoints, steady_state
from app.plant import Grade, Unit

# crude economics: value of product - variable cost of hydrogen / comonomer / catalyst
_PRICE_PRODUCT = 1.15      # $/kg
_COST_H2 = 40.0           # $ per unit ratio*h (penalises high H2)
_COST_COMONOMER = 55.0    # $ per unit ratio*h
_COST_CATALYST = 8.0      # $ per unit rel*h


@dataclass
class OptimizationResult:
    unit: str
    grade: str
    success: bool
    iterations: int
    method: str
    setpoints: dict[str, float]
    baseline_setpoints: dict[str, float]
    predicted_quality: dict[str, float]
    baseline_quality: dict[str, float]
    objective: float
    economic_margin_delta_usd_h: float
    within_spec: bool
    message: str

    def as_dict(self) -> dict:
        return {
            "unit": self.unit,
            "grade": self.grade,
            "success": self.success,
            "iterations": self.iterations,
            "method": self.method,
            "setpoints": {k: round(v, 5) for k, v in self.setpoints.items()},
            "baseline_setpoints": {k: round(v, 5) for k, v in self.baseline_setpoints.items()},
            "predicted_quality": self.predicted_quality,
            "baseline_quality": self.baseline_quality,
            "objective": round(self.objective, 5),
            "economic_margin_delta_usd_h": round(self.economic_margin_delta_usd_h, 1),
            "within_spec": self.within_spec,
            "message": self.message,
        }


def economic_margin(unit: Unit, setpoints: dict[str, float], quality: dict[str, float]) -> float:
    canon = normalize_setpoints(unit, setpoints)
    revenue = quality["production_rate_tph"] * 1000.0 * _PRICE_PRODUCT
    cost = (
        _COST_H2 * canon.get("h2_ratio", 0.0) * 1000.0
        + _COST_COMONOMER * canon.get("comonomer_ratio", 0.0) * 1000.0
        + _COST_CATALYST * canon.get("catalyst_feed", 1.0) * 100.0
    )
    return revenue - cost


def _coolable(unit: Unit, setpoints: dict[str, float], state_M: float,
              jacket_min_c: float = 40.0) -> float:
    """Constraint >= 0 : available jacket cooling exceeds reaction heat."""
    p = unit.reactor
    canon = normalize_setpoints(unit, setpoints)
    T = canon.get("reactor_temp", unit.mv("reactor_temp").default) + C_TO_K
    q_rxn = -p.dH_rxn * _kp(p, T) * p.catalyst_conc * state_M * p.V
    q_cool_max = p.UA * (T - (jacket_min_c + C_TO_K))
    return (q_cool_max - q_rxn) / max(q_rxn, 1.0)


def optimize_setpoints(
    unit: Unit,
    grade: Grade,
    baseline_setpoints: dict[str, float] | None = None,
    weights: dict[str, float] | None = None,
    frozen: dict[str, float] | None = None,
    multistart: int = 6,
    maxiter: int = 120,
) -> OptimizationResult:
    mvs = unit.manipulated
    base = {**unit.default_setpoints(), **(baseline_setpoints or {})}
    frozen = frozen or {}
    w = {"mi": 1.0, "rho": 1.0, "move": 0.05, "econ": 0.06, **(weights or {})}

    free_keys = [mv.key for mv in mvs if mv.key not in frozen]
    lo = np.array([unit.mv(k).lo for k in free_keys])
    hi = np.array([unit.mv(k).hi for k in free_keys])
    span = np.maximum(hi - lo, 1e-9)
    u0 = np.array([float(np.clip(base[k], unit.mv(k).lo, unit.mv(k).hi)) for k in free_keys])

    _, base_q = steady_state(unit, base)
    base_q_d = base_q.as_dict()
    base_margin = economic_margin(unit, base, base_q_d)
    econ_scale = max(abs(base_margin), 1.0)

    def unpack(x: np.ndarray) -> dict[str, float]:
        sp = dict(base)
        sp.update(frozen)
        for k, v in zip(free_keys, x, strict=False):
            sp[k] = float(v)
        return sp

    def objective(x: np.ndarray) -> float:
        sp = unpack(x)
        state, q = steady_state(unit, sp, fast=True)
        qd = q.as_dict()
        j_mi = ((qd["mi"] - grade.target_mi) / grade.mi_tol) ** 2
        j_rho = ((qd["density"] - grade.target_density) / grade.density_tol) ** 2
        j_move = float(np.sum(((x - u0) / span) ** 2))
        j_econ = economic_margin(unit, sp, qd) / econ_scale
        return w["mi"] * j_mi + w["rho"] * j_rho + w["move"] * j_move - w["econ"] * j_econ

    def cooling_constraint(x: np.ndarray) -> float:
        sp = unpack(x)
        state, _ = steady_state(unit, sp, fast=True)
        return _coolable(unit, sp, state.M)

    bounds = list(zip(lo, hi, strict=False))
    constraints = [{"type": "ineq", "fun": cooling_constraint}]
    best_x, best_f, best_iter, best_method = u0.copy(), objective(u0), 0, "baseline"

    rng = np.random.default_rng(2024)
    starts = [u0] + [rng.uniform(lo, hi) for _ in range(max(multistart - 1, 0))]
    for i, x_start in enumerate(starts):
        try:
            res = minimize(objective, x_start, method="SLSQP", bounds=bounds,
                           constraints=constraints,
                           options={"maxiter": maxiter, "ftol": 1e-6})
        except Exception:  # pragma: no cover - solver guard
            continue
        if res.fun < best_f:
            best_x, best_f = res.x, float(res.fun)
            best_iter = int(res.nit)
            best_method = "SLSQP" if i == 0 else f"SLSQP+multistart[{i}]"

    opt_sp = unpack(best_x)
    _, opt_q = steady_state(unit, opt_sp)
    opt_q_d = opt_q.as_dict()
    opt_margin = economic_margin(unit, opt_sp, opt_q_d)

    within_spec = (
        abs(opt_q_d["mi"] - grade.target_mi) <= grade.mi_tol
        and abs(opt_q_d["density"] - grade.target_density) <= grade.density_tol
    )
    return OptimizationResult(
        unit=unit.key, grade=grade.key,
        success=best_method != "baseline",
        iterations=best_iter, method=best_method,
        setpoints={k: opt_sp[k] for k in [mv.key for mv in mvs]},
        baseline_setpoints={k: base[k] for k in [mv.key for mv in mvs]},
        predicted_quality=opt_q_d, baseline_quality=base_q_d,
        objective=best_f,
        economic_margin_delta_usd_h=opt_margin - base_margin,
        within_spec=within_spec,
        message="Optimum found within operating envelope"
        if within_spec else "Best achievable - target not fully reachable within limits",
    )
