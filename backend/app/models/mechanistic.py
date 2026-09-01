"""Mechanistic model of a polyolefin polymerization reactor.

Lumped CSTR with:
  * Arrhenius propagation and catalyst deactivation kinetics
  * dynamic monomer, active-site and temperature balances (ODEs, solved with LSODA)
  * method-of-moments -> number/weight average molecular weight and PDI
  * correlations MW -> melt index and comonomer -> density
  * a sampled Schulz-Flory / log-normal molecular-weight distribution for the UI

This is a synthetic but physically-consistent model (FR-3). It is deliberately
CPU-cheap so it can run every twin step on a commodity core (design constraint 2.4).
"""
from __future__ import annotations

import threading
from dataclasses import dataclass

import numpy as np
from scipy.integrate import solve_ivp

from app.plant import ReactorParams, Unit

R_GAS = 8.314  # J/(mol*K)
C_TO_K = 273.15
_MW_REF = 2.5e5  # reference weight-average MW for the MI correlation

# SciPy's LSODA wraps non-reentrant Fortran with global state and raises
# IntegratorConcurrencyError if two integrations run at once (the twin loop runs
# in a worker thread, API requests in others). LSODA is markedly faster than the
# pure-Python solvers here, so we keep it and serialize solves with a lock.
_SOLVER_LOCK = threading.Lock()


def normalize_setpoints(unit: Unit, setpoints: dict[str, float]) -> dict[str, float]:
    """Map unit-specific MV keys (h2_c2 / h2_c3 ...) onto canonical names and
    fill missing entries with unit defaults, clamped to the operating envelope."""
    defaults = unit.default_setpoints()
    merged = {**defaults, **{k: v for k, v in setpoints.items() if v is not None}}

    canon: dict[str, float] = {}
    for mv in unit.manipulated:
        val = float(np.clip(merged[mv.key], mv.lo, mv.hi))
        merged[mv.key] = val
        if mv.key.startswith("h2_"):
            canon["h2_ratio"] = val
        elif mv.key.startswith("comonomer_"):
            canon["comonomer_ratio"] = val
        elif mv.key == "reactor_temp":
            canon["reactor_temp"] = val
        elif mv.key == "catalyst_feed":
            canon["catalyst_feed"] = val
    canon["_raw"] = merged
    return canon


@dataclass
class ReactorState:
    M: float       # monomer concentration in reactor, mol/m3
    Cstar: float   # active catalyst site concentration, mol/m3
    T: float       # reactor temperature, K

    def as_array(self) -> np.ndarray:
        return np.array([self.M, self.Cstar, self.T], dtype=float)

    @classmethod
    def from_array(cls, a: np.ndarray) -> ReactorState:
        return cls(M=float(a[0]), Cstar=float(a[1]), T=float(a[2]))


@dataclass
class QualityResult:
    mi: float                 # melt index, g/10min
    density: float            # kg/m3
    mn: float                 # number-average molecular weight, g/mol
    mw: float                 # weight-average molecular weight, g/mol
    pdi: float                # polydispersity
    comonomer_wt_pct: float   # incorporated comonomer, wt%
    production_rate_tph: float # tonnes/hour
    conversion: float         # monomer conversion, -
    reactor_temp_c: float     # deg C
    space_time_yield: float   # kg/(m3*h)

    def as_dict(self) -> dict[str, float]:
        return {
            "mi": round(self.mi, 4),
            "density": round(self.density, 2),
            "mn": round(self.mn, 1),
            "mw": round(self.mw, 1),
            "pdi": round(self.pdi, 3),
            "comonomer_wt_pct": round(self.comonomer_wt_pct, 3),
            "production_rate_tph": round(self.production_rate_tph, 3),
            "conversion": round(self.conversion, 4),
            "reactor_temp_c": round(self.reactor_temp_c, 2),
            "space_time_yield": round(self.space_time_yield, 2),
        }


def _kp(p: ReactorParams, T: float) -> float:
    return p.A_p * np.exp(-p.Ea_p / (R_GAS * T))


def _kd(p: ReactorParams, T: float) -> float:
    return p.A_d * np.exp(-p.Ea_d / (R_GAS * T))


# physical jacket coolant limits (chilled-water supply .. max steam trim), deg C
_JACKET_MIN_C = 12.0
_JACKET_MAX_C = 135.0


