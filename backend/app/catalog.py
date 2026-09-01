"""Plant catalog: sensors, heavy-duty machinery, energy carriers, product
economics and commercial reference data.

All figures are representative / synthetic for the Jam Petrochemical polyolefin
complex and drive the sensor gauges, the 3D equipment view, the energy dashboard
and the commercial / sales / market tabs. Persian labels are provided for the
RTL dashboard.
"""
from __future__ import annotations

from dataclasses import dataclass

# --------------------------------------------------------------------------- #
#  Sensors                                                                     #
# --------------------------------------------------------------------------- #
SENSOR_CATEGORIES = {
    "process": "فرایندی",
    "quality": "کیفی",
    "equipment": "سلامت تجهیزات",
    "safety": "ایمنی و محیط زیست",
    "energy": "انرژی و یوتیلیتی",
}


@dataclass(frozen=True)
class Sensor:
    key: str
    label_fa: str
    unit: str
    category: str
    lo: float                 # gauge scale minimum
    hi: float                 # gauge scale maximum
    warn_lo: float            # below -> orange
    warn_hi: float            # above -> orange
    alarm_lo: float           # below -> red
    alarm_hi: float           # above -> red
    tag: str                  # source tag in the twin snapshot, or a synth key
    scope: str = "unit"       # "unit" (per polymerization unit) or "plant"
    smart: bool = True        # part of the "smart production line" instrumentation
    recommended: bool = False # proposed as a NEW sensor for quality uplift

    def classify(self, value: float) -> str:
        if value <= self.alarm_lo or value >= self.alarm_hi:
            return "red"
        if value <= self.warn_lo or value >= self.warn_hi:
            return "orange"
        return "green"


