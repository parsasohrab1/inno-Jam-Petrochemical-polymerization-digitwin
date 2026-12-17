# Maturity assessment (evidence-based)

Say **maturity level 5** for the public-data benchmark path. Do not use technology-readiness labels in submissions.

## Level 5 — SRMG melt-index soft-sensor benchmark

Command: `python3 -m research.srmg_benchmark.run`  
Output: `research/srmg_benchmark/outputs/results.json`  
Data: official SRMG XLS (academic use only) via `data/srmg/DATA_MANIFEST.json` — downloaded on first run, not committed.

| Evidence | Module | Validated on |
|---|---|---|
| Rolling-origin MI3 soft sensors vs last-lab baseline | `research/srmg_benchmark/` | Liu, Gao & Chen (2013) public PE line, n=331 |
| Unit tests (synthetic only) | `tests/test_srmg_benchmark.py` | logic of baselines and shapes |

## Level 4 components — synthetic kinetics scaffold (not cited in the melt-index paper)

`src/jam_twin/` kinetic model, PLS sensor on synthetic kinetics, residual corrector, optimiser, and anomaly helper remain tested with `pytest` on **synthetic** data only. They support the SRS roadmap but are **not** the maturity level 5 claim for the melt-index resubmission.

## Not claimed

- Live Jam DCS / historian / LIMS integration  
- Closed-loop setpoint deployment  
- Client-confidential reactor data  