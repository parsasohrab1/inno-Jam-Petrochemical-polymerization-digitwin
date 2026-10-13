"""Hybrid corrector (FR-4): mechanistic prediction + learned residual.

The mechanistic model is unbiased in shape but drifts against reality (catalyst
batch, fouling, sensor calibration). Every time a LIMS lab result arrives we push
`(features, lab_value - mechanistic_value)` into a ring buffer and refit a small
Ridge model on the residuals. The online correction is:

    y_hybrid = y_mechanistic + residual_model(features)     (clipped)

Until enough lab points are seen the corrector falls back to an EWMA bias.

Melt index spans decades and the model error is *multiplicative* (MI ~ Mw^3.4, so
a few-percent kinetic mismatch becomes ~20 % in MI). The MI corrector therefore
works in **log space** (residual = ln(lab / mechanistic), applied as a ratio);
density keeps the additive form.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field

import numpy as np
from sklearn.linear_model import Ridge

_MIN_SAMPLES_FOR_MODEL = 12


@dataclass
class ResidualCorrector:
    target: str
    log_space: bool = False       # multiplicative (ratio) correction, e.g. melt index
    max_buffer: int = 200
    ewma_alpha: float = 0.25
    max_rel_correction: float = 0.4
    _feat: deque = field(default_factory=lambda: deque(maxlen=200))
    _resid: deque = field(default_factory=lambda: deque(maxlen=200))
    _ewma_bias: float = 0.0
    _model: Ridge | None = None
    _fitted: bool = False
    _mu: np.ndarray | None = None
    _sd: np.ndarray | None = None

    def observe(self, features: list[float], mechanistic_value: float, lab_value: float) -> None:
        if self.log_space and lab_value > 0 and mechanistic_value > 0:
            residual = float(np.log(lab_value / mechanistic_value))
        else:
            residual = lab_value - mechanistic_value
        self._feat.append(list(features))
        self._resid.append(residual)
        self._ewma_bias = (1 - self.ewma_alpha) * self._ewma_bias + self.ewma_alpha * residual
        if len(self._resid) >= _MIN_SAMPLES_FOR_MODEL:
            X = np.asarray(self._feat, float)
            y = np.asarray(self._resid, float)
            # standardise with a floor (2 % of the mean) so a narrow calibration
            # campaign cannot produce wild slopes when the optimiser moves far away
            mu = X.mean(axis=0)
            sd = np.maximum(X.std(axis=0), 0.02 * np.abs(mu) + 1e-9)
            model = Ridge(alpha=3.0)
            model.fit((X - mu) / sd, y)
            self._model, self._mu, self._sd = model, mu, sd
            self._fitted = True

    def correct(self, features: list[float], mechanistic_value: float) -> float:
        if not self._fitted or self._model is None:
            delta = self._ewma_bias
        else:
            z = (np.asarray([features], float) - self._mu) / self._sd
            delta = float(self._model.predict(z)[0])
        if self.log_space and mechanistic_value > 0:
            delta = float(np.clip(delta, -self.max_rel_correction, self.max_rel_correction))
            return float(mechanistic_value * np.exp(delta))
        cap = self.max_rel_correction * abs(mechanistic_value) + 1e-9
        delta = float(np.clip(delta, -cap, cap))
        return mechanistic_value + delta

    @property
    def status(self) -> dict:
        resid = np.asarray(self._resid, float) if self._resid else np.zeros(1)
        return {
            "target": self.target,
            "n_samples": len(self._resid),
            "mode": "residual-model" if self._fitted else "ewma-bias",
            "space": "log" if self.log_space else "additive",
            "ewma_bias": round(self._ewma_bias, 5),
            "residual_std": round(float(resid.std()), 5),
        }


@dataclass
class HybridModel:
    unit_key: str
    correctors: dict[str, ResidualCorrector] = field(default_factory=dict)

    def __post_init__(self) -> None:
        for t in ("mi", "density"):
            self.correctors.setdefault(
                t, ResidualCorrector(target=t, log_space=(t == "mi")))

    def observe_lab(self, features: list[float], mechanistic: dict[str, float],
                    lab: dict[str, float]) -> None:
        for t, corr in self.correctors.items():
            if t in lab and t in mechanistic:
                corr.observe(features, mechanistic[t], lab[t])

    def apply(self, features: list[float], mechanistic: dict[str, float]) -> dict[str, float]:
        out = dict(mechanistic)
        for t, corr in self.correctors.items():
            if t in mechanistic:
                out[t] = corr.correct(features, mechanistic[t])
        return out

    @property
    def status(self) -> dict:
        return {t: c.status for t, c in self.correctors.items()}
