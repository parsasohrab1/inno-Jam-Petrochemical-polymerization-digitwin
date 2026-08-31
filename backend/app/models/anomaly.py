"""Process anomaly detection (FR-8).

An Isolation Forest is trained on synthetic "normal" operation (setpoints jittered
around each grade's recipe). At runtime the live feature vector is scored; scores
below a threshold raise an alert whose severity depends on how far outside the
normal envelope the point sits.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import joblib
import numpy as np
from sklearn.ensemble import IsolationForest

from app.models.mechanistic import simulate
from app.plant import Unit

ANOMALY_FEATURES = ["reactor_temp_c", "monomer_conc", "catalyst_conc",
                    "production_rate_tph", "mi", "density"]


@dataclass
class AnomalyResult:
    is_anomaly: bool
    score: float
    severity: str          # ok | info | warning | critical
    contributions: dict[str, float]

    def as_dict(self) -> dict:
        return {
            "is_anomaly": self.is_anomaly,
            "score": round(self.score, 4),
            "severity": self.severity,
            "contributions": {k: round(v, 3) for k, v in self.contributions.items()},
        }


@dataclass
class AnomalyDetector:
    unit_key: str
    model: IsolationForest | None = None
    mean_: np.ndarray | None = None
    std_: np.ndarray | None = None
    warn_score: float = 0.0
    crit_score: float = -0.15

    def fit(self, unit: Unit, n: int = 600) -> None:
        rng = np.random.default_rng(11)
        rows = []
        for _ in range(n):
            sp = {}
            for mv in unit.manipulated:
                span = mv.hi - mv.lo
                sp[mv.key] = float(np.clip(mv.default + rng.normal(0, 0.09 * span),
                                           mv.lo, mv.hi))
            # include the slow disturbances the live twin actually experiences
            dist = {
                "jacket_temp_bias": float(rng.uniform(-3.5, 3.5)),
                "catalyst_activity_factor": float(rng.uniform(0.8, 1.15)),
            }
            state, q, _ = simulate(unit, sp, horizon_min=150, n_points=2,
                                   disturbances=dist, fast=True)
            rows.append([state.T - 273.15, state.M, state.Cstar,
                         q.production_rate_tph, q.mi, q.density])
        X = np.asarray(rows, float)
        self.mean_ = X.mean(axis=0)
        self.std_ = X.std(axis=0) + 1e-9
        Xs = (X - self.mean_) / self.std_
        self.model = IsolationForest(n_estimators=200, contamination=0.01,
                                     random_state=42)
        self.model.fit(Xs)
        train_scores = self.model.decision_function(Xs)
        self.warn_score = float(np.quantile(train_scores, 0.01)) - 0.03
        self.crit_score = float(np.quantile(train_scores, 0.002)) - 0.08

    def score(self, features: dict[str, float]) -> AnomalyResult:
        if self.model is None:
            raise RuntimeError("AnomalyDetector not fitted")
        x = np.asarray([[features.get(k, 0.0) for k in ANOMALY_FEATURES]], float)
        xs = (x - self.mean_) / self.std_
        score = float(self.model.decision_function(xs)[0])
        z = np.abs(xs[0])
        contributions = {k: float(v) for k, v in zip(ANOMALY_FEATURES, z, strict=False)}

        if score < self.crit_score:
            severity = "critical"
        elif score < self.warn_score:
            severity = "warning"
        elif score < self.warn_score + 0.05:
            severity = "info"
        else:
            severity = "ok"
        return AnomalyResult(
            is_anomaly=severity in ("warning", "critical"),
            score=score, severity=severity, contributions=contributions,
        )

    def save(self, path: Path) -> None:
        joblib.dump(self, path)

    @staticmethod
    def load(path: Path) -> AnomalyDetector:
        return joblib.load(path)
