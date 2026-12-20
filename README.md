# APS Power — RMS & Inventory Management System (JREDA Operations)

A unified **Remote Monitoring System (RMS)** and **Inventory Management System (IMS)** built for **APS Power (Ranchi, Jharkhand)** to manage public-sector solar plant/grid installations (government schools, colleges, police stations, district courts, and government offices) under **JREDA** tenders.

> **Portfolio / Privacy Notice:** The sample dataset and offline dashboard snapshot included in this repository use **sanitized synthetic Jharkhand data**. No real credentials, private vendor pricing, or sensitive government site coordinates are stored in this repo.

---

## Key Capabilities

1. **Inventory Classification & Demand Analytics (`FSN × ABC × VED`)**
   - Automated **Fast / Slow / Non-moving (FSN)** tagging (`90 / 180 / 365` day configurable windows).
   - **ABC Pareto consumption-value** matrix cross-tabulated with **FSN** to surface dead capital (`N-A` / `N-B` items) while protecting `Vital` emergency insurance spares.
   - Stock aging buckets (`0–30d`, `31–90d`, `91–180d`, `181–365d`, `>365d`), **Days of Inventory on Hand (DOH)**, **Reorder Point (ROP)**, and suggested PO quantities respecting **MOQ**.
2. **Purchase Order (PO) Quantity Reconciliation**
   - Tracks `Ordered Qty` vs. `Accepted GRN Qty` vs. `Rejected Qty` vs. `Pending Qty`, `% Fulfilled`, and overdue PO alerts.
   - Over-receipt tolerance guard prevents accidental excess GRNs.
3. **Material-in-Motion & Append-Only Stock Ledger**
   - Tracks dispatches (Delivery Challans / e-Way Bill references) from **Ranchi Central Warehouse → District Hubs → Sites**.
   - Flags consignments stuck **In-Transit ≥ 7 days** and tracks short/damaged discrepancies.
4. **Remote Monitoring System (RMS) & Ooorja Rush Bridge**
   - Designed to wrap APS Power's existing monitoring portal **[Ooorja Rush](https://rush.ooorja.com/)** (*Resonant Electronics Pvt. Ltd.*):
     - **Tier 1 (Live API):** Authorized REST API client skeleton (credentials loaded solely from `.env`).
     - **Tier 2 (Dual CSV Bridge):**
     - **Telemetry CSV:** `POST /api/v1/rms/import/ooorja-csv` (idempotent generation import + QA rejection log).
     - **Issues / Faults CSV:** `POST /api/v1/rms/import/ooorja-issues-csv` (matches the exact real 11-column Ooorja Rush export: auto-skips Row 1 index `0..10`, parses `DD/MM/YYYY hh:mm AM/PM`, fixes `"OVER TEMPRATURE"` typos, collapses 30-min alarm bursts, excludes `MAINS OVER VOLTAGE` from equipment SLA penalty, links faults to suggested spare SKUs, and flags `closed` issues missing `Fixed By`/`Fixed At`).
     - **Manual Fallback:** Mobile-friendly endpoint for non-telemetered/offline sites (`POST /api/v1/rms/manual`).
   - Computes **kWh, Specific Yield (`kWh/kWp/day`), CUF %, PR Proxy %, and Uptime %** — **excluding utility grid outages** from APS Power's equipment-fault SLA.
5. **CMMS Fault Tickets & OEM Warranty RMA**
   - Rule-based fault evaluation (`INVERTER`, `BATTERY`, `WIRING`, `LOGGER_OFFLINE`, `GRID`).
   - Links spare-part consumption and serial swaps (`removed_serial → installed_serial`) directly to stock deduction and warranty eligibility flags.
6. **JREDA Compliance Export**
   - One-click **JREDA Monthly Report CSV** export via dashboard or `GET /api/v1/reports/jreda/monthly`.

---

## Project Structure

