# Patent & prior-art landscape — polymerization digital twin / soft sensing / RTO

_Compiled 2026-08-31 as background for invention disclosure **JAM-DT-001**. This
is an informal engineering scan, **not** a freedom-to-operate opinion; a
registered patent attorney must run a formal FTO/novelty search before any
filing._

## 1. Search scope

Keywords: *polymerization reactor digital twin, soft sensor melt index, hybrid
mechanistic + machine-learning model, molecular-weight-distribution prediction,
real-time optimization polyolefin, grade transition / grade changeover
optimization, physics-informed neural network reactor, APC set-point
recommendation.*

## 2. What is already well covered (crowded art)

| Area | Representative prior art | Notes |
|------|--------------------------|-------|
| Steady-state **melt-index soft sensors** using PLS / PCA / neural nets / ELM | CN102609593B "Polypropylene melt index predicating method based on multiple priori knowledge mixed model"; "A soft sensor for industrial melt index prediction based on evolutionary extreme learning machine" (*Chinese J. Chem. Eng.*) | Mature. Multi-model / prior-knowledge blends are explicitly claimed. |
| **Hybrid mechanistic + ML** quality models (white-box kinetics + black-box residual) | "Hybrid modeling approach for polymer melt index prediction" (*J. Appl. Polym. Sci.* 2023, SAN process); AspenTech Hybrid Models (commercial) | The *combination* of kinetics + ML residual for MI is published and commercialized. |
| **LSTM / sequence** soft sensors for MI | "Soft Sensor for Melt Index Prediction Based on Long Short-Term Memory Network" (IFAC-PapersOnLine) | Time-series soft sensing is established. |
| **Clustering / grade-aware** soft sensors that *tolerate* grade changeover | "Clustering-Based Hybrid Soft Sensor for an Industrial Polypropylene Process with Grade Changeover Operation" (*Ind. Eng. Chem. Res.*) | Handles transitions as a *modelling* problem (regime switching), **not** as a control/trajectory optimization problem. |
| **Physics-informed neural networks** for reactor **design** / simulation speed-up | "Physics-informed neural networks for optimization of polymer reactor design" (*Comput. Aided Chem. Eng.* 2023); "Leveraging PINNs for Faster and More Accurate Simulation of Gas-to-Liquid Operations" (ADIPEC 2024) | Focus is design-space optimization and surrogate acceleration, not online closed-loop set-point trajectories. |
| **Hybrid physics–data digital twins** for batch processes | "A Hybrid Physics–Data Digital Twin for Industrial Batch Melt Crystallization" (SSRN) | Batch crystallization, transition-point identification — different unit operation. |
| Commercial digital-twin / RTO platforms | AVEVA Digital Twin (FMI/FMU), Honeywell Forge, Siemens COMOS, Cognite Data Fusion, Seeq | Broad platform patents exist; specific transition-trajectory claims not identified in this scan. |

## 3. Apparent white space (candidate novelty for JAM-DT-001)

The scan did **not** surface prior art that claims all of the following in
combination:

1. **Online optimization of the _dynamic set-point trajectory_** (ramp start
   times, ramp durations, and a deliberate transient hydrogen over/under-shoot
   "pulse") of a *running* gas-phase/slurry polyolefin reactor **during a grade
   change**, with the explicit objective of **minimizing the integrated mass of
   off-specification polymer** (not just settling time, and not steady-state
   set-point selection).
2. Use of the plant's own **hybrid mechanistic + learned-residual model** as the
   predictor inside that trajectory optimization, so the trajectory adapts as the
   residual model is recalibrated from LIMS.
3. A **prediction-interval ("confidence") gate**: the optimized moves are
   dispatched to APC automatically **only if** the model's 95 % prediction
   interval for the destination quality lies entirely inside the grade spec band;
   otherwise the plan is downgraded to operator-advisory. This ties automatic
   write-back to a quantified model-trust criterion.

Points (1)+(3) together — *minimum-off-spec transition trajectory with
prediction-interval-gated automatic APC dispatch* — is the core claim direction.

## 4. Risks / adjacent art to clear in a formal search

- Ethylene/propylene plant "grade transition optimization" dynamic-optimization
  papers (e.g. work by Flores-Tlacuahuac & Biegler on simultaneous dynamic
  optimization of polymerization grade transitions) — **this is the closest
  academic art**; the differentiator must be the hybrid-model-in-the-loop plus
  the confidence-gated dispatch, and the off-spec-mass objective formulation.