def _rhs(t: float, y: np.ndarray, p: ReactorParams, canon: dict, jacket_temp_c: float,
         temp_control_gain: float, ua: float) -> list[float]:
    M, Cstar, T = y
    M = max(M, 1e-6)
    Cstar = max(Cstar, 1e-9)
    T = float(np.clip(T, 250.0, 500.0))

    kp = _kp(p, T)
    kd = _kd(p, T)
    Rp = kp * Cstar * M  # mol/(m3*s)

    cat_feed = canon.get("catalyst_feed", 1.0)
    # Monomer balance (CSTR): feed - outflow - consumption
    dMdt = (p.M_feed - M) / p.tau - Rp
    # Active-site balance: catalyst feed in, washout, thermal deactivation
    Cstar_in = p.catalyst_conc * cat_feed
    dCdt = (Cstar_in - Cstar) / p.tau - kd * Cstar
    # Energy balance. A proportional controller trims the jacket temperature to
    # track the reactor temperature setpoint, but the coolant loop has finite
    # authority (jacket temperature is clamped), so a large exotherm or a loss
    # of heat-transfer area (ua < UA) produces a genuine excursion.
    T_sp = canon.get("reactor_temp", jacket_temp_c + 15.0) + C_TO_K
    q_rxn = -p.dH_rxn * Rp * p.V                     # W (exothermic release)
    Tj = jacket_temp_c + C_TO_K + temp_control_gain * (T_sp - T)
    Tj = float(np.clip(Tj, _JACKET_MIN_C + C_TO_K, _JACKET_MAX_C + C_TO_K))
    q_jacket = ua * (Tj - T)                         # W
    dTdt = (q_rxn + q_jacket) / p.rho_cp_V
    return [dMdt, dCdt, dTdt]


def steady_state(unit: Unit, setpoints: dict[str, float],
                 jacket_temp_c: float | None = None,
                 fast: bool = False) -> tuple[ReactorState, QualityResult]:
    """Integrate to (approximate) steady state from the nominal initial guess.

    ``fast=True`` loosens the ODE tolerances (~3x quicker, same result to 4 s.f.)
    and is used inside the optimisers where thousands of evaluations are needed.
    """
    state, quality, _ = simulate(unit, setpoints, horizon_min=180,
                                 jacket_temp_c=jacket_temp_c, n_points=2, fast=fast)
    return state, quality


def simulate(
    unit: Unit,
    setpoints: dict[str, float],
    horizon_min: int = 60,
    initial_state: ReactorState | None = None,
    jacket_temp_c: float | None = None,
    disturbances: dict[str, float] | None = None,
    n_points: int = 61,
    temp_control_gain: float = 18.0,
    fast: bool = False,
) -> tuple[ReactorState, QualityResult, list[dict[str, float]]]:
    """Run the dynamic model forward `horizon_min` minutes.

    Returns the final state, the quality at the final state, and a trajectory
    (list of {t_min, reactor_temp_c, monomer_conc, mi, density, production_rate_tph}).
    """
    p = unit.reactor
    canon = normalize_setpoints(unit, setpoints)
    disturbances = disturbances or {}
    jt = float(jacket_temp_c if jacket_temp_c is not None else unit.jacket_temp_default)
    jt += float(disturbances.get("jacket_temp_bias", 0.0))

    if initial_state is None:
        T0 = canon.get("reactor_temp", jt + 15.0) + C_TO_K
        M0 = p.M_feed / (1.0 + _kp(p, T0) * p.catalyst_conc * p.tau)
        initial_state = ReactorState(M=M0, Cstar=p.catalyst_conc, T=T0)

    t_end = max(horizon_min, 1) * 60.0
    t_eval = np.linspace(0.0, t_end, max(n_points, 2))
    fouling = float(disturbances.get("catalyst_activity_factor", 1.0))
    ua_eff = p.UA * float(disturbances.get("ua_factor", 1.0))
    canon_run = dict(canon)
    canon_run["catalyst_feed"] = canon.get("catalyst_feed", 1.0) * fouling

    rtol, atol, max_step = (5e-4, 1e-7, 600.0) if fast else (1e-6, 1e-9, 120.0)
    with _SOLVER_LOCK:
        sol = solve_ivp(
            _rhs, (0.0, t_end), initial_state.as_array(),
            args=(p, canon_run, jt, temp_control_gain, ua_eff),
            method="LSODA", t_eval=t_eval, rtol=rtol, atol=atol, max_step=max_step,
        )
    if not sol.success:  # pragma: no cover - solver rarely fails on this system
        raise RuntimeError(f"ODE integration failed: {sol.message}")

    traj: list[dict[str, float]] = []
    final_state = ReactorState.from_array(sol.y[:, -1])
    for i, tt in enumerate(sol.t):
        st = ReactorState.from_array(sol.y[:, i])
        q = _quality_from_state(unit, st, canon_run)
        traj.append({
            "t_min": round(tt / 60.0, 2),
            "reactor_temp_c": round(st.T - C_TO_K, 3),
            "monomer_conc": round(st.M, 2),
            "catalyst_conc": round(st.Cstar, 5),
            "mi": q.mi,
            "density": q.density,
            "mw": q.mw,
            "production_rate_tph": q.production_rate_tph,
            "conversion": q.conversion,
        })
    quality = _quality_from_state(unit, final_state, canon_run)
    return final_state, quality, traj


