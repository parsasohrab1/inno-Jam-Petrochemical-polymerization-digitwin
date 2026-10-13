"""Runs the OPC UA ingestion service inside the application (shadow mode).

Enabled with ``DT_INGEST_OPCUA_ENDPOINT`` (e.g. ``opc.tcp://dcs-emulator:4850/jam/dcs/``).
The service validates and alarms on the DCS feed *in parallel* with the twin loop and
never writes set-points — the safe configuration for the TRL-6 shadow-mode phase.
"""
from __future__ import annotations

import logging

from app.config import get_settings

log = logging.getLogger(__name__)
_service = None


async def start() -> bool:
    global _service
    settings = get_settings()
    if not settings.ingest_opcua_endpoint or _service is not None:
        return _service is not None
    from app.ingestion.opcua_client import IngestionService
    from app.services.digital_twin import engine
    _service = IngestionService(settings.ingest_opcua_endpoint, twins=engine.twins,
                                period_s=settings.ingest_period_s,
                                security=settings.ingest_security or None)
    await _service.start()
    log.info("OPC UA ingestion started: %s", settings.ingest_opcua_endpoint)
    return True


async def stop() -> None:
    global _service
    if _service is not None:
        await _service.stop()
        _service = None


def status() -> dict:
    if _service is None:
        return {"running": False,
                "hint_fa": ("برای فعال‌سازی، DT_INGEST_OPCUA_ENDPOINT را "
                            "روی آدرس OPC UA مجتمع تنظیم کنید.")}
    return {"running": True, **_service.snapshot()}
