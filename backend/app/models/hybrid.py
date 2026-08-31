"""Hybrid corrector (FR-4): mechanistic prediction + learned residual.

The mechanistic model is unbiased in shape but drifts against reality (catalyst
batch, fouling, sensor calibration). Every time a LIMS lab result arrives we push
`(features, lab_value - mechanistic_value)` into a ring buffer and refit a small
Ridge model on the residuals. The online correction is:

    y_hybrid = y_mechanistic + residual_model(features)     (clipped)

Until enough lab points are seen the corrector falls back to an EWMA bias.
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
    max_buffer: int = 200
    ewma_alpha: float = 0.25
    max_rel_correction: float = 0.4
    _feat: deque = field(default_factory=lambda: deque(maxlen=200))
    _resid: deque = field(default_factory=lambda: deque(maxlen=200))
    _ewma_bias: float = 0.0
    _model: Ridge | None = None
    _fitted: bool = False

    def observe(self, features: list[float], mechanistic_value: float, lab_value: float) -> None:
        residual = lab_value - mechanistic_value
        self._feat.append(list(features))
        self._resid.append(residual)
        self._ewma_bias = (1 - self.ewma_alpha) * self._ewma_bias + self.ewma_alpha * residual
        if len(self._resid) >= _MIN_SAMPLES_FOR_MODEL:
            X = np.asarray(self._feat, float)
            y = np.asarray(self._resid, float)
            model = Ridge(alpha=1.0)
            model.fit(X, y)
            self._model = model
            self._fitted = True

    def correct(self, features: list[float], mechanistic_value: float) -> float:
        if not self._fitted or self._model is None:
            delta = self._ewma_bias
        else:
            delta = float(self._model.predict(np.asarray([features], float))[0])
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
            "ewma_bias": round(self._ewma_bias, 5),
            "residual_std": round(float(resid.std()), 5),
        }


@dataclass
class HybridModel:
    unit_key: str
    correctors: dict[str, ResidualCorrector] = field(default_factory=dict)

    def __post_init__(self) -> None:
        for t in ("mi", "density"):
            self.correctors.setdefault(t, ResidualCorrector(target=t))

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
