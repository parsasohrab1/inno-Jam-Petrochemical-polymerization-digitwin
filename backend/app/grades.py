"""Full synthetic quality spec-sheets for every production grade.

`plant.py` holds the model-critical target window (MFR + density + tolerances).
This module layers the rest of a commercial data-sheet on top:

* family / conversion process / end-use / comonomer / additive package
* secondary quality targets — flexural modulus, tensile yield, Izod impact,
  ESCR F50, Vicat softening point, film haze — derived from physically sensible
  correlations of (MFR, density, comonomer, Mw) so the *same* function scores the
  live product against the sheet.

Everything is synthetic and internally consistent; no real plant data.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from app.plant import UNITS

# --------------------------------------------------------------------------- #
#  Grade metadata (hand-authored, concise)                                     #
# --------------------------------------------------------------------------- #
_FAM = {
    "HP": "هوموپلیمر پلی‌پروپیلن",
    "RP": "کوپلیمر رندوم پلی‌پروپیلن",
    "EP": "کوپلیمر ضربه‌ای پلی‌پروپیلن",
    "PE_BLOW": "HDPE بادی",
    "PE_PIPE": "HDPE لوله",
    "PE_FILM": "HDPE فیلم",
    "PE_INJ": "HDPE تزریقی",
    "PE_MONO": "HDPE مونوفیلامنت/رافیا",
    "LL_FILM": "LLDPE فیلم",
    "LL_ROTO": "LLDPE/MDPE دورانی",
    "LL_INJ": "LLDPE تزریقی",
    "MPE": "LLDPE متالوسن",
}

# key -> (family, process_fa, application_fa, comonomer_fa, [additives], notes_fa)
GRADE_META: dict[str, tuple] = {
    # ---- PP-1 ----
    "HP500N": (_FAM["HP"], "اکستروژن نخ/رافیا", "کیسه بافته، تسمه، طناب", "—",
               ["آنتی‌اکسیدان", "خنثی‌کننده اسید"], "کشش‌پذیری بالا و پایداری حرارتی خط کشش"),
    "HP510L": (_FAM["HP"], "ترموفرمینگ/ورق", "لیوان و ظرف یکبارمصرف", "—",
               ["آنتی‌اکسیدان", "نوکلانت"], "سفتی ورق و توزیع ضخامت یکنواخت"),
    "HP550J": (_FAM["HP"], "فیلم دوکششی BOPP", "بسته‌بندی مواد غذایی، برچسب", "—",
               ["آنتی‌اکسیدان", "آنتی‌استاتیک"], "شفافیت و پروفایل ذوب مناسب کشش دوطرفه"),
    "HP640M": (_FAM["HP"], "قالب‌گیری تزریقی", "لوازم خانگی، ظروف", "—",
               ["آنتی‌اکسیدان", "نوکلانت شفاف‌کننده"], "سیالیت بالا برای قطعات جدارمتوسط"),
    "HP648R": (_FAM["HP"], "تزریق جدارنازک", "ظروف دیواره‌نازک، درب", "—",
               ["آنتی‌اکسیدان", "نوکلانت", "روان‌کننده"], "MFR بسیار بالا، سیکل کوتاه"),
    "HP422H": (_FAM["HP"], "ذوب‌ریسی الیاف/اسپان‌باند", "الیاف بهداشتی، ملبلون", "—",
               ["آنتی‌اکسیدان", "خنثی‌کننده اسید"], "یکنواختی گرانول و کمینه ژل برای ریسندگی"),
    "RP240R": (_FAM["RP"], "تزریق شفاف", "ظروف شفاف، مصارف پزشکی", "اتیلن ~۳٪",
               ["آنتی‌اکسیدان", "شفاف‌کننده (کلاریفایر)"], "شفافیت بالا و مقاومت ضربه بهتر از هومو"),
    "RP340": (_FAM["RP"], "تزریق/ترموفرم", "ظرف غذا، جعبه", "اتیلن ~۳.۵٪",
              ["آنتی‌اکسیدان", "کلاریفایر", "آنتی‌استاتیک"], "تعادل شفافیت و سفتی"),
    "RP270": (_FAM["RP"], "قالب‌گیری بادی", "بطری و ظروف بادی PP", "اتیلن ~۴٪",
              ["آنتی‌اکسیدان"], "استحکام مذاب کافی برای پارایزون"),
    "RP144": (_FAM["RP"], "اکستروژن لوله", "لوله آب گرم و سرد، اتصالات", "اتیلن ~۴.۵٪",
              ["آنتی‌اکسیدان بلندمدت", "پایدارکننده حرارتی"], "مقاومت فشار هیدرواستاتیک بلندمدت"),
    "EP440L": (_FAM["EP"], "تزریق قطعات بزرگ", "سپر و قطعات داخلی خودرو", "اتیلن (فاز EPR) ~۱۲٪",
               ["آنتی‌اکسیدان", "UV", "پایدارکننده حرارتی"], "مقاومت ضربه در دمای پایین"),
    "EP332L": (_FAM["EP"], "قالب‌گیری تزریقی", "بدنه لوازم خانگی، صندلی", "اتیلن ~۸٪",
               ["آنتی‌اکسیدان", "نوکلانت"], "تعادل سفتی/ضربه برای قطعات ساختاری"),
    "EP548R": (_FAM["EP"], "تزریق جدارنازک مقاوم", "جعبه باتری، پالت", "اتیلن ~۷٪",
               ["آنتی‌اکسیدان", "روان‌کننده", "دوده (مشکی)"], "MFR بالا با حفظ ضربه"),
    # ---- HDPE-1 ----
    "BL3": (_FAM["PE_BLOW"], "قالب‌گیری بادی اکستروژن", "ظروف شوینده و آرایشی", "بوتن-۱ کم",
            ["آنتی‌اکسیدان", "روان‌کننده"], "براقیت سطح و توزیع ضخامت"),
    "BL4": (_FAM["PE_BLOW"], "بادی قطعات بزرگ", "بشکه ۲۰۰ لیتری، مخزن", "بوتن-۱",
            ["آنتی‌اکسیدان", "UV"], "استحکام مذاب بالا برای پارایزون بزرگ"),
    "BM8255": (_FAM["PE_BLOW"], "بادی چندلایه", "گالن و دبه مواد شیمیایی", "بوتن-۱ کم",
               ["آنتی‌اکسیدان", "روان‌کننده"], "ESCR بالا برای نگهداری مواد شیمیایی"),
    "PE100": (_FAM["PE_PIPE"], "اکستروژن لوله فشار", "لوله آب و فاضلاب فشار قوی", "هگزن-۱",
              ["آنتی‌اکسیدان بلندمدت", "پایدارکننده", "دوده N220"], "رده MRS 10.0 — طول عمر ۵۰ سال"),
    "PE80": (_FAM["PE_PIPE"], "اکستروژن لوله گاز", "شبکه توزیع گاز شهری", "بوتن-۱",
             ["آنتی‌اکسیدان", "دوده"], "رده MRS 8.0، رنگ زرد گاز"),
    "CRP100N": (_FAM["PE_PIPE"], "کامپاند لوله", "کامپاند سیاه آماده اکستروژن", "هگزن-۱",
                ["آنتی‌اکسیدان بلندمدت", "دوده ۲.۲۵٪", "پایدارکننده UV"], "کامپاند رنگ‌شده PE100"),
    "HF5110": (_FAM["PE_FILM"], "فیلم دمشی HMWPE", "کیسه صنعتی، لایه‌ی مقاوم", "بوتن-۱",
               ["آنتی‌اکسیدان", "پروسس‌اید (PPA)"], "استحکام پارگی و باد کردن حباب بالا"),
    "EX5": (_FAM["PE_FILM"], "فیلم دمشی", "کیسه خرید و زباله", "بوتن-۱ کم",
            ["آنتی‌اکسیدان", "اسلیپ", "آنتی‌بلاک"], "فرآیندپذیری آسان روی خطوط عمومی"),
    "I4": (_FAM["PE_INJ"], "قالب‌گیری تزریقی", "درب و بست نوشیدنی", "—",
           ["آنتی‌اکسیدان", "روان‌کننده", "اسلیپ"], "سیکل کوتاه و کمینه تاب‌برداشتن"),
    "52518": (_FAM["PE_INJ"], "تزریق قطعات بزرگ", "سبد میوه، جعبه، صندلی", "بوتن-۱ کم",
              ["آنتی‌اکسیدان", "UV"], "تعادل سفتی و مقاومت ضربه"),
    "HI0500": (_FAM["PE_INJ"], "تزریق جدارنازک", "ظروف بستنی و لبنیات", "—",
               ["آنتی‌اکسیدان", "روان‌کننده"], "سیالیت بالا، سطح براق"),
    "MDR7000": (_FAM["PE_MONO"], "مونوفیلامنت/رافیا HDPE", "طناب، تور، geotextile", "—",
                ["آنتی‌اکسیدان", "UV"], "استحکام کششی نخ و پایداری نور"),
    # ---- LLDPE-1 ----
    "FT5230": (_FAM["LL_FILM"], "فیلم دمشی", "فیلم عمومی، لمینیت", "بوتن-۱ ~۸٪",
               ["آنتی‌اکسیدان", "اسلیپ", "آنتی‌بلاک"], "تعادل کشش/فرآیندپذیری برای مصارف عمومی"),
    "LL0209": (_FAM["LL_FILM"], "فیلم استرچ کست/دمشی", "فیلم کشسان پالت‌بندی", "هگزن-۱",
               ["آنتی‌اکسیدان", "چسبندگی (tackifier)"], "کشش‌پذیری و چسبندگی لایه‌ها"),
    "LLC4200": (_FAM["LL_FILM"], "فیلم لمینیت", "لایه آب‌بند بسته‌بندی نرم", "بوتن-۱",
                ["آنتی‌اکسیدان", "اسلیپ"], "دوخت‌پذیری در دمای پایین"),
    "LL235F6": (_FAM["LL_FILM"], "فیلم دمشی سنگین", "کیسه کود و مواد فله", "هگزن-۱",
                ["آنتی‌اکسیدان", "UV", "آنتی‌بلاک"], "مقاومت پارگی و سوراخ‌شدن بالا"),
    "MDPE-R": (_FAM["LL_ROTO"], "قالب‌گیری دورانی", "مخزن آب یک‌تکه", "هگزن-۱",
               ["آنتی‌اکسیدان", "UV پایدار"], "توزیع پودر یکنواخت و کمینه تاب"),
    "RM3": (_FAM["LL_ROTO"], "دورانی چندلایه", "مخزن سوخت و مواد شیمیایی", "هگزن-۱",
            ["آنتی‌اکسیدان بلندمدت", "UV"], "ESCR بالا برای نگهداری بلندمدت مایعات"),
    "LLI22": (_FAM["LL_INJ"], "قالب‌گیری تزریقی", "درب انعطاف‌پذیر، اسباب‌بازی", "بوتن-۱",
              ["آنتی‌اکسیدان", "روان‌کننده"], "MFR بالا، انعطاف و مقاومت ترک"),
    "mPE18F": (_FAM["MPE"], "فیلم دمشی متالوسن", "لایه دوخت پریمیوم، بهداشتی", "هگزن-۱",
               ["آنتی‌اکسیدان", "PPA", "اسلیپ"], "توزیع باریک وزن مولکولی، دوخت داغ عالی"),
    "mPE17S": (_FAM["MPE"], "فیلم استرچ متالوسن", "استرچ ماشینی پیش‌کشش بالا", "هگزن-۱",
               ["آنتی‌اکسیدان", "tackifier"], "پیش‌کشش تا ۳۰۰٪ بدون پارگی"),
    "SP2020": (_FAM["LL_FILM"], "فیلم دمشی صنعتی", "شرینک و فیلم کشاورزی", "بوتن-۱",
               ["آنتی‌اکسیدان", "UV", "آنتی‌فوگ"], "دوام در برابر نور خورشید"),
}


# --------------------------------------------------------------------------- #
#  Property correlations (synthetic, physically monotone)                      #
# --------------------------------------------------------------------------- #
def estimate_properties(process: str, family_fa: str, mfr: float, density: float,
                        comonomer_wt: float, mw: float) -> dict[str, float]:
    """Secondary mechanical / optical properties from primary quality variables."""
    mfr = max(mfr, 1e-3)
    is_pp = process == "PP"
    if is_pp:
        base_flex = 1550.0 if "هومو" in family_fa else 1150.0 if "رندوم" in family_fa else 900.0
        flex = base_flex - 90.0 * comonomer_wt + 6.0 * (density - 902.0)
        tensile = (34.0 if "هومو" in family_fa else 27.0 if "رندوم" in family_fa else 22.0) \
            - 0.4 * comonomer_wt
        vicat = 150.0 - 2.2 * comonomer_wt - 3.0 * math.log10(mfr / 3.0 + 1)
        izod = (2.5 if "هومو" in family_fa else 6.0 if "رندوم" in family_fa else 12.0) \
            + 2.0 * comonomer_wt + 1.5 / mfr ** 0.4
    else:
        flex = max(120.0, (density - 912.0) * 42.0 - 3.0 * comonomer_wt)
        tensile = max(8.0, (density - 900.0) * 0.75 + 6.0)
        vicat = 0.92 * density - 754.0
        izod = 3.0 + 3.2 * comonomer_wt + max(0.0, (940.0 - density)) * 0.12 + 2.5 / mfr ** 0.35
    escr = 8.0 * (mw / 1e5) ** 1.6 / (mfr ** 0.4 * max(density - 900.0, 1.0)) * 100.0
    haze = max(3.0, 46.0 - 0.02 * (mw / 100.0) - 3.0 * math.log10(mfr + 1) + 0.25 * comonomer_wt)
    gloss = max(20.0, 118.0 - 0.9 * haze)
    return {
        "flexural_modulus_mpa": round(max(flex, 60.0), 0),
        "tensile_yield_mpa": round(max(tensile, 5.0), 1),
        "izod_impact_kj_m2": round(min(izod, 90.0), 1),
        "escr_f50_h": round(min(escr, 5000.0), 0),
        "vicat_c": round(vicat, 1),
        "haze_pct": round(min(haze, 95.0), 1),
        "gloss": round(gloss, 0),
    }


@dataclass(frozen=True)
class GradeSheet:
    key: str
    unit_key: str
    process: str                     # PP / HDPE / LLDPE
    label_fa: str
    family_fa: str
    conversion_fa: str
    application_fa: str
    comonomer_fa: str
    additives_fa: list[str]
    notes_fa: str
    mfr_target: float
    mfr_tol: float
    density_target: float
    density_tol: float
    pdi_target: float
    props_target: dict[str, float] = field(default_factory=dict)

    def as_dict(self) -> dict:
        return {**{k: getattr(self, k) for k in (
            "key", "unit_key", "process", "label_fa", "family_fa", "conversion_fa",
            "application_fa", "comonomer_fa", "additives_fa", "notes_fa",
            "mfr_target", "mfr_tol", "density_target", "density_tol", "pdi_target")},
            "props_target": self.props_target}


def _build() -> dict[str, GradeSheet]:
    sheets: dict[str, GradeSheet] = {}
    for uk, unit in UNITS.items():
        for g in unit.grades:
            meta = GRADE_META.get(g.key)
            if meta is None:
                fam, conv, app, com, adds, notes = (
                    unit.process, "—", "—", "—", ["آنتی‌اکسیدان"], "")
            else:
                fam, conv, app, com, adds, notes = meta
            # estimate comonomer wt% typical for the family/density
            com_wt = {"PP": 0.0}.get(unit.process, max(0.0, (958.0 - g.target_density) * 0.25))
            if "کوپلیمر" in fam:
                com_wt = 3.5 if "رندوم" in fam else 9.0
            mw_guess = 1.0e5 * (3.0 / max(g.target_mi, 0.05)) ** 0.25
            props = estimate_properties(unit.process, fam, g.target_mi, g.target_density,
                                        com_wt, mw_guess)
            sheets[g.key] = GradeSheet(
                key=g.key, unit_key=uk, process=unit.process, label_fa=g.label,
                family_fa=fam, conversion_fa=conv, application_fa=app, comonomer_fa=com,
                additives_fa=list(adds), notes_fa=notes,
                mfr_target=g.target_mi, mfr_tol=g.mi_tol,
                density_target=g.target_density, density_tol=g.density_tol,
                pdi_target=round(unit.reactor.base_pdi, 2),
                props_target=props,
            )
    return sheets


SHEETS: dict[str, GradeSheet] = _build()


def sheet(grade_key: str) -> GradeSheet | None:
    return SHEETS.get(grade_key)


def catalog(unit_key: str | None = None, family: str | None = None,
            process: str | None = None) -> list[dict]:
    out = []
    for s in SHEETS.values():
        if unit_key and s.unit_key != unit_key:
            continue
        if process and s.process != process:
            continue
        if family and family not in s.family_fa:
            continue
        out.append(s.as_dict())
    return out
