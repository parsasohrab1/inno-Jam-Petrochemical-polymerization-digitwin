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
        Grade("HP550J", "Homopolymer HP550J", target_mi=3.4, target_density=905.0,
              mi_tol=0.4, density_tol=3.0),
        Grade("RP340", "Random copolymer RP340", target_mi=6.0, target_density=900.0,
              mi_tol=0.6, density_tol=3.0),
        Grade("EP440L", "Impact copolymer EP440L", target_mi=1.1, target_density=902.0,
              mi_tol=0.2, density_tol=3.0),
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
        Grade("BL3", "Blow moulding BL3", target_mi=0.30, target_density=953.0,
              mi_tol=0.05, density_tol=1.5),
        Grade("PE100", "Pipe grade PE100", target_mi=0.09, target_density=959.0,
              mi_tol=0.02, density_tol=1.0),
        Grade("HF5110", "Film HF5110", target_mi=0.95, target_density=951.0,
              mi_tol=0.10, density_tol=1.5),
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
        Grade("FT5230", "Film FT5230", target_mi=1.0, target_density=923.0,
              mi_tol=0.1, density_tol=2.0),
        Grade("MDPE-R", "MDPE rotomoulding", target_mi=4.0, target_density=934.0,
              mi_tol=0.4, density_tol=2.0),
    ],
)

UNITS: dict[str, Unit] = {u.key: u for u in (_PP1, _HDPE1, _LLDPE1)}


def get_unit(key: str) -> Unit:
    try:
        return UNITS[key]
    except KeyError as exc:  # pragma: no cover - trivial
        raise KeyError(f"Unknown unit '{key}'. Known units: {list(UNITS)}") from exc
