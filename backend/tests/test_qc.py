"""Product quality control & improvement (SPC, lots, NCR/CAPA, COPQ)."""
from app import grades
from app.plant import UNITS
from app.services import qc


def test_history_covers_every_grade():
    produced = {x["grade"] for x in qc.store.lots}
    expected = {g.key for u in UNITS.values() for g in u.grades}
    # every grade of the catalogue has a spec sheet; almost all were campaigned in 90 d
    assert expected <= set(grades.SHEETS)
    assert len(produced) >= len(expected) - 4
    assert {x["status"] for x in qc.store.lots} == {"prime", "downgrade", "offspec"}


def test_quality_improves_over_history():
    ov = qc.overview()
    assert ov["current"]["fpy_pct"] > ov["baseline"]["fpy_pct"]
    assert ov["current"]["offspec_pct"] < ov["baseline"]["offspec_pct"]
    assert ov["copq_30d"]["usd"] < ov["copq_baseline_30d"]["usd"]


def test_control_limits_and_rules():
    ch = qc.control_chart("PP-1", "HP550J", "mfr", 40)
    assert ch["points"]
    assert ch["lcl"] < ch["center"] < ch["ucl"]
    assert ch["lsl"] < ch["target"] < ch["usl"]
    # Western-Electric: a point beyond 3 sigma, and a run of 8 on one side
    vals = [0.0] * 12 + [4.0] + [0.1] * 3 + [0.2] * 8
    flags = qc._we_rules(vals, 0.0, 1.0)
    assert any("R1" in r for r in flags[12])
    assert any("R4" in r for rs in flags.values() for r in rs)


def test_pareto_is_sorted_and_cumulative():
    p = qc.pareto()
    shares = [r["copq_usd"] for r in p["rows"]]
    assert shares == sorted(shares, reverse=True)
    assert abs(p["rows"][-1]["cum_pct"] - 100.0) < 0.5


def test_qc_api_overview_and_lots(client):
    r = client.get("/api/v1/qc/overview?unit=PP-1")
    assert r.status_code == 200
    body = r.json()
    assert body["grade_matrix"] and body["current_lots"][0]["unit"] == "PP-1"
    r = client.get("/api/v1/qc/lots?unit=HDPE-1&days=30&limit=5")
    assert r.status_code == 200 and r.json()["count"] <= 5
    lot = r.json()["lots"][0]["id"]
    r = client.put(f"/api/v1/qc/lots/{lot}/disposition", json={"disposition": "hold"})
    assert r.status_code == 200 and r.json()["disposition"] == "hold"
    assert client.put(f"/api/v1/qc/lots/{lot}/disposition",
                      json={"disposition": "nonsense"}).status_code == 422
    assert client.get("/api/v1/qc/control-chart?unit=PP-1&grade=NOPE").status_code == 404


def test_ncr_lifecycle(client):
    r = client.post("/api/v1/qc/ncr", json={"unit": "PP-1", "grade": "HP550J",
                                            "title_fa": "آزمون عدم انطباق", "severity": "critical"})
    assert r.status_code == 200
    nid = r.json()["id"]
    inv = client.patch(f"/api/v1/qc/ncr/{nid}", json={"status": "investigating"}).json()
    assert inv["status"] == "investigating"
    closed = client.patch(f"/api/v1/qc/ncr/{nid}", json={"status": "closed", "note": "ok"}).json()
    assert closed["status"] == "closed" and closed["closure_note"] == "ok"
    assert client.patch("/api/v1/qc/ncr/999999", json={"status": "closed"}).status_code == 404
