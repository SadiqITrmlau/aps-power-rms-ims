# Business Requirements Document (BRD)

## Remote Monitoring System (RMS) cum Inventory Management System (IMS) for APS Power

| Metadata | Details |
| :--- | :--- |
| **Document ID** | `APS-BRD-2026-001` |
| **Version** | 1.0 (Draft for Stakeholder Sign-Off) |
| **Date** | December 20, 2026 |
| **Client Organization** | APS Power, Ranchi, Jharkhand, India |
| **Regulatory / Tender Body** | Jharkhand Renewable Energy Development Agency (JREDA) |
| **Prepared By** | Business Analyst & Data Analytics Lead |
| **Document Status** | Pending Discovery Validation with APS Power Operations |

> [!NOTE]
> Quantitative targets marked `[TBC]` (To Be Confirmed) represent industry benchmarks or placeholders that must be formally ratified with APS Power leadership and cross-checked against specific JREDA tender agreements/CMC SLAs during project kickoff.

---

## 1. Executive Summary

APS Power, headquartered in Ranchi, executes government tender-allocated solar grid and solar power plant installations across public institutions in Jharkhand under **JREDA** (including government schools, colleges, police stations, district courts, and government offices). Beyond EPC (Engineering, Procurement, and Construction) commissioning, APS Power holds ongoing **Operation & Maintenance (O&M) / Comprehensive Maintenance Contract (CMC)** obligations requiring reliable power generation, timely fault resolution, and full accountability over spare parts and raw materials.

Currently, solar production and site health are viewed through external monitoring portal(s) — specifically **Ooorja Rush** (`https://rush.ooorja.com/`, operated by Resonant Electronics Pvt. Ltd.) — while operational data across procurement, warehouse inventory, inter-district material dispatch, and maintenance faults tends to be fragmented across spreadsheets, WhatsApp messages, vendor invoices, and paper Delivery Challans. This fragmentation causes stockouts of fast-moving spares, capital lock-up in slow-/non-moving items, untracked materials in transit, delayed correlation between generation drops and maintenance/spares, and high manual effort when compiling JREDA compliance reports.

This BRD defines the business case, objectives, scope, stakeholder needs, processes, high-level business requirements, risks, and success criteria for an integrated **Remote Monitoring System (RMS) cum Inventory Management System (IMS)** that gives APS Power end-to-end visibility—from **Purchase Order creation in Ranchi** to **raw material in motion**, **site-level installation**, **live solar power generation**, and **fault-to-resolution spare consumption**.

---

## 2. Business Background & Organizational Context

- **Company Profile:** APS Power (Ranchi, Jharkhand) — Solar EPC & O&M contractor executing JREDA-allocated public-sector solar plant/grid projects across Jharkhand's 24 districts.
- **Site Categories Covered:**
  - Government Schools & Residential Schools
  - Government Colleges & Educational Institutions
  - Police Stations & Outposts
  - District Courts & Judicial Complexes
  - District/Block/State Government Offices
- **Operating Model:**
  1. **Tender Allocation & Survey:** JREDA awards district/lot-wise tenders with defined kWp capacities, technical specifications, timelines, and CMC/SLA terms.
  2. **Procurement & Central Warehousing:** APS Power raises Purchase Orders (POs) to OEMs/vendors; goods arrive at the Ranchi central warehouse (or occasionally direct-to-district hubs).
  3. **Dispatch & Installation (Material-in-Motion):** Raw materials (serialized major equipment + bulk BOS/consumables) are moved from Ranchi → district staging points/vehicles → public site locations.
  4. **Commissioning & Asset Handover:** Plants are installed, commissioned, inspected, and linked to asset serial numbers and RMS loggers.
  5. **O&M, Power Monitoring & Fault Response:** APS Power continuously monitors generation (kWh), diagnoses failures/underperformance, dispatches technicians with replacement spares, and submits periodic performance/uptime reports to JREDA.

---

## 3. Business Problem Statement

