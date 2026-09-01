"""Plant model: polymerization units, product grades and operating envelopes.

Values are representative (synthetic) figures for gas-phase / slurry polyolefin
reactors and are used by the mechanistic model and the optimizer. They are *not*
proprietary data from any real plant.
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class ManipulatedVar:
    """A setpoint the operator / APC can move."""

    key: str
    label: str
    unit: str
    lo: float
    hi: float
    default: float


@dataclass(frozen=True)
class ReactorParams:
    """Lumped kinetic + energy-balance parameters for a CSTR-like polymer reactor."""

    # Kinetics (Arrhenius): kp = A_p * exp(-Ea_p / (R T))
    A_p: float          # pre-exponential, m3/(mol*s)
    Ea_p: float         # activation energy, J/mol
    A_d: float           # catalyst deactivation pre-exponential, 1/s
    Ea_d: float          # catalyst deactivation activation energy, J/mol
    # Molecular weight via a Mayo-type relation:
    #   1/DPn = 1/dp_max + ktr_ratio * (H2/monomer ratio) * f(T)
    ktr_ratio: float    # chain-transfer-to-hydrogen constant (per unit H2 ratio)
    dp_max: float       # limiting degree of polymerization at zero hydrogen
    # Energy balance
    UA: float            # overall heat-transfer coeff * area, W/K
    dH_rxn: float        # heat of polymerization, J/mol (exothermic, negative)
    rho_cp_V: float      # rho * Cp * V effective heat capacity of reactor, J/K
    # Feed / holdup
    M_feed: float        # monomer feed concentration, mol/m3
    tau: float           # mean residence time, s
    catalyst_conc: float # active-site concentration, mol/m3
    V: float             # effective reactor (reacting phase) volume, m3
    monomer_mw: float    # g/mol of the principal monomer
    base_pdi: float      # polydispersity from catalyst site distribution
    h2_ref: float        # reference H2/monomer ratio for MW correlation
    density_base: float  # kg/m3 homopolymer density at reference T
    comonomer_density_k: float  # kg/m3 density drop per mol% comonomer incorporated
    comonomer_incorp: float     # incorporation efficiency (F_comonomer / feed ratio)
    mi_coeff: float      # MI = mi_coeff * (Mw_ref / Mw) ** 3.4


@dataclass(frozen=True)
class Grade:
    key: str
    label: str
    target_mi: float          # melt index, g/10min
    target_density: float     # kg/m3
    mi_tol: float
    density_tol: float


@dataclass(frozen=True)
class Unit:
    key: str
    label: str
    process: str
    catalyst: str
    reactor: ReactorParams
    manipulated: list[ManipulatedVar]
    grades: list[Grade]
    # Nominal disturbance / ambient
    jacket_temp_default: float = 65.0  # deg C
    grades_by_key: dict[str, Grade] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "grades_by_key", {g.key: g for g in self.grades})

    def mv(self, key: str) -> ManipulatedVar:
        for m in self.manipulated:
            if m.key == key:
                return m
        raise KeyError(key)

    def default_setpoints(self) -> dict[str, float]:
        return {m.key: m.default for m in self.manipulated}


_PP1 = Unit(
    key="PP-1",
    label="Polypropylene Unit 1 (gas-phase, Ziegler-Natta)",
    process="PP",
    catalyst="Ziegler-Natta",
    reactor=ReactorParams(
        A_p=2.4e6, Ea_p=4.30e4,
        A_d=3.0e-3, Ea_d=3.5e4,
        ktr_ratio=0.028, dp_max=6000.0,
        UA=9.5e4, dH_rxn=-8.4e4, rho_cp_V=9.0e6,
        M_feed=1.9e3, tau=3600.0, catalyst_conc=1.1e-2,
        V=60.0, monomer_mw=42.08, base_pdi=5.5, h2_ref=0.022,
        density_base=907.0, comonomer_density_k=2.1, comonomer_incorp=0.55,
        mi_coeff=6.0,
    ),
    manipulated=[
        ManipulatedVar("h2_c3", "H2 / C3 ratio", "mol/mol", 0.008, 0.060, 0.022),
        ManipulatedVar("reactor_temp", "Reactor temperature", "degC", 65.0, 90.0, 78.0),
        ManipulatedVar("comonomer_c3", "Comonomer / C3 ratio", "mol/mol", 0.0, 0.12, 0.03),
        ManipulatedVar("catalyst_feed", "Catalyst feed", "rel", 0.6, 1.4, 1.0),
    ],
    grades=[
        Grade("HP500N", "هوموپلیمر نساجی/رافیا HP500N", 3.0, 905.0, 0.4, 2.5),
        Grade("HP510L", "هوموپلیمر ترموفرمینگ HP510L", 1.3, 905.0, 0.3, 2.5),
        Grade("HP550J", "هوموپلیمر فیلم BOPP HP550J", 3.4, 905.0, 0.4, 3.0),
        Grade("HP640M", "هوموپلیمر تزریقی لوازم‌خانگی HP640M", 12.0, 905.0, 1.5, 2.5),
        Grade("HP648R", "هوموپلیمر جدارنازک HP648R", 22.0, 904.0, 2.5, 3.0),
        Grade("HP422H", "هوموپلیمر الیاف و اسپان‌باند HP422H", 25.0, 904.0, 3.0, 3.0),
        Grade("RP240R", "کوپلیمر رندوم شفاف تزریقی RP240R", 8.0, 900.0, 0.8, 3.0),
        Grade("RP340", "کوپلیمر رندوم ظرف غذا RP340", 6.0, 900.0, 0.6, 3.0),
        Grade("RP270", "کوپلیمر رندوم بادی RP270", 1.5, 900.0, 0.3, 3.0),
        Grade("RP144", "کوپلیمر رندوم لوله و اتصالات RP144", 0.35, 901.0, 0.08, 3.0),
        Grade("EP440L", "کوپلیمر ضربه‌ای قطعات خودرو EP440L", 1.1, 902.0, 0.2, 3.0),
        Grade("EP332L", "کوپلیمر ضربه‌ای لوازم خانگی EP332L", 4.0, 902.0, 0.6, 3.0),
        Grade("EP548R", "کوپلیمر ضربه‌ای جعبه باتری EP548R", 20.0, 903.0, 2.5, 3.0),
    ],
)

_HDPE1 = Unit(
    key="HDPE-1",
    label="HDPE Unit 1 (slurry, Ziegler-Natta)",
    process="HDPE",
    catalyst="Ziegler-Natta",
    reactor=ReactorParams(
        A_p=3.1e6, Ea_p=4.10e4,
        A_d=2.4e-3, Ea_d=3.4e4,
        ktr_ratio=0.0015, dp_max=9000.0,
        UA=1.4e5, dH_rxn=-9.3e4, rho_cp_V=1.05e7,
        M_feed=2.2e3, tau=3000.0, catalyst_conc=1.3e-2,
        V=90.0, monomer_mw=28.05, base_pdi=6.5, h2_ref=0.18,
        density_base=962.0, comonomer_density_k=12.0, comonomer_incorp=0.9,
        mi_coeff=3.0,
    ),
    manipulated=[
        ManipulatedVar("h2_c2", "H2 / C2 ratio", "mol/mol", 0.02, 0.55, 0.18),
        ManipulatedVar("reactor_temp", "Reactor temperature", "degC", 70.0, 95.0, 84.0),
        ManipulatedVar("comonomer_c2", "1-butene / C2 ratio", "mol/mol", 0.0, 0.05, 0.006),
        ManipulatedVar("catalyst_feed", "Catalyst feed", "rel", 0.6, 1.4, 1.0),
    ],
    grades=[
        Grade("BL3", "بادی ظروف کوچک BL3", 0.30, 953.0, 0.05, 1.5),
        Grade("BL4", "بادی بشکه بزرگ BL4", 0.20, 950.0, 0.05, 1.5),
        Grade("BM8255", "بادی گالن و دبه BM8255", 0.25, 955.0, 0.06, 1.5),
        Grade("PE100", "لوله تحت‌فشار PE100", 0.09, 959.0, 0.02, 1.0),
        Grade("PE80", "لوله گاز PE80", 0.20, 953.0, 0.05, 1.2),
        Grade("CRP100N", "کامپاند لوله سیاه CRP100N", 0.08, 960.0, 0.02, 1.0),
        Grade("HF5110", "فیلم HMWPE HF5110", 0.95, 951.0, 0.10, 1.5),
        Grade("EX5", "فیلم کیسه خرید EX5", 0.30, 952.0, 0.08, 1.5),
        Grade("I4", "تزریقی درب و بست I4", 4.0, 958.0, 0.6, 1.5),
        Grade("52518", "تزریقی سبد و جعبه 52518", 4.5, 953.0, 0.6, 2.0),
        Grade("HI0500", "تزریقی جدارنازک HI0500", 7.0, 955.0, 1.0, 2.0),
        Grade("MDR7000", "رافیا HDPE MDR7000", 0.70, 960.0, 0.15, 1.5),
    ],
)

_LLDPE1 = Unit(
    key="LLDPE-1",
    label="LLDPE Unit 1 (gas-phase, metallocene)",
    process="LLDPE",
    catalyst="Metallocene",
    reactor=ReactorParams(
        A_p=2.8e6, Ea_p=4.00e4,
        A_d=1.8e-3, Ea_d=3.3e4,
        ktr_ratio=0.0022, dp_max=8000.0,
        UA=1.15e5, dH_rxn=-9.1e4, rho_cp_V=9.6e6,
        M_feed=2.0e3, tau=3300.0, catalyst_conc=0.9e-2,
        V=75.0, monomer_mw=28.05, base_pdi=2.6, h2_ref=0.09,
        density_base=958.0, comonomer_density_k=4.0, comonomer_incorp=0.75,
        mi_coeff=0.73,
    ),
    manipulated=[
        ManipulatedVar("h2_c2", "H2 / C2 ratio", "mol/mol", 0.01, 0.30, 0.09),
        ManipulatedVar("reactor_temp", "Reactor temperature", "degC", 68.0, 88.0, 80.0),
        ManipulatedVar("comonomer_c2", "1-hexene / C2 ratio", "mol/mol", 0.0, 0.20, 0.08),
        ManipulatedVar("catalyst_feed", "Catalyst feed", "rel", 0.6, 1.4, 1.0),
    ],
    grades=[
        Grade("FT5230", "فیلم عمومی FT5230", 1.0, 923.0, 0.1, 2.0),
        Grade("LL0209", "فیلم کشسان (استرچ) LL0209", 0.9, 920.0, 0.2, 2.0),
        Grade("LLC4200", "فیلم لمینیت بوتن-۱ LLC4200", 2.0, 918.0, 0.3, 2.0),
        Grade("LL235F6", "فیلم کیسه سنگین LL235F6", 0.33, 926.0, 0.08, 2.0),
        Grade("MDPE-R", "دورانی مخزن آب MDPE-R", 4.0, 934.0, 0.4, 2.0),
        Grade("RM3", "دورانی چندلایه RM3", 3.5, 936.0, 0.4, 2.0),
        Grade("LLI22", "تزریقی سبک LLI22", 20.0, 928.0, 2.5, 2.5),
        Grade("mPE18F", "متالوسن فیلم mPE18F", 1.0, 918.0, 0.15, 1.5),
        Grade("mPE17S", "متالوسن استرچ mPE17S", 2.3, 917.0, 0.3, 1.5),
        Grade("SP2020", "فیلم صنعتی سوپرپاک SP2020", 2.0, 921.0, 0.3, 2.0),
    ],
)

UNITS: dict[str, Unit] = {u.key: u for u in (_PP1, _HDPE1, _LLDPE1)}


def get_unit(key: str) -> Unit:
    try:
        return UNITS[key]
    except KeyError as exc:  # pragma: no cover - trivial
        raise KeyError(f"Unknown unit '{key}'. Known units: {list(UNITS)}") from exc
