# International benchmark — polymerization digital-twin / RTO platforms

_Compiled 2026-09-01. Positions the Jam Petrochemical Process Digital Twin against
the platforms named in the SRS §8 plus the wider APC/RTO field, records the gaps
that review surfaced, and states what this repository now implements to close
them._

This is an engineering comparison for internal roadmap use, based on public
product documentation and literature. It is not a procurement evaluation.

---

## 1. Reference platforms

| Platform | Core strength | Polyolefin-relevant capability |
|----------|---------------|--------------------------------|
| **AVEVA** Process Simulation / Predictive Analytics / PI System | First-principles dynamic simulation, FMI/FMU export, historian of record | Rigorous reactor models, offline grade studies; twin fed from PI |
| **AspenTech** Hybrid Models / DMC3 / GDOT | Hybrid (first-principles + ML) quality models, economic MPC, plant-wide RTO | Melt-index/density inferentials, closed-loop economic optimisation |
| **Honeywell** Forge / Profit Suite (Profit Controller, Profit Optimizer) | Predictive APC + embedded RTO, "digital twin of the process unit" | Layered APC with economic optimiser, alarm rationalisation |
| **Siemens** COMOS / gPROMS / Xcelerator | Asset lifecycle + equation-oriented process modelling | gPROMS FormulatedProducts / polymer kinetics, model-based design |
| **Cognite** Data Fusion | Industrial data model, contextualisation, hybrid AI, 3D | Contextualised P&ID/3D, data plumbing for twins |
| **Seeq** | Advanced trending / analytics on historian data | Fast soft-sensor prototyping, capsule-based batch/transition analysis |
| **Yokogawa** (incl. Shell collab.) | Autonomous control, industrial AI (FKDPP RL) | RL-based control demos on chemical units |
| **Emerson** DeltaV / Mimic | DCS-embedded simulation and APC | Operator training sims, embedded MPC |
| **dataPARC / TrendMiner / PARCview** | Lightweight plant analytics | Soft sensors, KPI dashboards |

---

## 2. Feature comparison

Legend: ● native / strong  ◐ partial or add-on  ○ not a focus

| Capability | AVEVA | AspenTech | Honeywell | Siemens | Cognite | Seeq | **Jam DT (this repo)** |
|---|:--:|:--:|:--:|:--:|:--:|:--:|:--:|
| Mechanistic polymerization kinetics | ● | ● | ◐ | ● | ○ | ○ | ● lumped ZN/metallocene, ODE (LSODA/BDF) |
| MWD / CCD prediction | ◐ | ◐ | ○ | ● | ○ | ○ | ● log-normal MWD curve + PDI |
| Hybrid mechanistic + ML residual | ◐ | ● | ◐ | ◐ | ◐ | ◐ | ● online residual corrector, LIMS-recalibrated |
| Soft sensors (MI, density, …) | ◐ | ● | ● | ◐ | ◐ | ● | ● PLS + metrics (R²/RMSE/MAPE) |
| Real-time quality forecast + off-spec **risk %** | ◐ | ◐ | ◐ | ○ | ○ | ◐ | ● probabilistic off-spec risk on dashboard |
| Setpoint RTO (quality + economics) | ◐ | ● | ● | ◐ | ○ | ○ | ● SLSQP + multi-start, econ margin |
| **Multi-objective** optimiser (quality/energy/throughput) w/ Pareto | ○ | ◐ | ◐ | ○ | ○ | ○ | ● Pareto front + knee + weighted optimum |
| Grade-transition trajectory optimisation | ◐ | ● (GDOT) | ◐ | ◐ | ○ | ○ | ● **JAM-DT-001** min-off-spec trajectory + PI-gated dispatch |
| What-if / pre-execution scenario guard | ● | ● | ◐ | ● | ○ | ◐ | ● twin what-if + GO/CAUTION/NO-GO guard |
| Anomaly detection | ◐ | ◐ | ● | ◐ | ● | ● | ● Isolation Forest w/ contributions |
| Energy monitoring w/ **Rial/USD/% saving attribution** | ◐ | ◐ | ◐ | ◐ | ◐ | ◐ | ● per-carrier saving vs baseline, live, dual-currency |
| Notification **routing by role + impact class** | ◐ | ◐ | ● (alarms) | ◐ | ◐ | ○ | ● operator/prod-mgr/CEO routing, dispatch queue |
| Commercial (inventory fill/drain advice) | ○ | ○ | ○ | ◐ | ○ | ○ | ● days-of-cover + margin-aware advice |
| Sales / CRM + add-customer feasibility scenario | ○ | ○ | ○ | ○ | ○ | ○ | ● capacity + margin uplift evaluation |
| Market / exchange feed (IME بورس کالا) + margin | ○ | ○ | ○ | ○ | ○ | ○ | ● synthetic IME feed, feedstock, live margin |
| 3D equipment view | ◐ | ○ | ◐ | ● | ● | ○ | ● three.js line-of-equipment, health-coloured |
| Operator decision-support / advisor | ◐ | ◐ | ● | ◐ | ◐ | ◐ | ● ranked recommendations + data-driven decisions |
| ERP / BPMS integration bus | ◐ (via PI) | ◐ | ◐ | ● | ● | ◐ | ● generic entity/verb bus, API-key inbound |
| On-prem, source-available, no per-tag licence | ○ | ○ | ○ | ○ | ○ | ○ | ● |
| RL / autonomous closed-loop control | ○ | ◐ | ◐ | ○ | ○ | ○ | ○ (advisory RTO only — deliberate) |
| OPC UA / MQTT-Sparkplug ingestion | ● | ● | ● | ● | ● | ◐ | ◐ interface defined, simulator stands in |
| FMI/FMU co-simulation export | ● | ● | ◐ | ● | ○ | ○ | ○ (SRS FR-3.5, roadmap) |

