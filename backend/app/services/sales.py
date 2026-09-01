"""Sales / CRM: domestic & export customers, prospect pipeline, order book and
an "add-customer" scenario evaluator (allocation feasibility + margin impact)."""
from __future__ import annotations

import itertools
from dataclasses import asdict
from datetime import datetime, timezone

from app.catalog import CUSTOMERS, Customer
from app.plant import UNITS

_GRADE_UNIT = {g.key: u.key for u in UNITS.values() for g in u.grades}


class SalesService:
    def __init__(self) -> None:
        self.customers: dict[str, Customer] = {c.key: Customer(**vars(c)) for c in CUSTOMERS}
        self._seq = itertools.count(1)
        self.orders: list[dict] = []
        self._seed_orders()

    def _seed_orders(self) -> None:
        for c in self.customers.values():
            if c.status != "active":
                continue
            for g in c.grades[:1]:
                self.orders.append({
                    "id": next(self._seq),
                    "customer": c.key, "customer_name": c.name_fa,
                    "market": c.market, "grade": g,
                    "unit": _GRADE_UNIT.get(g, "-"),
                    "quantity_t": round(c.monthly_demand_t, 0),
                    "status": "confirmed",
                    "created_at": datetime.now(timezone.utc).isoformat(),
                })

    # ------------------------------------------------------------------ #
    def daily_demand_for_unit(self, unit_key: str) -> float:
        total = 0.0
        for c in self.customers.values():
            if c.status != "active":
                continue
            for g in c.grades:
                if _GRADE_UNIT.get(g) == unit_key:
                    total += c.monthly_demand_t / len(c.grades)
        return total / 30.0

    def list_customers(self, market: str | None = None, status: str | None = None) -> list[dict]:
        out = []
        for c in self.customers.values():
            if market and c.market != market:
                continue
            if status and c.status != status:
                continue
            d = asdict(c)
            d["unit"] = sorted({_GRADE_UNIT.get(g, "-") for g in c.grades})
            out.append(d)
        return out

    def pipeline(self) -> dict:
        active = [c for c in self.customers.values() if c.status == "active"]
        prospects = [c for c in self.customers.values() if c.status == "prospect"]
        return {
            "active_count": len(active),
            "prospect_count": len(prospects),
            "active_demand_t_month": round(sum(c.monthly_demand_t for c in active), 0),
            "prospect_demand_t_month": round(sum(c.monthly_demand_t for c in prospects), 0),
            "domestic_share": round(
                100.0 * sum(c.monthly_demand_t for c in active if c.market == "domestic")
                / max(sum(c.monthly_demand_t for c in active), 1), 1),
        }

    # ------------------------------------------------------------------ #
    def capacity_t_month(self, unit_key: str) -> float:
        from app.services.digital_twin import engine
        twin = engine.twins.get(unit_key)
        if twin is None:
            return 0.0
        tph = float(twin.snapshot.get("tags", {}).get("production_rate_tph", 0.0))
        return tph * 24 * 30

    def committed_t_month(self, unit_key: str) -> float:
        return sum(o["quantity_t"] for o in self.orders
                   if o["unit"] == unit_key and o["status"] in ("confirmed", "allocated"))

    def evaluate_new_customer(self, payload: dict) -> dict:
        """What-if for onboarding a customer: is there free capacity, what is the
        margin uplift, and what allocation is recommended."""
        from app.services.market import market

        name = payload.get("name_fa") or payload.get("name") or "مشتری جدید"
        grades = payload.get("grades") or []
        demand = float(payload.get("monthly_demand_t") or 0)
        cust_market = payload.get("market", "export")
        per_grade = demand / max(len(grades), 1)

        lines = []
        feasible = True
        total_margin_uplift = 0.0
        for g in grades:
            unit = _GRADE_UNIT.get(g)
            if unit is None:
                lines.append({"grade": g, "feasible": False,
                              "reason_fa": "گرید ناشناخته"})
                feasible = False
                continue
            cap = self.capacity_t_month(unit)
            committed = self.committed_t_month(unit)
            free = cap - committed
            m = market.margin_for(unit, g)
            ok = free >= per_grade
            feasible = feasible and ok
            uplift = m.get("margin_usd_t", 0) * per_grade if ok else 0.0
            total_margin_uplift += uplift
            lines.append({
                "grade": g, "unit": unit, "feasible": ok,
                "free_capacity_t_month": round(free, 0),
                "requested_t_month": round(per_grade, 0),
                "margin_usd_t": m.get("margin_usd_t", 0),
                "margin_uplift_usd_month": round(uplift, 0),
                "reason_fa": ("ظرفیت آزاد کافی است" if ok
                              else f"کمبود ظرفیت: تنها {max(free,0):.0f} تن در ماه آزاد است"),
            })

        recs = []
        if not feasible:
            recs.append("افزایش نرخ تولید یا جابجایی کمپین گرید برای آزادسازی ظرفیت")
            recs.append("اولویت‌بندی بر اساس حاشیه سود؛ کاهش تخصیص به مشتریان کم‌حاشیه")
        if cust_market == "export":
            recs.append("بررسی شرایط پرداخت (LC)، ریسک اعتباری و لجستیک صادرات")
        recs.append("ارسال نمونه و اخذ تاییدیه کیفی پیش از انعقاد قرارداد")

        return {
            "customer": name,
            "market": cust_market,
            "monthly_demand_t": demand,
            "feasible": feasible,
            "lines": lines,
            "total_margin_uplift_usd_month": round(total_margin_uplift, 0),
            "total_margin_uplift_irr_month": round(total_margin_uplift * market.fx_usd_irr, 0),
            "recommendations_fa": recs,
        }

    def add_customer(self, payload: dict) -> dict:
        key = payload.get("key") or f"C-{900 + len(self.customers)}"
        cust = Customer(
            key=key,
            name_fa=payload.get("name_fa") or payload.get("name") or key,
            market=payload.get("market", "export"),
            status=payload.get("status", "prospect"),
            country_fa=payload.get("country_fa", "-"),
            grades=payload.get("grades") or [],
            monthly_demand_t=float(payload.get("monthly_demand_t") or 0),
            credit_rating=payload.get("credit_rating", "B"),
            price_sensitivity=float(payload.get("price_sensitivity") or 0.5),
            notes_fa=payload.get("notes_fa", ""),
        )
        self.customers[key] = cust
        return {"added": key, "evaluation": self.evaluate_new_customer(payload)}

    def create_order(self, payload: dict) -> dict:
        oid = next(self._seq)
        order = {
            "id": oid,
            "customer": payload.get("customer", "-"),
            "customer_name": self.customers.get(payload.get("customer", ""),
                                                Customer("", payload.get("customer_name", "-"),
                                                         "export", "prospect", "-", [], 0,
                                                         "B", 0.5)).name_fa,
            "market": payload.get("market", "export"),
            "grade": payload.get("grade"),
            "unit": _GRADE_UNIT.get(payload.get("grade", ""), "-"),
            "quantity_t": float(payload.get("quantity_t") or 0),
            "status": "pending",
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        self.orders.append(order)
        return order


sales = SalesService()
