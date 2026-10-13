"""Process-data validation (SRS FR-1.5) with OPC UA style quality codes.

Every raw DCS reading passes through a per-tag :class:`TagValidator` that checks

* **availability** — NaN / None / bad OPC UA status / stale source timestamp
* **physical range** — value must sit inside the instrument's physical limits
* **sensor-glitch rate** — an impossible jump (faster than the sensor can move)
  is rejected as a spike and the last good value is substituted
* **process-rate** — a *plausible but fast* change is passed through (it may be a
  genuine excursion the alarm logic must see) and flagged ``fast_change``
* **outlier** — robust (median / MAD) z-score over a rolling window
* **frozen sensor** — identical value for the whole freeze window

The output carries a quality code (192 good / 64 uncertain / 0 bad — the OPC UA
"Good", "Uncertain_LastUsableValue" and "Bad" classes) so downstream consumers
(twin, historian, alarms) can weigh each value.
"""
from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass, field

GOOD, UNCERTAIN, BAD = 192, 64, 0
QUALITY_NAME = {GOOD: "good", UNCERTAIN: "uncertain", BAD: "bad"}


@dataclass(frozen=True)
class TagSpec:
    lo: float                 # physical instrument minimum
    hi: float                 # physical instrument maximum
    glitch_rate: float        # units/s above which a jump is a sensor glitch
    process_rate: float       # units/s above which a change is "fast" (event)
    max_stale_s: float = 20.0 # source-timestamp age after which the value is bad
    discrete: bool = False    # discrete tags are exempt from frozen / outlier checks


@dataclass
class ValidationResult:
    tag: str
    value: float | None       # value to use downstream (may be a substitute)
    raw: float | None
    quality: int
    flags: list[str] = field(default_factory=list)
    age_s: float = 0.0        # age of the *used* value

    @property
    def quality_name(self) -> str:
        return QUALITY_NAME[self.quality]


class TagValidator:
    """Stateful validator for one tag. Not thread-safe (owned by one ingest loop)."""

    def __init__(self, tag: str, spec: TagSpec, window: int = 60, freeze_n: int = 45,
                 outlier_k: float = 9.0) -> None:
        self.tag, self.spec = tag, spec
        self.window = deque(maxlen=window)
        self.freeze_n = freeze_n
        self.outlier_k = outlier_k
        self.last_good: float | None = None
        self.last_good_ts: float | None = None
        self._prev_ts: float | None = None
        self._same = 0

    # ------------------------------------------------------------------ #
    def _substitute(self, now: float, flags: list[str], raw) -> ValidationResult:
        """Use the last good value (T-2: lost DCS data) and degrade its quality."""
        if self.last_good is None:
            return ValidationResult(self.tag, None, raw, BAD, flags + ["no_history"])
        age = now - (self.last_good_ts or now)
        q = UNCERTAIN if age <= self.spec.max_stale_s else BAD
        if q == BAD:
            flags = flags + ["stale_expired"]
        return ValidationResult(self.tag, self.last_good, raw, q, flags + ["substituted"], age)

    def check(self, raw, src_ts: float, now: float, status_good: bool = True) -> ValidationResult:
        s = self.spec
        flags: list[str] = []

        # 1) availability ------------------------------------------------
        if (not status_good) or raw is None or (isinstance(raw, float) and not math.isfinite(raw)):
            return self._substitute(now, ["bad_status" if not status_good else "missing"], raw)
        x = float(raw)
        if src_ts is not None and (now - src_ts) > s.max_stale_s:
            return self._substitute(now, ["stale"], x)

        # 2) physical range -----------------------------------------------
        if x < s.lo or x > s.hi:
            return self._substitute(now, ["range"], x)

        # 3) rate of change ------------------------------------------------
        if self.last_good is not None and self._prev_ts is not None:
            dt = max(src_ts - self._prev_ts, 1e-3)
            rate = abs(x - self.last_good) / dt
            if rate > s.glitch_rate:
                return self._substitute(now, ["glitch_rate"], x)
            if rate > s.process_rate:
                flags.append("fast_change")

        # 4) outlier (robust z over rolling window) -------------------------
        if not s.discrete and len(self.window) >= 20:
            med = _median(self.window)
            mad = _median([abs(v - med) for v in self.window]) * 1.4826
            floor = 1e-6 + 1e-4 * abs(med)
            if abs(x - med) > self.outlier_k * max(mad, floor):
                flags.append("outlier")

        # 5) frozen sensor ---------------------------------------------------
        if self.last_good is not None and x == self.last_good:
            self._same += 1
        else:
            self._same = 0
        quality = GOOD
        if not s.discrete and self._same >= self.freeze_n:
            flags.append("frozen")
            quality = UNCERTAIN

        self.window.append(x)
        self.last_good, self.last_good_ts, self._prev_ts = x, now, src_ts
        return ValidationResult(self.tag, x, x, quality, flags, 0.0)


def _median(vals) -> float:
    a = sorted(vals)
    n = len(a)
    return a[n // 2] if n % 2 else 0.5 * (a[n // 2 - 1] + a[n // 2])


# Physical limits for the tags the DCS exposes per polymerization unit.
CORE_TAG_SPECS: dict[str, TagSpec] = {
    "reactor_temp_c": TagSpec(20.0, 150.0, glitch_rate=15.0, process_rate=0.4),
    "reactor_pressure_bar": TagSpec(0.0, 60.0, glitch_rate=8.0, process_rate=0.5),
    "monomer_conc": TagSpec(0.0, 3000.0, glitch_rate=400.0, process_rate=40.0),
    "catalyst_conc": TagSpec(0.0, 0.1, glitch_rate=0.01, process_rate=0.0005),
    "jacket_temp_c": TagSpec(5.0, 140.0, glitch_rate=20.0, process_rate=0.6),
    "production_rate_tph": TagSpec(0.0, 60.0, glitch_rate=8.0, process_rate=0.3),
    "conversion": TagSpec(0.0, 1.0, glitch_rate=0.2, process_rate=0.01),
    "bed_level_pct": TagSpec(0.0, 100.0, glitch_rate=25.0, process_rate=0.8),
    "space_time_yield": TagSpec(0.0, 400.0, glitch_rate=60.0, process_rate=2.0),
}
SETPOINT_SPEC = TagSpec(-1e6, 1e6, glitch_rate=1e9, process_rate=1e9, discrete=True,
                        max_stale_s=3600.0)
FILLER_SPEC = TagSpec(-1e9, 1e9, glitch_rate=1e12, process_rate=1e12, max_stale_s=3600.0)