| # | Pain Point | Business Impact |
| :--- | :--- | :--- |
| P1 | **No centralized tracking of fast- vs slow-/non-moving items (FSN)** | Frequent stockouts of critical spares (MC4 connectors, fuses, surge protectors, cables, breakers) delay site repairs, while excess slow-moving stock ties up working capital and occupies Ranchi warehouse space. |
| P2 | **Poor Purchase Order (PO) quantity & fulfillment visibility** | Difficulty reconciling PO Ordered Qty vs. Partially Received Qty (GRN) vs. Pending Qty vs. Vendor Invoiced Qty leads to duplicate orders, missed delivery SLAs, or billing mismatches. |
| P3 | **Untracked "raw materials in motion"** | Limited real-time accountability for items dispatched from Ranchi to district hubs/vehicles/sites increases risk of misplacement, pilferage, delayed site handovers, and untracked unreturned surplus material. |
| P4 | **Disconnected monitoring portal(s) & site operations** | Generation/fault data sits inside external portal(s) like **Ooorja Rush** (`rush.ooorja.com`), isolated from tender masters, site maintenance tickets, and spare-part inventory—making unified KPIs (CUF/PR, fault-to-spare linkage) manual. |
| P5 | **Reactive fault & failure handling** | Faults at remote schools, police stations, or courts often go unnoticed until a site official complains, increasing downtime (MTTR) and risking JREDA SLA penalties or payment retention. |
| P6 | **Disconnected maintenance & inventory records** | Spares taken by technicians for fault repairs are not automatically linked to site IDs, ticket IDs, asset warranties, or stock ledgers—distorting per-site/per-tender profitability and true consumption rates. |
| P7 | **High manual reporting burden for JREDA** | Compiling monthly district-wise generation, uptime, fault logs, and CMC compliance reports from disparate sources consumes significant analyst/admin hours and is prone to errors. |

---

## 4. Business Objectives & Success Metrics (KPIs)

| Objective ID | Business Objective | Primary KPI(s) | Baseline | Target (`[TBC]`) |
| :--- | :--- | :--- | :--- | :--- |
| **BO-1** | Optimize inventory health & working capital | Inventory Turnover Ratio; % Dead/Non-moving Stock Value; Stockout Incidents for Vital/Fast items | Manual / Unmeasured | ≥ 20% reduction in dead stock; ≥ 95% availability for V/F items |
| **BO-2** | Establish 100% PO quantity & vendor accountability | PO Quantity Variance (`Ordered - Received - Cancelled`); On-Time In-Full (OTIF) Vendor Delivery % | Spreadsheets | 100% POs tracked digitally; ≥ 90% OTIF visibility |
| **BO-3** | Achieve full material-in-motion traceability | % Dispatches reconciled (Dispatched vs. Site Received vs. Returned); Transit Aging (> 7 days) | Paper Challans | 100% digital Gate Pass/Challan tracking; < 1% unexplained variance |
| **BO-4** | Maximize solar fleet uptime & energy yield | Plant Availability / Uptime (%); Fleet CUF (%); Performance Ratio (PR %); Silent-Site Detection Time | Ad-hoc / Complaint-driven | ≥ 98% uptime (or per JREDA SLA); detection within 1–2 hrs of outage (connected sites) |
| **BO-5** | Accelerate fault resolution & warranty recovery | Mean Time To Acknowledge (MTTA); Mean Time To Repair (MTTR); % Faults under OEM warranty claimed | Unmeasured | ≥ 30% reduction in MTTR; 100% warranty-eligible serials flagged |
| **BO-6** | Automate analytics & JREDA compliance reporting | Time to generate monthly district/tender report; % Reports submitted on time | Several days manual work | < 1 hour (automated export); 100% on-time submission |

---

## 5. Stakeholder Analysis

