import numpy as np
import pytest

from jam_twin import anomaly, kinetics, sensor, validation

P = kinetics.Params()


def test_validation_flags_range_rate_and_outliers():
    x = np.full(50, 80.0); x[10] = 400.0; x[20] = 79.0 + 30; x[30] = np.nan
    ok = validation.validate(x, 0, 150, max_rate=10.0)
    assert not ok[10] and not ok[30] and ok[0] and ok[40]


def test_more_hydrogen_gives_lower_mn_and_higher_mi():
    lo, hi = kinetics.steady_mi(P, 1.0, 0.002, 80), kinetics.steady_mi(P, 1.0, 0.02, 80)
    assert hi > lo
    assert kinetics.simulate(P, 1.0, 0.02, 80)[1][-1] < kinetics.simulate(P, 1.0, 0.002, 80)[1][-1]


def test_ode_matches_analytic_steady_mn():
    t, mn = kinetics.simulate(P, 1.0, 0.01, 80, t_end=10 * 3600.0)
    assert mn[-1] == pytest.approx(kinetics.steady_mn_analytic(P, 1.0, 0.01, 80), rel=0.01)


def make_data(n=300, seed=0, bias=1.0):
    rng = np.random.default_rng(seed)
    h2 = np.exp(rng.uniform(np.log(1e-3), np.log(3e-2), n)); m = rng.uniform(0.6, 1.4, n); t = rng.uniform(72, 88, n)
    true_p = kinetics.Params(kp=P.kp * bias)
    log_mi = sensor.kinetic_log_mi(true_p, h2, m, t)
    return h2, m, t, log_mi + rng.normal(0, 0.03, n)


def test_pls_sensor_metrics_on_holdout():
    h2, m, t, y = make_data(400, seed=1); X = sensor.features(h2, m, t)
    pls = sensor.fit_pls(X[:300], y[:300], 4); yhat = pls.predict(X[300:])
    r = sensor.metrics(np.exp(y[300:]), np.exp(yhat))
    assert r["r2"] > 0.9 and r["mape"] < 0.25


def test_residual_learning_beats_biased_kinetic_model():
    h2, m, t, y = make_data(200, seed=2, bias=1.3)                       # plant propagates 30 % faster than the model assumes
    base = sensor.kinetic_log_mi(P, h2[100:], m[100:], t[100:])
    res = sensor.ResidualModel(P).fit(h2[:100], m[:100], t[:100], y[:100]).predict(h2[100:], m[100:], t[100:])
    assert np.sqrt(np.mean((res - y[100:]) ** 2)) < 0.5 * np.sqrt(np.mean((base - y[100:]) ** 2))


def test_optimiser_reaches_target_mi():
    target = 2.0 * kinetics.steady_mi(P, 1.0, 0.005, 80)
    h2, t, mi = sensor.optimise_setpoints(P, target, 1.0)
    assert mi == pytest.approx(target, rel=0.02) and 70 <= t <= 90


def test_anomaly_detector_finds_injected_faults_with_few_false_alarms():
    rng = np.random.default_rng(0)
    Xn = rng.normal(0, 1, (3000, 5)); det = anomaly.AnomalyDetector().fit(Xn)
    test_n = rng.normal(0, 1, (1000, 5)); test_f = rng.normal(0, 1, (200, 5)) + 6.0
    assert np.mean(det.level(test_n) != "info") < 0.05
    assert np.mean(det.level(test_f) != "info") > 0.9
