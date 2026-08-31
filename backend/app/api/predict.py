"""Quality prediction endpoint (FR-5.2)."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query

from app.db import utcnow
from app.schemas import PredictRequest, PredictResponse
from app.services.digital_twin import engine

router = APIRouter()


def _predict(unit: str, horizon_min: int, setpoints: dict | None) -> PredictResponse:
    try:
        twin = engine.get(unit)
    except KeyError:
        raise HTTPException(404, f"Unknown unit '{unit}'") from None
    out = twin.predict(horizon_min, setpoints=setpoints)
    return PredictResponse(
        unit=unit, horizon_min=horizon_min, generated_at=utcnow(),
        setpoints=out["setpoints"], quality_final=out["quality_final"],
        hybrid_quality_final=out["hybrid_quality_final"],
        trajectory=out["trajectory"], model_version=out["model_version"],
    )


@router.get("/predict/{unit}/quality", response_model=PredictResponse)
def predict_quality(unit: str, horizon: int = Query(60, ge=1, le=240)) -> PredictResponse:
    return _predict(unit, horizon, None)


@router.post("/predict/quality", response_model=PredictResponse)
def predict_quality_post(req: PredictRequest) -> PredictResponse:
    return _predict(req.unit, req.horizon_min, req.setpoints)