| Stakeholder Role | Key Interests & Needs | Level of Influence | Primary System Usage |
| :--- | :--- | :--- | :--- |
| **Managing Director / Promoter (APS Power)** | Cash flow, working capital, tender profitability, JREDA SLA compliance, theft/loss prevention, fleet health | High | Executive dashboards, approvals, financial/risk summaries |
| **Data Analyst / RMS-IMS Owner** | Clean unified dataset, FSN/ABC classification, PO variance, CUF/PR analytics, anomaly detection, automated reports | High | Analytics dashboards, SQL/BI layer, data quality monitoring |
| **Procurement Manager** | Requisition approvals, vendor comparison, PO quantity tracking, partial receipts, lead times, reorder triggers | High | PO module, vendor scorecards, reorder alerts |
| **Central Warehouse Manager (Ranchi)** | Accurate stock ledger, GRN entry, QR tagging, bin locations, picking/packing, Gate Pass & Challan dispatch | High | IMS core, GRN, dispatch, cycle count, returns |
| **District Hub / Store Coordinator** | Receiving goods in transit, confirming site transfers, tracking local buffer spares, returning defective items | Medium | Transfer receipt, local stock view, return challans |
| **O&M / Service Manager** | Fleet fault queue, SLA countdowns, technician dispatch, preventive maintenance (PM) planning, warranty claims | High | RMS live map, fault alerts, CMMS ticketing, technician workload |
| **Field Technicians / Site Engineers** | Clear job tickets, simple mobile checklist, photo/GPS evidence, fast spare request/consumption, offline support | Medium | Offline-capable Mobile PWA (tickets, receipts, meter fallback) |
| **Finance & Accounts Team** | Three-way matching (PO vs. GRN vs. Invoice), e-Way bill / Challan records, inventory valuation, tender cost attribution | Medium | Read/export PO, GRN, stock valuation, site cost reports |
| **JREDA Nodal Officers / Client Auditors** *(External)* | Verified generation logs, uptime %, fault resolution proof, site compliance certificates | High (External) | Read-only portal or scheduled PDF/Excel compliance reports |
| **Site Custodian (School Principal / SHO / Court Admin)** *(External)* | Knowing system works, easy way to report local issues | Low | Optional QR/helpline fault submission (no full login needed) |

### High-Level RACI Summary (Core Processes)

| Process | MD/Mgmt | Data Analyst | Procurement | Ranchi Store | O&M Mgr | Field Tech | Finance |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| PO Creation & Approval | A | I | R | C | C | I | C |
| GRN & Warehouse Put-Away | I | I | C | R/A | I | I | C |
| Material-in-Motion Dispatch & Receipt | I | I | I | R | C | R (Site) | I |
| FSN / ABC / Reorder Analysis | I | R | A | C | C | I | I |
| Live RMS Monitoring & Fault Triage | I | C | I | I | R/A | I | I |
| Fault Repair & Spare Consumption | I | I | I | C | A | R | I |
| JREDA Monthly SLA Reporting | A | R | I | I | C | I | I |

*(R = Responsible, A = Accountable, C = Consulted, I = Informed)*

---

## 6. Project Scope

### 6.1 In-Scope
1. **Master Data Governance:** Tenders/lots, Jharkhand districts/blocks, public site registry (GPS, capacity kWp, site type, custodian contact), vendor master, SKU/material catalog (serialized & bulk), warehouse/hub/vehicle locations, BOM templates per plant size.
2. **Procurement & PO Quantity Tracking:** Purchase requisitions, PO lifecycle, vendor delivery schedules, partial/full Goods Receipt Notes (GRN), PO vs. GRN vs. Pending vs. Cancelled quantity reconciliation, invoice/e-Way bill reference linkage, vendor lead-time tracking.
3. **Inventory & Material-in-Motion Management:** Multi-location stock ledger (Ranchi Central Store → District Hubs / Transit Vehicles → Sites → Defective/RMA Quarantine), Gate Pass / Delivery Challan generation, dispatch-in-transit aging, partial/damaged receipt handling, site-to-site transfers, surplus material returns, physical cycle counting & adjustments.
4. **Inventory Analytics (Data Analyst Core):** Automated **FSN** (Fast/Slow/Non-moving), **ABC** (value), **VED** (criticality) classification, aging/dead-stock analysis, Reorder Point (ROP) & Safety Stock alerts, stockout risk dashboard, tender/district consumption heatmaps.
5. **Remote Monitoring System (RMS):** Automated ingestion of solar telemetry via MQTT/REST/OEM APIs (with manual fallback entry for non-connected sites), tracking kW/kWh, CUF, PR, voltage/current/grid status, battery SoC (for hybrid/off-grid sites), logger heartbeat/offline detection.
6. **Fault Tracking & Maintenance (CMMS):** Automated rule-based fault/anomaly alerting (zero generation, low PR, inverter fault codes, grid outage vs. equipment failure, offline logger), SLA tracking, ticket assignment, WhatsApp/SMS/email alerts, preventive maintenance schedules, technician mobile closure with GPS & photo proof, **mandatory linkage of spare-part consumption to tickets and inventory deduction**, OEM warranty/RMA tracking.
7. **Reporting & Dashboards:** Executive KPI cockpit, district/site map view, Data Analyst BI suite, automated JREDA monthly/quarterly compliance packs (PDF/Excel/CSV).

