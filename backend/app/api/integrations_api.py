"""Integration bus API — bind ERP / BPMS / MES to the digital twin.

Inbound endpoints require the ``X-API-Key`` header (``DT_INTEGRATION_API_KEY``,
default ``jam-dt-dev-key``). Outbound events are visible via ``/integrations/events``.
"""
from __future__ import annotations

import os

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel

from app.services.integrations import bus

router = APIRouter()

_API_KEY = os.environ.get("DT_INTEGRATION_API_KEY", "jam-dt-dev-key")


def _auth(x_api_key: str | None) -> None:
    if x_api_key != _API_KEY:
        raise HTTPException(401, "invalid or missing X-API-Key")


class InboundEvent(BaseModel):
    entity: str
    verb: str = "create"
    payload: dict = {}


@router.get("/integrations")
def list_integrations() -> dict:
    return {"integrations": bus.status()}


@router.get("/integrations/events")
def integration_events(limit: int = 50) -> dict:
    return {"events": bus.events(limit)}


@router.post("/integrations/{system}/test")
def test_integration(system: str) -> dict:
    try:
        return bus.test(system)
    except KeyError:
        raise HTTPException(404, f"Unknown integration '{system}'") from None


@router.post("/integrations/erp")
def erp_inbound(evt: InboundEvent, x_api_key: str | None = Header(default=None)) -> dict:
    _auth(x_api_key)
    return bus.ingest("erp-sap", evt.entity, evt.verb, evt.payload)


@router.post("/integrations/bpms")
def bpms_inbound(evt: InboundEvent, x_api_key: str | None = Header(default=None)) -> dict:
    _auth(x_api_key)
    return bus.ingest("bpms", evt.entity, evt.verb, evt.payload)


@router.post("/integrations/{system}/inbound")
def generic_inbound(system: str, evt: InboundEvent,
                    x_api_key: str | None = Header(default=None)) -> dict:
    _auth(x_api_key)
    try:
        return bus.ingest(system, evt.entity, evt.verb, evt.payload)
    except KeyError:
        raise HTTPException(404, f"Unknown integration '{system}'") from None
