"""Rolling-origin soft sensors and baselines for MI3."""
from __future__ import annotations

import numpy as np
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import Ridge
from sklearn.model_selection import KFold


ALPHAS = np.logspace(-3, 3, 13)


def last_lab_same_grade(y: np.ndarray, grades: np.ndarray, t: int) -> float:
    g = grades[t]
    hist = np.where(grades[:t] == g)[0]
    if len(hist) == 0:
        return float(y[t - 1])
    return float(y[hist[-1]])


def last_sample_baseline(y: np.ndarray, t: int) -> float:
    return float(y[t - 1])


def _ridge_cv_alpha(X: np.ndarray, y: np.ndarray, *, n_splits: int = 5) -> float:
    n = len(y)
    if n < n_splits + 1:
        return 1.0
    kf = KFold(n_splits=min(n_splits, n), shuffle=False)
    best_a, best_mse = ALPHAS[0], np.inf
    for a in ALPHAS:
        mses = []
        for tr, va in kf.split(X):
            if len(va) == 0:
                continue
            m = Ridge(alpha=float(a)).fit(X[tr], y[tr])
            mses.append(float(np.mean((y[va] - m.predict(X[va])) ** 2)))
        if mses and np.mean(mses) < best_mse:
            best_mse = np.mean(mses)
            best_a = a
    return float(best_a)


def predict_ridge(X_tr: np.ndarray, y_tr: np.ndarray, x_te: np.ndarray) -> float:
    a = _ridge_cv_alpha(X_tr, y_tr)
    return float(Ridge(alpha=a).fit(X_tr, y_tr).predict(x_te.reshape(1, -1))[0])


def predict_rf(X_tr: np.ndarray, y_tr: np.ndarray, x_te: np.ndarray, *, seed: int = 42) -> float:
    if len(y_tr) < 3:
        return float(np.mean(y_tr))
    m = RandomForestRegressor(n_estimators=100, random_state=seed, n_jobs=1)
    m.fit(X_tr, y_tr)
    return float(m.predict(x_te.reshape(1, -1))[0])


def predict_jit(X_tr: np.ndarray, y_tr: np.ndarray, x_te: np.ndarray, k: int = 10) -> float:
    """Inverse-distance weighted average of k nearest training targets."""
    if len(y_tr) == 0:
        return 0.0
    if len(y_tr) <= k:
        return float(np.mean(y_tr))
    d = np.linalg.norm(X_tr - x_te, axis=1)
    idx = np.argsort(d)[:k]
    w = 1.0 / (d[idx] + 1e-8)
    w /= w.sum()
    return float(np.dot(w, y_tr[idx]))