# tag == snapshot path "tags.<x>" / "hybrid.<x>" / "quality_now.<x>" / synthetic "synth.<x>"
SENSORS: list[Sensor] = [
    # ---- process ---------------------------------------------------------
    Sensor("reactor_temp", "دمای راکتور", "°C", "process", 60, 100, 74, 88, 70, 92,
           "tags.reactor_temp_c"),
    Sensor("reactor_pressure", "فشار راکتور", "bar", "process", 0, 5, 0.35, 3.2, 0.15, 4.2,
           "tags.reactor_pressure_bar"),
    Sensor("bed_level", "سطح بستر راکتور", "%", "process", 0, 100, 45, 80, 35, 90,
           "tags.bed_level_pct"),
    Sensor("jacket_temp", "دمای ژاکت خنک‌کننده", "°C", "process", 10, 120, 30, 95, 15, 110,
           "tags.jacket_temp_c"),
    Sensor("monomer_conc", "غلظت مونومر واکنش‌نداده", "mol/m³", "process", 0, 120, 8, 95, 3, 110,
           "tags.monomer_conc"),
    Sensor("space_time_yield", "بازده فضایی-زمانی", "kg/m³·h", "process", 0, 160, 40, 130, 20, 150,
           "tags.space_time_yield"),
    Sensor("conversion", "درصد تبدیل مونومر", "%", "process", 80, 100, 92, 99.4, 88, 99.8,
           "tags.conversion", smart=True),
    # ---- quality (online soft/hard sensors) -----------------------------
    Sensor("mi_online", "شاخص مذاب (رئومتر برخط)", "g/10min", "quality", 0, 12, 0.2, 8, 0.05, 10,
           "hybrid.mi"),
    Sensor("density_online", "دانسیته (دانسیتومتر برخط)", "kg/m³", "quality", 890, 975, 900, 965,
           895, 970, "hybrid.density"),
    Sensor("mw_online", "وزن مولکولی وزنی Mw", "kg/mol", "quality", 100, 700, 150, 620, 110, 670,
           "quality_now.mw", recommended=True),
    Sensor("pdi_online", "پهنای توزیع وزن مولکولی (PDI)", "-", "quality", 1.5, 12, 2, 9, 1.8, 11,
           "quality_now.pdi", recommended=True),
    Sensor("comonomer_online", "درصد کومونومر (NIR برخط)", "wt%", "quality", 0, 12, 0.1, 9, 0, 11,
           "quality_now.comonomer_wt_pct", recommended=True),
    Sensor("bulk_density", "دانسیته توده پودر", "kg/m³", "quality", 300, 520, 340, 480, 320, 500,
           "synth.bulk_density", recommended=True),
    Sensor("xrf_ash", "خاکستر کاتالیستی (XRF برخط)", "ppm", "quality", 0, 120, 5, 60, 0, 90,
           "synth.xrf_ash", recommended=True),
    Sensor("gel_count", "شمارش ژل (اسکنر نوری فیلم)", "count/m²", "quality", 0, 200, 5, 90, 0, 140,
           "synth.gel_count", recommended=True),
    # ---- equipment health --------------------------------------------
    Sensor("k301_vibration", "لرزش کمپرسور گاز برگشتی K-301", "mm/s", "equipment", 0, 18, 1, 7.1,
           0, 11, "synth.k301_vibration"),
    Sensor("ex601_motor_current", "جریان موتور اکسترودر EX-601", "A", "equipment", 0, 900, 250,
           760, 150, 840, "synth.ex601_motor_current"),
    Sensor("k301_bearing_temp", "دمای یاتاقان K-301", "°C", "equipment", 20, 130, 45, 95, 30, 115,
           "synth.k301_bearing_temp"),
    Sensor("p701_seal_pressure", "فشار آب‌بندی پمپ کاتالیست P-701", "bar", "equipment", 0, 12, 3,
           9, 2, 10.5, "synth.p701_seal_pressure"),
    Sensor("d501_outlet_moisture", "رطوبت خروجی خشک‌کن D-501", "ppm", "equipment", 0, 400, 20,
           250, 0, 320, "synth.d501_outlet_moisture", recommended=True),
    # ---- safety / environment --------------------------------------
    Sensor("hc_gas_detector", "گاز هیدروکربنی محیط (LEL)", "%LEL", "safety", 0, 100, 0, 10, 0, 20,
           "synth.hc_gas_detector"),
    Sensor("h2_area", "هیدروژن محیط", "ppm", "safety", 0, 4000, 0, 800, 0, 1600,
           "synth.h2_area"),
    Sensor("flare_stack", "دبی فلر", "t/h", "safety", 0, 10, 0, 2.5, 0, 5, "synth.flare_stack"),
    Sensor("stack_nox", "NOx دودکش بویلر", "mg/Nm³", "safety", 0, 250, 0, 150, 0, 200,
           "synth.stack_nox", recommended=True),
    # ---- energy / utilities --------------------------------------
    Sensor("power_draw", "توان مصرفی واحد", "MW", "energy", 0, 20, 3, 14, 1, 17,
           "synth.power_draw"),
    Sensor("hp_steam", "بخار فشار بالا", "t/h", "energy", 0, 40, 5, 30, 2, 36, "synth.hp_steam"),
    Sensor("cooling_water_dt", "اختلاف دمای آب خنک‌کننده", "°C", "energy", 0, 20, 4, 12, 2, 15,
           "synth.cooling_water_dt"),
    Sensor("fuel_gas", "گاز سوخت", "kNm³/h", "energy", 0, 12, 1.5, 9, 0.5, 10.5,
           "synth.fuel_gas"),
    Sensor("nitrogen", "نیتروژن", "kNm³/h", "energy", 0, 6, 0.5, 4.2, 0.2, 5, "synth.nitrogen"),
    Sensor("specific_energy", "انرژی ویژه تولید", "GJ/t", "energy", 0, 6, 1.5, 4, 1, 5,
           "synth.specific_energy", recommended=True),
]

SENSORS_BY_KEY = {s.key: s for s in SENSORS}


# --------------------------------------------------------------------------- #
#  Heavy-duty machinery (3D view)                                              #
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class Equipment:
    key: str
    label_fa: str
    kind: str                # shape hint for the 3D view
    x: float
    y: float
    z: float
    h: float                 # height (m, for the 3D box/cylinder)
    r: float                 # radius / half-width (m)
    sensors: list[str]       # sensor keys mounted on it
    duty_fa: str


