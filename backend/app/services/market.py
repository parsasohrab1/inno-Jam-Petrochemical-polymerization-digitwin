"""Polymer market / Iran Mercantile Exchange (بورس کالا) feed.

A synthetic but internally consistent feed: base (پایه) prices per grade, a daily
IME offering with traded volume and premium/discount, feedstock prices and a
live production margin. Values random-walk on each :meth:`tick`.
"""
from __future__ import annotations

import random
from collections import deque
from datetime import datetime, timezone

from app.catalog import ECON_BY_GRADE, FEEDSTOCKS, FX_USD_IRR, PRODUCT_ECONOMICS
from app.plant import UNITS


class MarketFeed:
    def __init__(self) -> None:
        self._rng = random.Random(7)
        self.fx_usd_irr = FX_USD_IRR
        self.tick_count = 0
        self.prices: dict[str, dict] = {}
        self.feedstocks: dict[str, dict] = {
            k: {**v, "price_usd_t": v["price_usd_t"]} for k, v in FEEDSTOCKS.items()
        }
        self._history: dict[str, deque] = {}
        for p in PRODUCT_ECONOMICS:
            gk = p.grade_key
            self.prices[gk] = {
                "grade": gk,
                "unit": p.unit_key,
                "base_price_usd_t": p.base_price_usd_t,
                "settle_usd_t": round(p.base_price_usd_t * (1 + p.premium_pct), 1),
                "premium_pct": round(p.premium_pct * 100, 2),
                "day_volume_t": self._rng.randint(400, 3200),
                "open_interest_t": self._rng.randint(2000, 12000),
                "bid_usd_t": 0.0, "ask_usd_t": 0.0, "change_pct": 0.0,
            }
            self._history[gk] = deque(maxlen=240)
        self.tick()

    # ------------------------------------------------------------------ #
    def tick(self) -> None:
        self.tick_count += 1
        self.fx_usd_irr *= 1 + self._rng.gauss(0, 0.0015)
        for fs in self.feedstocks.values():
            fs["price_usd_t"] = round(
                max(200.0, fs["price_usd_t"] * (1 + self._rng.gauss(0, 0.004))), 1)
        ts = datetime.now(timezone.utc).isoformat()
        for gk, row in self.prices.items():
            drift = self._rng.gauss(0, 0.005)
            new = max(300.0, row["settle_usd_t"] * (1 + drift))
            row["change_pct"] = round(100.0 * (new - row["settle_usd_t"]) / row["settle_usd_t"], 2)
            row["settle_usd_t"] = round(new, 1)
            row["premium_pct"] = round(
                100.0 * (new - row["base_price_usd_t"]) / row["base_price_usd_t"], 2)
            spread = new * 0.004
            row["bid_usd_t"] = round(new - spread, 1)
            row["ask_usd_t"] = round(new + spread, 1)
            row["day_volume_t"] = max(
                0, int(row["day_volume_t"] * (1 + self._rng.gauss(0, 0.05))))
            self._history[gk].append({"ts": ts, "settle_usd_t": row["settle_usd_t"]})

    # ------------------------------------------------------------------ #
    def margin_for(self, unit_key: str, grade_key: str,
                   production_tph: float | None = None) -> dict:
        econ = ECON_BY_GRADE.get((unit_key, grade_key))
        price = self.prices.get(grade_key)
        if econ is None or price is None:
            return {}
        unit = UNITS[unit_key]
        # feedstock cost: dominant monomer + hydrogen + comonomer
        mono = "propylene" if unit.process == "PP" else "ethylene"
        feed_cost = self.feedstocks[mono]["price_usd_t"] * 1.02
        margin_usd_t = price["settle_usd_t"] - econ.variable_cost_usd_t
        out = {
            "unit": unit_key, "grade": grade_key,
            "sales_price_usd_t": price["settle_usd_t"],
            "base_price_usd_t": econ.base_price_usd_t,
            "variable_cost_usd_t": econ.variable_cost_usd_t,
            "feedstock_usd_t": round(feed_cost, 1),
            "margin_usd_t": round(margin_usd_t, 1),
            "margin_pct": round(100.0 * margin_usd_t / price["settle_usd_t"], 1),
            "export_share": econ.export_share,
        }
        if production_tph:
            out["margin_usd_per_hour"] = round(margin_usd_t * production_tph, 1)
            out["margin_irr_per_hour"] = round(margin_usd_t * production_tph * self.fx_usd_irr, 0)
        return out

    def snapshot(self) -> dict:
        from app.services.digital_twin import engine
        margins = []
        for key, twin in engine.twins.items():
            prod = twin.snapshot.get("tags", {}).get("production_rate_tph")
            m = self.margin_for(key, twin.active_grade, prod)
            if m:
                margins.append(m)
        return {
            "ts": datetime.now(timezone.utc).isoformat(),
            "tick": self.tick_count,
            "fx_usd_irr": round(self.fx_usd_irr, 0),
            "prices": list(self.prices.values()),
            "feedstocks": self.feedstocks,
            "margins": margins,
            "best_margin_grade": max(margins, key=lambda m: m["margin_usd_t"], default={}).get("grade"),
        }

    def history(self, grade_key: str) -> list[dict]:
        return list(self._history.get(grade_key, []))


market = MarketFeed()
