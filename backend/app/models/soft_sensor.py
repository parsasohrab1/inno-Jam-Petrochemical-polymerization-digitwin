"""Soft sensors for quality variables (FR-2).

A PLS regression maps easily-measured process variables (reactor temperature,
H2/monomer, comonomer/monomer, catalyst feed, monomer partial pressure proxy)
onto melt index and density. The training set is generated from the mechanistic
model over the operating envelope with measurement noise, then the model is
scored with R2 / RMSE / MAPE on a hold-out split.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import joblib
import numpy as np
from sklearn.cross_decomposition import PLSRegression
from sklearn.metrics import mean_absolute_percentage_error, mean_squared_error, r2_score
from sklearn.model_selection import train_test_split

from app.models.mechanistic import normalize_setpoints, steady_state
from app.plant import Unit

FEATURES = ["reactor_temp", "h2_ratio", "comonomer_ratio", "catalyst_feed", "monomer_conc"]
TARGETS = ["mi", "density"]


@dataclass
class SoftSensorMetrics:
    r2: dict[str, float]
    rmse: dict[str, float]
    mape: dict[str, float]
    n_train: int
    n_test: int

    def as_dict(self) -> dict:
        return {
            "r2": {k: round(v, 4) for k, v in self.r2.items()},
            "rmse": {k: round(v, 4) for k, v in self.rmse.items()},
            "mape": {k: round(v, 4) for k, v in self.mape.items()},
            "n_train": self.n_train,
            "n_test": self.n_test,
        }


@dataclass
class SoftSensor:
    unit_key: str
    n_components: int = 4
    model: PLSRegression | None = None
    x_mean: np.ndarray | None = None
    x_std: np.ndarray | None = None
    y_log_mi: bool = True
    metrics: SoftSensorMetrics | None = None
    _rng: np.random.Generator = field(default_factory=lambda: np.random.default_rng(42))

    # ---- feature engineering ------------------------------------------------
    def _row(self, unit: Unit, setpoints: dict[str, float], monomer_conc: float) -> list[float]:
        canon = normalize_setpoints(unit, setpoints)
        return [
            canon.get("reactor_temp", unit.mv("reactor_temp").default),
            canon.get("h2_ratio", unit.reactor.h2_ref),
            canon.get("comonomer_ratio", 0.0),
            canon.get("catalyst_feed", 1.0),
            monomer_conc,
        ]

    def _transform_y(self, y: np.ndarray) -> np.ndarray:
        y = y.copy()
        if self.y_log_mi:
            y[:, 0] = np.log(np.clip(y[:, 0], 1e-3, None))
        return y

    def _inverse_y(self, y: np.ndarray) -> np.ndarray:
        y = np.atleast_2d(y).copy()
        if self.y_log_mi:
            y[:, 0] = np.exp(y[:, 0])
        return y

    # ---- training ---------------------------------------------------------
    def generate_dataset(self, unit: Unit, n: int = 900) -> tuple[np.ndarray, np.ndarray]:
        mvs = unit.manipulated
        X, Y = [], []
        for _ in range(n):
            sp = {}
            for mv in mvs:
                sp[mv.key] = float(self._rng.uniform(mv.lo, mv.hi))
            state, q = steady_state(unit, sp)
            row = self._row(unit, sp, state.M)
            # measurement noise
            row = [v * (1.0 + self._rng.normal(0, 0.01)) for v in row]
            mi = q.mi * (1.0 + self._rng.normal(0, 0.05))
            dens = q.density + self._rng.normal(0, 0.8)
            X.append(row)
            Y.append([mi, dens])
        return np.asarray(X, float), np.asarray(Y, float)

    def fit(self, unit: Unit, n: int = 900) -> SoftSensorMetrics:
        X, Y = self.generate_dataset(unit, n)
        Xtr, Xte, Ytr, Yte = train_test_split(X, Y, test_size=0.25, random_state=7)

        self.x_mean = Xtr.mean(axis=0)
        self.x_std = Xtr.std(axis=0) + 1e-9
        Xtr_s = (Xtr - self.x_mean) / self.x_std
        Xte_s = (Xte - self.x_mean) / self.x_std

        self.model = PLSRegression(n_components=self.n_components, scale=False)
        self.model.fit(Xtr_s, self._transform_y(Ytr))

        pred = self._inverse_y(self.model.predict(Xte_s))
        r2, rmse, mape = {}, {}, {}
        for i, name in enumerate(TARGETS):
            r2[name] = float(r2_score(Yte[:, i], pred[:, i]))
            rmse[name] = float(np.sqrt(mean_squared_error(Yte[:, i], pred[:, i])))
            mape[name] = float(mean_absolute_percentage_error(Yte[:, i], pred[:, i]))
        self.metrics = SoftSensorMetrics(r2, rmse, mape, len(Xtr), len(Xte))
        return self.metrics

    # ---- inference ------------------------------------------------------
    def predict(self, unit: Unit, setpoints: dict[str, float],
                monomer_conc: float) -> dict[str, float]:
        if self.model is None:
            raise RuntimeError("SoftSensor not fitted")
        row = np.asarray([self._row(unit, setpoints, monomer_conc)], float)
        row_s = (row - self.x_mean) / self.x_std
        pred = self._inverse_y(self.model.predict(row_s))[0]
        return {"mi": float(pred[0]), "density": float(pred[1])}

    # ---- persistence --------------------------------------------------
    def save(self, path: Path) -> None:
        joblib.dump(self, path)

    @staticmethod
    def load(path: Path) -> SoftSensor:
        return joblib.load(path)