### 6.2 Out-of-Scope (Phase 1)
- Full statutory accounting / GST filing / payroll ERP (system exports clean data to Tally/Zoho Books instead of replacing them).
- Automated online banking payments to vendors.
- Custom hardware design or manufacturing of solar data loggers (platform integrates with existing/procured loggers and OEM APIs).
- Bidding/e-Tendering portal automation on JREDA/GeM websites.
- AI predictive maintenance (deferred to Phase 3 once 6–12 months of clean telemetry & failure history exist).
- End-consumer electricity billing / net-metering utility settlement software.

### 6.3 Phased Rollout Roadmap

```mermaid
flowchart LR
    P1["Phase 1: Foundation & IMS/PO\n(Months 1-2)\nMaster Data, PO Tracking, GRN,\nChallan/Transit, FSN/ABC"]
    P2["Phase 2: RMS & Fault Engine\n(Months 2-4)\nTelemetry Ingestion, Fault Rules,\nAlerts, CMMS Tickets, Spare Sync"]
    P3["Phase 3: Field PWA & JREDA Pilot\n(Month 4-5)\nOffline Mobile App, Pilot in\n2-3 Districts, UAT & Training"]
    P4["Phase 4: Statewide Rollout & ML\n(Month 6+)\nAll 24 Districts, OEM Warranty,\nDemand Forecasting & Anomaly ML"]

    P1 --> P2 --> P3 --> P4
```

---

## 7. High-Level Business Requirements (BR Catalogue)

Priority follows **MoSCoW** (`Must`, `Should`, `Could`).

