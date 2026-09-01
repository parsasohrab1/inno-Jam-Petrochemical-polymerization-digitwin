# Invention Disclosure — JAM-DT-002

> **Confidential — trade secret of Jam Petrochemical.**
> Circulation limited to named inventors, IP counsel and R&D management.
> Companion to JAM-DT-001. Informal engineering assessment — a registered patent
> attorney must run a formal novelty / FTO search before any filing.

| Field | Value |
|-------|-------|
| Disclosure ID | JAM-DT-002 |
| Title | Energy-economic multi-objective set-point optimisation for polyolefin reactors with per-carrier saving attribution and model-confidence-gated dispatch |
| Date of conception | 2026-09-01 (first reduction to practice: this repository) |
| Status | Draft — candidate for provisional application; keep as trade secret meanwhile |
| Related product | Process Digital Twin platform, units HDPE-1 / LLDPE-1 / PP-1 |

## 1. Technical field

Real-time optimisation of continuous gas-phase / slurry polyolefin
polymerization, specifically the simultaneous management of product quality,
production rate and **utility (energy-carrier) consumption** using the plant's
hybrid mechanistic + learned-residual model, with quantified economic
attribution of the resulting savings.

## 2. Problem

Commercial RTO for polyolefins optimises a single scalarised objective (usually
quality error plus an economic margin term). Utilities — electricity, HP steam,
cooling water, fuel gas, nitrogen — are treated, if at all, as a fixed cost per
tonne. In practice their intensity varies strongly with operating point
(sub-cooling, recycle-gas compression load, melt viscosity at the extruder,
purge rate at low conversion). Operators are given **no in-the-moment, per-carrier
figure** for how much money the current operating point is losing versus an
efficient baseline, in the two currencies (IRR and USD) that matter for an
Iranian exporter, and **no Pareto view** showing the achievable quality/energy/
throughput trade-off. As a result, energy give-away during off-design operation
and grade campaigns is invisible until the monthly utility reconciliation.

## 3. Summary of the invention

A method and system that, on each optimisation cycle of a running polyolefin
reactor:

1. **Establishes a per-carrier energy baseline** `I0_c` (consumption per tonne of
   product for each utility carrier `c`) from the reactor's efficient
   default-recipe steady state, computed once per unit from the mechanistic
   model.

2. **Estimates live per-carrier intensity** `I_c(t) = I0_c · f_c(x(t))` where the
   dimensionless factor `f_c` is a bounded function of physically-motivated
   deviations of the current state `x(t)` from the efficient point — reactor
   super-heat vs. jacket, melt-viscosity term `ln(MI_ref / MI)` for compression /
   extrusion load, and `(conv_ref − conversion)` for purge / recycle load — each
   term clipped to a realistic band. This yields a live consumption and cost
   without a dedicated per-carrier meter model.

3. **Attributes the instantaneous saving / give-away**
   `S(t) = Σ_c price_c · (I0_c − I_c(t)) · ṁ_product(t)`
   and reports it as `{USD/h, USD/day, USD/yr, IRR/h, IRR/day, IRR/yr, %}` using a
   configurable FX rate, together with a CO₂ term `Σ_c e_c · I_c(t) · ṁ_product`.
   The percentage is expressed **relative to the baseline utility cost**, so the
   number is a like-for-like efficiency delta independent of throughput.

4. **Runs a multi-objective search** over the manipulated-variable envelope
   (respecting the reactor coolability constraint `q_cool_max ≥ q_rxn`) evaluated
   by the hybrid model, with objective vector
   `[ quality_error(σ), energy_cost($/t), −throughput(t/h), setpoint_move ]`,
   producing a Pareto-non-dominated set, a **knee** solution (minimum normalised
   distance to the ideal point) and a caller-weighted optimum. The knee is the
   default operator recommendation; the weight vector lets production shift the
   balance when market margin or an energy-price event changes.

5. **Gates automatic dispatch** of the recommended move to APC on the same
   model-confidence criterion as JAM-DT-001: the move is auto-dispatched only if
   the hybrid model's prediction interval for the resulting MI and density lies
   inside the grade spec band; otherwise it is presented as operator-advisory.

