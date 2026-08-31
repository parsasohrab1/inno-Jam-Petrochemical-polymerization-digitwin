"""Parallel scenario evaluation and persistence (FR-7)."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

from app.db import Scenario, record_audit, session_scope
from app.services.digital_twin import engine


def run_batch(unit_key: str, scenarios: list[dict], horizon_min: int) -> list[dict]:
    twin = engine.get(unit_key)

    def _run(spec: dict) -> dict:
        name = spec.get("name", "scenario")
        changes = {k: float(v) for k, v in spec.get("changes", {}).items()}
        result = twin.what_if(changes, horizon_min)
        return {
            "name": name,
            "changes": changes,
            "new_quality": result["new_quality"],
            "delta": result["delta"],
            "trajectory": result["trajectory"],
        }

    with ThreadPoolExecutor(max_workers=min(4, max(len(scenarios), 1))) as ex:
        results = list(ex.map(_run, scenarios))

    with session_scope() as s:
        for r in results:
            s.add(Scenario(name=r["name"], unit=unit_key, changes=r["changes"],
                           horizon_min=horizon_min,
                           result={"new_quality": r["new_quality"], "delta": r["delta"]}))
    record_audit("engineer", "scenario_batch", {"unit": unit_key, "count": len(results)})
    return results
