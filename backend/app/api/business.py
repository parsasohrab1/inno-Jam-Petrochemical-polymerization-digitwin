"""Business API: notifications routing, commercial / inventory, sales / CRM,
market & exchange (بورس کالا)."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.services.commercial import commercial
from app.services.market import market
from app.services.notifications import CATEGORY_FA, ROLES_FA, notifications
from app.services.sales import sales

router = APIRouter()


# ---- notifications ---------------------------------------------------- #
@router.get("/notifications")
def list_notifications(status: str | None = None, role: str | None = None) -> dict:
    rows = notifications.active()
    if status:
        rows = [r for r in rows if r["status"] == status]
    if role:
        rows = [r for r in rows if role in r["recipients"]]
    return {"roles_fa": ROLES_FA, "categories_fa": CATEGORY_FA,
            "summary": notifications.summary(), "notifications": rows}


@router.post("/notifications/scan")
def scan_notifications() -> dict:
    return {"notifications": notifications.scan(), "summary": notifications.summary()}


@router.post("/notifications/{notif_id}/dispatch")
def dispatch_notification(notif_id: int, actor: str = "production_manager") -> dict:
    try:
        return notifications.dispatch(notif_id, actor)
    except KeyError:
        raise HTTPException(404, f"Notification {notif_id} not found") from None


@router.post("/notifications/{notif_id}/ack")
def ack_notification(notif_id: int, actor: str = "operator") -> dict:
    try:
        return notifications.acknowledge(notif_id, actor)
    except KeyError:
        raise HTTPException(404, f"Notification {notif_id} not found") from None


# ---- commercial / inventory --------------------------------------- #
@router.get("/commercial/inventory")
def inventory() -> dict:
    commercial.update_from_plant()
    return {"warehouses": commercial.inventory()}


@router.get("/commercial/recommendations")
def commercial_recs() -> dict:
    commercial.update_from_plant()
    return {"recommendations": commercial.recommendations(),
            "inventory": commercial.inventory()}


class StockAdjust(BaseModel):
    unit: str
    delta_t: float


@router.post("/commercial/adjust-stock")
def adjust_stock(req: StockAdjust) -> dict:
    try:
        return commercial.adjust_stock(req.unit, req.delta_t)
    except KeyError:
        raise HTTPException(404, f"No warehouse for unit '{req.unit}'") from None


# ---- sales / CRM -------------------------------------------------- #
@router.get("/sales/customers")
def customers(market: str | None = None, status: str | None = None) -> dict:
    return {"customers": sales.list_customers(market, status), "pipeline": sales.pipeline()}


@router.get("/sales/orders")
def orders() -> dict:
    return {"orders": sales.orders}


class NewCustomer(BaseModel):
    name_fa: str
    market: str = "export"
    status: str = "prospect"
    country_fa: str = "-"
    grades: list[str] = []
    monthly_demand_t: float = 0
    credit_rating: str = "B"
    price_sensitivity: float = 0.5
    notes_fa: str = ""


@router.post("/sales/customers/evaluate")
def evaluate_customer(req: NewCustomer) -> dict:
    return sales.evaluate_new_customer(req.model_dump())


@router.post("/sales/customers")
def add_customer(req: NewCustomer) -> dict:
    return sales.add_customer(req.model_dump())


class NewOrder(BaseModel):
    customer: str
    grade: str
    quantity_t: float
    market: str = "domestic"


@router.post("/sales/orders")
def create_order(req: NewOrder) -> dict:
    return sales.create_order(req.model_dump())


# ---- market / exchange ------------------------------------------- #
@router.get("/market")
def market_snapshot() -> dict:
    return market.snapshot()


@router.get("/market/history/{grade}")
def market_history(grade: str) -> dict:
    return {"grade": grade, "points": market.history(grade)}
