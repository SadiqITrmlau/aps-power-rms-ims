# APS Power — Tech Stack & Architecture Recommendation

**Project:** Remote Monitoring System (RMS) cum Inventory Management System (IMS)  
**Client:** APS Power, Ranchi (Jharkhand — JREDA Tender Operations)  
**Prepared For:** Data Analyst / Product & Engineering Implementation Team  
**Version:** 1.0  
**Date:** December 20, 2026  

---

## 1. Executive Recommendation Summary

Because you are approaching this as a **Data Analyst** building a dual-purpose system — **(1) real-time/near-real-time solar grid telemetry & fault tracking (RMS)** and **(2) tender-to-site inventory, material-in-motion, FSN classification, and PO quantity tracking (IMS)** — the best stack balances:

- **Strong Python analytics compatibility** (pandas, SQL, forecasting, anomaly detection).
- **Reliable time-series handling** for solar generation telemetry without paying for overly complex distributed infrastructure.
- **Strong relational integrity** for Purchase Orders, stock ledgers, Delivery Challans, GRNs, and serialized assets.
- **Offline resilience** for remote districts across Jharkhand with intermittent network connectivity.
- **Fast iteration & low total cost of ownership (TCO)** for a growing EPC/O&M company.

### Recommended Default Stack (Best Overall Balance)

| Layer | Primary Recommendation | Why It Fits APS Power |
| :--- | :--- | :--- |
| **IoT / Telemetry Ingestion** | **MQTT (EMQX / Eclipse Mosquitto)** + REST fallback (for OEM APIs & manual uploads) | Lightweight for 2G/3G/4G solar data loggers; supports QoS and buffered backfill after outages |
| **Backend & Analytics API** | **FastAPI (Python 3.12+)** + **Celery / APScheduler** (or Redis Queue) | Ideal for a Data Analyst; native SQL + pandas/Polars/scikit-learn integration; fast async APIs; automatic OpenAPI docs |
| **Operational + Time-Series DB** | **PostgreSQL 16 + TimescaleDB extension** | One database for both ACID inventory/PO ledgers **and** high-volume solar telemetry hypertables (huge operational win) |
| **Cache / Task Broker** | **Redis** | Alert deduplication, rate limiting, live dashboard caching, background job queue |
| **Frontend Web App & Field PWA** | **Next.js (React + TypeScript) + Tailwind CSS + shadcn/ui** | Clean operational console, responsive tables, and installable offline-first PWA for district technicians |
| **BI & Analytics Dashboards** | **Apache Superset** or **Metabase** (embedded/companion) + **Recharts / ECharts** in-app | Self-service SQL dashboards for FSN/ABC matrices, PO variance, CUF/PR trends, and JREDA SLA reports |
| **File & Media Storage** | **S3-compatible Object Storage** (Cloudflare R2 / AWS S3 / MinIO) | Stores GRN invoices, Delivery Challans, e-Way bills, fault photos, and JREDA compliance PDFs |
| **Notifications & Alerting** | **WhatsApp Business API** (Gupshup/Interakt/Twilio) + **SMS (MSG91)** + **Email (SES/SMTP)** | Critical in India: field technicians respond fastest on WhatsApp/SMS rather than email |
| **Auth & Security** | **JWT + RBAC** (via FastAPI or Keycloak/Supabase Auth) + TLS/HTTPS | Role- and district-level data scoping (HO vs District Store vs Field Engineer vs JREDA viewer) |
| **Deployment & Monitoring** | **Docker Compose** on Linux VPS (AWS Mumbai `ap-south-1` / DigitalOcean Bengaluru) + **Grafana/Prometheus/Sentry** | Low cost, India data residency, easy backups, simple ops for small team |

---

## 2. Three Stack Options Compared (Choose by Team Size & Timeline)

### Option A: **Rapid Data Analyst MVP Stack** (Fastest: 4–8 weeks)
Best if **you are building solo** to prove value quickly with APS Power leadership and immediately replace spreadsheets.

