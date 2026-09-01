"""International benchmark data for the dashboard.

Structured form of docs/BENCHMARK.md — reference platforms, a capability
comparison matrix and a set of quantitative KPI targets from the polyolefin
APC / RTO literature. Some "our" KPI values are filled live from the running
platform; the rest are static references with a stated source.
"""
from __future__ import annotations

# --------------------------------------------------------------------------- #
#  Reference platforms                                                         #
# --------------------------------------------------------------------------- #
PLATFORMS = [
    {"key": "aveva", "name": "AVEVA", "suite": "Process Simulation / PI System",
     "strength_fa": "شبیه‌سازی دینامیکی مکانیستیک، خروجی FMI/FMU، Historian مرجع"},
    {"key": "aspentech", "name": "AspenTech", "suite": "Hybrid Models / DMC3 / GDOT",
     "strength_fa": "مدل هیبریدی کیفیت، MPC اقتصادی، بهینه‌سازی بلادرنگ حلقه‌بسته"},
    {"key": "honeywell", "name": "Honeywell", "suite": "Forge / Profit Suite",
     "strength_fa": "APC پیش‌بین + RTO توکار، منطقی‌سازی آلارم"},
    {"key": "siemens", "name": "Siemens", "suite": "COMOS / gPROMS",
     "strength_fa": "چرخه حیات دارایی + مدل‌سازی معادله‌محور فرآیند"},
    {"key": "cognite", "name": "Cognite", "suite": "Data Fusion",
     "strength_fa": "مدل داده صنعتی، زمینه‌سازی، هوش هیبریدی و سه‌بعدی"},
    {"key": "seeq", "name": "Seeq", "suite": "Advanced Analytics",
     "strength_fa": "تحلیل روند و ساخت سریع حسگر مجازی روی Historian"},
    {"key": "jam", "name": "دوقلوی دیجیتال جم", "suite": "این مخزن",
     "strength_fa": "متن‌باز، On-Prem، بدون لایسنس per-tag، رابط فارسی"},
]

_L = {"native": "●", "partial": "◐", "none": "○"}

