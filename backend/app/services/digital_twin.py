"""Digital Twin engine (section 7): orchestrates the mechanistic model, soft
sensors, hybrid corrector and anomaly detector for every polymerization unit.

Responsibilities
----------------
* hold the live reactor state and current setpoints per unit
* advance the twin one step (called by the simulator loop)
* answer prediction / what-if / optimization queries
* ingest LIMS lab results and feed the hybrid corrector
* keep a rolling snapshot that the API and WebSocket expose
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from pathlib import Path
from threading import RLock

import numpy as np

from app.config import get_settings
from app.models.anomaly import ANOMALY_FEATURES, AnomalyDetector
from app.models.hybrid import HybridModel
from app.models.mechanistic import (
    C_TO_K,
    ReactorState,
    mwd_curve,
    normalize_setpoints,
    simulate,
    steady_state,
)
from app.models.soft_sensor import SoftSensor
from app.plant import UNITS, Unit, get_unit

MODEL_VERSION = "twin-0.1.0"


def _feature_row(unit: Unit, setpoints: dict[str, float], monomer_conc: float) -> list[float]:
    canon = normalize_setpoints(unit, setpoints)
    return [
        canon.get("reactor_temp", unit.mv("reactor_temp").default),
        canon.get("h2_ratio", unit.reactor.h2_ref),
        canon.get("comonomer_ratio", 0.0),
        canon.get("catalyst_feed", 1.0),
        monomer_conc,
    ]


@dataclass
class UnitTwin:
    unit: Unit
    setpoints: dict[str, float]
    active_grade: str
    state: ReactorState
    soft_sensor: SoftSensor
    hybrid: HybridModel
    anomaly: AnomalyDetector
    disturbances: dict[str, float] = field(default_factory=dict)
    snapshot: dict = field(default_factory=dict)
    _lock: RLock = field(default_factory=RLock)

    # ---- lifecycle ---------------------------------------------------------
    def step(self, dt_s: float) -> dict:
        """Advance the reactor state by dt_s seconds and refresh the snapshot."""
        with self._lock:
            horizon_min = max(dt_s / 60.0, 0.1)
            final_state, quality, _traj = simulate(
                self.unit, self.setpoints, horizon_min=horizon_min,
                initial_state=self.state, disturbances=self.disturbances,
                n_points=2,
            )
            self.state = final_state
            return self._refresh_snapshot(quality.as_dict())

    def _tags(self, quality: dict[str, float]) -> dict[str, float]:
        p = self.unit.reactor
        canon = normalize_setpoints(self.unit, self.setpoints)
        pressure_bar = self.state.M * 8.314 * self.state.T / 1e5
        raw = canon["_raw"]
        tags = {
            "reactor_temp_c": round(self.state.T - C_TO_K, 3),
            "reactor_pressure_bar": round(pressure_bar, 3),
            "monomer_conc": round(self.state.M, 2),
            "catalyst_conc": round(self.state.Cstar, 6),
            "jacket_temp_c": round(self.unit.jacket_temp_default
                                   + self.disturbances.get("jacket_temp_bias", 0.0), 2),
            "production_rate_tph": quality["production_rate_tph"],
            "conversion": quality["conversion"],
            "bed_level_pct": round(float(np.clip(62.0 + 8.0 * quality["conversion"], 0, 100)), 2),
            "space_time_yield": quality["space_time_yield"],
        }
        for mv in self.unit.manipulated:
            tags[f"sp_{mv.key}"] = round(raw[mv.key], 5)
        _ = p
        return tags

    def _refresh_snapshot(self, quality: dict[str, float]) -> dict:
        row = _feature_row(self.unit, self.setpoints, self.state.M)
        soft = self.soft_sensor.predict(self.unit, self.setpoints, self.state.M) \
            if self.soft_sensor.model is not None else {}
        hybrid = self.hybrid.apply(row, {"mi": quality["mi"], "density": quality["density"]})
        tags = self._tags(quality)
        anomaly_feat = {
            "reactor_temp_c": tags["reactor_temp_c"],
            "monomer_conc": tags["monomer_conc"],
            "catalyst_conc": tags["catalyst_conc"],
            "production_rate_tph": tags["production_rate_tph"],
            "mi": hybrid["mi"],
            "density": hybrid["density"],
        }
        _ = ANOMALY_FEATURES
        anomaly = self.anomaly.score(anomaly_feat).as_dict() \
            if self.anomaly.model is not None else {"severity": "ok", "is_anomaly": False}

        self.snapshot = {
            "unit": self.unit.key,
            "ts": None,  # filled by caller with tz-aware time
            "setpoints": {mv.key: normalize_setpoints(self.unit, self.setpoints)["_raw"][mv.key]
                          for mv in self.unit.manipulated},
            "tags": tags,
            "quality_now": quality,
            "soft_sensor": {k: round(v, 4) for k, v in soft.items()},
            "hybrid": {k: round(v, 4) for k, v in hybrid.items()},
            "mwd": mwd_curve(quality["mw"], quality["pdi"]),
            "anomaly": anomaly,
            "active_grade": self.active_grade,
            "model_version": MODEL_VERSION,
        }
        return self.snapshot

    # ---- queries ---------------------------------------------------------
    def predict(self, horizon_min: int, setpoints: dict[str, float] | None = None) -> dict:
        with self._lock:
            sp = {**self.setpoints, **(setpoints or {})}
            final_state, quality, traj = simulate(
                self.unit, sp, horizon_min=horizon_min,
                initial_state=self.state, disturbances=self.disturbances,
            )
            row = _feature_row(self.unit, sp, final_state.M)
            qd = quality.as_dict()
            hybrid_final = self.hybrid.apply(row, {"mi": qd["mi"], "density": qd["density"]})
            for pt in traj:
                hb = self.hybrid.apply(
                    _feature_row(self.unit, sp, pt["monomer_conc"]),
                    {"mi": pt["mi"], "density": pt["density"]},
                )
                pt["mi_hybrid"] = round(hb["mi"], 4)
                pt["density_hybrid"] = round(hb["density"], 3)
            return {
                "setpoints": {mv.key: normalize_setpoints(self.unit, sp)["_raw"][mv.key]
                              for mv in self.unit.manipulated},
                "quality_final": qd,
                "hybrid_quality_final": {k: round(v, 4) for k, v in hybrid_final.items()},
                "trajectory": traj,
                "model_version": MODEL_VERSION,
            }

    def what_if(self, changes: dict[str, float], horizon_min: int) -> dict:
        with self._lock:
            base_sp = dict(self.setpoints)
            new_sp = {**base_sp, **changes}
            _, base_q = steady_state(self.unit, base_sp)
            pred = self.predict(horizon_min, setpoints=new_sp)
            base_qd, new_qd = base_q.as_dict(), pred["quality_final"]
            delta = {k: round(new_qd[k] - base_qd[k], 4)
                     for k in ("mi", "density", "mw", "production_rate_tph", "conversion")}
            return {
                "base_setpoints": {mv.key: normalize_setpoints(self.unit, base_sp)["_raw"][mv.key]
                                   for mv in self.unit.manipulated},
                "new_setpoints": pred["setpoints"],
                "base_quality": base_qd,
                "new_quality": new_qd,
                "delta": delta,
                "trajectory": pred["trajectory"],
            }

    def corrector(self):
        """Hybrid (LIMS-calibrated) correction as a callable for the optimisers:
        (setpoints, reactor_state, quality_dict) -> corrected quality_dict."""
        unit, hybrid = self.unit, self.hybrid

        def _apply(sp: dict, state, qd: dict) -> dict:
            row = _feature_row(unit, sp, state.M)
            out = hybrid.apply(row, {"mi": qd["mi"], "density": qd["density"]})
            return {**qd, "mi": float(out["mi"]), "density": float(out["density"])}
        return _apply

    def lab_samples(self) -> int:
        return max((c.status["n_samples"] for c in self.hybrid.correctors.values()), default=0)

    def set_setpoints(self, changes: dict[str, float]) -> dict[str, float]:
        with self._lock:
            for k, v in changes.items():
                if k in {mv.key for mv in self.unit.manipulated} and v is not None:
                    self.setpoints[k] = float(v)
            return dict(self.setpoints)

    def set_active_grade(self, grade_key: str) -> None:
        if grade_key not in self.unit.grades_by_key:
            raise KeyError(grade_key)
        self.active_grade = grade_key

    def observe_lab(self, mi: float | None, density: float | None) -> dict:
        with self._lock:
            _, q = steady_state(self.unit, self.setpoints)
            qd = q.as_dict()
            row = _feature_row(self.unit, self.setpoints, self.state.M)
            lab = {}
            if mi is not None:
                lab["mi"] = float(mi)
            if density is not None:
                lab["density"] = float(density)
            self.hybrid.observe_lab(row, {"mi": qd["mi"], "density": qd["density"]}, lab)
            return self.hybrid.status

    def inject_disturbance(self, **kw: float) -> dict:
        with self._lock:
            self.disturbances.update({k: float(v) for k, v in kw.items()})
            return dict(self.disturbances)

    def clear_disturbances(self) -> None:
        with self._lock:
            self.disturbances.clear()


class DigitalTwinEngine:
    """Holds every UnitTwin and trains the models once at startup."""

    def __init__(self) -> None:
        self.settings = get_settings()
        self.twins: dict[str, UnitTwin] = {}
        self.started_at = time.monotonic()
        self.trained = False

    def build(self) -> None:
        for key, unit in UNITS.items():
            ss = SoftSensor(unit_key=key)
            ss_path = self.settings.artifacts_dir / f"soft_sensor_{key}.joblib"
            an_path = self.settings.artifacts_dir / f"anomaly_{key}.joblib"
            n_train = int(get_settings().model_train_samples)
            try:
                ss = SoftSensor.load(ss_path)
            except Exception:
                ss.fit(unit, n=n_train)
                ss.save(ss_path)
            try:
                det = AnomalyDetector.load(an_path)
            except Exception:
                det = AnomalyDetector(unit_key=key)
                det.fit(unit, n=max(n_train // 2, 200))
                det.save(an_path)

            state, _ = steady_state(unit, unit.default_setpoints())
            twin = UnitTwin(
                unit=unit,
                setpoints=unit.default_setpoints(),
                active_grade=unit.grades[0].key,
                state=state,
                soft_sensor=ss,
                hybrid=HybridModel(unit_key=key),
                anomaly=det,
            )
            twin._refresh_snapshot(steady_state(unit, twin.setpoints)[1].as_dict())
            self.twins[key] = twin
        self.trained = True

    def get(self, unit_key: str) -> UnitTwin:
        if unit_key not in self.twins:
            get_unit(unit_key)  # raises a helpful KeyError
            raise KeyError(unit_key)
        return self.twins[unit_key]

    @property
    def uptime_s(self) -> float:
        return time.monotonic() - self.started_at

    def artifacts_path(self, name: str) -> Path:
        return self.settings.artifacts_dir / name


engine = DigitalTwinEngine()
