"""Fault detection, classification and notification routing (FR-8.2 / FR-8.3).

:meth:`NotificationEngine.scan` inspects every unit's enriched snapshot plus the
commercial / market state, raises typed findings, classifies them by domain and
severity, and routes each to the responsible roles (اپراتور / مدیر تولید /
مدیر عامل و ...). Notifications are persisted and can be *dispatched* (queued for
the configured channel — email / SMS / dashboard) via the API.
"""
from __future__ import annotations

from datetime import datetime, timezone

from app.db import Notification, session_scope, select

ROLES_FA = {
    "operator": "اپراتور اتاق کنترل",
    "production_manager": "مدیر تولید",
    "ceo": "مدیر عامل",
    "maintenance": "واحد تعمیرات و نگهداری",
    "commercial_manager": "مدیر بازرگانی",
    "hse": "واحد HSE",
}
CATEGORY_FA = {
    "process": "انحراف فرایندی",
    "quality": "کیفیت محصول",
    "equipment": "سلامت تجهیزات",
    "safety": "ایمنی و محیط زیست",
    "energy": "مصرف انرژی",
    "commercial": "بازرگانی و انبار",
    "market": "بازار و بورس",
}
_SEV_RANK = {"info": 0, "warning": 1, "critical": 2}
_CHANNELS = {"info": ["dashboard"], "warning": ["dashboard", "email"],
             "critical": ["dashboard", "email", "sms"]}