# capability -> {platform_key: level}, plus our note
CAPABILITIES = [
    {"fa": "سینتیک مکانیستیک پلیمریزاسیون",
     "levels": {"aveva": "native", "aspentech": "native", "honeywell": "partial",
                "siemens": "native", "cognite": "none", "seeq": "none", "jam": "native"},
     "note_fa": "مدل تجمیعی زیگلر-ناتا/متالوسن، حل ODE با LSODA/BDF"},
    {"fa": "پیش‌بینی توزیع وزن مولکولی (MWD/CCD)",
     "levels": {"aveva": "partial", "aspentech": "partial", "honeywell": "none",
                "siemens": "native", "cognite": "none", "seeq": "none", "jam": "native"},
     "note_fa": "منحنی MWD لگ‌نرمال + شاخص PDI"},
    {"fa": "مدل هیبریدی (مکانیستیک + باقیمانده ML)",
     "levels": {"aveva": "partial", "aspentech": "native", "honeywell": "partial",
                "siemens": "partial", "cognite": "partial", "seeq": "partial", "jam": "native"},
     "note_fa": "تصحیح‌گر باقیمانده برخط، کالیبراسیون با LIMS"},
    {"fa": "حسگرهای مجازی (MI، دانسیته، …)",
     "levels": {"aveva": "partial", "aspentech": "native", "honeywell": "native",
                "siemens": "partial", "cognite": "partial", "seeq": "native", "jam": "native"},
     "note_fa": "PLS + معیارهای R²/RMSE/MAPE"},
    {"fa": "پیش‌بینی کیفیت بلادرنگ + ریسک خارج از مشخصات (٪)",
     "levels": {"aveva": "partial", "aspentech": "partial", "honeywell": "partial",
                "siemens": "none", "cognite": "none", "seeq": "partial", "jam": "native"},
     "note_fa": "ریسک احتمالاتی خارج از مشخصات روی داشبورد"},
    {"fa": "بهینه‌سازی نقاط تنظیم (کیفیت + اقتصاد)",
     "levels": {"aveva": "partial", "aspentech": "native", "honeywell": "native",
                "siemens": "partial", "cognite": "none", "seeq": "none", "jam": "native"},
     "note_fa": "جستجوی تصادفی + Nelder-Mead، حاشیه اقتصادی"},
    {"fa": "بهینه‌ساز چندهدفه (کیفیت/انرژی/تولید) با پارتو",
     "levels": {"aveva": "none", "aspentech": "partial", "honeywell": "partial",
                "siemens": "none", "cognite": "none", "seeq": "none", "jam": "native"},
     "note_fa": "جبهه پارتو + نقطه زانو + بهینه وزنی"},
    {"fa": "بهینه‌سازی مسیر گذار گرید",
     "levels": {"aveva": "partial", "aspentech": "native", "honeywell": "partial",
                "siemens": "partial", "cognite": "none", "seeq": "none", "jam": "native"},
     "note_fa": "JAM-DT-001: مسیر کمینه محصول خارج از مشخصات + دروازه بازه اطمینان"},
    {"fa": "شبیه‌سازی What-if و نگهبان سناریو پیش از اجرا",
     "levels": {"aveva": "native", "aspentech": "native", "honeywell": "partial",
                "siemens": "native", "cognite": "none", "seeq": "partial", "jam": "native"},
     "note_fa": "دوقلوی What-if + حکم GO/CAUTION/NO-GO"},
    {"fa": "تشخیص ناهنجاری",
     "levels": {"aveva": "partial", "aspentech": "partial", "honeywell": "native",
                "siemens": "partial", "cognite": "native", "seeq": "native", "jam": "native"},
     "note_fa": "Isolation Forest با سهم متغیرها"},
    {"fa": "SPC / توانمندی فرآیند (Cp/Cpk) به تفکیک گرید",
     "levels": {"aveva": "partial", "aspentech": "partial", "honeywell": "partial",
                "siemens": "none", "cognite": "none", "seeq": "native", "jam": "native"},
     "note_fa": "Cp/Cpk و درصد خارج از مشخصات از تاریخچه واقعی"},
    {"fa": "پایش انرژی با انتساب صرفه‌جویی ریال/دلار/٪",
     "levels": {"aveva": "partial", "aspentech": "partial", "honeywell": "partial",
                "siemens": "partial", "cognite": "partial", "seeq": "partial", "jam": "native"},
     "note_fa": "صرفه‌جویی هر حامل نسبت به خط پایه، دوارزی، لحظه‌ای"},
    {"fa": "مسیردهی اعلان بر اساس نقش + دسته اثر",
     "levels": {"aveva": "partial", "aspentech": "partial", "honeywell": "native",
                "siemens": "partial", "cognite": "partial", "seeq": "none", "jam": "native"},
     "note_fa": "مسیردهی اپراتور/مدیر تولید/مدیر عامل، صف ارسال"},
    {"fa": "بازرگانی (توصیه پر/خالی کردن انبار)",
     "levels": {"aveva": "none", "aspentech": "none", "honeywell": "none",
                "siemens": "partial", "cognite": "none", "seeq": "none", "jam": "native"},
     "note_fa": "پوشش موجودی + توصیه آگاه از حاشیه سود"},
    {"fa": "فروش/CRM + سناریوی امکان‌سنجی مشتری جدید",
     "levels": {"aveva": "none", "aspentech": "none", "honeywell": "none",
                "siemens": "none", "cognite": "none", "seeq": "none", "jam": "native"},
     "note_fa": "ارزیابی ظرفیت آزاد + افزایش حاشیه سود"},
    {"fa": "فید بازار/بورس کالا + حاشیه سود",
     "levels": {"aveva": "none", "aspentech": "none", "honeywell": "none",
                "siemens": "none", "cognite": "none", "seeq": "none", "jam": "native"},
     "note_fa": "فید سنتتیک IME، خوراک، حاشیه سود لحظه‌ای"},
    {"fa": "نمای سه‌بعدی تجهیزات",
     "levels": {"aveva": "partial", "aspentech": "none", "honeywell": "partial",
                "siemens": "native", "cognite": "native", "seeq": "none", "jam": "native"},
     "note_fa": "خط تجهیزات three.js، رنگ‌بندی سلامت"},
    {"fa": "تصمیم‌یار/توصیه‌گر عملیاتی",
     "levels": {"aveva": "partial", "aspentech": "partial", "honeywell": "native",
                "siemens": "partial", "cognite": "partial", "seeq": "partial", "jam": "native"},
     "note_fa": "توصیه‌های رتبه‌بندی‌شده + تصمیم‌های داده‌محور"},
    {"fa": "گذرگاه یکپارچه‌سازی ERP / BPMS",
     "levels": {"aveva": "partial", "aspentech": "partial", "honeywell": "partial",
                "siemens": "native", "cognite": "native", "seeq": "partial", "jam": "native"},
     "note_fa": "گذرگاه عمومی entity/verb، ورودی با API-Key"},
    {"fa": "On-Prem، متن‌باز، بدون لایسنس per-tag",
     "levels": {"aveva": "none", "aspentech": "none", "honeywell": "none",
                "siemens": "none", "cognite": "none", "seeq": "none", "jam": "native"},
     "note_fa": "استقرار کامل درون‌سازمانی"},
    {"fa": "کنترل خودمختار حلقه‌بسته (RL)",
     "levels": {"aveva": "none", "aspentech": "partial", "honeywell": "partial",
                "siemens": "none", "cognite": "none", "seeq": "none", "jam": "none"},
     "note_fa": "خارج از دامنه عمداً — RTO مشاوره‌ای با دروازه اطمینان"},
    {"fa": "دریافت OPC UA / MQTT-Sparkplug",
     "levels": {"aveva": "native", "aspentech": "native", "honeywell": "native",
                "siemens": "native", "cognite": "native", "seeq": "partial", "jam": "partial"},
     "note_fa": "قرارداد رابط تعریف‌شده، شبیه‌ساز جایگزین"},
    {"fa": "خروجی هم‌شبیه‌سازی FMI/FMU",
     "levels": {"aveva": "native", "aspentech": "native", "honeywell": "partial",
                "siemens": "native", "cognite": "none", "seeq": "none", "jam": "none"},
     "note_fa": "SRS FR-3.5 (مطلوب) — نقشه راه"},
]

