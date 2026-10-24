"""Anomaly detection with Isolation Forest (FR-8.1) and three alert levels (FR-8.3)."""
import numpy as np
from sklearn.ensemble import IsolationForest


class AnomalyDetector:
    def __init__(self, seed=0):
        self.model = IsolationForest(n_estimators=200, random_state=seed)

    def fit(self, X):
        self.model.fit(X)
        s = -self.model.score_samples(X)
        self.warn, self.crit = np.quantile(s, 0.99), np.quantile(s, 0.999)
        return self

    def level(self, X):
        s = -self.model.score_samples(X)
        return np.where(s >= self.crit, "critical", np.where(s >= self.warn, "warning", "info"))