- **Database:** **Supabase (Managed PostgreSQL + Auth + Storage)** — enable TimescaleDB or standard monthly partitioning for telemetry.
- **ETL & Ingestion:** **Python scripts** (FastAPI webhook / scheduled cron pulling inverter OEM APIs or CSV/Excel uploads).
- **Analytics & FSN/PO Engine:** **SQL Views + dbt-core + Python (pandas / Polars)**.
- **Internal UI / App:** **Streamlit** (for analytics/FSN/RMS explorer) **OR** **Appsmith / Retool / Budibase** (for CRUD forms: POs, Challans, GRNs, Tickets).
- **BI & Executive Reports:** **Power BI** or **Metabase (Open Source)**.
- **Field Data Collection:** **AppSheet / Glide** or **Google Forms → Postgres sync** (Phase 0 only) before moving to a PWA.
- **Pros:** Minimal boilerplate, very fast delivery, SQL-first, tiny hosting bill.
- **Cons:** Limited offline-first field capability and complex multi-tenant workflows become harder to maintain past ~100–200 sites or ~15+ concurrent field users.

### Option B: **Recommended Production Stack** (Best Long-Term: 10–16 weeks)
Best for **full-scale APS Power operations** across all 24 Jharkhand districts, hundreds of solar sites, live IoT loggers, and automated inventory ledgering.

- **Stack:** `EMQX/Mosquitto (MQTT) → FastAPI (Python) + Celery → PostgreSQL + TimescaleDB + Redis → Next.js (TypeScript) PWA + ECharts → Metabase/Superset → S3/R2 → Docker (AWS ap-south-1)`
- **Pros:**
  - Single unified database (**PostgreSQL + TimescaleDB**) eliminates sync headaches between SQL inventory and NoSQL telemetry.
  - Python backend lets the Data Analyst directly productionize FSN, reorder point, PR degradation, and fault-anomaly logic without rewriting it in another language.
  - Next.js PWA gives technicians an offline queue (IndexedDB) for rural Jharkhand police stations/schools with weak signal.
  - Easy to scale to 1,000+ solar sites and millions of telemetry rows/month via TimescaleDB compression & continuous aggregates.
- **Cons:** Requires either a full-stack developer alongside the Data Analyst or strong full-stack skills.

### Option C: **Enterprise / High-Scale IoT Stack** (500–5,000+ sites with heavy streaming)
Only needed if APS Power expands beyond Jharkhand to multi-state utility-scale portfolios.

- **Ingestion:** **EMQX Cluster + Apache Kafka**
- **Stream Processing:** **Apache Flink / Spark Structured Streaming**
- **Data Store:** **PostgreSQL** (ERP/IMS) + **ClickHouse or TimescaleDB Multi-Node** (telemetry) + **MinIO/S3 Data Lake (Parquet)**
- **Backend:** **Go / Java Spring Boot** (core ERP/IMS) + **Python FastAPI** (analytics/ML microservice)
- **Mobile:** **Flutter** (native Android/iOS offline-first app with SQLite/Drift sync & QR/barcode scanning)
- **Pros:** Extreme throughput and strict separation of concerns.
- **Cons:** Over-engineered and expensive to maintain for a single-state tender business today.

---

## 3. Recommended High-Level System Architecture

```mermaid
flowchart LR
    subgraph Field["Public Sites & Existing RMS (24 Districts of Jharkhand)"]
        INV["Solar Inverters / PCUs / Batteries"]
        LOG["RMS Data Logger / IIoT Gateway\n(e.g., Resonant 4G / Modbus-RTU)"]
        OOORJA["Ooorja Rush Portal\n(rush.ooorja.com — Resonant Electronics)"]
        OEM["Additional Portal / OEM APIs (TBC)"]
        TECH["Field Technician (Mobile PWA / Offline Queue)"]
    end

    subgraph Warehouse["Supply Chain Nodes"]
        HO["Ranchi Central Warehouse"]
        HUB["District Hubs / Stores"]
        VEND["Vendors / Suppliers"]
    end

    subgraph Platform["APS Power RMS + IMS Platform (AWS Mumbai / Local Cloud)"]
        MQTT["MQTT Broker (EMQX / Mosquitto)"]
        API["Backend API (FastAPI + Python)"]
        WRK["Async Workers (Celery + Redis)\nAlerts | FSN | PR Calc | Reports"]
        DB[("PostgreSQL 16 + TimescaleDB\nRelational Ledger + Telemetry Hypertables")]
        OBJ[("Object Storage (S3 / R2)\nChallans, Invoices, Fault Photos")]
    end

    subgraph Users["Presentation & Analytics"]
        WEB["Next.js Web Console\nIMS, PO, Tickets, Admin"]
        BI["Metabase / Superset\nFSN, ABC, PO Variance, JREDA KPIs"]
        ALERT["WhatsApp / SMS / Email\nFault & Low-Stock Alerts"]
    end

    INV --> LOG
    LOG -->|"Current Path"| OOORJA
    LOG -.->|"Optional Future Direct MQTT/TLS"| MQTT
    OOORJA -->|"Authorized REST API / CSV Bridge"| WRK
    OEM -->|"REST Poll / CSV"| WRK
    TECH -->|"HTTPS + Offline Sync"| API
    HO & HUB & VEND -->|"Web/Mobile Actions"| WEB

    MQTT --> WRK
    WEB --> API
    API --> DB
    API --> OBJ
    WRK --> DB
    WRK --> ALERT
    DB --> BI
    DB --> API
```