GAPS_CLOSED = [
    ("G1", "نبود نمای چندهدفه — تنها یک هدف وزنی RTO", "services/moo.py + تب «بهینه‌ساز چندهدفه»"),
    ("G2", "انرژی رصد می‌شد اما انتساب اقتصادی صرفه‌جویی نداشت", "live_metrics.energy_report: ریال/دلار/٪ + CO₂"),
    ("G3", "ناهنجاری‌ها دسته‌بندی و مسیردهی نمی‌شدند", "services/notifications.py: دسته + شدت + مسیردهی نقش"),
    ("G4", "بررسی ایمنی پیش از اجرای حرکت اپراتور نبود", "advisor.scenario_guard: GO/CAUTION/NO-GO"),
    ("G5", "کیفیت فقط مقدار نقطه‌ای بود، ریسک احتمالاتی نداشت", "ریسک خارج از مشخصات (دم گاوسی)"),
    ("G6", "لایه تصمیم‌یار عملیاتی نبود", "services/advisor.py: توصیه + تصمیم داده‌محور"),
    ("G7", "زمینه کسب‌وکار (انبار، فروش، بازار) وجود نداشت", "سرویس‌های commercial/sales/market + تب‌ها"),
    ("G8", "اتصال ERP/BPMS نبود", "services/integrations.py + /integrations/*"),
    ("G9", "نمای سه‌بعدی خط وجود نداشت", "Machinery3D.jsx + /equipment"),
    ("G10", "رابط تنها انگلیسی", "بازنویسی کامل فارسی RTL با ناوبری کناری"),
    ("G11", "سنسورها فهرست تگ بودند نه گیج با باند آلارم", "رجیستری سنسور + گیج SVG سه‌رنگ + سنسورهای کیفی پیشنهادی"),
    ("G12", "کاتالوگ گرید و بهینه‌سازی به تفکیک گرید نبود", "grades.py (۳۵ گرید) + services/quality.py + تب بهینه‌سازی کیفیت"),
]


def _kpi(fa, ours, best, typ, unit, better, source):
    return {"metric_fa": fa, "our_value": ours, "industry_best": best,
            "industry_typical": typ, "unit": unit, "better": better, "source_fa": source}


def _static_kpis() -> list[dict]:
    return [
        _kpi("تأخیر پیش‌بینی کیفیت", None, 5, 30, "s", "lower",
             "SRS NFR-1؛ inferential های صنعتی معمولاً ۳۰–۶۰ ثانیه"),
        _kpi("خطای پیش‌بینی دانسیته (MAPE حسگر مجازی)", None, 0.3, 1.0, "%", "lower",
             "هدف پذیرش SRS؛ مدل هیبریدی با کالیبراسیون LIMS"),
        _kpi("چرخه بهینه‌سازی بلادرنگ", 60, 60, 300, "s", "lower",
             "AspenTech GDOT / Honeywell Profit Optimizer معمولاً ۱–۵ دقیقه"),
        _kpi("هدف توانمندی فرآیند Cpk", None, 1.67, 1.33, "-", "higher",
             "استاندارد صنعتی؛ ۱٫۳۳ حداقل، ۱٫۶۷ پیشرو"),
        _kpi("کاهش مصرف انرژی با RTO", None, 5.0, 2.5, "%", "higher",
             "گزارش‌های economic-MPC / RTO پلی‌الفین"),
        _kpi("کاهش تولید خارج از مشخصات", None, 50, 25, "%", "higher",
             "مطالعات APC کیفیت پلی‌الفین"),
        _kpi("کاهش زمان/ضایعات گذار گرید", None, 40, 20, "%", "higher",
             "Flores-Tlacuahuac & Biegler؛ AspenTech GDOT"),
    ]