- MPC / economic-MPC patents that include set-point ramping.
- "Model confidence / trust region" gating in APC (some vendor patents exist for
  gain-uncertainty handling in MPC).

## 4a. Second disclosure — JAM-DT-002 (energy-economic multi-objective RTO)

Scan keywords: *multi-objective real-time optimization polymerization, energy
intensity attribution process control, utility cost soft sensor, Pareto set-point
selection reactor, economic MPC utilities polyolefin, alarm classification role
routing.*

Crowded art:

| Area | Representative prior art |
|------|--------------------------|
| Economic MPC / RTO with an energy cost term | AspenTech GDOT, Honeywell Profit Optimizer, large economic-MPC literature |
| Multi-objective / Pareto optimisation of chemical processes | Extensive academic work (NSGA-II on reactors, distillation); generally **offline design**, not online set-point cycles |
| Energy KPI / utility monitoring dashboards | Every plant-information vendor (AVEVA, AspenTech MTell, Seeq, TrendMiner) |
| Alarm rationalisation / prioritisation (ISA-18.2) | Honeywell, Yokogawa, PAS alarm-management suites |

Apparent white space for JAM-DT-002 (combination not found in this scan):

1. A **per-utility-carrier live intensity estimate** derived as a first-principles
   baseline scaled by *bounded, physically-named deviation factors* (super-heat,
   `ln(MI_ref/MI)` viscosity term, conversion deficit) — i.e. an energy soft
   sensor that needs no dedicated per-carrier meter model — feeding an
   **instantaneous saving attribution in two currencies** relative to the
   efficient-recipe baseline.
2. Using that live energy-cost term as one axis of an **online multi-objective
   (Pareto) set-point search** whose **knee point** is the default operator
   recommendation and whose weight vector is the market-facing tuning knob, with
   the **same model-confidence gate** as JAM-DT-001 governing automatic APC
   dispatch.
3. Binding the energy-give-away signal to a **domain-classified, role-routed,
   signature-de-duplicated, auto-resolving** notification addressed to
   operator / production-manager / CEO with impact + action + severity-scaled
   channel set.

Risks / adjacent art to clear: economic-MPC patents with utility terms; vendor
alarm-prioritisation patents; NSGA-II-for-process-control papers; "virtual energy
meter" / energy-disaggregation patents in the building-automation field (different
domain but semantically close on point 1).



1. Formal novelty + FTO search by patent counsel (focus on Flores-Tlacuahuac /
   Biegler grade-transition dynamic optimization and vendor economic-MPC).
2. Keep the module under trade-secret control (see `SECURITY_IP_ZONE.md`) until a
   provisional application is on file.
3. Collect plant data quantifying off-spec tonnes saved per transition to
   support the "unexpected results" argument.

## Sources

- [CN102609593B — Polypropylene melt index predicating method based on multiple priori knowledge mixed model](https://patents.google.com/patent/CN102609593B/en)
- [Hybrid modeling approach for polymer melt index prediction (J. Appl. Polym. Sci.)](https://onlinelibrary.wiley.com/doi/10.1002/app.52987)
- [Soft Sensor for Melt Index Prediction Based on Long Short-Term Memory Network (ScienceDirect)](https://www.sciencedirect.com/science/article/pii/S2405896322009582)
- [A soft sensor for industrial melt index prediction based on evolutionary extreme learning machine (ScienceDirect)](https://www.sciencedirect.com/science/article/abs/pii/S1004954116305067)
- [Clustering-Based Hybrid Soft Sensor for an Industrial Polypropylene Process with Grade Changeover Operation (Ind. Eng. Chem. Res.)](https://pubs.acs.org/doi/abs/10.1021/ie049803b)
- [A Hybrid Physics–Data Digital Twin for Industrial Batch Melt Crystallization (SSRN)](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=6555378)
- [Physics-informed neural networks for optimization of polymer reactor design (ScienceDirect)](https://www.sciencedirect.com/science/chapter/bookseries/abs/pii/B9780443152740500792)
- [Leveraging Physics-Informed Neural Networks for Faster and More Accurate Simulation of Gas-to-Liquid Operations and Design (OnePetro / ADIPEC 2024)](https://onepetro.org/SPEADIP/proceedings-abstract/24ADIP/24ADIP/D031S088R001/585285)
- [Development of an extruder based melt index soft sensor (ScienceDirect)](https://www.sciencedirect.com/science/article/pii/S147466701635368X)
