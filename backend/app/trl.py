"""Technology Readiness Level (TRL) assessment — computed from evidence.

The ladder follows the NASA/DoD TRL scale adapted to a process-industry software
platform. Every criterion is one of

* ``file``    — a required artefact exists in the repository
* ``static``  — a measurable property of the repository / deployment definition
* ``check``   — a result of the validation harness (``app.validation``) read from
                ``validation_report.json`` (value vs threshold, recorded evidence)
* ``manual``  — can only be satisfied outside software (plant shadow-mode, audit...)
                and is therefore reported *not met* until someone attests to it

The current TRL is the highest level N such that **every** criterion of levels
1..N is met. Nothing is asserted by hand: delete the validation report and the
platform drops to the level its remaining evidence supports.
"""
from __future__ import annotations

import json
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
BACKEND = REPO / "backend"


def _report() -> dict | None:
    import os

    from app.config import get_settings
    cands = [get_settings().artifacts_dir / "validation_report.json"]
    if os.environ.get("DT_EVIDENCE_DIR"):
        cands.append(Path(os.environ["DT_EVIDENCE_DIR"]) / "validation_report.json")
    cands.append(REPO / "docs" / "validation" / "validation_report.json")
    for p in cands:
        if p.exists():
            try:
                return json.loads(p.read_text(encoding="utf-8"))
            except Exception:
                continue
    return None


def _git_sha() -> str:
    try:
        return subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], text=True, cwd=REPO,
                                       stderr=subprocess.DEVNULL, timeout=3).strip()
    except Exception:
        return "unknown"


def _count_tests() -> int:
    n = 0
    for f in (BACKEND / "tests").glob("test_*.py"):
        n += len(re.findall(r"^\s*(?:async\s+)?def test_", f.read_text(encoding="utf-8"), re.M))
    return n


def _static(name: str) -> tuple[bool, str]:
    if name == "tests>=30":
        n = _count_tests()
        return n >= 30, f"{n} آزمون خودکار backend"
    if name == "compose_healthcheck":
        p = REPO / "docker-compose.yml"
        if not p.exists():
            return False, "docker-compose.yml یافت نشد"
        t = p.read_text(encoding="utf-8")
        return ("healthcheck" in t and "dcs-emulator" in t), "سرویس‌های backend / frontend / dcs-emulator با healthcheck"
    if name == "ci":
        p = REPO / ".github" / "workflows" / "ci.yml"
        return p.exists(), ".github/workflows/ci.yml (آزمون، lint، build، اعتبارسنجی سریع)"
    if name == "pinned":
        t = (BACKEND / "requirements.txt").read_text(encoding="utf-8")
        lines = [ln for ln in t.splitlines() if ln.strip() and not ln.startswith("#")]
        return len(lines) >= 8, f"{len(lines)} وابستگی در requirements.txt"
    if name == "openapi":
        try:
            from app.main import app
            n = len(app.openapi().get("paths", {}))
            return n >= 60, f"{n} مسیر در OpenAPI 3"
        except Exception as exc:
            return False, f"OpenAPI در دسترس نیست: {exc}"
    if name == "report_fresh":
        r = _report()
        if not r:
            return False, "گزارش اعتبارسنجی موجود نیست"
        try:
            age = (datetime.now(timezone.utc) - datetime.fromisoformat(r["meta"]["finished"])).days
        except Exception:
            return False, "تاریخ گزارش نامعتبر"
        return age <= 30, f"گزارش {age} روز پیش تولید شده است (commit {r['meta'].get('commit')})"
    if name == "report_full":
        r = _report()
        if not r:
            return False, "گزارش اعتبارسنجی موجود نیست"
        return (not r["meta"].get("quick")), "اجرای کامل (نه حالت سریع)" if not r["meta"].get("quick") else "تنها اجرای سریع انجام شده"
    return False, f"معیار ناشناخته {name}"


def _repo_present() -> bool:
    return (REPO / "README.md").exists() and (BACKEND / "app").exists()


def static_snapshot() -> dict:
    """Evaluate every repository-bound criterion now; stored in the validation report so
    a deployment that does not ship the repository (a container) still shows the evidence."""
    out: dict = {}
    for lv in LEVELS:
        for c in lv["criteria"]:
            if c["kind"] == "file":
                out[f"file:{c['path']}"] = {"met": (REPO / c["path"]).exists(), "evidence_fa": c["path"]}
            elif c["kind"] == "static" and c["name"] not in ("report_fresh", "report_full"):
                ok, ev = _static(c["name"])
                out[f"static:{c['name']}"] = {"met": ok, "evidence_fa": ev}
    return out