---

## 3. Gaps this review surfaced — and status

| # | Gap vs. best-in-class | Action taken |
|---|---|---|
| G1 | No **multi-objective** view — only single weighted RTO objective | Added `services/moo.py`: Pareto front + knee + weighted optimum over quality/energy/throughput/move; UI tab «بهینه‌ساز چندهدفه» |
| G2 | Energy tracked but **no economic attribution** of savings | Added `live_metrics.energy_report`: per-carrier live intensity vs unit baseline → USD & IRR saving per hour/day/year and % + CO₂ |
| G3 | Anomalies raised but **not classified or routed** to a responsible role | Added `services/notifications.py`: domain + severity classification, routing to operator / production-manager / CEO / maintenance / commercial, dispatch queue with channel intent |
| G4 | No **pre-execution safety check** for operator moves | Added `advisor.scenario_guard`: twin what-if + coolability + spec checks → GO / CAUTION / NO-GO |
| G5 | Quality shown as point value, **no probabilistic off-spec risk** | Added off-spec risk (Gaussian tail on model+measurement dispersion) to quality index + forecast |
| G6 | No **operator decision-support** layer tying signals to actions | Added `services/advisor.py`: ranked recommendations with machine-actionable payloads + "data-driven decisions" |
| G7 | Business context (inventory, sales, market) **absent** | Added `commercial`, `sales`, `market` services + tabs; production rate drives inventory, margin drives advice |
| G8 | No **ERP/BPMS** connectivity | Added `services/integrations.py` + `/integrations/*`: generic bus, ERP production-order → grade apply, BPMS approval callbacks |
| G9 | No **3D** representation of the line | Added `Machinery3D.jsx` (three.js) + `/equipment` layout & health rollup |
| G10 | English-only UI | Full Persian RTL rewrite with sidebar navigation (17 views) |
| G11 | Sensors listed as tags, not **instrument gauges with alarm bands** | Added sensor registry with green/orange/red bands + SVG `Gauge`; recommended new quality sensors (online GPC/NIR, bulk density, XRF ash, gel scanner, dryer moisture) flagged |

## 4. Deliberately *not* matched

- **Autonomous closed-loop RL control** (Yokogawa/Shell FKDPP): out of scope for a
  safety-conscious first deployment; RTO stays advisory with a confidence gate.
- **Per-tag-licensed historian at 5000 tags/1 s**: the platform defines the OPC UA /
  MQTT contract but ships a simulator; a production historian binding is a
  deployment task, not a product gap.
- **FMI/FMU export** (SRS FR-3.5, "مطلوب"): on the roadmap, not blocking.

## 5. Sources

- AspenTech Hybrid Models / GDOT product pages and white papers
- Honeywell Profit Suite / Forge documentation
- AVEVA Process Simulation & PI System documentation
- Siemens gPROMS / COMOS documentation
- Cognite Data Fusion documentation
- Seeq product documentation
- Yokogawa–Shell autonomous control (FKDPP reinforcement learning) press material
- Flores-Tlacuahuac & Biegler, "Simultaneous dynamic optimization of grade
  transitions" (*Ind. Eng. Chem. Res.*)