```text
.
├── docs/
│   ├── APS_Power_BRD.md                      # Business Requirements Document
│   ├── APS_Power_FRD.md                      # Functional Requirements Document
│   └── APS_Power_Tech_Stack_Recommendation.md# Full Stack & Ooorja Rush Strategy
├── infra/
│   ├── docker-compose.yml                    # Prod stack: TimescaleDB, Redis, FastAPI, Metabase
│   └── schema_timescaledb.sql                # PostgreSQL 16 + TimescaleDB hypertables & views
├── sql/
│   └── analytics_queries.sql                 # Portfolio SQL pack (CTEs, Window Functions, KPIs)
├── backend/
│   ├── app/
│   │   ├── adapters/ooorja_rush.py           # Ooorja Rush API client + idempotent CSV parser
│   │   ├── analytics/fsn_abc.py              # FSN, ABC, VED, Aging & Reorder Point engine
│   │   ├── analytics/solar_kpis.py           # CUF, Specific Yield, Uptime & Fault Rules
│   │   ├── models.py                         # SQLAlchemy 2.0 ORM models
│   │   ├── seed.py                           # Sanitized Jharkhand operational seed data
│   │   └── main.py                           # FastAPI REST API + dashboard hosting
│   ├── data/sample_ooorja_export.csv         # Sample Ooorja Rush CSV for import testing
│   ├── tests/test_core.py                    # Pytest suite
│   ├── requirements.txt
│   └── Dockerfile
├── frontend/
│   ├── index.html                            # Interactive Control Tower Dashboard
│   ├── styles.css
│   ├── app.js                                # Live API client + offline snapshot fallback
│   └── demo_data.js                          # Precomputed sanitized snapshot
├── scripts/
│   └── verify_and_generate_demo.py           # Zero-dependency test runner & snapshot builder
└── .env.example
```

---

## Quick Start

### 1. Instant Preview (No Install Needed)
Open [frontend/index.html](frontend/index.html) in your browser to explore all 6 views (Control Tower, FSN/ABC & Aging, Purchase Orders, Material in Motion, Solar RMS & Sites, Faults & Ooorja Sync) using the precomputed sanitized snapshot.

### 2. Run the Verification & Snapshot Script (Stdlib Python)
```powershell
python scripts/verify_and_generate_demo.py
```

### 3. Run the Full FastAPI Backend Locally (SQLite Mode)
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```
- **Interactive Dashboard:** `http://localhost:8000/`
- **Swagger / OpenAPI Docs:** `http://localhost:8000/docs`
- **Run Pytest:** `pytest`
- **Interactive Operational Modals:** `+ New PO`, `Record GRN` (with over-receipt guard), `+ Dispatch Challan` (blocks negative stock), `Confirm Receipt` (damaged/discrepancy handling), `+ Log Fault Ticket`, `Close Ticket` (spare deduction + serial swap), and `+ Manual Meter Read`.
- **Append-Only Stock Ledger & Audit Log:** View recent double-entry movements under **FSN / ABC & Aging** (`GET /api/v1/inventory/ledger`, `GET /api/v1/audit-logs`).
- **Test Ooorja CSV Imports:** Upload `backend/data/sample_ooorja_issues.csv` or `backend/data/sample_ooorja_export.csv` inside **Faults & Ooorja Sync**.

### 4. Production Deployment (PostgreSQL 16 + TimescaleDB + Metabase)
```powershell
copy .env.example .env
# Edit .env with strong DB password and authorized Ooorja Rush API keys
docker compose --env-file .env -f infra/docker-compose.yml up -d
```

---

## Tech Stack
- **Backend & Analytics:** Python 3.12+, FastAPI, SQLAlchemy 2.0, Pydantic v2, Celery/Redis (prod), OpenPyXL/CSV
- **Database:** SQLite (zero-setup local dev) → **PostgreSQL 16 + TimescaleDB** (production hypertables, compression & continuous aggregates)
- **Frontend:** Responsive HTML5/CSS3/JS Control Tower with inline SVG charts (Next.js 15 PWA target architecture documented in `docs/`)
- **BI & Reporting:** Metabase (OSS) + standalone PostgreSQL analytics pack (`sql/analytics_queries.sql`) + Jupyter case study (`notebooks/aps_power_analysis.ipynb`)
- **External RMS Integration:** Ooorja Rush (`rush.ooorja.com`) adapter (API + dual CSV bridges)

---

## Resume / Portfolio Highlights (Sanitized Demo)
- **Unified Data Architecture:** Modeled relational + time-series schema (**PostgreSQL + TimescaleDB**) integrating solar generation, fault tickets, POs, GRNs, Delivery Challans, and append-only stock ledgers across 12 Jharkhand districts and 30 public sites.
- **Inventory & Supply Chain Analytics:** Built automated **FSN / ABC / VED**, stock aging, **DOH**, **Reorder Point (ROP/MOQ)**, **Vendor OTIF Scorecard**, and **Tender Cost / kWp** engines protecting `Vital` emergency insurance spares from dead-stock flags.
- **Real-World Data Cleaning:** Engineered an idempotent **Ooorja Rush** issue CSV adapter handling Row 1 index headers (`0..10`), `DD/MM/YYYY hh:mm AM/PM` timestamps, typo normalization, 30-min alarm-burst collapsing, grid-outage SLA exclusions, and accountability-gap audits.
- **Security & Reporting:** Implemented salted `scrypt` + `HS256` JWT authentication with district-level RBAC scoping and one-click JREDA monthly CSV compliance exports.