def _quality_from_state(unit: Unit, st: ReactorState, canon: dict) -> QualityResult:
    p = unit.reactor
    T = st.T
    kp = _kp(p, T)
    Rp = kp * st.Cstar * st.M  # mol/(m3*s)

    # --- Molecular weight via a Mayo-type relation -----------------------
    #   1/DPn = 1/dp_max + C_H2 * (H2/monomer) * f(T)
    h2 = max(canon.get("h2_ratio", p.h2_ref), 0.0)
    t_ref = unit.mv("reactor_temp").default + C_TO_K
    f_T = float(np.exp(-1500.0 * (1.0 / T - 1.0 / t_ref)))  # mild thermal acceleration
    inv_dp = 1.0 / p.dp_max + p.ktr_ratio * h2 * f_T
    nu = 1.0 / max(inv_dp, 1e-9)              # monomer units per chain
    mn = p.monomer_mw * nu
    comonomer_ratio = max(canon.get("comonomer_ratio", 0.0), 0.0)
    F_com = p.comonomer_incorp * comonomer_ratio / (1.0 + p.comonomer_incorp * comonomer_ratio)
    pdi = p.base_pdi * (1.0 + 0.6 * F_com)
    mw = mn * pdi

    # --- Melt index (viscosity ~ Mw^3.4) ---------------------------------
    mi = p.mi_coeff * (_MW_REF / max(mw, 1.0)) ** 3.4
    mi = float(np.clip(mi, 1e-3, 2000.0))

    # --- Density ---------------------------------------------------------
    comonomer_mol_pct = 100.0 * F_com
    density = p.density_base - p.comonomer_density_k * comonomer_mol_pct
    density -= 0.35 * (T - C_TO_K - 80.0)  # mild thermal-history effect
    density = float(np.clip(density, 850.0, 975.0))

    # comonomer wt% (approx, comonomer ~1.5x monomer MW)
    comonomer_wt_pct = 100.0 * (1.5 * F_com) / (1.5 * F_com + (1.0 - F_com))

    # --- Production & conversion ---------------------------------------
    prod_kg_h = Rp * p.V * p.monomer_mw * 3600.0 / 1000.0
    production_rate_tph = prod_kg_h / 1000.0
    conversion = float(np.clip(1.0 - st.M / p.M_feed, 0.0, 1.0))
    space_time_yield = prod_kg_h / p.V

    return QualityResult(
        mi=mi, density=density, mn=mn, mw=mw, pdi=pdi,
        comonomer_wt_pct=comonomer_wt_pct,
        production_rate_tph=production_rate_tph,
        conversion=conversion,
        reactor_temp_c=T - C_TO_K,
        space_time_yield=space_time_yield,
    )


def mwd_curve(mw: float, pdi: float, n: int = 60) -> dict[str, list[float]]:
    """Sample a log-scale molecular-weight distribution (Schulz-Zimm / gamma form).

    Returns {'logM': [...], 'w': [...]} where w is the weight fraction density
    dW/dlogM normalised to unit peak - suitable for a distribution chart (FR-9.2).
    """
    pdi = max(pdi, 1.01)
    k = 1.0 / (pdi - 1.0)          # shape parameter of the Schulz-Zimm distribution
    mn = mw / pdi
    theta = mn / k                 # scale
    logM = np.linspace(np.log10(max(mn / 30.0, 100.0)), np.log10(mw * 30.0), n)
    M = np.power(10.0, logM)
    # weight distribution W(M) ∝ M * M^(k-1) exp(-M/theta)
    w = np.power(M, k) * np.exp(-M / theta)
    w = w * M * np.log(10.0)       # convert dW/dM -> dW/dlogM
    peak = w.max() if w.max() > 0 else 1.0
    return {"logM": [round(x, 4) for x in logM], "w": [round(float(x / peak), 5) for x in w]}