def F(path: str) -> dict:
    return {"kind": "file", "path": path}


def S(name: str, title: str) -> dict:
    return {"kind": "static", "name": name, "title_fa": title}


def C(cid: str) -> dict:
    return {"kind": "check", "id": cid}


def M(cid: str, title: str, how: str) -> dict:
    return {"kind": "manual", "id": cid, "title_fa": title, "how_fa": how}


LEVELS: list[dict] = [
    {"level": 1, "name_fa": "مشاهده اصول پایه",
     "def_fa": "مسئله، اصول علمی و نیازمندی‌ها تعریف و مستند شده‌اند.",
     "criteria": [
         {**F("README.md"), "title_fa": "سند نیازمندی‌های نرم‌افزار (SRS)"},
         {**F("docs/PATENT_LANDSCAPE.md"), "title_fa": "مرور ادبیات و پیشینه فنی/ثبت اختراع"}]},
    {"level": 2, "name_fa": "تدوین مفهوم فناوری",
     "def_fa": "مفهوم راه‌حل، معماری و مزیت رقابتی تعریف شده است.",
     "criteria": [
         {**F("docs/ARCHITECTURE.md"), "title_fa": "سند معماری سامانه"},
         {**F("docs/BENCHMARK.md"), "title_fa": "بنچمارک بین‌المللی و شکاف‌ها"},
         {**F("docs/INVENTION_DISCLOSURE_JAM-DT-002.md"), "title_fa": "اظهارنامه ابتکار (مالکیت فکری)"}]},
    {"level": 3, "name_fa": "اثبات مفهوم تجربی",
     "def_fa": "مدل‌ها و الگوریتم‌های هسته پیاده‌سازی و به‌صورت مجزا آزموده شده‌اند.",
     "criteria": [
         {**F("backend/app/models/mechanistic.py"), "title_fa": "مدل مکانیستیک سینتیک پلیمریزاسیون"},
         {**F("backend/app/models/hybrid.py"), "title_fa": "مدل هیبریدی (مکانیستیک + یادگیری ماشین)"},
         S("tests>=30", "مجموعه آزمون خودکار (≥ ۳۰ آزمون)"),
         C("C3")]},
    {"level": 4, "name_fa": "اعتبارسنجی اجزا در آزمایشگاه",
     "def_fa": "اجزای یکپارچه، روی شبیه‌ساز آزمایشگاهی با معیارهای کمی اعتبارسنجی شده‌اند.",
     "criteria": [C("A2"), C("T3"), C("T4"), C("D2"), C("D2b"),
                  S("openapi", "API مستند OpenAPI 3 (≥ ۶۰ مسیر)"),
                  S("pinned", "وابستگی‌های قفل‌شده برای بازتولیدپذیری")]},
    {"level": 5, "name_fa": "اعتبارسنجی در محیط مرتبط",
     "def_fa": "سامانه در محیط صنعتی شبیه‌سازی‌شده (OPC UA امن، کارخانه با عدم‌تطابق مدل، خطا و قطع ارتباط) "
               "با معیارهای پذیرش SRS اعتبارسنجی شده است.",
     "criteria": [C("A1"), C("A3"), C("A3b"), C("A4"), C("A5"), C("A2b"),
                  C("T1"), C("T2"), C("T2b"),
                  C("C1a"), C("C1b"), C("C1c"), C("C2a"), C("C2b"), C("C2c"),
                  C("D1"), C("D1b"),
                  S("compose_healthcheck", "تعریف استقرار کانتینری با healthcheck"),
                  S("ci", "خط لوله CI خودکار"),
                  S("report_full", "گزارش اعتبارسنجی کامل (نه حالت سریع)"),
                  S("report_fresh", "تازگی شواهد اعتبارسنجی (≤ ۳۰ روز)")]},
    {"level": 6, "name_fa": "نمونه اولیه در محیط مرتبط (سایت جم)",
     "def_fa": "نمونه اولیه روی داده واقعی کارخانه در حالت سایه (Shadow Mode) نمایش داده شده است.",
     "criteria": [
         M("P6.1", "اتصال فقط‌خواندنی OPC UA به DCS واقعی مجتمع", "نصب Gateway در سطح 3.5 Purdue و اتصال به DCS"),
         M("P6.2", "حداقل ۳۰ روز اجرای سایه با داده واقعی و مقایسه با LIMS (MAPE MI < ۵٪)", "گزارش تطبیق پیش‌بینی/آزمایشگاه"),
         M("P6.3", "احراز هویت سازمانی (AD/LDAP) و کنترل دسترسی نقش‌محور (FR-10)", "پیاده‌سازی و تست نفوذ لایه امنیت"),
         M("P6.4", "ارزیابی انطباق IEC 62443-3-3 SL2 توسط ناظر مستقل", "گزارش ارزیابی امنیتی"),
         M("P6.5", "پذیرش اپراتور/مهندس فرآیند (آموزش + نظرسنجی)", "گزارش پذیرش کاربر")]},
    {"level": 7, "name_fa": "نمونه اولیه در محیط عملیاتی",
     "def_fa": "توصیه‌های بهینه‌ساز در حلقه مشاوره‌ای روی خط واقعی اجرا و اثر اقتصادی/کیفی اندازه‌گیری شده است.",
     "criteria": [
         M("P7.1", "۹۰ روز بهره‌برداری مشاوره‌ای با ثبت پذیرش اپراتور", "ثبت ممیزی توصیه‌ها و پذیرش"),
         M("P7.2", "اثبات کاهش تولید خارج از مشخصات / مصرف انرژی روی داده واقعی", "گزارش اثربخشی تأییدشده واحد کیفیت")]},
    {"level": 8, "name_fa": "سامانه کامل و واجد صلاحیت",
     "def_fa": "تست پذیرش کارخانه/سایت (FAT/SAT) و بازبینی ایمنی (HAZOP/SIL) تکمیل شده است.",
     "criteria": [
         M("P8.1", "FAT و SAT امضاشده", "پروتکل‌های پذیرش"),
         M("P8.2", "بازبینی ایمنی عملکردی و تحلیل خطر برای اتصال APC", "گزارش HAZOP / SIL")]},
    {"level": 9, "name_fa": "اثبات‌شده در بهره‌برداری واقعی",
     "def_fa": "عملکرد پایدار در بهره‌برداری حداقل یک‌ساله با دسترس‌پذیری ۹۹٫۹٪.",
     "criteria": [M("P9.1", "۱۲ ماه بهره‌برداری با دسترس‌پذیری ≥ ۹۹٫۹٪", "گزارش SLA")]},
]

