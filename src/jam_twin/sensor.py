"""PLS virtual sensor (FR-2.1/2.2/2.4), residual learning on top of the kinetic model (FR-4.1) and set-point optimisation (FR-6.2)."""
import numpy as np
from scipy.optimize import minimize
from sklearn.cross_decomposition import PLSRegression
from sklearn.linear_model import Ridge

from . import kinetics


def metrics(y, yhat):
    y, yhat = np.asarray(y, float), np.asarray(yhat, float).ravel()
    ss = np.sum((y - y.mean()) ** 2)
    return dict(r2=float(1 - np.sum((y - yhat) ** 2) / ss), rmse=float(np.sqrt(np.mean((y - yhat) ** 2))), mape=float(np.mean(np.abs((y - yhat) / y))))


def features(h2, monomer, temp_c):
    h2, m, t = (np.asarray(v, float) for v in (h2, monomer, temp_c))
    return np.column_stack([np.log(h2), np.log(m), t, np.log(h2) * t / 100.0, np.log(m) * np.log(h2)])


def fit_pls(X, log_mi, n_components=3):
    return PLSRegression(n_components=n_components).fit(X, log_mi)


def kinetic_log_mi(p, h2, monomer, temp_c):
    return np.log([kinetics.steady_mi(p, m, h, t) for h, m, t in zip(h2, monomer, temp_c)])


class ResidualModel:
    """log MI = kinetic prediction (possibly biased) + ridge correction learned from plant-like data."""
    def __init__(self, p, alpha=1e-3):
        self.p, self.reg = p, Ridge(alpha=alpha)

    def fit(self, h2, monomer, temp_c, log_mi):
        self.reg.fit(features(h2, monomer, temp_c), np.asarray(log_mi) - kinetic_log_mi(self.p, h2, monomer, temp_c)); return self

    def predict(self, h2, monomer, temp_c):
        return kinetic_log_mi(self.p, h2, monomer, temp_c) + self.reg.predict(features(h2, monomer, temp_c))


def optimise_setpoints(p, target_mi, monomer, temp_bounds=(70.0, 90.0), h2_bounds=(1e-4, 5e-2), temp_cost=0.0):
    """Choose hydrogen and temperature to reach `target_mi` (SLSQP, bounded); returns (h2, temp_c, achieved_mi)."""
    f = lambda v: (np.log(kinetics.steady_mi(p, monomer, np.exp(v[0]), v[1])) - np.log(target_mi)) ** 2 + temp_cost * (v[1] - 80.0) ** 2
    r = minimize(f, x0=[np.log(5e-3), 80.0], bounds=[(np.log(h2_bounds[0]), np.log(h2_bounds[1])), temp_bounds], method="SLSQP")
    h2, t = float(np.exp(r.x[0])), float(r.x[1])
    return h2, t, kinetics.steady_mi(p, monomer, h2, t)
