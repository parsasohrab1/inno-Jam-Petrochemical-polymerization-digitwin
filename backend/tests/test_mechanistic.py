import numpy as np
import pytest

from app.models.mechanistic import mwd_curve, simulate, steady_state
from app.plant import UNITS


@pytest.mark.parametrize("key", list(UNITS))
def test_steady_state_physical_ranges(key):
    unit = UNITS[key]
    state, q = steady_state(unit, unit.default_setpoints())
    d = q.as_dict()
    assert 0.0 < d["mi"] < 200.0
    assert 850.0 < d["density"] < 975.0
    assert 5e4 < d["mw"] < 1.2e6
    assert 1.5 < d["pdi"] < 12.0
    assert 0.0 < d["conversion"] <= 1.0
    assert d["production_rate_tph"] > 0.0
    # reactor tracks its temperature setpoint within controller authority
    assert abs(d["reactor_temp_c"] - unit.mv("reactor_temp").default) < 12.0


def test_hydrogen_lowers_molecular_weight_and_raises_mi():
    unit = UNITS["HDPE-1"]
    lo = unit.default_setpoints() | {"h2_c2": 0.05}
    hi = unit.default_setpoints() | {"h2_c2": 0.45}
    _, q_lo = steady_state(unit, lo)
    _, q_hi = steady_state(unit, hi)
    assert q_hi.mw < q_lo.mw
    assert q_hi.mi > q_lo.mi


def test_comonomer_lowers_density():
    unit = UNITS["LLDPE-1"]
    base = unit.default_setpoints() | {"comonomer_c2": 0.0}
    com = unit.default_setpoints() | {"comonomer_c2": 0.18}
    _, q_base = steady_state(unit, base)
    _, q_com = steady_state(unit, com)
    assert q_com.density < q_base.density


def test_temperature_excursion_on_cooling_loss():
    unit = UNITS["PP-1"]
    state, _ = steady_state(unit, unit.default_setpoints())
    # lose ~65% of the jacket heat-transfer duty (fouling / pump trip)
    _, q, traj = simulate(unit, unit.default_setpoints(), horizon_min=25,
                          initial_state=state,
                          disturbances={"ua_factor": 0.35}, n_points=26)
    assert traj[-1]["reactor_temp_c"] > traj[0]["reactor_temp_c"] + 2.0


def test_mwd_curve_shape():
    c = mwd_curve(2.5e5, 4.0, n=50)
    assert len(c["logM"]) == len(c["w"]) == 50
    assert max(c["w"]) == pytest.approx(1.0)
    assert np.all(np.array(c["w"]) >= 0.0)