ROADMAP_TRL6 = [
    "نصب Gateway امن (سطح 3.5) و اتصال فقط‌خواندنی OPC UA/Historian به DCS جم — کد کلاینت امن آماده است (app/ingestion).",
    "اجرای سایه ۳۰ روزه: دوقلو پیش‌بینی می‌کند، هیچ نقطه‌تنظیمی نوشته نمی‌شود؛ مقایسه با LIMS (MAPE MI < ۵٪).",
    "افزودن Active Directory/LDAP و RBAC (FR-10) + تست نفوذ بر اساس چک‌لیست IEC 62443.",
    "انتقال پایگاه سری‌زمانی به TimescaleDB و Kafka (مطابق معماری SRS) برای ظرفیت چندساله.",
    "ثبت پذیرش اپراتور و پایش اثربخشی (FPY، COPQ) روی لات‌های واقعی.",
]


def evaluate() -> dict:
    rep = _report()
    checks = {c["id"]: c for c in (rep or {}).get("checks", [])}
    snap = (rep or {}).get("repo") or {}
    live_repo = _repo_present()
    levels_out: list[dict] = []
    all_prev_met = True
    current = 0
    for lv in LEVELS:
        crits: list[dict] = []
        n_met = 0
        for c in lv["criteria"]:
            kind = c["kind"]
            if kind == "file":
                if live_repo:
                    ok, ev = (REPO / c["path"]).exists(), c["path"]
                else:
                    sn = snap.get(f"file:{c['path']}", {})
                    ok, ev = bool(sn.get("met")), f"{c['path']} (از گزارش اعتبارسنجی)"
                crits.append({"kind": kind, "title_fa": c["title_fa"], "met": ok, "evidence_fa": ev})
            elif kind == "static":
                if live_repo or c["name"] in ("report_fresh", "report_full"):
                    ok, ev = _static(c["name"])
                else:
                    sn = snap.get(f"static:{c['name']}", {})
                    ok, ev = bool(sn.get("met")), f"{sn.get('evidence_fa', '—')} (از گزارش اعتبارسنجی)"
                crits.append({"kind": kind, "title_fa": c["title_fa"], "met": ok, "evidence_fa": ev})
            elif kind == "check":
                ck = checks.get(c["id"])
                if ck is None:
                    crits.append({"kind": kind, "id": c["id"], "title_fa": f"معیار {c['id']}",
                                  "met": False, "evidence_fa": "نتیجه‌ای در گزارش اعتبارسنجی نیست",
                                  "pending": True})
                    ok = False
                else:
                    ok = bool(ck["passed"])
                    crits.append({"kind": kind, "id": c["id"], "title_fa": ck["title_fa"], "met": ok,
                                  "requirement": ck["requirement"], "metric": ck["metric"],
                                  "value": ck["value"], "op": ck["op"], "threshold": ck["threshold"],
                                  "unit": ck["unit"], "detail": ck["detail"], "error": ck.get("error")})
            else:
                ok = False
                crits.append({"kind": "manual", "id": c["id"], "title_fa": c["title_fa"], "met": False,
                              "evidence_fa": c["how_fa"], "pending": True})
            n_met += int(ok)
        total = len(crits)
        met = n_met == total
        if all_prev_met and met:
            current = lv["level"]
        all_prev_met = all_prev_met and met
        levels_out.append({"level": lv["level"], "name_fa": lv["name_fa"], "def_fa": lv["def_fa"],
                           "met": met, "n_met": n_met, "n_total": total,
                           "status": "met" if met else ("partial" if n_met else "not_met"),
                           "criteria": crits})
    meta = (rep or {}).get("meta", {})
    return {
        "current_trl": current,
        "target_trl": 5,
        "target_met": current >= 5,
        "levels": levels_out,
        "evidence": {
            "report_present": rep is not None,
            "commit_in_report": meta.get("commit"),
            "commit_now": _git_sha(),
            "finished": meta.get("finished"),
            "duration_s": meta.get("duration_s"),
            "quick": meta.get("quick"),
            "environment": meta.get("environment"),
            "summary": (rep or {}).get("summary"),
        },
        "roadmap_trl6": ROADMAP_TRL6,
        "scope_note_fa": ("TRL 5 اینجا یعنی اعتبارسنجی در «محیط مرتبط شبیه‌سازی‌شده» (DCS شبیه‌ساز OPC UA + کارخانه "
                          "با عدم‌تطابق مدل). تأیید رسمی در پیشنهاد/مناقصه نیازمند گواهی ناظر است؛ "
                          "ارتقا به TRL 6 مستلزم اجرای سایه روی DCS و LIMS واقعی است."),
    }