| BR ID | Category | Business Requirement Statement | Priority | Business Rationale |
| :--- | :--- | :--- | :--- | :--- |
| **BR-01** | Master Data | The business must maintain a single source of truth for all JREDA tenders, districts, public institution sites, plant capacities (kWp), BOMs, SKUs, serialized equipment, vendors, and storage locations. | Must | Eliminates duplicate site names, SKU mismatches, and unlinked assets across sheets. |
| **BR-02** | Procurement / PO | The business must track Purchase Order quantities end-to-end—Ordered, Partially/Fully Received (GRN), Rejected, Cancelled, and Balance Pending—across all vendors and tenders. | Must | Prevents duplicate ordering, tracks vendor delays, and simplifies accounts reconciliation. |
| **BR-03** | Material-in-Motion | Every movement of raw materials (Ranchi → District Hub → Transit Vehicle → Site, Site → Site, or Site → Defective/Return) must be recorded via a digital Challan/Gate Pass with dispatch and receipt confirmation. | Must | Stops material loss/pilferage and tracks stranded stock across districts. |
| **BR-04** | Serial & Warranty | High-value equipment (PV modules, inverters/PCUs, batteries, data loggers, net meters) must be tracked by unique serial number with purchase date, warranty expiry, installed site, and RMA status. | Must | Ensures warranty claims are filed before expiry and prevents asset swapping. |
| **BR-05** | FSN / ABC / VED | The system must automatically classify all SKUs into Fast-moving, Slow-moving, and Non-moving (FSN) tiers, alongside ABC (consumption value) and VED (operational criticality), using configurable lookback windows. | Must | Core Data Analyst objective: prevent stockouts of fast/vital items and liquidate slow/dead stock. |
| **BR-06** | Replenishment | The system must flag SKUs breaching Reorder Points or Safety Stock levels and recommend PO quantities considering vendor lead time and historical site consumption. | Should | Moves procurement from reactive emergency buying to planned purchasing. |
| **BR-07** | Cycle Count & Audit | Warehouse managers must be able to perform periodic physical stock counts, log variances with reason codes, and require management approval before adjusting stock balances. | Must | Ensures digital inventory stays faithful to physical Ranchi/hub warehouse shelves. |
| **BR-08** | RMS Telemetry | The system must ingest, normalize, and store time-series power generation and health telemetry from heterogeneous solar sites across Jharkhand, including offline data backfill and manual entry fallback. | Must | Unified monitoring across mixed inverter/logger vendors and patchy rural networks. |
| **BR-09** | Energy Analytics | The system must compute site-, institution-type-, district-, and tender-level KPIs including kWh generated, Specific Yield (kWh/kWp/day), CUF %, PR %, and actual-vs-expected variance. | Must | Required to detect underperforming plants and satisfy JREDA performance audits. |
| **BR-10** | Fault Detection | The system must automatically detect and classify site issues (equipment faults, zero generation during daylight, low PR, battery low voltage, grid outages, communication offline) and trigger tiered alerts (WhatsApp/SMS/Email). | Must | Reduces silent downtime and shifts O&M from complaint-driven to proactive. |
| **BR-11** | CMMS & Spare Link | Every fault/preventive maintenance ticket must track SLA timers, assigned technician, root cause, resolution proof (photo/GPS), and directly issue/deduct consumed spare parts from inventory to the specific site/tender. | Must | Connects operational maintenance directly to stock accuracy and site cost tracking. |
| **BR-12** | Field Offline Ops | Field technicians must be able to confirm material receipts, log manual meter readings, and update/close fault tickets from mobile devices even with intermittent or no internet connectivity. | Should | Rural Jharkhand districts (schools, police stations) often have weak 3G/4G signal. |
| **BR-13** | Compliance Reports | The system must generate standardized, auditable monthly/quarterly reports for JREDA (generation, uptime %, fault logs, MTTR) and internal finance (PO variance, stock valuation, site cost). | Must | Slashes manual reporting time and improves tender audit readiness. |
| **BR-14** | Access & Governance | Access to financial values, PO approvals, stock adjustments, and district/tender data must be controlled by Role-Based Access Control (RBAC) with an immutable audit trail. | Must | Protects sensitive pricing/tender data and ensures accountability for every change. |
| **BR-15** | External Fault Intake | Site custodians (e.g., school principal, police station officer) should be able to report visible faults via a simple QR-code form or WhatsApp intake linked to the site ID without full system credentials. | Could | Captures non-telemetered issues (e.g., physical damage, theft, dirty panels) quickly. |

---

## 8. Key Business Process Flows (To-Be)

### 8.1 End-to-End Material-in-Motion & PO Flow

```mermaid
flowchart TD
    A["Low Stock / Tender BOM Need"] --> B["Purchase Requisition & Approval"]
    B --> C["Create PO to Vendor\n(Ordered Qty & Tender Ref)"]
    C --> D["Material Arrives at Ranchi Warehouse"]
    D --> E["GRN Inspection\n(Accepted / Rejected / Balance PO Pending)"]
    E --> F["Stock Ledger Updated & QR Labels Applied"]
    F --> G{"Dispatch Destination?"}
    G -->|"District Buffer"| H["Digital Delivery Challan\n(Status: In Transit)"]
    G -->|"Direct to Site"| H
    H --> I["Hub / Field Tech Receives & Scans\n(Verify Qty / Log Damage)"]
    I --> J{"Installed / Used or Surplus?"}
    J -->|"Installed / Used on Site"| K["Asset Linked to Site ID &\nStock Deducted to Tender Cost"]
    J -->|"Surplus / Defective"| L["Return Challan → Ranchi Store\n(Good Stock or RMA Quarantine)"]
```