EQUIPMENT: list[Equipment] = [
    Equipment("V801", "درام خوراک مونومر V-801", "tank_v", -18, 0, -6, 9, 2.2,
              ["monomer_conc"], "ذخیره و تنظیم خوراک اتیلن/پروپیلن"),
    Equipment("P701", "پمپ خوراک کاتالیست P-701", "pump", -12, 0, -1, 1.6, 0.9,
              ["p701_seal_pressure"], "تزریق دقیق دوغاب کاتالیست زیگلر-ناتا/متالوسن"),
    Equipment("R201", "راکتور پلیمریزاسیون R-201", "reactor", -2, 0, 0, 14, 3.0,
              ["reactor_temp", "reactor_pressure", "bed_level", "jacket_temp",
               "space_time_yield", "conversion"], "بستر سیال/حلقه‌ای گازفاز"),
    Equipment("K301", "کمپرسور گاز برگشتی K-301", "compressor", 6, 0, -5, 3.0, 1.6,
              ["k301_vibration", "k301_bearing_temp", "power_draw"],
              "چرخش و خنک‌سازی گاز واکنش‌نداده"),
    Equipment("E401", "مخزن تخلیه/پرج E-401", "tank_v", 8, 0, 3, 8, 1.8,
              ["hc_gas_detector"], "حذف مونومر باقی‌مانده از پودر پلیمر"),
    Equipment("D501", "خشک‌کن پودر D-501", "dryer", 13, 0, 0, 6, 1.5,
              ["d501_outlet_moisture", "nitrogen"], "خشک‌سازی نیتروژنی فلاف"),
    Equipment("EX601", "اکسترودر گرانول‌ساز EX-601", "extruder", 18, 0, 2, 3, 1.2,
              ["ex601_motor_current", "power_draw"], "ذوب، اختلاط افزودنی و گرانول‌سازی"),
    Equipment("S901", "سیلوهای محصول S-901", "silo", 24, 0, -4, 16, 2.4,
              ["bulk_density"], "ذخیره و هموژن‌سازی گرید محصول"),
    Equipment("C101", "برج خنک‌کننده C-101", "tower", 4, 0, 9, 12, 2.6,
              ["cooling_water_dt"], "تامین آب خنک‌کننده ژاکت و کندانسور"),
    Equipment("B102", "بویلر بخار B-102", "box", -8, 0, 9, 7, 2.4,
              ["hp_steam", "fuel_gas", "stack_nox"], "تولید بخار فشار بالا"),
]
EQUIPMENT_BY_KEY = {e.key: e for e in EQUIPMENT}


# --------------------------------------------------------------------------- #
#  Energy carriers & economics                                                 #
# --------------------------------------------------------------------------- #
FX_USD_IRR = 890_000.0  # reference free-market rate, IRR per USD (synthetic, 2026)


@dataclass(frozen=True)
class EnergyCarrier:
    key: str
    label_fa: str
    unit: str
    price_usd: float          # USD per unit
    co2_kg_per_unit: float
    base_intensity: float     # nominal consumption per tonne of product


ENERGY_CARRIERS: list[EnergyCarrier] = [
    EnergyCarrier("power", "برق", "kWh", 0.072, 0.45, 540.0),
    EnergyCarrier("hp_steam", "بخار فشار بالا", "t", 21.0, 190.0, 0.75),
    EnergyCarrier("cooling_water", "آب خنک‌کننده", "m³", 0.16, 0.30, 42.0),
    EnergyCarrier("fuel_gas", "گاز سوخت", "Nm³", 0.12, 2.0, 38.0),
    EnergyCarrier("nitrogen", "نیتروژن", "Nm³", 0.05, 0.10, 55.0),
    EnergyCarrier("instrument_air", "هوای ابزار دقیق", "Nm³", 0.012, 0.02, 40.0),
]
ENERGY_BY_KEY = {c.key: c for c in ENERGY_CARRIERS}


