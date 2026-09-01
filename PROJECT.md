# Process Digital Twin — implementation guide

This repo contains the SRS (`README.md`) **and** a working reference
implementation of the platform: a mechanistic + hybrid polymerization twin, a
FastAPI service, a synthetic DCS feed, and a React dashboard.

```
.
├── README.md                     SRS v1.0 (unchanged requirements document)
├── PROJECT.md                    this file
├── docs/
│   ├── ARCHITECTURE.md           how the pieces fit together
│   ├── BENCHMARK.md              international benchmark + gaps closed
│   ├── PATENT_LANDSCAPE.md       prior-art scan for JAM-DT-001 / -002
│   ├── INVENTION_DISCLOSURE_JAM-DT-001.md   (confidential) grade transition
│   ├── INVENTION_DISCLOSURE_JAM-DT-002.md   (confidential) energy-economic MOO
│   └── SECURITY_IP_ZONE.md       how the sealed module works
├── backend/                      FastAPI + models + simulator + tests
│   ├── app/
│   │   ├── plant.py              units, grades, reactor parameters
│   │   ├── catalog.py            sensors, 3D equipment, energy carriers, market, CRM
│   │   ├── models/               mechanistic, soft_sensor, hybrid, anomaly
│   │   ├── services/             digital_twin, optimizer, simulator, scenarios,
│   │   │                         live_metrics, moo, advisor, notifications,
│   │   │                         energy attribution, market, commercial, sales, integrations
│   │   ├── security/ipvault.py   at-rest encryption for the IP zone
│   │   ├── proprietary/          SEALED module (JAM-DT-001) — ciphertext only
│   │   └── api/                  REST + WebSocket routes
│   ├── tools/ipvault.py          seal / unseal / status CLI
│   └── tests/
├── frontend/                     Vite + React + Recharts dashboard
└── docker-compose.yml            backend + dashboard, self-contained
```

## Requirements

* Python 3.10+ , Node 18+ (dev tested on 3.10 / Node 24)
* or Docker + Docker Compose

## Quick start (local)

```bash
# backend
python -m venv backend/.venv
backend/.venv/Scripts/python -m pip install -r backend/requirements-dev.txt   # (bin/python on macOS/Linux)
cd backend && .venv/Scripts/python -m uvicorn app.main:app --reload --port 8000
#   -> http://localhost:8000/docs   (OpenAPI)
#   -> the synthetic DCS feed + twin loop start automatically

# frontend (second terminal)
cd frontend && npm install && npm run dev
#   -> http://localhost:5173   (dashboard, proxies /api to :8000)
```

`make setup` then `make dev-backend` / `make dev-frontend` do the same.

## Quick start (Docker)

```bash
docker compose up --build -d
#   dashboard : http://localhost:8080
#   API       : http://localhost:8000/docs
```

## Enabling the protected grade-transition optimizer (JAM-DT-001)

The module `backend/app/proprietary/` ships as **ciphertext**. Without a key the
platform runs normally with that one capability disabled
(`/api/v1/transition/optimize` → HTTP 403; the dashboard shows a 🔒 panel).

Authorized personnel:

```bash
export DT_IPVAULT_KEY='<passphrase from the secret manager>'
cd backend && .venv/Scripts/python -m uvicorn app.main:app --reload
# or:  docker compose up  (compose passes DT_IPVAULT_KEY through)
```

See `docs/SECURITY_IP_ZONE.md` for the seal/unseal/rotate workflow.

## Tests & lint

```bash
cd backend && .venv/Scripts/python -m pytest -q        # 27 tests
cd backend && .venv/Scripts/python -m ruff check app tools tests
```

## What is implemented vs. the SRS