### 8.2 Fault-to-Resolution & Spare Consumption Flow

```mermaid
sequenceDiagram
    participant Site as Solar Plant / Logger
    participant RMS as RMS Engine
    participant OM as O&M Manager
    participant Tech as Field Technician (PWA)
    participant IMS as Inventory Ledger

    Site->>RMS: Telemetry / Fault Code / Heartbeat Miss
    RMS->>RMS: Validate & Suppress Noise (Debouncing)
    RMS-->>OM: Auto-Create Fault Ticket + WhatsApp/SMS Alert (SLA starts)
    OM->>Tech: Assign Ticket + Site GPS + History
    Tech->>IMS: Request Required Spare(s) (if needed)
    IMS-->>Tech: Issue Spare via Gate Pass (Reserved -> In Transit)
    Tech->>Site: Visit Site, Repair, Capture Photo/GPS & Old Serial
    Tech->>IMS: Confirm Spare Installed + Return Defective Serial (RMA)
    IMS->>IMS: Deduct Stock, Update Site Asset Map & Tender Cost
    Tech->>RMS: Close Ticket (Root Cause Code + Verification)
    RMS->>OM: SLA Met / Verify Generation Resumed
```

---

## 9. Business Rules

1. **Append-Only Stock Ledger:** Inventory balances must never be directly overwritten. Every change must result from a typed transaction (GRN, Dispatch, Receipt, Site Consumption, Return, Transfer, Approved Adjustment).
2. **PO Over-Receipt Tolerance:** Receipts exceeding PO quantity beyond a configurable tolerance (default `0%` unless overridden with manager approval) must be blocked.
3. **FSN Default Definition (Configurable by Data Analyst):**
   - **Fast-Moving (F):** Issued/consumed regularly within the last `90` days (e.g., ≥ threshold movement count or high turnover rate).
   - **Slow-Moving (S):** Issued infrequently within `91–180` days (or below fast threshold).
   - **Non-Moving / Dead (N):** Zero outward movement for `> 180` days (with optional `> 365` days "Obsolete/Dead" flag).
   *(Note: Exclude newly commissioned safety spares from triggering premature "Non-moving" disposal alerts using a `Vital` flag in VED.)*
4. **Distinguishing Grid Outage vs. Plant Fault:** A zero-generation event caused by utility grid failure (on grid-tied sites without backup) or nighttime hours must **not** count against APS Power's equipment-fault SLA.
5. **Mandatory Serial Swap Tracking:** Closing a ticket that replaces a serialized asset (inverter, PV panel, battery, logger) requires capturing both the **removed (defective) serial** and **installed (new) serial**.
6. **Three-Stage Transit Accountability:** Goods dispatched from Ranchi remain in `In-Transit` ownership until explicitly accepted by the receiving District Hub or Field Technician; items stuck `In-Transit > 7 days` (`[TBC]`) trigger an escalation alert.
7. **Evidence-Based Closure:** Fault tickets cannot be marked `Closed` without a root-cause code, resolution timestamp, and (for on-site visits) photo + GPS proof.

---

## 10. Assumptions, Constraints & Dependencies

### Assumptions
- APS Power will provide an initial cleaned/raw baseline dump of existing tenders, sites, SKUs, vendor masters, and opening warehouse stock counts prior to go-live.
- Existing or newly installed solar plants either have RMS-compatible 4G/GSM data loggers, OEM cloud portal APIs, or designated personnel for periodic manual meter logging.
- Field technicians are equipped with Android smartphones capable of running a modern web browser (Chrome) and camera scanning.
- Management will designate one process owner each for Procurement/Warehouse (Ranchi) and O&M to enforce SOP compliance (no off-system dispatches).

### Constraints
- **Patchy Rural Connectivity:** Remote blocks in Jharkhand frequently experience cellular outages; field workflows and telemetry ingestion cannot assume continuous real-time connectivity.
- **Mixed Legacy Hardware:** Public tender installations across different phases/years may involve multiple inverter and logger brands with inconsistent fault codes and data formats.
- **Data Residency & Tender Sensitivity:** Tender pricing, public site locations (especially police stations/courts), and operational logs must be hosted securely with India region preference and strict access control.
- **User Digital Literacy:** Some site-level staff or store assistants may prefer simple, mobile-friendly, Hindi/English-clear interfaces over dense ERP forms.