---

## 4. Deep-Dive: Why Key Technology Choices Matter Here

### 4.1 Why PostgreSQL + TimescaleDB (instead of Postgres + InfluxDB / MongoDB)?
A classic mistake in combined RMS + IMS projects is running two completely separate database engines early on. With **TimescaleDB** inside PostgreSQL:
- You can run a **single SQL `JOIN`** between `telemetry_5min` (generation, faults) and `sites`, `tenders`, `districts`, `maintenance_tickets`, and `spare_parts_consumed`.
- **Continuous Aggregates** automatically pre-compute hourly, daily, and monthly site generation (`kWh`), `CUF`, and `PR` so JREDA monthly reports load in milliseconds.
- **Compression policies** shrink historical 5-minute solar telemetry by 85–95% while keeping it queryable.
- Strict **ACID transactions** prevent double-deduction of inventory or negative stock during concurrent Ranchi warehouse dispatches.

### 4.2 Why FastAPI (Python) Over Node.js or Java for a Data Analyst?
- Directly run **FSN (Fast/Slow/Non-moving)**, **ABC (value-based)**, **VED**, **Reorder Point (ROP)**, **Safety Stock**, and **Linear/Seasonal Solar Yield Anomaly** calculations inside the same language ecosystem (`pandas` / `Polars` / `NumPy` / `scikit-learn`).
- If you later add **ML-based inverter failure prediction** or **spare-part demand forecasting**, there is zero microservice rewrite required.

### 4.3 Integrating with Existing Portal: Ooorja Rush (`https://rush.ooorja.com/`)
APS Power currently fetches solar production and site monitoring data from **Ooorja Rush** (`https://rush.ooorja.com/`), part of the **Resonant Electronics Pvt. Ltd.** IIoT / solar RMS ecosystem (which typically pairs field Modbus-RTU 4G gateways with authenticated cloud dashboards and internal REST APIs under `/r_api/...`).

**Important Strategic Decision — Wrap & Integrate Before Replacing:**  
Do **not** attempt to rip out Ooorja Rush loggers in Phase 1 (which risks disrupting active JREDA monitoring). Instead, build a lightweight **Ooorja Rush Ingestion Adapter** with three practical tiers:

1. **Tier 1 — Authorized REST API Sync (Recommended Production Path):**  
   Request official API documentation, client credentials/token details, endpoint schemas, and rate limits from **Resonant Electronics** (vendor support / your account administrator). Poll site list, generation telemetry, inverter status, and alarm logs on a scheduled Celery job (e.g., every 15 min) using a mapping table (`ooorja_device_id ↔ aps_site_code`).
2. **Tier 2 — Scheduled CSV / Excel Export Bridge (Zero-Blocker Phase 1 Fallback):**  
   While awaiting vendor API keys, export daily/monthly generation and fault sheets from `rush.ooorja.com` and ingest them via an automated FastAPI upload screen (or watched S3/folder pipeline) that validates, deduplicates, and loads records into TimescaleDB.
3. **Tier 3 — Direct Edge Dual-Forwarding (Optional Future Independence):**  
   Only if future tenders deploy APS-managed gateways or Resonant supports custom forwarding endpoints, push telemetry directly to your MQTT broker (`EMQX`/`Mosquitto`) alongside any required JREDA/OEM portal.

> **Security & Compliance Note:** Always use authorized API credentials or official exports from `rush.ooorja.com`. Do not hardcode portal passwords in scripts or bypass authentication controls.

