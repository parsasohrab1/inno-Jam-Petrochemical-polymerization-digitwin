"""Logic tests for SRMG benchmark helpers (synthetic only)."""
import numpy as np

from research.srmg_benchmark import models
from research.srmg_benchmark.evaluate import metrics, rolling_eval


def test_last_grade_baseline_uses_same_grade():
    y = np.array([0.1, 0.2, 0.3, 0.9])
    grades = np.array([1, 1, 2, 2])
    assert models.last_lab_same_grade(y, grades, 3) == 0.3
    assert models.last_lab_same_grade(y, grades, 1) == y[0]


def test_metrics_perfect_prediction():
    y = np.array([1.0, 2.0, 3.0])
    m = metrics(y, y)
    assert m["rmse"] == 0.0
    assert m["r2"] == 1.0


def test_rolling_eval_shapes_on_tiny_series():
    X = np.random.default_rng(0).normal(size=(20, 4))
    y = X[:, 0] * 0.1 + 0.05
    grades = np.ones(20, dtype=int)
    transition = np.zeros(20, dtype=bool)
    ev = rolling_eval(X, y, grades, transition, test_start=10)
    assert len(ev.y_true) == 11
    assert set(ev.preds) == {
        "last_lab_same_grade",
        "last_lab_any_grade",
        "ridge",
        "random_forest",
        "jit",
    }