# --------------------------------------------------------------------------- #
#  Product & feedstock economics / market                                      #
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class ProductEconomics:
    unit_key: str
    grade_key: str
    base_price_usd_t: float      # IME base (پایه) price
    premium_pct: float            # typical traded premium over base
    variable_cost_usd_t: float
    export_share: float


# premium (over the unit base price) and export tilt by grade family keyword
_FAMILY_ECON = {
    # keyword in grade label : (extra_usd_t, premium_pct, export_share)
    "لوله": (210, 0.12, 0.55), "PE100": (240, 0.13, 0.6), "گاز": (170, 0.10, 0.45),
    "کامپاند": (150, 0.09, 0.4),
    "متالوسن": (280, 0.11, 0.5), "استرچ": (120, 0.08, 0.45), "کشسان": (110, 0.08, 0.4),
    "ضربه‌ای": (160, 0.10, 0.30), "خودرو": (200, 0.11, 0.25),
    "دورانی": (90, 0.06, 0.25), "رافیا": (40, 0.05, 0.35), "الیاف": (70, 0.06, 0.4),
    "BOPP": (110, 0.08, 0.4), "فیلم": (70, 0.06, 0.4),
    "بادی": (50, 0.05, 0.4), "تزریق": (80, 0.07, 0.3),
    "لمینیت": (90, 0.07, 0.45), "سنگین": (60, 0.06, 0.35),
}
_UNIT_BASE = {"PP-1": 1180.0, "HDPE-1": 1160.0, "LLDPE-1": 1190.0}
_UNIT_VARCOST = {"PP-1": 720.0, "HDPE-1": 690.0, "LLDPE-1": 705.0}


def _build_economics() -> list[ProductEconomics]:
    from app.plant import UNITS
    out: list[ProductEconomics] = []
    for uk, unit in UNITS.items():
        for g in unit.grades:
            extra, prem, exp = 40.0, 0.05, 0.30
            for kw, (e, p, x) in _FAMILY_ECON.items():
                if kw in g.label or kw == g.key:
                    extra, prem, exp = e, p, x
                    break
            out.append(ProductEconomics(
                unit_key=uk, grade_key=g.key,
                base_price_usd_t=round(_UNIT_BASE[uk] + extra, 0),
                premium_pct=prem,
                variable_cost_usd_t=round(_UNIT_VARCOST[uk] + extra * 0.45, 0),
                export_share=exp,
            ))
    return out


PRODUCT_ECONOMICS: list[ProductEconomics] = _build_economics()
ECON_BY_GRADE = {(p.unit_key, p.grade_key): p for p in PRODUCT_ECONOMICS}

FEEDSTOCKS = {
    "ethylene": {"label_fa": "اتیلن", "price_usd_t": 820.0},
    "propylene": {"label_fa": "پروپیلن", "price_usd_t": 790.0},
    "hydrogen": {"label_fa": "هیدروژن", "price_usd_t": 2100.0},
    "butene1": {"label_fa": "بوتن-۱", "price_usd_t": 1150.0},
    "hexene1": {"label_fa": "هگزن-۱", "price_usd_t": 1650.0},
}


# --------------------------------------------------------------------------- #
#  Commercial / inventory                                                      #
# --------------------------------------------------------------------------- #
@dataclass
class Warehouse:
    key: str
    label_fa: str
    unit_key: str
    capacity_t: float
    stock_t: float
    target_days: float           # target days-of-sales cover
    inbound_tph: float = 0.0     # filled from live production


WAREHOUSES: list[Warehouse] = [
    Warehouse("WH-PP", "انبار پلی‌پروپیلن", "PP-1", 12_000, 8_900, 12),
    Warehouse("WH-HDPE", "انبار HDPE", "HDPE-1", 15_000, 4_200, 12),
    Warehouse("WH-LLDPE", "انبار LLDPE", "LLDPE-1", 10_000, 1_500, 10),
]
WAREHOUSE_BY_UNIT = {w.unit_key: w for w in WAREHOUSES}


