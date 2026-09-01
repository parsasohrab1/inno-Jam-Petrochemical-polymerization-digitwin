"""Commercial layer: finished-goods inventory and warehouse actions.

Tracks stock per unit, integrates the live production rate as inbound flow and
sales orders as outbound flow, and produces "fill the warehouse" / "release
stock" recommendations from days-of-cover vs. target and the current margin.
"""
from __future__ import annotations

from datetime import datetime, timezone

from app.catalog import WAREHOUSES, Warehouse


class CommercialService:
    def __init__(self) -> None:
        self.warehouses: dict[str, Warehouse] = {
            w.key: Warehouse(**vars(w)) for w in WAREHOUSES
        }
        self._by_unit = {w.unit_key: w for w in self.warehouses.values()}
        self.last_update = datetime.now(timezone.utc)

    def update_from_plant(self) -> None:
        """Advance stock by production since the last update (bounded demo step)."""
        from app.services.digital_twin import engine

        now = datetime.now(timezone.utc)
        dt_h = min((now - self.last_update).total_seconds() / 3600.0, 0.25)
        self.last_update = now
        for key, twin in engine.twins.items():
            wh = self._by_unit.get(key)
            if wh is None:
                continue
            prod = float(twin.snapshot.get("tags", {}).get("production_rate_tph", 0.0))
            wh.inbound_tph = round(prod, 3)
            wh.stock_t = round(min(wh.capacity_t, wh.stock_t + prod * dt_h), 1)

    # ------------------------------------------------------------------ #
    def _daily_sales(self, unit_key: str) -> float:
        from app.services.sales import sales
        return sales.daily_demand_for_unit(unit_key)

    def inventory(self) -> list[dict]:
        rows = []
        for wh in self.warehouses.values():
            daily = max(self._daily_sales(wh.unit_key), 1e-6)
            cover = wh.stock_t / daily
            fill_pct = 100.0 * wh.stock_t / wh.capacity_t
            rows.append({
                "key": wh.key, "label_fa": wh.label_fa, "unit": wh.unit_key,
                "capacity_t": wh.capacity_t, "stock_t": wh.stock_t,
                "fill_pct": round(fill_pct, 1),
                "inbound_tph": wh.inbound_tph,
                "daily_sales_t": round(daily, 1),
                "days_of_cover": round(cover, 1),
                "target_days": wh.target_days,
                "status": ("red" if cover < wh.target_days * 0.5 or fill_pct > 92
                           else "orange" if cover < wh.target_days * 0.8 or fill_pct > 82
                           else "green"),
            })
        return rows

    def recommendations(self) -> list[dict]:
        from app.services.digital_twin import engine
        from app.services.market import market

        recs: list[dict] = []
        for inv in self.inventory():
            wh = self.warehouses[inv["key"]]
            twin = engine.twins.get(wh.unit_key)
            grade = twin.active_grade if twin else "-"
            m = market.margin_for(wh.unit_key, grade)
            margin_txt = f"حاشیه سود جاری {m.get('margin_usd_t', 0):.0f} دلار بر تن" if m else ""
            if inv["fill_pct"] > 90 or inv["days_of_cover"] > wh.target_days * 1.6:
                too_full = inv["fill_pct"] > 90
                recs.append({
                    "warehouse": wh.key, "unit": wh.unit_key, "action": "release",
                    "action_fa": "تخلیه انبار / تسریع فروش",
                    "severity": "high" if inv["fill_pct"] > 92 else "medium",
                    "quantity_t": round(wh.stock_t - wh.target_days * inv["daily_sales_t"], 0),
                    "rationale_fa": (
                        (f"انبار {inv['fill_pct']:.0f}٪ پر است و ظرفیت خالی محدود؛ "
                         "ریسک توقف تولید به دلیل نبود فضای انبار. "
                         if too_full else
                         f"پوشش موجودی {inv['days_of_cover']:.0f} روز در برابر هدف "
                         f"{wh.target_days} روز؛ سرمایه در گردش راکد و ریسک افت کیفیت انبارش. ")
                        + f"نرخ تولید ({inv['inbound_tph']:.1f} t/h) بیش از نرخ فروش است. {margin_txt}."),
                })
            elif inv["days_of_cover"] < wh.target_days * 0.7:
                recs.append({
                    "warehouse": wh.key, "unit": wh.unit_key, "action": "build",
                    "action_fa": "پر کردن انبار / افزایش تولید یا نگهداشت",
                    "severity": "high" if inv["days_of_cover"] < wh.target_days * 0.5 else "medium",
                    "quantity_t": round(wh.target_days * inv["daily_sales_t"] - wh.stock_t, 0),
                    "rationale_fa": (
                        f"پوشش موجودی تنها {inv['days_of_cover']:.0f} روز است "
                        f"(هدف {wh.target_days}). ریسک عدم تحویل به مشتری. {margin_txt}."),
                })
            else:
                recs.append({
                    "warehouse": wh.key, "unit": wh.unit_key, "action": "hold",
                    "action_fa": "نگهداشت وضعیت موجود",
                    "severity": "info", "quantity_t": 0,
                    "rationale_fa": f"موجودی در محدوده هدف است. {margin_txt}.",
                })
        return recs

    def adjust_stock(self, unit_key: str, delta_t: float) -> dict:
        wh = self._by_unit.get(unit_key)
        if wh is None:
            raise KeyError(unit_key)
        wh.stock_t = round(max(0.0, min(wh.capacity_t, wh.stock_t + delta_t)), 1)
        return {"unit": unit_key, "stock_t": wh.stock_t}


commercial = CommercialService()