### Dependencies
- Authorized REST API documentation, tokens/keys, and rate-limit guidance from **Resonant Electronics Pvt. Ltd.** for **Ooorja Rush** (`https://rush.ooorja.com/`), plus confirmation of any second monitoring portal URL and credentials.
- Mapping sheet linking external portal site/device IDs (`ooorja_device_id` / logger ID) to official APS Power / JREDA Site Codes.
- Exact JREDA tender SLA formulas (uptime %, PR/CUF expectations, penalty slabs, required report templates).
- Approval of WhatsApp Business API / SMS sender ID (DLT registration in India for transactional SMS).

---

## 11. Risk Register & Mitigation

| Risk ID | Risk Description | Likelihood | Impact | Mitigation Strategy |
| :--- | :--- | :---: | :---: | :--- |
| **R-01** | **Process Bypass (Off-System Dispatches):** Staff dispatch urgent spares via WhatsApp/verbal calls without creating a Challan. | High | High | Make Ranchi gate security & reimbursement tied to system Challan IDs; provide ultra-fast mobile UI (< 30 sec entry). |
| **R-02** | **Inaccurate Opening Stock / Bad Master Data:** Duplicate SKUs or wrong initial counts corrupt FSN/PO insights. | High | High | Conduct mandatory physical stock count & SKU standardization workshop before go-live. |
| **R-03** | **External Portal API Access Delay / Legacy Offline Loggers:** Resonant Electronics API credentials/docs for `rush.ooorja.com` may take time to provision, or older sites may have dead SIM cards. | High | High | Start Phase 1 with an automated **CSV/Excel Export Bridge** from `rush.ooorja.com` + manual meter fallback + SIM expiry tracking, then switch adapter to live REST API once authorized keys are issued. |
| **R-04** | **Alert Fatigue:** Too many false-positive WhatsApp alerts (e.g., clouds, grid cuts, brief signal drops) cause team to ignore alerts. | Medium | Medium | Implement debouncing windows, daylight-only zero-gen rules, grid-outage tagging, and severity escalation tiers. |
| **R-05** | **Field Technician Adoption Resistance:** Complex app slows down technicians in the field. | Medium | High | Pilot in 2 districts first; minimize typing (dropdowns, QR scan, photo upload); offline auto-sync; bilingual labels if needed. |
| **R-06** | **Security / Theft of Sensitive Site Data:** Unauthorized exposure of police station/court solar layouts or vendor pricing. | Low | High | Strict RBAC, district-level scoping, encrypted storage/TLS, audit logging, and periodic access reviews. |

---

## 12. Discovery Questions for APS Power Sign-Off

Before finalizing development estimates and exact JREDA report templates, confirm the following with APS Power:
1. Total active sites right now (and planned additions over the next 24 months), broken down by **grid-tied vs. off-grid/hybrid** and by **district**.
2. Which **additional monitoring portals** (if any, alongside `https://rush.ooorja.com/`) and **inverter / PCU / data logger brands** are deployed, and do we already have API access from **Resonant Electronics** (or only web portal login/export)?
3. Current **inventory size** (approximate count of unique SKUs, Ranchi + district hubs, average monthly PO volume and dispatch volume).
4. Current **accounting tool** (e.g., TallyPrime, Zoho Books, Busy) and whether CSV/Excel export integration is sufficient for Phase 1.
5. Exact **JREDA CMC / SLA definitions** (uptime formula, penalty triggers, expected PR/CUF, and official monthly reporting format).
6. Approval hierarchy thresholds (e.g., PO value limits requiring MD sign-off, stock variance adjustment limits).
7. Preferred **FSN aging thresholds** (e.g., 90/180 days vs. 60/120 days) and whether **Hindi UI labels** are needed for store/field users.
