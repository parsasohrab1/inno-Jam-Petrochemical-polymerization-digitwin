"""HTTP + WebSocket API (OpenAPI 3.0, section 6)."""
from fastapi import APIRouter

from app.api import anomaly, data, meta, optimize, predict, scenarios, transition, whatif

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(meta.router, tags=["meta"])
api_router.include_router(predict.router, tags=["prediction"])
api_router.include_router(whatif.router, tags=["what-if"])
api_router.include_router(scenarios.router, tags=["scenarios"])
api_router.include_router(optimize.router, tags=["optimization"])
api_router.include_router(transition.router, tags=["grade-transition (JAM-DT-001)"])
api_router.include_router(anomaly.router, tags=["anomaly"])
api_router.include_router(data.router, tags=["data"])

__all__ = ["api_router"]
