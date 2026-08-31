"""What-if analysis endpoint (FR-7.1)."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app.db import Scenario, record_audit, session_scope
from app.schemas import WhatIfRequest, WhatIfResponse
from app.services.digital_twin import engine

router = APIRouter()


@router.post("/whatif", response_model=WhatIfResponse)
def whatif(req: WhatIfRequest) -> WhatIfResponse:
    try:
        twin = engine.get(req.unit)
    except KeyError:
        raise HTTPException(404, f"Unknown unit '{req.unit}'") from None
    unknown = set(req.changes) - {m.key for m in twin.unit.manipulated}
    if unknown:
        raise HTTPException(422, f"Unknown setpoints: {sorted(unknown)}")

    result = twin.what_if({k: float(v) for k, v in req.changes.items()}, req.horizon_min)

    scenario_id = None
    if req.persist_as:
        with session_scope() as s:
            sc = Scenario(name=req.persist_as, unit=req.unit, changes=req.changes,
                          horizon_min=req.horizon_min,
                          result={"new_quality": result["new_quality"],
                                  "delta": result["delta"]})
            s.add(sc)
            s.flush()
            scenario_id = sc.id
        record_audit("engineer", "scenario_saved", {"unit": req.unit, "name": req.persist_as})

    return WhatIfResponse(unit=req.unit, horizon_min=req.horizon_min,
                          scenario_id=scenario_id, **result)
