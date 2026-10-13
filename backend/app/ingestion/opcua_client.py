"""OPC UA ingestion service (SRS FR-1.1 / FR-1.5 / FR-8, acceptance tests T-1, T-2).

Cycle (default 1 s)::

    OPC UA bulk read  ->  tag validation (quality codes)  ->  twin features
        ->  virtual-sensor MFR/density (hybrid-corrected)  ->  anomaly + excursion rules
        ->  alerts (with end-to-end latency)  ->  optional historian write

The service survives DCS outages: on any transport error it marks the link down,
keeps serving the *last valid* values with degraded quality (T-2) and reconnects
with back-off. Statistics (cycle latency percentiles, quality-code counts, alerts,
reconnects) are exposed for the dashboard and the validation harness.
"""
from __future__ import annotations

import asyncio
import contextlib
import logging
import time
from collections import Counter, deque
from dataclasses import dataclass, field
from datetime import datetime, timezone

import numpy as np
from asyncua import Client, ua

from app.ingestion.dcs_emulator import PROCESS_TAGS
from app.ingestion.validation import (
    CORE_TAG_SPECS,
    FILLER_SPEC,
    GOOD,
    SETPOINT_SPEC,
    UNCERTAIN,
    TagValidator,
    ValidationResult,
)
from app.models.mechanistic import ReactorState, _quality_from_state, normalize_setpoints
from app.plant import UNITS

log = logging.getLogger(__name__)


@dataclass
class IngestAlert:
    unit: str
    kind: str                 # excursion | anomaly | comm_loss | data_quality
    severity: str             # warning | critical
    message: str
    t_source: float           # epoch seconds of the triggering source timestamp
    t_alert: float            # epoch seconds when the alert was raised
    detail: dict = field(default_factory=dict)

    @property
    def latency_s(self) -> float:
        return max(0.0, self.t_alert - self.t_source)

    def as_dict(self) -> dict:
        return {"unit": self.unit, "kind": self.kind, "severity": self.severity,
                "message": self.message, "latency_s": round(self.latency_s, 3),
                "ts": datetime.fromtimestamp(self.t_alert, timezone.utc).isoformat(),
                "detail": self.detail}


@dataclass
class IngestStats:
    cycles: int = 0
    errors: int = 0
    reconnects: int = 0
    connected: bool = False
    tags_per_cycle: int = 0
    cycle_s: deque = field(default_factory=lambda: deque(maxlen=2000))
    data_age_s: deque = field(default_factory=lambda: deque(maxlen=2000))
    quality: Counter = field(default_factory=Counter)
    flags: Counter = field(default_factory=Counter)
    started: float = field(default_factory=time.time)

    @staticmethod
    def _pct(d, q) -> float | None:
        return float(np.percentile(list(d), q)) if d else None

    def as_dict(self) -> dict:
        return {
            "connected": self.connected, "cycles": self.cycles, "errors": self.errors,
            "reconnects": self.reconnects, "tags_per_cycle": self.tags_per_cycle,
            "cycle_p50_s": self._pct(self.cycle_s, 50), "cycle_p95_s": self._pct(self.cycle_s, 95),
            "cycle_max_s": max(self.cycle_s) if self.cycle_s else None,
            "data_age_p95_s": self._pct(self.data_age_s, 95),
            "quality": dict(self.quality), "flags": dict(self.flags),
            "uptime_s": round(time.time() - self.started, 1),
        }


@dataclass
class Source:
    """One OPC UA server (e.g. one DCS controller group) and the tags it hosts."""
    endpoint: str
    keys: list[str] | None = None        # None -> all plant tags of the service
    client: Client | None = None
    nodes: list = field(default_factory=list)
    connected: bool = False
    next_try: float = 0.0
    backoff: float = 0.5