# --------------------------------------------------------------------------- #
#  Sales / CRM                                                                 #
# --------------------------------------------------------------------------- #
@dataclass
class Customer:
    key: str
    name_fa: str
    market: str                  # "domestic" | "export"
    status: str                  # "active" | "prospect"
    country_fa: str
    grades: list[str]
    monthly_demand_t: float
    credit_rating: str
    price_sensitivity: float     # 0..1
    notes_fa: str = ""


CUSTOMERS: list[Customer] = [
    Customer("C-001", "صنایع بسته‌بندی البرز", "domestic", "active", "ایران",
             ["HP550J", "RP340"], 2400, "A", 0.4, "قرارداد سالانه، پرداخت نقدی"),
    Customer("C-002", "لوله و اتصالات سپاهان", "domestic", "active", "ایران",
             ["PE100"], 1600, "A", 0.3, "گرید لوله، تقاضای پایدار"),
    Customer("C-003", "پلیمر خاورمیانه", "domestic", "active", "ایران",
             ["BL3", "HF5110"], 900, "B", 0.6, ""),
    Customer("C-101", "Anadolu Ambalaj", "export", "active", "ترکیه",
             ["FT5230"], 2900, "A", 0.5, "صادرات دریایی از بندر عباس"),
    Customer("C-102", "Gulf Plastics FZC", "export", "active", "امارات",
             ["HP550J", "BL3"], 2800, "A", 0.45, "خریدار حجمی، LC مدت‌دار"),
    Customer("C-201", "Deccan Polymers", "export", "prospect", "هند",
             ["PE100", "MDPE-R"], 2000, "B", 0.7, "مذاکره اولیه، حساس به قیمت"),
    Customer("C-202", "شرکت پخش پلاست عراق", "export", "prospect", "عراق",
             ["HP550J", "RP340"], 800, "C", 0.8, "بازار مرزی، ریسک اعتباری"),
    Customer("C-301", "تولیدی ظروف یکبار مصرف نگین", "domestic", "prospect", "ایران",
             ["RP340"], 350, "B", 0.5, "مشتری آتی، نیازمند نمونه"),
]
CUSTOMERS_BY_KEY = {c.key: c for c in CUSTOMERS}


# --------------------------------------------------------------------------- #
#  External system integrations (ERP / BPMS ...)                               #
# --------------------------------------------------------------------------- #
@dataclass
class Integration:
    key: str
    label_fa: str
    kind: str                    # "erp" | "bpms" | "mes" | "historian" | "lims"
    direction: str               # "inbound" | "outbound" | "bidirectional"
    transport: str               # "rest" | "webhook" | "opc-ua" | "sql" | "file"
    entities: list[str]
    status: str = "configured"   # configured | connected | error | disabled
    endpoint: str = ""


INTEGRATIONS: list[Integration] = [
    Integration("erp-sap", "ERP سازمانی (SAP/همکاران سیستم)", "erp", "bidirectional",
                "rest", ["production_order", "goods_receipt", "sales_order", "inventory",
                         "cost_center"], endpoint="/api/v1/integrations/erp"),
    Integration("bpms", "BPMS گردش‌کار (سامانه فرایندهای سازمانی)", "bpms", "bidirectional",
                "webhook", ["approval_task", "deviation_workflow", "maintenance_request"],
                endpoint="/api/v1/integrations/bpms"),
    Integration("historian", "Historian (PI System / IP.21)", "historian", "inbound",
                "opc-ua", ["process_tag"], status="connected"),
    Integration("lims", "LIMS آزمایشگاه", "lims", "inbound", "rest", ["lab_result"],
                status="connected", endpoint="/api/v1/data/lab"),
    Integration("mes", "MES / زمان‌بندی تولید", "mes", "bidirectional", "rest",
                ["campaign", "grade_schedule", "oee"]),
]
INTEGRATIONS_BY_KEY = {i.key: i for i in INTEGRATIONS}
