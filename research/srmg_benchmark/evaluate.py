"""Rolling-origin evaluation and block-bootstrap RMSE differences."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from . import models


@dataclass
class EvalResult:
    y_true: np.ndarray
    preds: dict[str, np.ndarray]
    transition_mask: np.ndarray


def rolling_eval(
    X: np.ndarray,
    y: np.ndarray,
    grades: np.ndarray,
    transition: np.ndarray,
    *,
    test_start: int = 166,
    seed: int = 42,
) -> EvalResult:
    """One-step-ahead from sample `test_start` through end (1-based indexing: 166..331)."""
    names = [
        "last_lab_same_grade",
        "last_lab_any_grade",
        "ridge",
        "random_forest",
        "jit",
    ]
    preds = {n: [] for n in names}
    y_true = []
    trans = []
    for t in range(test_start - 1, len(y)):
        X_tr, y_tr = X[:t], y[:t]
        x_te = X[t]
        preds["last_lab_same_grade"].append(models.last_lab_same_grade(y, grades, t))
        preds["last_lab_any_grade"].append(models.last_sample_baseline(y, t))
        preds["ridge"].append(models.predict_ridge(X_tr, y_tr, x_te))
        preds["random_forest"].append(models.predict_rf(X_tr, y_tr, x_te, seed=seed))
        preds["jit"].append(models.predict_jit(X_tr, y_tr, x_te))
        y_true.append(y[t])
        trans.append(transition[t])
    return EvalResult(
        y_true=np.asarray(y_true, float),
        preds={k: np.asarray(v, float) for k, v in preds.items()},
        transition_mask=np.asarray(trans, bool),
    )


def metrics(y: np.ndarray, yhat: np.ndarray) -> dict[str, float]:
    y, yhat = np.asarray(y, float), np.asarray(yhat, float)
    ss = np.sum((y - y.mean()) ** 2)
    return {
        "rmse": float(np.sqrt(np.mean((y - yhat) ** 2))),
        "r2": float(1.0 - np.sum((y - yhat) ** 2) / ss) if ss > 0 else float("nan"),
        "mape": float(np.mean(np.abs((y - yhat) / np.maximum(np.abs(y), 1e-6))) * 100.0),
    }


def block_bootstrap_rmse_diff(
    y: np.ndarray,
    yhat: np.ndarray,
    y_base: np.ndarray,
    *,
    block: int = 5,
    n_boot: int = 5000,
    seed: int = 42,
) -> tuple[float, float]:
    """95% interval for RMSE(model) - RMSE(baseline)."""
    rng = np.random.default_rng(seed)
    n = len(y)
    n_blk = int(np.ceil(n / block))
    diffs = []
    for _ in range(n_boot):
        starts = rng.integers(0, n - block + 1, size=n_blk)
        idx = np.concatenate([np.arange(s, min(s + block, n)) for s in starts])[:n]
        rmse_m = np.sqrt(np.mean((y[idx] - yhat[idx]) ** 2))
        rmse_b = np.sqrt(np.mean((y[idx] - y_base[idx]) ** 2))
        diffs.append(rmse_m - rmse_b)
    arr = np.asarray(diffs)
    return float(np.quantile(arr, 0.025)), float(np.quantile(arr, 0.975))