from app.models.anomaly import AnomalyDetector
from app.models.hybrid import HybridModel
from app.models.mechanistic import steady_state
from app.models.soft_sensor import SoftSensor
from app.plant import UNITS


def test_soft_sensor_trains_and_scores():
    unit = UNITS["PP-1"]
    ss = SoftSensor(unit_key="PP-1")
    m = ss.fit(unit, n=250)
    assert m.r2["mi"] > 0.6
    assert m.r2["density"] > 0.6
    state, _ = steady_state(unit, unit.default_setpoints())
    pred = ss.predict(unit, unit.default_setpoints(), state.M)
    assert pred["mi"] > 0


def test_hybrid_corrector_reduces_bias():
    hm = HybridModel(unit_key="PP-1")
    feats = [78.0, 0.02, 0.03, 1.0, 40.0]
    # mechanistic says 3.0, lab consistently says 3.5 -> corrector should learn +0.5
    for _ in range(20):
        hm.observe_lab(feats, {"mi": 3.0, "density": 900.0},
                       {"mi": 3.5, "density": 902.0})
    out = hm.apply(feats, {"mi": 3.0, "density": 900.0})
    assert abs(out["mi"] - 3.5) < 0.2
    assert out["density"] > 900.0


def test_anomaly_detector_flags_out_of_envelope():
    unit = UNITS["HDPE-1"]
    det = AnomalyDetector(unit_key="HDPE-1")
    det.fit(unit, n=300)
    state, q = steady_state(unit, unit.default_setpoints())
    normal = {"reactor_temp_c": state.T - 273.15, "monomer_conc": state.M,
              "catalyst_conc": state.Cstar, "production_rate_tph": q.production_rate_tph,
              "mi": q.mi, "density": q.density}
    weird = dict(normal)
    weird["reactor_temp_c"] += 40.0
    weird["production_rate_tph"] *= 3.0
    weird["mi"] *= 20.0
    assert det.score(normal).severity in ("ok", "info")
    assert det.score(weird).is_anomaly
