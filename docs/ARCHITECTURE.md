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
| Hybrid corrector | `app/models/hybrid.py` | Ring buffer of LIMS residuals → Ridge model (+ EWMA fallback); `y_hybrid = y_mech + residual`. |
| Anomaly | `app/models/anomaly.py` | Isolation Forest on the normal operating envelope; severity + feature contributions. |
| Twin engine | `app/services/digital_twin.py` | Holds live state + models per unit; `step`, `predict`, `what_if`, `observe_lab`, disturbances. |
| Optimizer | `app/services/optimizer.py` | SLSQP + multistart, coolability constraint, move-suppression, economic margin. |
| Simulator | `app/services/simulator.py` | Generates the plant signal + slow disturbances; drives the twin; persists; broadcasts. |
| Realtime | `app/services/realtime.py` | WebSocket connection manager / fan-out. |
| Security | `app/security/ipvault.py` | scrypt + AES-256-GCM envelope for the IP zone. |
| Protected IP | `app/proprietary/` | Loader (plaintext) + sealed `transition_optimizer` (ciphertext). |
| API | `app/api/*` | `meta`, `predict`, `whatif`, `scenarios`, `optimize`, `transition`, `anomaly`, `data`, `ws`. |

## Production integration points (not in this build)

| Concern | This build | Production |
|---------|-----------|-----------|
| Ingestion | in-proc synthetic feed | OPC UA (Sign & Encrypt) + MQTT/Sparkplug B → Kafka |
| Time-series store | SQLite | TimescaleDB / InfluxDB |
| Reference store | SQLite | PostgreSQL |
| Model registry | joblib files in `artifacts/` | MLflow / DVC |
| Co-simulation | native model | FMU/FMI export (FR-3.5) |
| AuthN/Z | audit log only | Active Directory / LDAP, RBAC, TLS 1.3 (FR-10) |
| Deploy | docker-compose | Kubernetes, one service per container (§7) |