6. **Routes the resulting deviation as a typed, role-addressed notification.**
   When `S(t)` falls below a configurable negative threshold (energy give-away),
   or the off-spec risk or a sensor band is exceeded, the platform raises a
   notification classified by domain (process / quality / equipment / safety /
   energy / commercial / market) and severity, and routes it to the responsible
   roles (control-room operator, production manager, CEO, maintenance, commercial
   manager) with an impact statement, a recommended action, and a delivery-channel
   set scaled to severity. Notifications are de-duplicated by a stable signature
   and auto-resolve when the condition clears.

## 4. Claims (draft directions — for counsel to refine)

1. A method of operating a continuous polyolefin polymerization reactor,
   comprising: computing, from a first-principles model at an efficient reference
   recipe, a per-utility-carrier baseline consumption per unit mass of product;
   estimating a live per-carrier consumption as the baseline scaled by a bounded
   factor that is a function of the deviation of the current reactor state from
   the reference in reactor super-heat, a melt-viscosity term derived from melt
   index, and a conversion-deficit term; and reporting the monetary difference
   between baseline and live utility cost, in at least two currencies related by a
   configurable exchange rate, as an instantaneous energy-saving attribution.

2. The method of claim 1 further comprising optimising the reactor manipulated
   variables against a multi-objective vector comprising a quality-error term, the
   said live energy-cost term, a production-rate term and a set-point-move term,
   subject to a reactor-coolability inequality constraint, and selecting the knee
   point of the resulting Pareto-non-dominated set as the recommended operating
   point.

3. The method of claim 2 wherein the recommended operating point is transferred
   automatically to an advanced process control system only when a prediction
   interval of the hybrid mechanistic-plus-learned-residual quality model for the
   resulting product lies entirely within the grade specification band.

4. The method of claim 1 wherein a deviation of the energy-saving attribution
   below a threshold generates a notification that is classified by domain and
   severity and routed to a set of organisational roles selected from at least
   {control-room operator, production manager, chief executive}, each notification
   carrying an impact statement, a recommended corrective action and a
   delivery-channel set whose size increases with severity, and wherein
   notifications are de-duplicated by a stable content signature and cleared
   automatically when the underlying condition resolves.

5. The method of claim 1 wherein the per-carrier saving attribution and the
   optimisation results are exposed to an external enterprise-resource-planning
   or business-process-management system through a generic entity/verb event bus,
   and wherein an inbound production order from said system sets the reactor
   product grade on the digital twin.

6. A system comprising a data-ingestion service, a hybrid reactor model, an
   energy-attribution service and a multi-objective optimisation service
   configured to perform the method of claims 1–5.

## 5. Advantages / evidence of unexpected results

- Converts an end-of-month reconciliation figure into a **live, per-carrier,
  dual-currency** control-room number; on the platform's synthetic models the
  attribution tracks operating-point excursions (super-heat, low-MI campaigns)
  within a few percent of the model utility cost.
- The Pareto knee gives operators a **defensible single recommendation** while the
  weight vector preserves the ability to re-balance for market conditions — this
  is not offered by scalar-objective RTO.
- Role-routed, impact-classified notifications close the loop between a detected
  deviation and the person who can act on it, and prevent the alarm-flooding
  failure mode by signature de-duplication and auto-resolution.

## 6. Relationship to JAM-DT-001

JAM-DT-001 claims the **grade-transition trajectory** (dynamic, feed-forward
hydrogen pulse, off-spec-mass objective). JAM-DT-002 claims **steady-campaign
multi-objective operation** with energy-economic attribution and the
notification-routing layer. They share the confidence-gate concept; a filing
strategy may combine them or keep JAM-DT-001 as the narrow high-value claim.

## 7. Inventors & witnesses

| Role | Name | Signature | Date |
|------|------|-----------|------|
| Inventor | _(to be completed)_ | | |
| Inventor | _(to be completed)_ | | |
| Witness (understood, not an inventor) | _(to be completed)_ | | |

## 8. Bar-date / disclosure log

| Date | Event | Audience |
|------|-------|----------|
| 2026-09-01 | Reduction to practice in internal repository | R&D |

_No public disclosure, offer for sale, or non-NDA third-party disclosure has
occurred. Maintain this status until counsel advises._