### 4.4 Handling Rural Jharkhand Connectivity & Real Hardware
- **Hardware Reality:** Public sites across Jharkhand may mix Ooorja/Resonant gateways with other inverter brands or offline legacy units. Keeping an **Ingestion Adapter Layer** ensures any second portal or hardware vendor maps cleanly to one canonical telemetry schema.
- **Offline Buffering:** Data loggers must buffer timestamped records locally when mobile signal drops and replay them chronologically upon reconnect. The ingestion service must be **idempotent** on `(site_id, device_id, recorded_at)` to prevent duplicate energy totals.
- **Technician App:** A **Progressive Web App (PWA)** built in Next.js using `IndexedDB` + background sync (or Flutter if barcode/NFC hardware integrations grow heavy) ensures technicians can log Delivery Challan receipt, fault closure photos, and spare consumption even without 4G at a remote school or police station.

### 4.5 Barcode / QR Code Tracking for High-Value Assets & Bulk Spares
- Use **QR codes** (printed via standard thermal label printer in Ranchi) scanned via the browser camera (`html5-qrcode` / Barcode Detection API) — no expensive dedicated scanner guns required.
- Tag **serialized assets** individually (PV modules, PCUs/inverters, battery banks, data loggers, net meters) and **bulk/fast-moving items** by SKU/bin (MC4 connectors, DC cables, fuses, lugs, earthing chemicals, nuts/bolts).

---

## 5. Essential Analytics & Data Engineering Stack

Since you are leading this as a Data Analyst:

| Task | Recommended Tool | Notes |
| :--- | :--- | :--- |
| **Data Modeling & Transformations** | **SQL + dbt-core** | Clean bronze (raw telemetry/ERP) → silver (validated/deduplicated) → gold (FSN, ABC, PR, SLA marts) |
| **Scheduling / ETL Pipelines** | **Celery Beat / Prefect / Dagster** | Start with Celery Beat or cron; add Prefect if OEM scrapers & tender imports grow complex |
| **FSN / ABC / PO Analytics** | **PostgreSQL Window Functions + Python (Polars/pandas)** | Nightly refresh of turnover ratio, days of inventory on hand (DOH), dead-stock aging |
| **BI & Executive Reporting** | **Metabase (OSS)** or **Apache Superset** | Share scheduled PDF/Excel JREDA compliance reports and interactive district drill-downs |
| **Data Quality Checks** | **Pydantic + Great Expectations / dbt tests** | Catch impossible telemetry spikes (e.g., negative kWh, flatline stuck readings, future timestamps) |

---

## 6. Estimated Infrastructure Sizing (Phase 1–2 Reference)

For ~100–500 solar sites reporting every 5–15 minutes + 25–100 internal/field users:
- **App + Worker + Broker Server:** 4 vCPU, 8–16 GB RAM, 80 GB SSD (e.g., AWS EC2 `t3.large` or equivalent VPS in Mumbai/Bengaluru region).
- **Database:** Managed PostgreSQL (or self-hosted on separate volume with daily automated off-site S3 snapshots), 4 vCPU, 8 GB RAM, 100–250 GB SSD (expandable with TimescaleDB compression).
- **Object Storage:** S3 / Cloudflare R2 (10–50 GB/month initially for challans, invoices, and site photos).
- **Backups:** Automated daily `pg_dump` + WAL archiving to encrypted object storage (30-day retention).
- **Security Baseline:** HTTPS everywhere, MQTT over TLS with per-device client credentials, daily DB backups, environment-variable secrets, audit logs on all stock/PO mutations.

*(Exact cloud/SMS/WhatsApp vendor pricing should be confirmed based on final site count, telemetry interval, and message volume.)*

---

## 7. Suggested Implementation Sequence

1. **Foundation & Master Data (Weeks 1–3):** Set up PostgreSQL + TimescaleDB, RBAC, Tenders, Districts, Sites, Asset Serials, SKU Master, Vendor Master, and Ranchi/District Warehouses.
2. **IMS Core & PO Tracking (Weeks 4–7):** Implement Purchase Orders, GRNs, Stock Ledger (append-only double-entry), Delivery Challans / Material-in-Motion, QR labeling, and FSN/ABC/ROP analytics.
3. **RMS Ingestion & Fault Engine (Weeks 8–12):** Connect MQTT/OEM API adapters, backfill handling, continuous aggregates (kWh, CUF, PR), fault detection rules, WhatsApp/SMS alerts, and CMMS ticketing linked to spare-part deduction.
4. **Dashboards, JREDA Reports & Field PWA (Weeks 13–16):** Offline-first technician PWA, Executive/Analyst BI dashboards, automated monthly JREDA compliance exports, UAT across 1–2 pilot districts, then full 24-district rollout.