| SRS area | Status in this reference build |
|----------|-------------------------------|
| FR-1 data ingestion / validation | Synthetic OPC-UA-style tag feed + range/rate validation in the simulator; SQLite historian (`process_data`). Real OPC UA / Kafka are integration points. |
| FR-2 soft sensors | PLS soft sensor for MI + density, trained from the mechanistic model, scored R²/RMSE/MAPE (`/api/v1/models/{unit}/soft-sensor`). |
| FR-3 mechanistic model | Lumped CSTR: Arrhenius kinetics, catalyst deactivation, energy balance (BDF/RK45 ODE), method-of-moments → Mn/Mw/PDI, MI & density correlations, sampled MWD. |
| FR-4 hybrid model | Online learned-residual corrector (Ridge on LIMS residuals, EWMA fallback). |
| FR-5 real-time prediction / what-if | `/predict`, `/whatif`, twin loop every 2 s, configurable horizon. |
| FR-6 optimization | SLSQP + multi-start with operating & coolability constraints, move-suppression, economic term (`/optimize`). |
| FR-7 scenarios | Parallel scenario batch, persisted & ranked by impact (`/scenarios/batch`). |
| FR-8 anomaly detection | Isolation Forest on operating envelope; severity levels; event feed + ack. |
| FR-9 dashboard / reports | React dashboard (trends, KPIs, MWD, panels); `/reports/{unit}/quality` daily/weekly/monthly. |
| FR-10 security / audit | `audit_log` on every write; **encrypted-at-rest IP zone**; RBAC/LDAP + TLS are deployment concerns. |
| **JAM-DT-001** (beyond SRS) | Minimum-off-spec grade-transition trajectory optimizer with prediction-interval-gated APC dispatch — sealed module. |

### Platform layer added 2026-09 (beyond SRS — see `docs/BENCHMARK.md`)

Persian RTL dashboard with a 17-view sidebar, plus:

| Area | Endpoints (all under `/api/v1`) | UI view |
|------|--------------------------------|---------|
| Smart sensors as gauges (green/orange/red bands) | `GET /units/{u}/sensors`, `GET /sensors` | سنسورها |
| 3D heavy-duty machinery + health rollup | `GET /units/{u}/equipment`, `GET /equipment` | ماشین‌آلات سه‌بعدی |
| Live process-data groups | `GET /units/{u}/process-data` | داده‌های فرایندی |
| Real-time quality index + off-spec risk | `GET /units/{u}/quality-index`, `.../quality-forecast` | پیش‌بینی کیفیت / داشبورد |
| Energy monitoring + Rial/USD/% saving attribution + CO₂ | `GET /units/{u}/energy`, `GET /energy` | انرژی و صرفه‌جویی |
| Real-time monitoring / RTO overviews | `GET /units/{u}/monitoring`, `.../rto` | پایش بلادرنگ / بهینه‌سازی بلادرنگ |
| Multi-objective optimiser (Pareto + knee) | `POST /optimize/multiobjective` | بهینه‌ساز چندهدفه |
| Operational advisor + data-driven decisions | `GET /units/{u}/advisor`, `POST .../apply-recommendation` | تصمیم‌یار عملیاتی |
| Pre-execution scenario guard | `POST /units/{u}/scenario-guard` | شبیه‌ساز / دوقلوی دیجیتال |
| Fault classification + role-routed notifications | `GET /notifications`, `POST /notifications/{id}/dispatch` | اعلان‌ها |
| Market / IME (بورس کالا) feed + margins | `GET /market`, `GET /market/history/{grade}` | بازار و بورس |
| Inventory fill/drain advice | `GET /commercial/inventory`, `.../recommendations` | بازرگانی و انبار |
| Sales / CRM + add-customer scenario | `GET /sales/customers`, `POST /sales/customers/evaluate` | فروش و مشتریان |
| ERP / BPMS integration bus | `GET /integrations`, `POST /integrations/erp` (needs `X-API-Key`) | یکپارچه‌سازی ERP/BPMS |
| Data catalog + audit log | `GET /units/{u}/data-catalog`, `GET /audit` | داده و مدل‌ها |

Inbound integration auth: header `X-API-Key` (env `DT_INTEGRATION_API_KEY`,
default `jam-dt-dev-key`). Frontend needs a build (`npm run build`) for the
FastAPI `/app/` mount; `npm run dev` serves it with hot reload at `:5173/app/`.

Not in scope for this reference build: FMU/FMI export, MLflow registry, Kafka,
TimescaleDB, Active Directory, real OPC UA / MQTT ingestion — all external
integration points in `docs/ARCHITECTURE.md`.
