"""Synthetic DCS / Historian feed and the real-time twin loop (FR-1, FR-5, FR-8).

In a real deployment the ingestion service subscribes to OPC UA / MQTT and the
twin loop consumes from Kafka. Here a single asyncio task both *generates* a
plausible plant signal (setpoints + slow disturbances + noise) and *drives* the
twin, persisting process data, quality predictions and anomaly events, then
broadcasting a snapshot to every WebSocket client.
"""
from __future__ import annotations

import asyncio
import random

from app.config import get_settings
from app.db import (
    AnomalyEvent,
    ProcessData,
    QualityPrediction,
    record_audit,
    session_scope,
    utcnow,
)
from app.services import live_metrics
from app.services.digital_twin import engine
from app.services.realtime import manager


class Simulator:
    def __init__(self) -> None:
        self.settings = get_settings()
        self._task: asyncio.Task | None = None
        self._stop = asyncio.Event()
        self.tick = 0
        self._rng = random.Random(2024)
        self._last_severity: dict[str, str] = {}
        self.running = False

    # ---- control ---------------------------------------------------------
    def start(self) -> None:
        if self._task and not self._task.done():
            return
        self._stop.clear()
        self._task = asyncio.create_task(self._run(), name="twin-simulator")
        self.running = True

    async def stop(self) -> None:
        self._stop.set()
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except (asyncio.CancelledError, Exception):
                pass
        self.running = False

    # ---- main loop -----------------------------------------------------
    async def _run(self) -> None:
        interval = self.settings.simulator_interval_s
        while not self._stop.is_set():
            try:
                await self._one_tick()
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # pragma: no cover - keep the loop alive
                record_audit("simulator", "loop_error", {"error": repr(exc)})
            try:
                await asyncio.wait_for(self._stop.wait(), timeout=interval)
            except asyncio.TimeoutError:
                pass

    async def _one_tick(self) -> None:
        self.tick += 1
        ts = utcnow()
        step_s = self.settings.simulator_interval_s

        for key, twin in engine.twins.items():
            self._evolve_disturbances(twin)
            snap = await asyncio.to_thread(twin.step, step_s)
            snap = self._add_measurement_noise(dict(snap))
            snap["ts"] = ts

            await asyncio.to_thread(self._persist_process, key, ts, snap)

            # quality prediction every ~6 ticks (matches FR-5.1 configurable cadence)
            if self.tick % 6 == 0:
                await asyncio.to_thread(self._persist_prediction, key, ts, twin)

            self._handle_anomaly(key, ts, snap)
            try:
                snap = await asyncio.to_thread(live_metrics.enrich, key, snap)
            except Exception as exc:  # pragma: no cover - enrichment must not kill the loop
                record_audit("simulator", "enrich_error", {"unit": key, "error": repr(exc)})
            await manager.broadcast({"type": "snapshot", "unit": key, "data": snap})

        await self._business_tick(ts)

    async def _business_tick(self, ts) -> None:
        """Market walk, inventory advance and notification re-scan on a slower cadence."""
        from app.services.commercial import commercial
        from app.services.market import market
        from app.services.notifications import notifications

        try:
            await asyncio.to_thread(market.tick)
            if self.tick % 3 == 0:
                await asyncio.to_thread(commercial.update_from_plant)
            if self.tick % 10 == 0:
                from app.services import qc
                await asyncio.to_thread(qc.scan_live)
            if self.tick % 5 == 0:
                findings = await asyncio.to_thread(notifications.scan)
                await manager.broadcast({"type": "notifications",
                                         "summary": notifications.summary(),
                                         "count": len(findings)})
            if self.tick % 3 == 0:
                await manager.broadcast({"type": "market", "data": market.snapshot()})
        except Exception as exc:  # pragma: no cover
            record_audit("simulator", "business_tick_error", {"error": repr(exc)})

    # ---- signal generation ------------------------------------------
    _NOISE = {
        "reactor_temp_c": 0.06, "reactor_pressure_bar": 0.004, "monomer_conc": 0.4,
        "production_rate_tph": 0.006, "bed_level_pct": 0.15, "jacket_temp_c": 0.05,
    }

    def _add_measurement_noise(self, snap: dict) -> dict:
        tags = dict(snap.get("tags", {}))
        for k, sd in self._NOISE.items():
            if k in tags and isinstance(tags[k], (int | float)):
                tags[k] = round(tags[k] + self._rng.gauss(0, sd), 4)
        snap["tags"] = tags
        hy = dict(snap.get("hybrid", {}))
        if "mi" in hy:
            hy["mi"] = round(hy["mi"] * (1.0 + self._rng.gauss(0, 0.004)), 4)
        if "density" in hy:
            hy["density"] = round(hy["density"] + self._rng.gauss(0, 0.15), 3)
        snap["hybrid"] = hy
        return snap

    def _evolve_disturbances(self, twin) -> None:
        d = twin.disturbances
        bias = d.get("jacket_temp_bias", 0.0)
        bias += self._rng.gauss(0, 0.05)
        bias = max(-4.0, min(4.0, bias * 0.98))
        d["jacket_temp_bias"] = bias

        act = d.get("catalyst_activity_factor", 1.0)
        act += self._rng.gauss(0, 0.002) - 0.0004  # slow deactivation drift
        d["catalyst_activity_factor"] = max(0.75, min(1.15, act))

    # ---- persistence ---------------------------------------------
    def _persist_process(self, unit: str, ts, snap: dict) -> None:
        rows = [
            ProcessData(ts=ts, unit=unit, tag=tag, value=float(val), quality=192)
            for tag, val in snap["tags"].items()
        ]
        rows.append(ProcessData(ts=ts, unit=unit, tag="quality.mi",
                                value=float(snap["hybrid"]["mi"]), quality=192))
        rows.append(ProcessData(ts=ts, unit=unit, tag="quality.density",
                                value=float(snap["hybrid"]["density"]), quality=192))
        with session_scope() as s:
            s.add_all(rows)

    def _persist_prediction(self, unit: str, ts, twin) -> None:
        horizon = self.settings.default_horizon_min
        pred = twin.predict(horizon)
        qf = pred["hybrid_quality_final"]
        with session_scope() as s:
            s.add(QualityPrediction(
                ts=ts, unit=unit, product_grade=twin.active_grade,
                horizon_min=horizon,
                predicted_mi=float(qf.get("mi", pred["quality_final"]["mi"])),
                predicted_density=float(qf.get("density", pred["quality_final"]["density"])),
                predicted_mw=float(pred["quality_final"]["mw"]),
                model_version=pred["model_version"],
                payload={"trajectory_tail": pred["trajectory"][-1]},
            ))

    def _handle_anomaly(self, unit: str, ts, snap: dict) -> None:
        anomaly = snap.get("anomaly", {})
        severity = anomaly.get("severity", "ok")
        prev = self._last_severity.get(unit, "ok")
        self._last_severity[unit] = severity
        if severity in ("warning", "critical") and severity != prev:
            msg = f"{unit}: {severity.upper()} process deviation (score={anomaly.get('score')})"
            with session_scope() as s:
                s.add(AnomalyEvent(
                    ts=ts, unit=unit, severity=severity,
                    score=float(anomaly.get("score", 0.0)), message=msg,
                    contributions=anomaly.get("contributions", {}),
                ))
            asyncio.create_task(manager.broadcast(  # noqa: RUF006
                {"type": "alert", "unit": unit, "severity": severity, "message": msg,
                 "ts": ts.isoformat()}
            ))


simulator = Simulator()