class NotificationEngine:
    def __init__(self) -> None:
        self.enabled = True

    # ------------------------------------------------------------------ #
    def scan(self) -> list[dict]:
        from app.services.digital_twin import engine
        from app.services import live_metrics
        from app.services.commercial import commercial
        from app.services.market import market

        findings: list[dict] = []
        for key, twin in engine.twins.items():
            snap = twin.snapshot
            findings += self._process_findings(key, snap)
            findings += self._sensor_findings(key, live_metrics.sensor_readings(key, snap))
            findings += self._quality_findings(key, live_metrics.quality_index(key, snap))
            findings += self._energy_findings(key, live_metrics.energy_report(key, snap))

        findings += self._commercial_findings(commercial.inventory())
        findings += self._market_findings(market.snapshot())

        self._upsert(findings)
        return self.active()

    # ---- finding builders ------------------------------------------- #
    def _f(self, *, sig, unit, category, severity, title, body, impact, action,
           recipients) -> dict:
        return {
            "signature": sig, "unit": unit, "category": category, "severity": severity,
            "title_fa": title, "body_fa": body, "impact_fa": impact,
            "recommended_action_fa": action, "recipients": recipients,
            "channels": _CHANNELS[severity],
        }

    def _process_findings(self, unit, snap) -> list[dict]:
        an = snap.get("anomaly", {})
        sev = an.get("severity", "ok")
        if sev not in ("warning", "critical"):
            return []
        contrib = an.get("contributions", {})
        top = max(contrib, key=contrib.get) if contrib else "-"
        severity = "critical" if sev == "critical" else "warning"
        return [self._f(
            sig=f"{unit}:process:anomaly", unit=unit, category="process", severity=severity,
            title=f"انحراف فرایندی در واحد {unit}",
            body=f"موتور تشخیص ناهنجاری وضعیت «{sev}» را با بیشترین سهم متغیر «{top}» گزارش کرد "
                 f"(امتیاز {an.get('score')}).",
            impact="ریسک تولید خارج از مشخصات و افت راندمان راکتور",
            action="بازگردانی نقاط تنظیم به محدوده مجاز؛ اجرای توصیه‌گر عملیاتی و بررسی خوراک/کاتالیست",
            recipients=["operator", "production_manager"] + (["ceo"] if severity == "critical" else []),
        )]

    def _sensor_findings(self, unit, readings) -> list[dict]:
        out = []
        for r in readings:
            if r["status"] == "green":
                continue
            cat = r["category"]
            sev = "critical" if r["status"] == "red" else "warning"
            base_recips = {
                "process": ["operator", "production_manager"],
                "quality": ["operator", "production_manager"],
                "equipment": ["maintenance", "production_manager"],
                "safety": ["operator", "hse", "production_manager"],
                "energy": ["production_manager"],
            }.get(cat, ["operator"])
            if sev == "critical" and cat in ("safety", "quality"):
                base_recips = [*base_recips, "ceo"]
            out.append(self._f(
                sig=f"{unit}:sensor:{r['key']}", unit=unit, category=cat, severity=sev,
                title=f"{r['label_fa']} خارج از محدوده ({unit})",
                body=f"مقدار لحظه‌ای {r['value']} {r['unit']} — وضعیت {r['status']}. "
                     f"محدوده مجاز {r['warn_lo']}…{r['warn_hi']} {r['unit']}.",
                impact={
                    "process": "افت پایداری فرایند", "quality": "ریسک افت نرخ کیفیت تولید",
                    "equipment": "ریسک خرابی تجهیز و توقف ناخواسته",
                    "safety": "ریسک ایمنی/زیست‌محیطی", "energy": "افزایش هزینه انرژی",
                }.get(cat, "-"),
                action={
                    "equipment": "صدور درخواست بازدید/تعمیر در BPMS و کاهش بار در صورت لزوم",
                    "safety": "فعال‌سازی رویه اضطراری، تهویه و بررسی نشتی",
                    "energy": "اجرای بهینه‌ساز بلادرنگ برای کاهش شدت انرژی",
                }.get(cat, "اصلاح نقطه تنظیم مرتبط و پایش روند"),
                recipients=base_recips,
            ))
        return out

    def _quality_findings(self, unit, qi) -> list[dict]:
        if qi["status"] == "green":
            return []
        sev = "critical" if qi["status"] == "red" else "warning"
        recips = ["operator", "production_manager"]
        if sev == "critical":
            recips.append("ceo")
        return [self._f(
            sig=f"{unit}:quality:index", unit=unit, category="quality", severity=sev,
            title=f"افت نرخ کیفیت تولید در {unit} (گرید {qi['grade']})",
            body=f"شاخص کیفیت لحظه‌ای {qi['index']} و احتمال تولید خارج از مشخصات "
                 f"{qi['off_spec_risk_pct']}٪ (MI: {qi['off_spec_risk_mi_pct']}٪، "
                 f"دانسیته: {qi['off_spec_risk_density_pct']}٪).",
            impact="درجه‌بندی نزولی محصول، دوباره‌کاری و کاهش حاشیه سود",
            action="اجرای بهینه‌ساز چندهدفه با وزن‌دهی کیفیت؛ بازبینی H2/دما/کومونومر",
            recipients=recips,
        )]

    def _energy_findings(self, unit, en) -> list[dict]:
        s = en["saving"]
        if s["pct"] >= -3:
            return []
        sev = "warning" if s["pct"] > -8 else "critical"
        return [self._f(
            sig=f"{unit}:energy:overrun", unit=unit, category="energy", severity=sev,
            title=f"مصرف انرژی بالاتر از خط پایه در {unit}",
            body=f"هزینه انرژی لحظه‌ای {en['total_cost_usd_per_hour']:.0f} دلار بر ساعت، "
                 f"{abs(s['pct']):.1f}٪ بالاتر از خط پایه ({abs(s['irr_per_day']):,.0f} ریال در روز).",
            impact="افزایش بهای تمام‌شده و انتشار CO₂",
            action="اجرای بهینه‌ساز بلادرنگ؛ بررسی راندمان کمپرسور K-301 و بار حرارتی",
            recipients=["production_manager", "ceo"],
        )]

    def _commercial_findings(self, inventory) -> list[dict]:
        out = []
        for inv in inventory:
            if inv["status"] == "green":
                continue
            sev = "critical" if inv["status"] == "red" else "warning"
            full = inv["fill_pct"] > 85
            out.append(self._f(
                sig=f"{inv['unit']}:commercial:{inv['key']}", unit=inv["unit"],
                category="commercial", severity=sev,
                title=(f"پر شدن انبار {inv['label_fa']}" if full
                       else f"کاهش موجودی انبار {inv['label_fa']}"),
                body=f"موجودی {inv['stock_t']:.0f} تن ({inv['fill_pct']:.0f}٪ ظرفیت)، "
                     f"پوشش {inv['days_of_cover']:.0f} روز در برابر هدف {inv['target_days']} روز.",
                impact=("ریسک توقف تولید به دلیل نبود فضای انبار" if full
                        else "ریسک عدم تحویل به مشتری و جریمه قرارداد"),
                action=("تسریع بارگیری/فروش و بررسی تغییر کمپین تولید" if full
                        else "افزایش نرخ تولید یا تخصیص از سایر انبارها"),
                recipients=["production_manager", "commercial_manager", "ceo"],
            ))
        return out

    def _market_findings(self, mk) -> list[dict]:
        out = []
        for m in mk.get("margins", []):
            if m["margin_pct"] >= 12:
                continue
            sev = "warning" if m["margin_pct"] >= 6 else "critical"
            out.append(self._f(
                sig=f"{m['unit']}:market:margin", unit=m["unit"], category="market", severity=sev,
                title=f"فشردگی حاشیه سود گرید {m['grade']}",
                body=f"قیمت فروش {m['sales_price_usd_t']:.0f} دلار بر تن و حاشیه سود "
                     f"{m['margin_usd_t']:.0f} دلار بر تن ({m['margin_pct']:.1f}٪).",
                impact="کاهش سودآوری؛ احتمال زیان‌ده شدن کمپین جاری",
                action="بازبینی سبد تولید به سمت گریدهای پرحاشیه؛ مذاکره قیمت با مشتریان",
                recipients=["commercial_manager", "ceo", "production_manager"],
            ))
        return out

    # ---- persistence ---------------------------------------------- #
    def _upsert(self, findings: list[dict]) -> None:
        now = datetime.now(timezone.utc)
        seen = {f["signature"] for f in findings}
        with session_scope() as s:
            existing = {n.signature: n for n in s.execute(select(Notification)).scalars().all()}
            for f in findings:
                n = existing.get(f["signature"])
                if n is None:
                    s.add(Notification(
                        signature=f["signature"], ts=now, unit=f["unit"],
                        category=f["category"], severity=f["severity"],
                        title=f["title_fa"], body=f["body_fa"], impact=f["impact_fa"],
                        recommended_action=f["recommended_action_fa"],
                        recipients=f["recipients"], channels=f["channels"],
                        status="new", last_seen=now,
                    ))
                else:
                    n.severity = f["severity"]
                    n.body = f["body_fa"]
                    n.last_seen = now
                    if n.status == "resolved":
                        n.status = "new"
            for sig, n in existing.items():
                if sig not in seen and n.status != "resolved":
                    n.status = "resolved"
                    n.last_seen = now

    def active(self) -> list[dict]:
        with session_scope() as s:
            rows = s.execute(
                select(Notification).order_by(Notification.last_seen.desc())
            ).scalars().all()
            return [self._to_dict(n) for n in rows]

    def _to_dict(self, n: Notification) -> dict:
        return {
            "id": n.id, "signature": n.signature, "ts": n.ts, "last_seen": n.last_seen,
            "unit": n.unit, "category": n.category, "category_fa": CATEGORY_FA.get(n.category, n.category),
            "severity": n.severity, "title_fa": n.title, "body_fa": n.body,
            "impact_fa": n.impact, "recommended_action_fa": n.recommended_action,
            "recipients": n.recipients or [],
            "recipients_fa": [ROLES_FA.get(r, r) for r in (n.recipients or [])],
            "channels": n.channels or [], "status": n.status,
            "dispatched_at": n.dispatched_at,
        }

    def dispatch(self, notif_id: int, actor: str = "production_manager") -> dict:
        from app.db import record_audit
        now = datetime.now(timezone.utc)
        with session_scope() as s:
            n = s.get(Notification, notif_id)
            if n is None:
                raise KeyError(notif_id)
            n.status = "dispatched"
            n.dispatched_at = now
            payload = self._to_dict(n)
        record_audit(actor, "notification_dispatch", {
            "id": notif_id, "recipients": payload["recipients"], "channels": payload["channels"]})
        # In production this hands off to the notification gateway. Here we only
        # queue and report the intent (no external message is actually sent).
        return {"queued": True, "notification": payload,
                "delivery": [{"role": r, "channels": payload["channels"]}
                             for r in payload["recipients"]]}

    def acknowledge(self, notif_id: int, actor: str = "operator") -> dict:
        with session_scope() as s:
            n = s.get(Notification, notif_id)
            if n is None:
                raise KeyError(notif_id)
            n.status = "acknowledged"
            return self._to_dict(n)

    def summary(self) -> dict:
        rows = self.active()
        by_cat: dict[str, int] = {}
        by_sev: dict[str, int] = {}
        by_role: dict[str, int] = {}
        for r in rows:
            if r["status"] in ("resolved",):
                continue
            by_cat[r["category"]] = by_cat.get(r["category"], 0) + 1
            by_sev[r["severity"]] = by_sev.get(r["severity"], 0) + 1
            for role in r["recipients"]:
                by_role[role] = by_role.get(role, 0) + 1
        return {
            "total_active": sum(1 for r in rows if r["status"] != "resolved"),
            "by_category": by_cat, "by_severity": by_sev,
            "by_role": {ROLES_FA.get(k, k): v for k, v in by_role.items()},
        }


notifications = NotificationEngine()