def kpi_table() -> list[dict]:
    """Fill the 'our_value' cells that can be measured from the running platform."""
    from app.services import quality
    from app.services.digital_twin import engine

    kpis = {k["metric_fa"]: k for k in _static_kpis()}
    kpis["تأخیر پیش‌بینی کیفیت"]["our_value"] = 2  # snapshot cadence

    # live Cpk — only from units that are actually on-grade (mean within 3*tol)
    from app import grades as _grades
    cpks = []
    for uk, twin in engine.twins.items():
        try:
            cap = quality.capability(uk, twin.active_grade)
            sheet = _grades.sheet(twin.active_grade)
            for side, tgt, tol in (("mfr", sheet.mfr_target, sheet.mfr_tol),
                                   ("density", sheet.density_target, sheet.density_tol)):
                c = cap[side]
                if c.get("cpk") is not None and c.get("mean") is not None \
                        and abs(c["mean"] - tgt) < 3 * tol:
                    cpks.append(c["cpk"])
        except Exception:
            continue
    if cpks:
        kpis["هدف توانمندی فرآیند Cpk"]["our_value"] = round(min(cpks), 2)

    # soft-sensor density MAPE (mean across units, %) — density model is the strong one
    mapes = []
    for uk in engine.twins:
        try:
            ss = engine.get(uk).soft_sensor
            m = ss.metrics.as_dict().get("mape", {}) if ss.metrics else {}
            v = m.get("density")
            if v is not None:
                mapes.append(v * 100 if v < 1.5 else v)
        except Exception:
            continue
    if mapes:
        kpis["خطای پیش‌بینی دانسیته (MAPE حسگر مجازی)"]["our_value"] = round(
            sum(mapes) / len(mapes), 3)

    # energy saving % (plant)
    try:
        from app.services.live_metrics import _saving_block, energy_report
        tot = totb = 0.0
        for uk in engine.twins:
            r = energy_report(uk, engine.get(uk).snapshot)
            tot += r["total_cost_usd_per_hour"]
            totb += r["baseline_cost_usd_per_hour"]
        kpis["کاهش مصرف انرژی با RTO"]["our_value"] = round(
            _saving_block(totb - tot, totb)["pct"], 2)
    except Exception:
        pass

    return list(kpis.values())


def report() -> dict:
    return {
        "platforms": PLATFORMS,
        "legend": {"native": "بومی/قوی", "partial": "جزئی/افزونه", "none": "خارج از تمرکز"},
        "capabilities": [
            {**c, "levels_symbol": {k: _L[v] for k, v in c["levels"].items()}}
            for c in CAPABILITIES
        ],
        "coverage": _coverage(),
        "gaps_closed": [{"id": g[0], "gap_fa": g[1], "action_fa": g[2]} for g in GAPS_CLOSED],
        "kpis": kpi_table(),
        "notes_fa": [
            "این مقایسه مهندسی برای نقشه راه داخلی است و ارزیابی خرید نیست.",
            "کنترل خودمختار حلقه‌بسته (RL) عمداً پیاده‌سازی نشده؛ RTO مشاوره‌ای با دروازه اطمینان است.",
            "دریافت OPC UA/MQTT و خروجی FMI/FMU در نقشه راه است؛ شبیه‌ساز فعلی جایگزین Historian است.",
        ],
        "source_doc": "docs/BENCHMARK.md",
    }


def _coverage() -> list[dict]:
    score = {"native": 1.0, "partial": 0.5, "none": 0.0}
    out = []
    for p in PLATFORMS:
        s = sum(score[c["levels"].get(p["key"], "none")] for c in CAPABILITIES)
        out.append({"key": p["key"], "name": p["name"],
                    "score_pct": round(100 * s / len(CAPABILITIES), 0)})
    return sorted(out, key=lambda x: -x["score_pct"])
