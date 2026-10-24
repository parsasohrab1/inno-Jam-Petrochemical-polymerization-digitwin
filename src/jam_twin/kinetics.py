"""Simplified isothermal CSTR chain-growth model with hydrogen transfer, integrated with LSODA (FR-3.4). Illustrative constants - not fitted to a plant.

States: dead-chain moments mu0, mu1 (mol/L, mol monomer/L) and live-chain concentration Y. Mn = mu1/mu0 * monomer molar mass.
Melt index from weight-average molar mass by a power law (MI = k * Mw^-3.4, a standard empirical form for polyethylene)."""
from dataclasses import dataclass, replace

import numpy as np
from scipy.integrate import solve_ivp


@dataclass(frozen=True)
class Params:
    kp: float = 1.5e3        # propagation L/(mol s)
    k_h: float = 40.0        # hydrogen transfer L/(mol s)
    k_s: float = 2.0e-3      # spontaneous transfer 1/s
    y_live: float = 1.0e-5   # live chain concentration mol/L (constant active-site pool)
    mw_monomer: float = 28.05
    pdi: float = 2.0
    mi_k: float = 1.0e19     # illustrative constant of MI = k * Mw^-3.4
    mi_exp: float = -3.4
    tau_s: float = 3600.0    # residence time
    arrhenius_ea: float = 3.0e4


def _rate_scale(p, temp_c, ref_c=80.0):
    return float(np.exp(-p.arrhenius_ea / 8.314 * (1 / (temp_c + 273.15) - 1 / (ref_c + 273.15))))


def simulate(p, monomer, h2, temp_c, t_end=3 * 3600.0, n=200):
    s = _rate_scale(p, temp_c)
    kp, kh, ks = p.kp * s, p.k_h * s, p.k_s * s

    def rhs(t, y):
        mu0, mu1, Y = y
        transfer = (kh * h2 + ks) * Y
        growth = kp * monomer * Y
        return [transfer - mu0 / p.tau_s, growth - mu1 / p.tau_s, 0.0]

    sol = solve_ivp(rhs, (0, t_end), [0.0, 0.0, p.y_live], method="LSODA", t_eval=np.linspace(0, t_end, n), rtol=1e-8, atol=1e-14)
    mu0, mu1 = sol.y[0], sol.y[1]
    mn = np.where(mu0 > 0, mu1 / np.maximum(mu0, 1e-30), np.nan) * p.mw_monomer
    return sol.t, mn


def melt_index(p, mn_g_mol):
    mw = np.asarray(mn_g_mol, float) * p.pdi
    return p.mi_k * mw ** p.mi_exp


def steady_mi(p, monomer, h2, temp_c):
    t, mn = simulate(p, monomer, h2, temp_c)
    return float(melt_index(p, mn[-1]))


def steady_mn_analytic(p, monomer, h2, temp_c):
    s = _rate_scale(p, temp_c)
    return p.mw_monomer * p.kp * s * monomer / (p.k_h * s * h2 + p.k_s * s)
