"""OPC UA ingestion, tag validation (FR-1.5) and the TRL evaluator."""
import asyncio
import time

import numpy as np

from app import trl
from app.ingestion.validation import CORE_TAG_SPECS, GOOD, UNCERTAIN, TagValidator


def _warm(v: TagValidator, n: int = 60, base: float = 78.0) -> float:
    rng = np.random.default_rng(1)
    for i in range(n):
        v.check(base + rng.normal(0, 0.05), 1000.0 + i, 1000.0 + i)
    return 1000.0 + n


def test_range_glitch_and_fast_change():
    spec = CORE_TAG_SPECS["reactor_temp_c"]

    def fresh():
        v = TagValidator("t", spec)
        return v, _warm(v)

    v, t = fresh()
    r = v.check(500.0, t, t)                         # outside the physical range
    assert "range" in r.flags and r.quality == UNCERTAIN and abs(r.value - 78) < 1
    v, t = fresh()
    r = v.check(120.0, t, t)                         # +40 C in 1 s: instrument glitch
    assert "glitch_rate" in r.flags and abs(r.value - 78) < 1
    v, t = fresh()
    r = v.check(78.9, t, t)                          # +0.9 C/s: fast but plausible -> pass + flag
    assert r.quality == GOOD and "fast_change" in r.flags


def test_missing_stale_and_expiry():
    spec = CORE_TAG_SPECS["reactor_temp_c"]
    v = TagValidator("t", spec)
    t = _warm(v)
    r = v.check(float("nan"), t, t)
    assert "missing" in r.flags and r.quality == UNCERTAIN       # T-2: last valid value
    r = v.check(78.0, t - 60, t + 1)
    assert "stale" in r.flags
    r = v.check(float("nan"), t + 120, t + 120)                   # substitute too old
    assert r.quality == 0


def test_frozen_sensor():
    v = TagValidator("t", CORE_TAG_SPECS["reactor_temp_c"])
    t = _warm(v)
    r = None
    for k in range(80):
        r = v.check(78.123, t + k, t + k)
    assert "frozen" in r.flags and r.quality == UNCERTAIN


async def test_opcua_ingestion_end_to_end():
    """Real OPC UA server + client: data flows, a step change raises an alert fast."""
    from app.ingestion.dcs_emulator import DcsEmulator
    from app.ingestion.opcua_client import IngestionService

    emu = DcsEmulator(units=["PP-1"], tick_s=0.5)
    await emu.start()
    svc = IngestionService(emu.endpoint, units=["PP-1"], period_s=0.5, max_stale_s=6.0)
    try:
        await svc.start()
        for _ in range(80):
            if svc.stats.cycles >= 6:
                break
            await asyncio.sleep(0.25)
        assert svc.stats.connected and svc.stats.cycles >= 6
        r = svc.latest["PP-1"]["reactor_temp_c"]
        assert r.quality == GOOD and 60 < r.value < 100
        t0 = time.time()
        emu.inject("PP-1", "reactor_temp_c", "step", delta=9.0, duration_s=10)
        alert = None
        for _ in range(60):
            alert = svc.alert_after(t0, "PP-1", "excursion")
            if alert:
                break
            await asyncio.sleep(0.25)
        assert alert is not None and alert.t_alert - t0 < 10.0
    finally:
        await svc.stop()
        await emu.stop()


def _fake_report(passing: bool = True) -> dict:
    ids = [c["id"] for lv in trl.LEVELS for c in lv["criteria"] if c["kind"] == "check"]
    return {"meta": {"finished": "2099-01-01T00:00:00+00:00", "commit": "test", "quick": False},
            "summary": {"checks": len(ids), "passed": len(ids), "failed": 0},
            "checks": [{"id": i, "passed": passing, "title_fa": i, "requirement": "x", "metric": "m",
                        "value": 1.0, "op": "<=", "threshold": 2.0, "unit": "", "detail": "",
                        "error": None} for i in ids]}


def test_trl_is_computed_from_evidence(monkeypatch):
    monkeypatch.setattr(trl, "_report", lambda: None)
    assert trl.evaluate()["current_trl"] < 5                       # no evidence -> cannot claim TRL 5
    monkeypatch.setattr(trl, "_report", lambda: _fake_report(True))
    ev = trl.evaluate()
    assert ev["current_trl"] >= 5 and ev["target_met"]
    assert ev["levels"][5]["status"] == "not_met"                  # TRL 6 needs real plant evidence
    monkeypatch.setattr(trl, "_report", lambda: _fake_report(False))
    assert trl.evaluate()["current_trl"] < 5                       # failing checks lower the level


def test_trl_api(client):
    r = client.get("/api/v1/trl")
    assert r.status_code == 200
    body = r.json()
    assert body["target_trl"] == 5 and len(body["levels"]) == 9
    assert client.get("/api/v1/ingestion/status").json()["running"] is False
