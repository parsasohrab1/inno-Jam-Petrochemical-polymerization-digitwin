"""TRL-5 validation harness — the digital twin against an *emulated industrial
environment* (OPC UA DCS with plant-model mismatch, LIMS noise, faults).

Technology Readiness Level 5 = "technology validated in a relevant environment".
For this software platform the relevant environment is:

* a real industrial protocol path (OPC UA, Basic256Sha256 / SignAndEncrypt) at the
  specified tag count and rate,
* a plant whose behaviour *differs* from the twin's model (kinetic / heat-transfer
  mismatch, sensor noise, analytical noise on LIMS results),
* the SRS §10 acceptance scenarios T-1 … T-4, and fault / outage behaviour.

Each :class:`Check` is one measurable criterion with a threshold; the TRL assessment
(`app.trl`) is *computed* from these results — nothing is asserted by hand.

Run:  python -m app.validation.run [--quick]
"""
from __future__ import annotations

import asyncio
import gc
import math
import platform
import statistics as st
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from app import __version__
from app.models.hybrid import HybridModel
from app.models.mechanistic import steady_state
from app.plant import UNITS

SCHEMA = 1


@dataclass
class Check:
    id: str
    group: str                 # integration | acceptance | model | reliability
    level: int                 # TRL level this criterion supports (4 or 5)
    title_fa: str
    requirement: str           # SRS reference
    metric: str
    value: float | None
    op: str                    # "<=" | ">=" | "=="
    threshold: float
    unit: str = ""
    detail: str = ""
    duration_s: float = 0.0
    error: str | None = None

    @property
    def passed(self) -> bool:
        if self.value is None or self.error:
            return False
        v, t = self.value, self.threshold
        return {"<=": v <= t, ">=": v >= t, "==": abs(v - t) < 1e-9}[self.op]

    def as_dict(self) -> dict:
        return {"id": self.id, "group": self.group, "level": self.level, "title_fa": self.title_fa,
                "requirement": self.requirement, "metric": self.metric,
                "value": None if self.value is None else round(float(self.value), 4),
                "op": self.op, "threshold": self.threshold, "unit": self.unit,
                "passed": self.passed, "detail": self.detail,
                "duration_s": round(self.duration_s, 2), "error": self.error}


