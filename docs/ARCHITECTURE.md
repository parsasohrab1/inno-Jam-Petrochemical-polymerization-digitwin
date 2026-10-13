# Architecture — reference implementation

```
                       ┌───────────────────────────── backend (FastAPI) ─────────────────────────────┐
  (synthetic)          │                                                                             │
  DCS / OPC UA ───────▶│  Simulator loop ──▶ DigitalTwinEngine ──▶ per-unit UnitTwin                 │
  Historian            │   (every 2 s)          │                     ├─ mechanistic model (ODE)      │
  LIMS  ──────────────▶│                        │                     ├─ PLS soft sensor             │
                       │                        │                     ├─ hybrid residual corrector   │
                       │                        │                     └─ Isolation-Forest anomaly    │
                       │                        ▼                                                    │
  APC  ◀───────────────│  optimizer (SLSQP)   SQLite  (process_data, quality_predictions,            │
      set-points       │  scenarios (parallel) audit_log, anomaly_events, scenarios, lab_results)    │
                       │  proprietary/ (SEALED): grade-transition trajectory optimizer JAM-DT-001    │
                       │                                                                             │
                       │  REST  /api/v1/*        WebSocket  /api/v1/ws/stream                         │
                       └──────────────┬───────────────────────────────┬──────────────────────────────┘
                                      │                               │
                             React dashboard (Vite)  ◀── snapshots / alerts (WS)
                             trends · KPIs · MWD · what-if sliders · optimize · transition · alerts
```

## Modules

| Layer | File(s) | Responsibility |
|-------|---------|----------------|
| Plant definition | `app/plant.py` | Units (HDPE-1/LLDPE-1/PP-1), grades, reactor kinetic + energy parameters, MV envelopes. |
| Mechanistic model | `app/models/mechanistic.py` | CSTR ODEs (monomer, active sites, temperature), moments → Mn/Mw/PDI, MI & density correlations, MWD sampling. |
| Soft sensor | `app/models/soft_sensor.py` | PLS regression MI/density from process variables; R²/RMSE/MAPE; joblib persistence. |
| Hybrid corrector | `app/models/hybrid.py` | Ring buffer of LIMS residuals → standardised Ridge (+ EWMA fallback). MI is corrected in **log space** (`MI_hybrid = MI_mech·exp(δ)`), density additively. |
| Anomaly | `app/models/anomaly.py` | Isolation Forest on the normal operating envelope; severity + feature contributions. |
| Twin engine | `app/services/digital_twin.py` | Holds live state + models per unit; `step`, `predict`, `what_if`, `observe_lab`, disturbances. |
| Optimizer | `app/services/optimizer.py` | Random search → Nelder-Mead → accurate refine (noise-robust), coolability penalty, move-suppression, economic margin. Takes the twin's **hybrid corrector** so LIMS calibration steers the set-points. |
| Simulator | `app/services/simulator.py` | Generates the plant signal + slow disturbances; drives the twin; persists; broadcasts. |
| Realtime | `app/services/realtime.py` | WebSocket connection manager / fan-out. |
| Security | `app/security/ipvault.py` | scrypt + AES-256-GCM envelope for the IP zone. |
| Protected IP | `app/proprietary/` | Loader (plaintext) + sealed `transition_optimizer` (ciphertext). |
| Quality control | `app/services/qc.py`, `app/grades.py` | Lots, SPC (I-MR + Western-Electric), FPY, COPQ, NCR/CAPA, improvement plan; 35-grade spec-sheet catalogue. |
| Ingestion | `app/ingestion/*` | OPC UA client (secure, multi-server, reconnecting), FR-1.5 tag validation with quality codes, DCS emulator + "true plant". |
| Validation / TRL | `app/validation/*`, `app/trl.py` | 23-check harness against the emulated environment; TRL 1-9 computed from its report. |
| API | `app/api/*` | `meta`, `predict`, `whatif`, `scenarios`, `optimize`, `transition`, `anomaly`, `data`, `ws`, `qc`, `quality`, `plant_ext`, `intelligence`, `business`, `integrations_api`, `benchmark`, `trl`. |

## Production integration points (not in this build)

| Concern | This build | Production |
|---------|-----------|-----------|
| Ingestion | in-proc synthetic feed **and** an OPC UA client (Basic256Sha256 Sign&Encrypt) validated against an emulated DCS; runs in shadow mode with `DT_INGEST_OPCUA_ENDPOINT` | real DCS gateway (Purdue 3.5) + MQTT/Sparkplug B → Kafka |
| Time-series store | SQLite | TimescaleDB / InfluxDB |
| Reference store | SQLite | PostgreSQL |
| Model registry | joblib files in `artifacts/` | MLflow / DVC |
| Co-simulation | native model | FMU/FMI export (FR-3.5) |
| AuthN/Z | audit log only | Active Directory / LDAP, RBAC, TLS 1.3 (FR-10) |
| Deploy | docker-compose | Kubernetes, one service per container (§7) |

## Validation environment (TRL 5)

```
 dcs-emulator process(es)                       backend / harness process
┌───────────────────────────────┐   OPC UA    ┌─────────────────────────────────────────┐
│ TruePlant (kinetic mismatch,  │ Basic256Sha │ IngestionService ─▶ TagValidator (FR-1.5)│
│ sensor + LIMS noise, faults)  │ 256 Sign&   │        │                                 │
│ asyncua Server  ◀─ sp_* write │ Encrypt     │        ├─▶ virtual MFR/density (hybrid)  │
└───────────────────────────────┘ ◀──────────▶│        └─▶ excursion / anomaly / data-   │
   x4 servers for the 5000-tag load test       │            quality alerts (latency logged)│
                                               │ Harness ─▶ validation_report.json ─▶ TRL │
                                               └─────────────────────────────────────────┘
```

The emulator keeps the *same reactor physics* but perturbed parameters, so the twin is
wrong in the way real models are wrong; the hybrid corrector + LIMS calibration is what
brings the closed loop back on-spec.
