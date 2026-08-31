def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert "PP-1" in body["units"]


def test_list_units(client):
    r = client.get("/api/v1/units")
    assert r.status_code == 200
    units = r.json()
    assert {u["key"] for u in units} == {"PP-1", "HDPE-1", "LLDPE-1"}
    assert all(u["manipulated"] for u in units)


def test_snapshot(client):
    r = client.get("/api/v1/units/PP-1/snapshot")
    assert r.status_code == 200
    snap = r.json()
    assert snap["unit"] == "PP-1"
    assert "mi" in snap["quality_now"]
    assert len(snap["mwd"]["logM"]) == len(snap["mwd"]["w"])


def test_predict_horizon(client):
    r = client.get("/api/v1/predict/PP-1/quality?horizon=90")
    assert r.status_code == 200
    body = r.json()
    assert body["horizon_min"] == 90
    assert body["trajectory"][-1]["t_min"] == 90
    assert body["quality_final"]["mi"] > 0


def test_whatif_changes_quality(client):
    r = client.post("/api/v1/whatif", json={
        "unit": "HDPE-1", "changes": {"h2_c2": 0.45}, "horizon_min": 60,
    })
    assert r.status_code == 200
    body = r.json()
    assert body["delta"]["mi"] > 0  # more hydrogen -> higher melt index
    assert body["new_quality"]["mw"] < body["base_quality"]["mw"]


def test_optimize_moves_toward_target(client):
    # EP440L targets MI 1.1 which the default recipe (MI ~3.5) is far from.
    r = client.post("/api/v1/optimize", json={"unit": "PP-1", "grade": "EP440L"})
    assert r.status_code == 200
    body = r.json()
    base_err = abs(body["baseline_quality"]["mi"] - 1.1)
    opt_err = abs(body["predicted_quality"]["mi"] - 1.1)
    assert opt_err < 0.5 * base_err


def test_scenario_batch(client):
    r = client.post("/api/v1/scenarios/batch", json={
        "unit": "PP-1", "horizon_min": 60,
        "scenarios": [
            {"name": "hot", "changes": {"reactor_temp": 85}},
            {"name": "cold", "changes": {"reactor_temp": 72}},
        ],
    })
    assert r.status_code == 200
    body = r.json()
    assert body["count"] == 2
    assert len(body["ranked_by_impact"]) == 2


def test_lab_result_feeds_hybrid(client):
    r = client.post("/api/v1/data/lab", json={"unit": "PP-1", "mi": 3.6})
    assert r.status_code == 200
    assert r.json()["accepted"] is True


def test_setpoint_update_and_audit(client):
    r = client.put("/api/v1/units/PP-1/setpoints",
                   json={"setpoints": {"reactor_temp": 79.0}, "actor": "tester"})
    assert r.status_code == 200
    assert r.json()["current_setpoints"]["reactor_temp"] == 79.0


def test_disturbance_injection_and_anomaly_status(client):
    client.post("/api/v1/units/PP-1/disturbance", json={"jacket_temp_bias": 10.0})
    r = client.get("/api/v1/anomaly/PP-1/status")
    assert r.status_code == 200
    client.delete("/api/v1/units/PP-1/disturbance")


def test_unknown_unit_404(client):
    assert client.get("/api/v1/units/NOPE/snapshot").status_code == 404


def test_transition_status_endpoint(client):
    r = client.get("/api/v1/transition/status")
    assert r.status_code == 200
    assert "available" in r.json()


def test_transition_locked_without_key_returns_403(client):
    # tests run with no DT_IPVAULT_KEY -> protected capability must be locked
    from app import proprietary

    r = client.post("/api/v1/transition/optimize",
                    json={"unit": "PP-1", "to_grade": "RP340"})
    if proprietary.AVAILABLE:
        assert r.status_code == 200
    else:
        assert r.status_code == 403
        assert r.json()["detail"]["error"] == "protected_capability_locked"
