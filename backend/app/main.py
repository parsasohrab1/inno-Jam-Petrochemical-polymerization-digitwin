"""FastAPI application entry point (Digital Twin platform - Jam Petrochemical)."""
from __future__ import annotations

import contextlib
import os
from collections.abc import AsyncIterator
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles

from app import __version__
from app.api import api_router
from app.api import ws as ws_module
from app.config import get_settings
from app.db import init_db, record_audit
from app.schemas import HealthResponse
from app.services.digital_twin import engine
from app.services.realtime import manager
from app.services.simulator import simulator

settings = get_settings()


@contextlib.asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    init_db()
    engine.build()
    record_audit("system", "startup", {"version": __version__, "units": list(engine.twins)})
    with contextlib.suppress(Exception):
        from app.services import qc
        from app.services.commercial import commercial
        from app.services.notifications import notifications
        qc.seed_ncrs()
        commercial.update_from_plant()
        notifications.scan()
        qc.scan_live()
    if settings.simulator_enabled:
        simulator.start()
    with contextlib.suppress(Exception):
        from app.services import ingest_runtime
        await ingest_runtime.start()
    try:
        yield
    finally:
        with contextlib.suppress(Exception):
            from app.services import ingest_runtime
            await ingest_runtime.stop()
        with contextlib.suppress(Exception):
            await simulator.stop()
        record_audit("system", "shutdown", {})


app = FastAPI(
    title=settings.app_name,
    version=__version__,
    description="Process Digital Twin for HDPE / LLDPE / PP polymerization units. "
                "Mechanistic + hybrid (ML) models, real-time prediction, what-if, "
                "setpoint optimization and anomaly detection.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_origin_regex=r"http://localhost:\d+",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router)
app.include_router(ws_module.router, prefix="/api/v1")


def _static_dir() -> Path | None:
    env = os.environ.get("DT_STATIC_DIR")
    candidates = [Path(env)] if env else []
    candidates.append(Path(__file__).resolve().parent.parent.parent / "frontend" / "dist")
    for c in candidates:
        if c.is_dir() and (c / "index.html").exists():
            return c
    return None


@app.get("/", include_in_schema=False)
def root() -> RedirectResponse:
    return RedirectResponse("/app/" if _static_dir() else "/docs")


@app.get("/health", response_model=HealthResponse, tags=["meta"])
@app.get("/api/v1/health", response_model=HealthResponse, tags=["meta"])
def health() -> HealthResponse:
    return HealthResponse(
        status="ok" if engine.trained else "starting",
        version=__version__,
        environment=settings.environment,
        units=list(engine.twins),
        simulator_running=simulator.running,
        uptime_s=round(engine.uptime_s, 1),
    )


@app.get("/api/v1/stats", tags=["meta"])
def stats() -> dict:
    return {
        "ws_clients": manager.count,
        "simulator_ticks": simulator.tick,
        "units": {
            k: {
                "active_grade": t.active_grade,
                "disturbances": t.disturbances,
                "anomaly": t.snapshot.get("anomaly", {}).get("severity", "ok"),
            }
            for k, t in engine.twins.items()
        },
    }


_static = _static_dir()
if _static is not None:
    app.mount("/app", StaticFiles(directory=str(_static), html=True), name="dashboard")