class IngestionService:
    """Reads the DCS over OPC UA and drives validation + alarming for each unit.

    ``extra_sources`` lets the service poll several OPC UA servers in parallel (a
    plant normally has one per controller group); an outage of one source degrades
    only its tags.
    """

    def __init__(self, endpoint: str, units: list[str] | None = None, period_s: float = 1.0,
                 twins: dict | None = None, n_filler: int = 0, security: str | None = None,
                 excursion_c: float = 3.0, max_stale_s: float = 6.0,
                 on_alert=None, historian=None, filler_sources: list[tuple[str, int, int]] | None = None,
                 ) -> None:
        self.endpoint = endpoint
        self.units = units or list(UNITS)
        self.period_s = period_s
        self.twins = twins or {}
        self.n_filler = n_filler
        self.security = security          # e.g. "Basic256Sha256,SignAndEncrypt,cert,key,server_cert"
        self.excursion_c = excursion_c
        self.on_alert = on_alert
        self.historian = historian
        self.stats = IngestStats()
        self.alerts: list[IngestAlert] = []
        self.latest: dict[str, dict[str, ValidationResult]] = {u: {} for u in self.units}
        self.latest_quality: dict[str, dict] = {}
        self.setpoints: dict[str, dict[str, float]] = {u: {} for u in self.units}
        self._val: dict[str, TagValidator] = {}
        self._keys: list[str] = []
        self._task: asyncio.Task | None = None
        self._stop = asyncio.Event()
        self._active: set[tuple[str, str]] = set()   # alert de-duplication
        self._clear_streak: dict[tuple[str, str], int] = {}
        for u in self.units:
            for tag in PROCESS_TAGS:
                spec = CORE_TAG_SPECS[tag]
                spec = type(spec)(**{**spec.__dict__, "max_stale_s": max_stale_s})
                self._val[f"{u}.{tag}"] = TagValidator(f"{u}.{tag}", spec)
            for mv in UNITS[u].manipulated:
                self._val[f"{u}.sp_{mv.key}"] = TagValidator(f"{u}.sp_{mv.key}", SETPOINT_SPEC)
        for i in range(n_filler):
            self._val[f"FILL.{i}"] = TagValidator(f"FILL.{i}", FILLER_SPEC)
        plant_keys = list(self._val)
        # additional servers: (endpoint, first_filler_index, count)
        self.sources: list[Source] = [Source(endpoint, plant_keys)]
        for ep, first, count in (filler_sources or []):
            keys = [f"FILL.{i}" for i in range(first, first + count)]
            for k in keys:
                self._val[k] = TagValidator(k, FILLER_SPEC)
            self.sources.append(Source(ep, keys))
        self._keys = [k for src in self.sources for k in (src.keys or [])]

    # ------------------------------------------------------------------ #
    async def start(self) -> None:
        self._stop.clear()
        self._task = asyncio.create_task(self._run(), name="opcua-ingest")

    async def stop(self) -> None:
        self._stop.set()
        if self._task:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await self._task
            self._task = None
        await self._disconnect()

    async def _connect_source(self, src: Source) -> None:
        client = Client(src.endpoint, timeout=4)
        client.application_uri = "urn:jam:dcs:client"
        if self.security:
            await client.set_security_string(self.security)
        await client.connect()
        idx = await client.get_namespace_index("urn:jam:dcs")
        src.nodes = [client.get_node(ua.NodeId(k, idx)) for k in (src.keys or [])]
        src.client, src.connected = client, True

    async def _drop_source(self, src: Source) -> None:
        src.connected = False
        if src.client is not None:
            with contextlib.suppress(Exception):
                await asyncio.wait_for(src.client.disconnect(), 2.0)
            src.client = None

    async def _disconnect(self) -> None:
        self.stats.connected = False
        for src in self.sources:
            await self._drop_source(src)

    async def _ensure_connected(self) -> None:
        """(Re)connect every source that is down, with per-source back-off."""
        now = time.monotonic()
        for i, src in enumerate(self.sources):
            if src.connected or now < src.next_try:
                continue
            try:
                await self._connect_source(src)
                src.backoff = 0.5
                if self.stats.cycles:
                    self.stats.reconnects += 1
                if i == 0:
                    self.link_restored()
            except Exception as exc:
                self.stats.errors += 1
                log.warning("OPC UA connect %s failed: %r", src.endpoint, exc)
                src.next_try = time.monotonic() + src.backoff
                src.backoff = min(src.backoff * 2, 3.0)
        self.stats.connected = all(s.connected for s in self.sources)

    async def _run(self) -> None:
        nxt = time.monotonic()
        while not self._stop.is_set():
            try:
                await self._ensure_connected()
                await self.cycle()
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # defensive: the loop must never die
                self.stats.errors += 1
                log.warning("ingest cycle failed: %r", exc)
                await asyncio.sleep(0.5)
                nxt = time.monotonic()
                continue
            nxt += self.period_s
            delay = nxt - time.monotonic()
            if delay < -self.period_s:          # fell behind: re-anchor, do not burst
                nxt = time.monotonic()
                delay = 0.0
            await asyncio.sleep(max(0.0, delay))

    # ------------------------------------------------------------------ #
    async def _read(self, src: Source):
        try:
            return await asyncio.wait_for(src.client.read_attributes(src.nodes), 5.0)
        except Exception as exc:
            log.warning("OPC UA read %s failed: %r", src.endpoint, exc)
            await self._drop_source(src)
            src.next_try = time.monotonic() + 0.5
            return None

    async def cycle(self) -> None:
        t0 = time.monotonic()
        live = [s for s in self.sources if s.connected]
        reads = await asyncio.gather(*[self._read(s) for s in live]) if live else []
        by_src = {id(s): r for s, r in zip(live, reads, strict=False)}
        now = time.time()
        results: dict[str, ValidationResult] = {}
        q_count: Counter = Counter()
        newest_src = 0.0
        for src in self.sources:
            dvs = by_src.get(id(src))
            if dvs is None:                     # source down: degrade its tags (T-2)
                for key in src.keys or []:
                    r = self._val[key].check(None, now, now, status_good=False)
                    results[key] = r
                    q_count[r.quality_name] += 1
                continue
            for key, dv in zip(src.keys or [], dvs, strict=False):
                raw = None
                good = dv.StatusCode_.is_good()
                if dv.Value is not None and dv.Value.Value is not None:
                    try:
                        raw = float(dv.Value.Value)
                    except (TypeError, ValueError):
                        raw = None
                ts = dv.SourceTimestamp.timestamp() if dv.SourceTimestamp else now
                newest_src = max(newest_src, ts)
                r = self._val[key].check(raw, ts, now, status_good=good)
                results[key] = r
                q_count[r.quality_name] += 1
                for f in r.flags:
                    self.stats.flags[f] += 1
        self.stats.connected = all(s.connected for s in self.sources)
        self.stats.quality.update(q_count)
        self.stats.tags_per_cycle = len(results)
        self._distribute(results)
        if not self.sources[0].connected:
            self._handle_link_down()
        self._evaluate(now, newest_src or now)
        self.stats.cycles += 1
        self.stats.cycle_s.append(time.monotonic() - t0)
        if newest_src:
            self.stats.data_age_s.append(max(0.0, time.time() - newest_src))

    def _distribute(self, results: dict[str, ValidationResult]) -> None:
        for key, r in results.items():
            if key.startswith("FILL."):
                continue
            unit, tag = key.split(".", 1)
            self.latest[unit][tag] = r
            if tag.startswith("sp_") and r.value is not None:
                self.setpoints[unit][tag[3:]] = r.value

    # ------------------------------------------------------------------ #
    def _evaluate(self, now: float, newest_src: float) -> None:
        for unit in self.units:
            tags = self.latest[unit]
            core = [tags.get(t) for t in PROCESS_TAGS]
            if any(c is None or c.value is None for c in core):
                continue
            val = {t: tags[t].value for t in PROCESS_TAGS}
            worst = min(tags[t].quality for t in PROCESS_TAGS)
            twin = self.twins.get(unit)
            u = UNITS[unit]
            sp = {k: self.setpoints[unit].get(k, u.mv(k).default) for k in
                  (m.key for m in u.manipulated)}

            # virtual sensor: MFR / density from the *measured* reactor state
            try:
                canon = dict(normalize_setpoints(u, sp))
                st = ReactorState(M=val["monomer_conc"], Cstar=max(val["catalyst_conc"], 1e-9),
                                  T=val["reactor_temp_c"] + 273.15)
                q = _quality_from_state(u, st, canon).as_dict()
                mi, dens = q["mi"], q["density"]
                if twin is not None:
                    from app.services.digital_twin import _feature_row
                    out = twin.hybrid.apply(_feature_row(u, sp, st.M), {"mi": mi, "density": dens})
                    mi, dens = out["mi"], out["density"]
                self.latest_quality[unit] = {"mi": mi, "density": dens, "ts": now,
                                             "data_quality": worst}
            except Exception:  # pragma: no cover
                mi = dens = None

            # rule 1: process excursion vs setpoint (T-1) — fast deterministic path
            t_sp = sp.get("reactor_temp")
            dT = val["reactor_temp_c"] - t_sp if t_sp is not None else 0.0
            self._flag(unit, "excursion", abs(dT) > self.excursion_c,
                       "critical" if abs(dT) > 2 * self.excursion_c else "warning",
                       f"انحراف دمای راکتور {dT:+.1f}°C نسبت به نقطه تنظیم", newest_src, now,
                       {"delta_c": round(dT, 2)})

            # rule 2: ML anomaly (isolation forest) on the validated feature vector
            if twin is not None and twin.anomaly.model is not None and mi is not None:
                try:
                    res = twin.anomaly.score({
                        "reactor_temp_c": val["reactor_temp_c"], "monomer_conc": val["monomer_conc"],
                        "catalyst_conc": val["catalyst_conc"],
                        "production_rate_tph": val["production_rate_tph"],
                        "mi": mi, "density": dens})
                    self._flag(unit, "anomaly", res.severity in ("warning", "critical"),
                               res.severity if res.severity in ("warning", "critical") else "warning",
                               f"ناهنجاری فرایندی ({res.severity}) — امتیاز {res.score:.3f}",
                               newest_src, now, {"score": round(res.score, 4)})
                except Exception:  # pragma: no cover
                    pass

            # rule 3: communication / data quality (T-2)
            bad = [t for t in PROCESS_TAGS if tags[t].quality != GOOD]
            self._flag(unit, "data_quality", bool(bad), "warning" if worst >= UNCERTAIN else "critical",
                       "کیفیت داده تگ‌ها کاهش یافت: " + "، ".join(bad[:4]), newest_src, now,
                       {"tags": bad, "flags": {t: tags[t].flags for t in bad}})

    def _flag(self, unit: str, kind: str, active: bool, severity: str, msg: str,
              t_src: float, now: float, detail: dict) -> None:
        key = (unit, kind)
        if active:
            self._clear_streak[key] = 0
            if key not in self._active:
                self._active.add(key)
                al = IngestAlert(unit, kind, severity, msg, t_src, time.time(), detail)
                self.alerts.append(al)
                if len(self.alerts) > 500:
                    self.alerts = self.alerts[-250:]
                if self.on_alert:
                    with contextlib.suppress(Exception):
                        self.on_alert(al)
        elif key in self._active:
            self._clear_streak[key] = self._clear_streak.get(key, 0) + 1
            if self._clear_streak[key] >= 3:
                self._active.discard(key)

    def _handle_link_down(self) -> None:
        """Link lost: values stay at last-valid with decaying quality (T-2)."""
        now = time.time()
        for unit in self.units:
            self._flag(unit, "comm_loss", True, "critical",
                       "قطع ارتباط با DCS؛ استفاده از آخرین مقدار معتبر", now, now, {})

    # ------------------------------------------------------------------ #
    def link_restored(self) -> None:
        for unit in self.units:
            self._active.discard((unit, "comm_loss"))

    def alert_after(self, t: float, unit: str | None = None, kind: str | None = None):
        for a in self.alerts:
            if a.t_alert >= t and (unit is None or a.unit == unit) and (kind is None or a.kind == kind):
                return a
        return None

    def snapshot(self) -> dict:
        return {
            "endpoint": self.endpoint, "stats": self.stats.as_dict(),
            "alerts": [a.as_dict() for a in self.alerts[-20:]],
            "units": {u: {"quality": self.latest_quality.get(u),
                          "tags": {t: {"value": r.value, "quality": r.quality_name, "flags": r.flags}
                                   for t, r in self.latest[u].items() if not t.startswith("sp_")}}
                      for u in self.units},
        }