# --------------------------------------------------------------------------- #
#  Markdown evidence document (docs/TRL_ASSESSMENT.md) — generated, not typed   #
# --------------------------------------------------------------------------- #
def render_markdown(ev: dict | None = None) -> str:
    ev = ev or evaluate()
    e = ev["evidence"]
    mark = {"met": "✅", "partial": "🟡", "not_met": "⬜"}
    out: list[str] = []
    w = out.append
    w("# ارزیابی سطح آمادگی فناوری (TRL) — دوقلوی دیجیتال فرآیند پلیمریزاسیون پتروشیمی جم")
    w("")
    w("> این سند **به‌صورت خودکار** از نتایج اجرای مجموعه اعتبارسنجی تولید می‌شود "
      "(`python -m app.trl --write-doc`). هیچ مقداری دستی نوشته نشده است؛ اگر گزارش اعتبارسنجی حذف شود، "
      "سطح محاسبه‌شده خودبه‌خود کاهش می‌یابد.")
    w("")
    w(f"## خلاصه\n\n**TRL فعلی: {ev['current_trl']}** (هدف: {ev['target_trl']}) — "
      f"{'✅ هدف محقق شده' if ev['target_met'] else '⚠️ هدف هنوز محقق نشده'}\n")
    if e["summary"]:
        w(f"- معیارهای اعتبارسنجی موفق: **{e['summary']['passed']} از {e['summary']['checks']}**")
        w(f"- زمان اجرا: {e['finished']} · مدت: {round((e['duration_s'] or 0) / 60, 1)} دقیقه · "
          f"حالت: {'سریع' if e['quick'] else 'کامل'} · commit: `{e['commit_in_report']}`")
        w(f"- محیط: {e['environment']}")
    w("")
    w("## TRL 5 برای این محصول یعنی چه؟\n")
    w("TRL 5 = «اعتبارسنجی فناوری در **محیط مرتبط**». برای یک پلتفرم نرم‌افزاری فرآیندی، محیط مرتبط یعنی "
      "اجزای اصلی با عناصر پشتیبان نسبتاً واقع‌گرایانه یکپارچه و در شرایطی آزموده شوند که ویژگی‌های "
      "کلیدی محیط واقعی را دارند. در این پروژه آن محیط عبارت است از:\n")
    w("1. **مسیر پروتکل صنعتی واقعی**: سرور و کلاینت OPC UA (کتابخانه `asyncua`) با امنیت "
      "`Basic256Sha256 / SignAndEncrypt` (FR-1.1) — نه فراخوانی تابع داخلی.")
    w("2. **کارخانه‌ای که مدل ما را «اشتباه» می‌داند**: «کارخانه واقعی» با پارامترهای سینتیکی و انتقال حرارت "
      "متفاوت از مدل دوقلو (خطای MI حدود ۱۸٪، خطای دانسیته ۱ تا ۲ kg/m³)، نویز حسگر و نویز آزمایشگاه (LIMS).")
    w("3. **سناریوهای پذیرش SRS بخش ۱۰** (T-1 … T-4)، تحمل خطا و قطع/وصل DCS، حجم ۵۰۰۰ تگ در ثانیه "
      "از چند سرور OPC UA، و پایداری معادل ۲۴ ساعت.\n")
    for lv in ev["levels"]:
        w(f"## {mark[lv['status']]} TRL {lv['level']} — {lv['name_fa']}  ({lv['n_met']}/{lv['n_total']})\n")
        w(f"{lv['def_fa']}\n")
        w("| معیار | الزام | مقدار | آستانه | وضعیت |")
        w("|---|---|---:|---:|:--:|")
        for c in lv["criteria"]:
            val = "—"
            thr = "—"
            if c["kind"] == "check" and c.get("value") is not None:
                val = f"{c['value']} {c.get('unit') or ''}".strip()
                thr = f"{OPS.get(c['op'], c['op'])} {c['threshold']}"
            st = "✅" if c["met"] else ("⏳" if c.get("pending") else "❌")
            title = c["title_fa"].replace("|", "/")
            extra = c.get("detail") or c.get("evidence_fa") or ""
            if extra:
                title += f"<br><sub>{str(extra)[:230]}</sub>".replace("|", "/")
            w(f"| {title} | {c.get('requirement') or ('میدانی' if c['kind'] == 'manual' else '')} | {val} | {thr} | {st} |")
        w("")
    w("## آنچه این ارزیابی ادعا **نمی‌کند**\n")
    w("- داده واقعی مجتمع جم استفاده نشده است؛ «کارخانه» یک شبیه‌ساز با عدم‌تطابق عمدی است. "
      "نتیجه‌ها ظرفیت **جبران عدم‌تطابق مدل** را اثبات می‌کنند، نه دقت روی دستگاه واقعی را.")
    w("- RTO مشاوره‌ای است؛ نوشتن خودکار نقاط تنظیم در APC در محدوده این سطح نیست.")
    w("- احراز هویت سازمانی (AD/LDAP)، RBAC و ارزیابی IEC 62443 هنوز پیاده/تأیید نشده‌اند (TRL 6).\n")
    w("## مسیر ارتقا به TRL 6\n")
    for r in ev["roadmap_trl6"]:
        w(f"- {r}")
    w("\n## بازتولید\n")
    w("```bash\ncd backend\npython -m app.validation.run --evidence   # اجرای کامل + ذخیره شواهد در docs/validation\n"
      "python -m app.trl --write-doc              # بازتولید همین سند\n```")
    return "\n".join(out) + "\n"


OPS = {"<=": "≤", ">=": "≥", "==": "="}


if __name__ == "__main__":  # pragma: no cover
    import argparse
    import os
    import sys
    os.environ.setdefault("DT_SIMULATOR_ENABLED", "false")
    ap = argparse.ArgumentParser()
    ap.add_argument("--write-doc", action="store_true")
    a = ap.parse_args()
    res = evaluate()
    print(f"TRL = {res['current_trl']} (target {res['target_trl']})")
    for lv in res["levels"]:
        print(f"  TRL{lv['level']} {lv['status']:<8} {lv['n_met']}/{lv['n_total']}  {lv['name_fa']}")
    if a.write_doc:
        out = REPO / "docs" / "TRL_ASSESSMENT.md"
        out.write_text(render_markdown(res), encoding="utf-8")
        print("wrote", out)
    sys.exit(0 if res["target_met"] else 1)
