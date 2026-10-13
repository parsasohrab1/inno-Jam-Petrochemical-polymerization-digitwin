"""HTTP + WebSocket API (OpenAPI 3.0, section 6)."""
from fastapi import APIRouter

from app.api import (
    anomaly,
    benchmark,
    business,
    data,
    integrations_api,
    intelligence,
    meta,
    optimize,
    plant_ext,
    predict,
    qc,
    quality,
    scenarios,
    transition,
    trl,
    whatif,
)

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(meta.router, tags=["meta"])
api_router.include_router(predict.router, tags=["prediction"])
api_router.include_router(whatif.router, tags=["what-if"])
api_router.include_router(scenarios.router, tags=["scenarios"])
api_router.include_router(optimize.router, tags=["optimization"])
api_router.include_router(transition.router, tags=["grade-transition (JAM-DT-001)"])
api_router.include_router(anomaly.router, tags=["anomaly"])
api_router.include_router(data.router, tags=["data"])
api_router.include_router(qc.router, tags=["quality control & improvement"])
api_router.include_router(quality.router, tags=["quality optimisation"])
api_router.include_router(plant_ext.router, tags=["monitoring (sensors / 3D / energy)"])
api_router.include_router(intelligence.router, tags=["process intelligence"])
api_router.include_router(business.router, tags=["business (notifications / sales / market)"])
api_router.include_router(integrations_api.router, tags=["integrations (ERP / BPMS)"])
api_router.include_router(benchmark.router, tags=["benchmark"])
api_router.include_router(trl.router, tags=["TRL / validation / ingestion"])

__all__ = ["api_router"]