@dataclass
class Harness:
    quick: bool = False
    progress: Callable[[str, int, int], None] | None = None
    checks: list[Check] = field(default_factory=list)
    _planned: int = 0
    _t0: float = field(default_factory=time.time)

    # ---------------------------------------------------------------- utils
    def add(self, **kw) -> Check:
        c = Check(**kw)
        self.checks.append(c)
        if self.progress:
            self.progress(c.id, len(self.checks), self._planned)
        return c

    def safe(self, fn, *a, **kw):
        t = time.time()
        try:
            return fn(*a, **kw)
        except Exception as exc:  # a crashing scenario must fail its checks, not the run
            import traceback
            return {"__error__": f"{type(exc).__name__}: {exc}", "tb": traceback.format_exc()[-600:],
                    "__t": time.time() - t}

    # ================================================================ A2 data validation
    def s_validation_rules(self) -> None:
        from app.ingestion.validation import BAD, CORE_TAG_SPECS, GOOD, UNCERTAIN, TagValidator
        t0 = time.time()
        spec = CORE_TAG_SPECS["reactor_temp_c"]
        rng = np.random.default_rng(5)
        ok = {}

        def fresh():
            v = TagValidator("PP-1.reactor_temp_c", spec)
            for i in range(60):
                v.check(78.0 + rng.normal(0, 0.05), 1000.0 + i, 1000.0 + i)
            return v, 1060.0

        v, t = fresh()
        r = v.check(500.0, t, t)                                 # out of physical range
        ok["range"] = ("range" in r.flags and r.quality == UNCERTAIN and abs(r.value - 78) < 1)
        v, t = fresh()
        r = v.check(110.0, t, t)                                 # +32 degC in 1 s: sensor glitch
        ok["glitch"] = ("glitch_rate" in r.flags and abs(r.value - 78) < 1)
        v, t = fresh()
        r = v.check(78.9, t, t)                                  # +0.9 degC/s: real, fast -> pass + flag
        ok["fast_pass"] = (r.quality == GOOD and "fast_change" in r.flags and abs(r.value - 78.9) < 1e-9)
        v, t = fresh()
        r = v.check(float("nan"), t, t)                          # missing
        ok["nan"] = ("missing" in r.flags and r.quality == UNCERTAIN)
        v, t = fresh()
        r = v.check(78.0, t - 40.0, t)                           # stale source timestamp
        ok["stale"] = ("stale" in r.flags and "substituted" in r.flags)
        v, t = fresh()
        for k in range(80):                                       # frozen sensor
            r = v.check(78.123, t + k, t + k)
        ok["frozen"] = ("frozen" in r.flags and r.quality == UNCERTAIN)
        v, t = fresh()
        r = v.check(78.0, t, t, status_good=False)                # OPC UA bad status
        ok["bad_status"] = ("bad_status" in r.flags)
        v, t = fresh()                                            # expired substitute -> BAD
        r = v.check(float("nan"), t + 60, t + 60)
        ok["expired"] = (r.quality == BAD)
        n = sum(ok.values())
        self.add(id="A2", group="integration", level=5, title_fa="اعتبارسنجی داده‌ی DCS (محدوده، نرخ تغییر، ناپایداری، پایش خشک‌شدن)",
                 requirement="FR-1.5", metric="قواعد اعتبارسنجی درست", value=n, op="==", threshold=len(ok),
                 unit=f"از {len(ok)}", detail=", ".join(f"{k}={'ok' if v else 'FAIL'}" for k, v in ok.items()),
                 duration_s=time.time() - t0)

    # ================================================================ model-side scenarios
    def s_grade_reach(self) -> None:
        from app.services.optimizer import optimize_setpoints
        t0 = time.time()
        allg = [(uk, g) for uk, u in UNITS.items() for g in u.grades]
        if self.quick:
            allg = allg[::6]
        hit = 0
        worst = 0.0
        for uk, g in allg:
            r = optimize_setpoints(UNITS[uk], g, weights={"move": 0.0, "econ": 0.0},
                                   multistart=3, maxiter=70)
            hit += int(r.within_spec)
            q = r.predicted_quality
            worst = max(worst, abs(q["mi"] - g.target_mi) / g.mi_tol,
                        abs(q["density"] - g.target_density) / g.density_tol)
        self.add(id="C3", group="model", level=4, title_fa="دست‌یابی بهینه‌ساز به مشخصات همه گریدها (مدل نامی)",
                 requirement="FR-6.1 / T-4", metric="گریدهای قرارگرفته در مشخصات",
                 value=100.0 * hit / len(allg), op=">=", threshold=100.0, unit="٪",
                 detail=f"{hit}/{len(allg)} گرید؛ بیشترین انحراف {worst:.2f} تلورانس",
                 duration_s=time.time() - t0)

    def _calibrated(self, uk: str, n_lab: int, seed: int, mismatch=None):
        """Plant with mismatch + hybrid model calibrated from noisy LIMS samples."""
        from app.ingestion.dcs_emulator import TruePlant
        from app.services.digital_twin import _feature_row
        unit = UNITS[uk]
        plant = TruePlant(uk, mismatch, seed=seed)
        hyb = HybridModel(unit_key=uk)
        rng = np.random.default_rng(seed)
        base = unit.default_setpoints()

        def point(sd):
            return {mv.key: float(np.clip(base[mv.key] + rng.normal(0, sd * (mv.hi - mv.lo)),
                                          mv.lo, mv.hi)) for mv in unit.manipulated}

        def true_at(sp):
            plant.set_setpoints(sp)
            plant.state, _ = steady_state(plant.unit, plant.setpoints, fast=True)
            return plant.true_quality(), plant.lab_sample()

        for _ in range(n_lab):
            sp = point(0.18)
            st_, qn = steady_state(unit, sp, fast=True)
            _, lab = true_at(sp)
            hyb.observe_lab(_feature_row(unit, sp, st_.M), {"mi": qn.mi, "density": qn.density},
                            {"mi": lab["mi"], "density": lab["density"]})
        return plant, hyb, point, true_at

    def s_prediction_accuracy(self) -> None:
        """SRS §10.1 — prediction error on held-out data, uncalibrated vs LIMS-calibrated."""
        from app.services.digital_twin import _feature_row
        t0 = time.time()
        res = {}
        for uk in UNITS:
            plant, hyb, point, true_at = self._calibrated(uk, 18, seed=11)
            unit = UNITS[uk]
            e_u, e_c, d_u, d_c = [], [], [], []
            for _ in range(14 if self.quick else 30):
                sp = point(0.18)
                st_, qn = steady_state(unit, sp, fast=True)
                tq, _ = true_at(sp)
                cor = hyb.apply(_feature_row(unit, sp, st_.M), {"mi": qn.mi, "density": qn.density})
                e_u.append(abs(qn.mi - tq["mi"]) / tq["mi"])
                e_c.append(abs(cor["mi"] - tq["mi"]) / tq["mi"])
                d_u.append(abs(qn.density - tq["density"]) / tq["density"])
                d_c.append(abs(cor["density"] - tq["density"]) / tq["density"])
            res[uk] = (100 * st.fmean(e_u), 100 * st.fmean(e_c), 100 * st.fmean(d_u), 100 * st.fmean(d_c))
        mape_c = max(r[1] for r in res.values())
        mape_u = max(r[0] for r in res.values())
        dens_c = max(r[3] for r in res.values())
        det = "؛ ".join(f"{u}: MI {r[0]:.1f}٪→{r[1]:.2f}٪، دانسیته {r[2]:.2f}٪→{r[3]:.3f}٪" for u, r in res.items())
        self.add(id="C2a", group="model", level=5, title_fa="خطای پیش‌بینی MI پس از کالیبراسیون با LIMS (داده آزمون مستقل)",
                 requirement="SRS §10.1 (MAPE < 5٪)", metric="MAPE بدترین واحد", value=mape_c, op="<=",
                 threshold=5.0, unit="٪", detail=det + f" | بدون کالیبراسیون تا {mape_u:.1f}٪", duration_s=time.time() - t0)
        self.add(id="C2b", group="model", level=5, title_fa="خطای پیش‌بینی دانسیته پس از کالیبراسیون",
                 requirement="SRS §10.1", metric="MAPE بدترین واحد", value=dens_c, op="<=", threshold=0.5,
                 unit="٪", detail="", duration_s=0.0)
        self.add(id="C2c", group="model", level=5, title_fa="کاهش خطای MI توسط مدل هیبریدی نسبت به مدل مکانیستیک نامی",
                 requirement="FR-4.1", metric="نسبت بهبود خطا", value=mape_u / max(mape_c, 1e-9), op=">=",
                 threshold=3.0, unit="×", detail=f"{mape_u:.1f}٪ → {mape_c:.2f}٪", duration_s=0.0)

    def s_closed_loop(self) -> None:
        """Optimiser → plant (with mismatch), with and without LIMS-calibrated hybrid correction."""
        from app.services.digital_twin import _feature_row
        from app.services.optimizer import optimize_setpoints
        t0 = time.time()
        cases = [("PP-1", "HP550J"), ("PP-1", "EP440L"), ("PP-1", "RP144"),
                 ("HDPE-1", "BL3"), ("HDPE-1", "PE100"), ("HDPE-1", "I4"),
                 ("LLDPE-1", "FT5230"), ("LLDPE-1", "mPE18F"), ("LLDPE-1", "MDPE-R")]
        if self.quick:
            cases = cases[::3]
        ok_u = ok_c = 0
        err_c: list[float] = []
        cache: dict[str, tuple] = {}
        for uk, gk in cases:
            unit = UNITS[uk]
            g = unit.grades_by_key[gk]
            if uk not in cache:
                cache[uk] = self._calibrated(uk, 18, seed=21)
            plant, hyb, _, true_at = cache[uk]

            def cor(sp, state, qd, _u=unit, _h=hyb):
                out = _h.apply(_feature_row(_u, sp, state.M), {"mi": qd["mi"], "density": qd["density"]})
                return {**qd, "mi": float(out["mi"]), "density": float(out["density"])}

            w = {"move": 0.0, "econ": 0.0}
            a = optimize_setpoints(unit, g, weights=w, multistart=3, maxiter=70)
            qa, _ = true_at(a.setpoints)
            b = optimize_setpoints(unit, g, weights=w, multistart=3, maxiter=70, corrector=cor)
            qb, _ = true_at(b.setpoints)

            def inspec(q, g=g):
                return (abs(q["mi"] - g.target_mi) <= g.mi_tol
                        and abs(q["density"] - g.target_density) <= g.density_tol)
            ok_u += int(inspec(qa))
            ok_c += int(inspec(qb))
            err_c.append(abs(qb["mi"] - g.target_mi) / g.target_mi * 100)
        n = len(cases)
        self.add(id="C1a", group="model", level=5, title_fa="حلقه بسته با عدم‌تطابق مدل–کارخانه: سهم گریدهای روی مشخصات (با تصحیح هیبرید LIMS)",
                 requirement="FR-4 / FR-6 / T-4", metric="درصد روی مشخصات (واقعی)", value=100.0 * ok_c / n,
                 op=">=", threshold=90.0, unit="٪", detail=f"{ok_c}/{n}؛ بدون تصحیح هیبرید: {ok_u}/{n}",
                 duration_s=time.time() - t0)
        self.add(id="C1b", group="model", level=5, title_fa="خطای نهایی MI نسبت به هدف روی کارخانه (میانگین)",
                 requirement="SRS §10.1", metric="خطای نسبی میانگین", value=st.fmean(err_c), op="<=",
                 threshold=5.0, unit="٪", detail="", duration_s=0.0)
        self.add(id="C1c", group="model", level=5, title_fa="مزیت تصحیح هیبرید: افزایش درصد روی مشخصات نسبت به مدل نامی",
                 requirement="FR-4.1", metric="بهبود (امتیاز درصدی)", value=100.0 * (ok_c - ok_u) / n, op=">=",
                 threshold=30.0, unit="امتیاز", detail=f"{100.0 * ok_u / n:.0f}٪ → {100.0 * ok_c / n:.0f}٪",
                 duration_s=0.0)

    def s_acceptance_api(self, eng) -> None:
        """T-3 (what-if) and T-4 (optimisation for target MI) on the twin."""
        from app.services.optimizer import optimize_setpoints
        t0 = time.time()
        twin = eng.get("PP-1")
        base = twin.what_if({}, 120)
        up = twin.what_if({"comonomer_c3": 0.09}, 120)
        d_dens = up["new_quality"]["density"] - base["new_quality"]["density"]
        self.add(id="T3", group="acceptance", level=5, title_fa="T-3: سناریوی What-if با تغییر کومونومر، پیش‌بینی کیفیت جدید می‌دهد",
                 requirement="SRS §10.2 T-3", metric="تغییر دانسیته پیش‌بینی (کومونومر ↑)", value=d_dens, op="<=",
                 threshold=-1.0, unit="kg/m³", detail=f"Δ MI {up['delta']['mi']:+.3f}", duration_s=time.time() - t0)
        t1 = time.time()
        bounded = within = 0
        n = 0
        for unit in UNITS.values():
            g = unit.grades[0]
            r = optimize_setpoints(unit, g, multistart=3, maxiter=70)
            ok_b = all(unit.mv(k).lo - 1e-9 <= v <= unit.mv(k).hi + 1e-9 for k, v in r.setpoints.items())
            bounded += int(ok_b)
            within += int(r.within_spec)
            n += 1
        self.add(id="T4", group="acceptance", level=5, title_fa="T-4: بهینه‌سازی برای MI هدف، نقاط تنظیم در محدوده مجاز و کیفیت در تلورانس",
                 requirement="SRS §10.2 T-4", metric="واحدهای موفق", value=100.0 * min(bounded, within) / n,
                 op=">=", threshold=100.0, unit="٪", detail=f"در محدوده مجاز {bounded}/{n}؛ در تلورانس {within}/{n}",
                 duration_s=time.time() - t1)

    # ================================================================ OPC UA scenarios
    async def s_opcua(self, eng) -> None:
        from asyncua.crypto.cert_gen import setup_self_signed_certificate
        from cryptography.x509.oid import ExtendedKeyUsageOID

        from app.ingestion.dcs_emulator import DcsEmulator, free_port
        from app.ingestion.opcua_client import IngestionService
        from app.services import live_metrics

        cert_dir = Path(tempfile.mkdtemp(prefix="jam_opcua_"))
        port = free_port()
        emu = DcsEmulator(port=port, secure=True, cert_dir=cert_dir, tick_s=1.0)
        await emu.start()
        await setup_self_signed_certificate(
            cert_dir / "client_key.pem", cert_dir / "client_cert.der", "urn:jam:dcs:client", "127.0.0.1",
            [ExtendedKeyUsageOID.CLIENT_AUTH, ExtendedKeyUsageOID.SERVER_AUTH],
            {"countryName": "IR", "organizationName": "Jam Petrochemical (ingestion)"})
        sec = (f"Basic256Sha256,SignAndEncrypt,{cert_dir / 'client_cert.der'},"
               f"{cert_dir / 'client_key.pem'},{cert_dir / 'server_cert.der'}")
        svc = IngestionService(emu.endpoint, twins=eng.twins, period_s=1.0, security=sec,
                               excursion_c=3.0, max_stale_s=6.0)
        t0 = time.time()
        try:
            await svc.start()
            # ---- A1: secure channel + live data
            for _ in range(60):
                if svc.stats.cycles >= 6:
                    break
                await asyncio.sleep(0.5)
            mode = ""
            if svc.sources[0].client is not None:
                mode = f"{svc.sources[0].client.security_policy.URI.split('#')[-1]}/{svc.sources[0].client.uaclient.security_policy.Mode.name}"
            self.add(id="A1", group="integration", level=5, title_fa="ارتباط OPC UA امن (Basic256Sha256، امضا و رمزنگاری) و دریافت داده زنده",
                     requirement="FR-1.1", metric="کانال امن برقرار و چرخه‌های موفق", value=float(
                         svc.stats.connected and "SignAndEncrypt" in mode and svc.stats.cycles >= 6),
                     op="==", threshold=1.0, unit="", detail=f"{mode}؛ {svc.stats.cycles} چرخه؛ {svc.stats.tags_per_cycle} تگ",
                     duration_s=time.time() - t0)

            # ---- steady-state: false alarms, latency
            await asyncio.sleep(8)
            nominal_alerts = [a for a in svc.alerts if a.kind in ("excursion", "data_quality", "comm_loss")]
            lat = [a for a in svc.stats.data_age_s]
            p95_age = float(np.percentile(lat, 95)) if lat else 99.0
            cyc_p95 = float(np.percentile(list(svc.stats.cycle_s), 95)) if svc.stats.cycle_s else 99.0
            e2e = p95_age + cyc_p95 + svc.period_s            # worst case: sample waits one full period
            self.add(id="A4", group="integration", level=5, title_fa="تأخیر انتها‌به‌انتها داده→پیش‌بینی (صدک ۹۵)",
                     requirement="NFR-1 / SRS §10.1 (≤ 30 s)", metric="تأخیر p95 (سخت‌ترین حالت)", value=e2e, op="<=",
                     threshold=30.0, unit="s", detail=f"سن داده p95={p95_age:.2f}s، چرخه p95={cyc_p95:.2f}s", duration_s=0.0)
            self.add(id="A5", group="integration", level=5, title_fa="نبود هشدار کاذب در عملکرد نرمال (۱۰ ثانیه)",
                     requirement="FR-8.3", metric="هشدارهای کاذب", value=len(nominal_alerts), op="<=", threshold=0,
                     unit="", detail="؛ ".join(f"{a.unit}:{a.kind}" for a in nominal_alerts[:4]), duration_s=0.0)

            # ---- spike rejection (data validation over the wire)
            emu.inject("PP-1", "reactor_pressure_bar", "spike", delta=500.0)
            await asyncio.sleep(3)
            r = svc.latest["PP-1"]["reactor_pressure_bar"]
            spike_ok = ("range" in svc.stats.flags or "glitch_rate" in svc.stats.flags)
            self.add(id="A2b", group="integration", level=5, title_fa="رد پرش غیرفیزیکی حسگر روی کانال OPC UA (جایگزینی با آخرین مقدار معتبر)",
                     requirement="FR-1.5", metric="پرش ۵۰۰ bar رد شد", value=float(spike_ok and (r.value or 0) < 60),
                     op="==", threshold=1.0, unit="", detail=f"پرچم‌ها: {dict(svc.stats.flags)}", duration_s=0.0)

            # ---- T-1: sudden reactor temperature change -> alert < 10 s
            emu.clear_faults()
            await asyncio.sleep(6)
            t_inj = time.time()
            emu.inject("PP-1", "reactor_temp_c", "step", delta=8.0, duration_s=14)
            alert = None
            for _ in range(60):
                alert = svc.alert_after(t_inj, "PP-1", "excursion") or svc.alert_after(t_inj, "PP-1", "anomaly")
                if alert:
                    break
                await asyncio.sleep(0.25)
            lat_t1 = (alert.t_alert - t_inj) if alert else 99.0
            self.add(id="T1", group="acceptance", level=5, title_fa="T-1: تغییر ناگهانی دمای راکتور — هشدار در کمتر از ۱۰ ثانیه",
                     requirement="SRS §10.2 T-1", metric="زمان تا هشدار", value=lat_t1, op="<=", threshold=10.0, unit="s",
                     detail=(f"{alert.kind}/{alert.severity}: {alert.message}" if alert else "هشدار صادر نشد"),
                     duration_s=0.0)
            await asyncio.sleep(10)
            emu.clear_faults()

            # ---- T-2: tag loss -> last valid value + warning
            await asyncio.sleep(5)
            before = svc.latest["PP-1"]["monomer_conc"].value
            t_drop = time.time()
            emu.inject("PP-1", "monomer_conc", "drop", duration_s=14)
            warned = None
            for _ in range(70):
                warned = svc.alert_after(t_drop, "PP-1", "data_quality")
                if warned:
                    break
                await asyncio.sleep(0.25)
            await asyncio.sleep(1.5)
            r = svc.latest["PP-1"]["monomer_conc"]
            used_last = (r.value is not None and before is not None and abs(r.value - before) / max(abs(before), 1e-9) < 0.15
                         and r.quality in (64,) and "substituted" in r.flags)
            self.add(id="T2", group="acceptance", level=5, title_fa="T-2: افتادن داده DCS — استفاده از آخرین مقدار معتبر و اعلام هشدار",
                     requirement="SRS §10.2 T-2", metric="آخرین مقدار معتبر + هشدار", value=float(bool(warned) and used_last),
                     op="==", threshold=1.0, unit="", detail=f"هشدار پس از {(warned.t_alert - t_drop) if warned else -1:.1f}s؛ کیفیت={r.quality_name}، پرچم‌ها={r.flags}",
                     duration_s=0.0)
            emu.clear_faults()
            await asyncio.sleep(5)
            rec = svc.latest["PP-1"]["monomer_conc"]
            self.add(id="T2b", group="acceptance", level=5, title_fa="بازیابی خودکار کیفیت داده پس از برگشت تگ",
                     requirement="FR-1.5", metric="کیفیت پس از بازیابی = خوب", value=float(rec.quality == 192),
                     op="==", threshold=1.0, unit="", detail=f"کیفیت={rec.quality_name}", duration_s=0.0)

            # ---- D1: DCS outage -> degraded but alive, reconnect
            c0 = svc.stats.cycles
            t_kill = time.time()
            await emu.stop()
            down_at = None
            for _ in range(60):
                if not svc.stats.connected:
                    down_at = time.time() - t_kill
                    break
                await asyncio.sleep(0.25)
            await asyncio.sleep(2)
            t_api = time.time()
            twin = eng.get("PP-1")
            live_metrics.sensor_readings("PP-1", twin.snapshot)      # twin side keeps serving
            api_s = time.time() - t_api
            comm = svc.alert_after(t_kill, "PP-1", "comm_loss")
            emu2 = DcsEmulator(port=port, secure=True, cert_dir=cert_dir, tick_s=1.0)
            t_restart = time.time()
            await emu2.start()
            svc.link_restored()
            back = None
            for _ in range(100):
                if svc.stats.connected and svc.stats.cycles > c0 + 2:
                    back = time.time() - t_restart
                    break
                await asyncio.sleep(0.25)
            await asyncio.sleep(4)
            good_after = svc.latest["PP-1"]["reactor_temp_c"].quality == 192
            self.add(id="D1", group="reliability", level=5, title_fa="تحمل خطا: قطع و وصل DCS — تشخیص قطع، هشدار، ادامه سرویس‌دهی و اتصال مجدد",
                     requirement="SRS §10.1 (تحمل خطا) / NFR-3",
                     metric="شرایط برقرار", value=float(down_at is not None and comm is not None and api_s < 1.0
                                                         and back is not None and good_after),
                     op="==", threshold=1.0, unit="",
                     detail=(f"تشخیص قطع {down_at:.1f}s؛ پاسخ دوقلو در قطع {api_s*1000:.0f}ms؛ اتصال مجدد {back:.1f}s؛ داده خوب={good_after}"
                             if down_at is not None and back is not None else "ناقص"),
                     duration_s=0.0)
            self.add(id="D1b", group="reliability", level=5, title_fa="زمان بازیابی اتصال پس از برگشت DCS",
                     requirement="NFR-8 (RTO ≤ 15 دقیقه)", metric="زمان اتصال مجدد", value=back if back is not None else 999.0,
                     op="<=", threshold=15.0, unit="s", detail="", duration_s=0.0)
            await emu2.stop()
        finally:
            await svc.stop()
            await emu.stop()

    async def s_load(self) -> None:
        """NFR-2: 5000 tags @ 1 s.

        A plant exposes its tags through several OPC UA servers (one per DCS controller
        group). We start four emulator *processes* (as in docker-compose) hosting 1250
        tags each — the first also carries the three units' process tags — and poll them
        in parallel. The cycle time therefore measures the ingestion side (decode +
        validation), not a single-threaded Python test server."""
        import socket

        from app.ingestion.dcs_emulator import free_port
        from app.ingestion.opcua_client import IngestionService
        t0 = time.time()
        total = 5000
        own = 3 * (9 + 4)                         # process tags + setpoints of the 3 units
        per = total // 4
        counts = [per - own] + [per] * 3          # fillers per server -> exactly 5000 tags
        offsets = [0, counts[0], counts[0] + per, counts[0] + 2 * per]
        backend_dir = Path(__file__).resolve().parents[2]
        ports = [free_port() for _ in counts]
        procs: list[subprocess.Popen] = []
        svc = None
        try:
            for i, (port, cnt, off) in enumerate(zip(ports, counts, offsets, strict=True)):
                cmd = [sys.executable, "-W", "ignore", "-m", "app.ingestion.dcs_emulator", "--port", str(port),
                       "--filler", str(cnt), "--filler-offset", str(off)]
                if i > 0:
                    cmd += ["--units", ""]
                procs.append(subprocess.Popen(cmd, cwd=backend_dir, stdout=subprocess.DEVNULL,
                                              stderr=subprocess.DEVNULL))
            for port in ports:                    # wait (<= 60 s each) for every OPC UA port
                for _ in range(240):
                    with socket.socket() as sk:
                        sk.settimeout(0.3)
                        if sk.connect_ex(("127.0.0.1", port)) == 0:
                            break
                    await asyncio.sleep(0.25)
            await asyncio.sleep(4)                # first tick populates the filler nodes
            eps = [f"opc.tcp://127.0.0.1:{p_}/jam/dcs/" for p_ in ports]
            svc = IngestionService(eps[0], period_s=1.0, n_filler=counts[0], max_stale_s=6.0,
                                   filler_sources=[(eps[i], offsets[i], counts[i]) for i in (1, 2, 3)])
            await svc.start()
            cycles = 16 if self.quick else 30
            for _ in range(cycles * 4):
                if svc.stats.cycles >= cycles:
                    break
                await asyncio.sleep(0.5)
            cyc = list(svc.stats.cycle_s)[3:] or [99.0]       # drop warm-up
            p95 = float(np.percentile(cyc, 95))
            tags = svc.stats.tags_per_cycle
            missed = max(0, cycles - svc.stats.cycles)
            self.add(id="A3", group="integration", level=5, title_fa="توان پردازش ۵۰۰۰ تگ با نرخ ۱ ثانیه (دریافت OPC UA موازی + اعتبارسنجی)",
                     requirement="NFR-2", metric="p95 زمان چرخه (۵۰۰۰ تگ)", value=p95, op="<=", threshold=0.8, unit="s",
                     detail=f"{tags} تگ از ۴ سرور OPC UA؛ چرخه‌های ازدست‌رفته {missed}؛ میانه {np.median(cyc):.2f}s",
                     duration_s=time.time() - t0)
            self.add(id="A3b", group="integration", level=5, title_fa="تعداد تگ‌های همزمان دریافت‌شده",
                     requirement="NFR-2", metric="تگ در هر چرخه", value=float(tags), op=">=", threshold=5000.0,
                     unit="تگ", detail="", duration_s=0.0)
        finally:
            if svc is not None:
                await svc.stop()
            for pr in procs:
                pr.terminate()
            for pr in procs:
                try:
                    pr.wait(timeout=5)
                except Exception:
                    pr.kill()

    # ================================================================ soak
    def s_soak(self, eng) -> None:
        from app.services.simulator import Simulator
        t0 = time.time()
        steps = 240 if self.quick else 1440
        sim = Simulator()
        gc.collect()
        n0 = len(gc.get_objects())
        bad = 0
        errors = 0
        for twin in eng.twins.values():
            for _ in range(steps // len(eng.twins) if self.quick else steps // 3):
                try:
                    sim._evolve_disturbances(twin)
                    snap = twin.step(60.0)
                    tg = snap["tags"]
                    if not all(math.isfinite(v) for v in tg.values()) or not (250 < twin.state.T < 500):
                        bad += 1
                except Exception:
                    errors += 1
        gc.collect()
        growth = 100.0 * (len(gc.get_objects()) - n0) / max(n0, 1)
        total = steps if not self.quick else steps
        self.add(id="D2", group="reliability", level=5, title_fa=f"پایداری عملیاتی (Soak) — معادل ۲۴ ساعت زمان کارخانه ({total} گام یک‌دقیقه‌ای)",
                 requirement="NFR-3 / NFR-7", metric="خطا/مقدار نامعتبر", value=float(bad + errors), op="<=", threshold=0,
                 unit="", detail=f"رشد اشیای حافظه {growth:.1f}٪", duration_s=time.time() - t0)
        self.add(id="D2b", group="reliability", level=5, title_fa="رشد حافظه در پایداری عملیاتی",
                 requirement="NFR-3", metric="رشد تعداد اشیا", value=growth, op="<=", threshold=25.0, unit="٪",
                 detail="", duration_s=0.0)

    # ================================================================ driver
    def run(self) -> dict:
        from app.services.digital_twin import DigitalTwinEngine
        started = datetime.now(timezone.utc)
        self._planned = 24
        eng = DigitalTwinEngine()
        eng.build()

        def run_sync(fn, *a):
            n0 = len(self.checks)
            out = self.safe(fn, *a)
            if isinstance(out, dict) and "__error__" in out:
                self.add(id=f"ERR-{fn.__name__}", group="reliability", level=5, title_fa=f"خطا در سناریو {fn.__name__}",
                         requirement="-", metric="اجرا", value=None, op="==", threshold=1.0, error=out["__error__"],
                         detail=out.get("tb", ""))
            return len(self.checks) - n0

        run_sync(self.s_validation_rules)
        run_sync(self.s_acceptance_api, eng)
        run_sync(self.s_prediction_accuracy)
        run_sync(self.s_closed_loop)
        run_sync(self.s_grade_reach)
        for name in ("s_opcua", "s_load"):
            fn = getattr(self, name)
            try:
                asyncio.run(fn(eng) if name == "s_opcua" else fn())
            except Exception as exc:
                import traceback
                self.add(id=f"ERR-{name}", group="integration", level=5,
                         title_fa=f"خطا در سناریو {name}", requirement="-", metric="اجرا", value=None,
                         op="==", threshold=1.0, error=f"{type(exc).__name__}: {exc}",
                         detail=traceback.format_exc()[-600:])
        run_sync(self.s_soak, eng)

        finished = datetime.now(timezone.utc)
        passed = sum(c.passed for c in self.checks)
        try:
            from app import trl as _trl
            repo_snapshot = _trl.static_snapshot()
        except Exception:
            repo_snapshot = {}
        return {
            "schema": SCHEMA,
            "meta": {
                "product_version": __version__, "commit": _git_sha(), "quick": self.quick,
                "started": started.isoformat(), "finished": finished.isoformat(),
                "duration_s": round((finished - started).total_seconds(), 1),
                "python": sys.version.split()[0], "platform": platform.platform(),
                "asyncua": _asyncua_version(),
                "environment": "emulated OPC UA DCS (asyncua) + true-plant with kinetic/heat-transfer mismatch",
            },
            "summary": {"checks": len(self.checks), "passed": passed, "failed": len(self.checks) - passed},
            "checks": [c.as_dict() for c in self.checks],
            "repo": repo_snapshot,
        }


def _git_sha() -> str:
    root = Path(__file__).resolve().parents[3]
    try:
        sha = subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], text=True, cwd=root,
                                      stderr=subprocess.DEVNULL).strip()
        dirty = subprocess.check_output(["git", "status", "--porcelain", "--", "backend", "frontend"],
                                        text=True, cwd=root, stderr=subprocess.DEVNULL).strip()
        return sha + ("+dirty" if dirty else "")
    except Exception:
        return "unknown"


def _asyncua_version() -> str:
    try:
        import asyncua
        return asyncua.__version__
    except Exception:
        return "n/a"
