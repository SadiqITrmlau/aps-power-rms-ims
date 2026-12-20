# Functional Requirements Document (FRD)

## Remote Monitoring System (RMS) cum Inventory Management System (IMS) for APS Power

| Metadata | Details |
| :--- | :--- |
| **Document ID** | `APS-FRD-2026-001` |
| **Version** | 1.0 (Draft — Aligned with `APS-BRD-2026-001`) |
| **Date** | December 20, 2026 |
| **Client Organization** | APS Power, Ranchi, Jharkhand |
| **Prepared By** | Business Analyst & Data Analytics Lead |
| **Companion Documents** | [APS_Power_BRD.md](./APS_Power_BRD.md) · [APS_Power_Tech_Stack_Recommendation.md](./APS_Power_Tech_Stack_Recommendation.md) |

---

## 1. Purpose & System Overview

This Functional Requirements Document (FRD) translates the business requirements from `APS-BRD-2026-001` into concrete, testable **functional specifications**, **data structures**, **user role permissions**, **API/telemetry contracts**, **non-functional requirements (NFRs)**, and **UAT acceptance scenarios**.

The platform consists of **9 core functional modules**:
1. Authentication, RBAC & District/Tender Scoping (`AUTH`)
2. Master Data Management (`MDM`)
3. Purchase Order & Procurement Quantity Tracking (`PROC`)
4. Inventory Management & Material-in-Motion (`INV`)
5. Inventory Classification & Demand Analytics (`ANL`)
6. Remote Monitoring System — Telemetry & Site Health (`RMS`)
7. Fault Detection, Alerting & Maintenance Ticketing (`CMMS`)
8. Dashboards, BI Reporting & JREDA Exports (`RPT`)
9. Audit Trail, Notifications & External Integrations (`INT`)

---

## 2. User Roles & Permissions Matrix (RBAC)

| Role | Scope | MDM | PO / Procure | GRN / Stock | Dispatch / Transfer | FSN / BI Analytics | RMS Telemetry | CMMS Tickets | Approvals / Admin |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Super Admin / IT** | All | Full | Full | Full | Full | Full | Full | Full | Full |
| **MD / Management** | All | Read | Approve / Read | Approve Adj / Read | Read | Full | Full | Read / Escalate | Approvals |
| **Data Analyst** | All | Read / Bulk Import | Read | Read | Read | Full (Config + Run) | Full | Read | None |
| **Procurement Mgr** | All | Manage Vendors/SKUs | Create / Edit / Close | Read | Read | Full (IMS) | Read | Read | PO (< Threshold) |
| **Central Warehouse Mgr** | Ranchi HO | Read / Bin Mgmt | Read | Create GRN / Count | Create Dispatch | Read | None | Issue Spares | None |
| **District Coordinator** | Assigned District(s) | Read | Raise Requisition | Receive / Local Count | Receive / Site Transfer | District View | District View | View / Coordinate | None |
| **O&M / Service Mgr** | Assigned Tender/District | Read / Site Edit | Raise Requisition | Read | Request Spare Dispatch | Full (O&M/RMS) | Full | Assign / SLA / Close | RMA Flag |
| **Field Technician** | Assigned Sites/Tickets | Read (Assigned) | None | None | Confirm Receipt / Return | None | Manual Read Entry | Update / Spare Use / Close | None |
| **Finance / Accounts** | All | Read | Read + Invoice Ref | Read + Valuation | Read Challans | Cost Reports | None | Read Cost | None |
| **JREDA Auditor** *(External)* | Assigned Tender(s) | Read (Limited) | None | None | None | Compliance Only | Read (Sanitized) | Read Summary | None |

---

## 3. Detailed Functional Specifications

### Module 1: Authentication, RBAC & Scoping (`AUTH`)

| Req ID | Feature | Functional Specification | Acceptance Criteria |
| :--- | :--- | :--- | :--- |
| **FR-AUTH-01** | Secure Login & Session | Users authenticate via Email/Mobile + Password (with optional OTP for field staff). Passwords hashed (Argon2/bcrypt). Access + refresh JWT tokens with configurable expiry and idle timeout. | Invalid credentials lock account after 5 attempts for 15 min; logout revokes refresh token. |
| **FR-AUTH-02** | RBAC & Row-Level Scoping | Every API request enforces role permissions **and** data scope (`all`, `assigned_tenders`, `assigned_districts`, or `assigned_sites`). | A District Coordinator for `Hazaribagh` receives `403` or empty set when querying `Dumka` sites/stock. |
| **FR-AUTH-03** | User Lifecycle | Super Admin can create, invite, deactivate users, reassign districts, and force password resets without deleting historical audit links. | Deactivated user cannot log in or sync offline queue, while past tickets/GRNs retain their name. |

---

### Module 2: Master Data Management (`MDM`)

| Req ID | Feature | Functional Specification | Acceptance Criteria |
| :--- | :--- | :--- | :--- |
| **FR-MDM-01** | Tender & Lot Master | Create/manage JREDA tenders: Tender ID, Work Order No., Title, Start/Commissioning Dates, CMC Duration (e.g., 5 yrs), Total Allocated kWp, District list, SLA targets (Uptime %, PR %, Max MTTR). | Each site must link to exactly one active Tender ID (nullable only for non-tender pilot sites). |
| **FR-MDM-02** | Site / Institution Master | Store unique Site Code (e.g., `JH-RNC-SCH-001`), Institution Name, Category (`School`, `College`, `Police Station`, `District Court`, `Govt Office`, `Other`), District, Block, Village/Panchayat, GPS Lat/Lng, Plant Type (`On-Grid`, `Off-Grid`, `Hybrid`), Installed Capacity (kWp), Battery Capacity (kWh, optional), Expected Specific Yield (seasonal curve), Commissioning Date, Custodian Name/Phone, Connectivity Status (`Online`, `Intermittent`, `Offline/Manual`). | Bulk CSV/Excel import validates required fields, rejects duplicate Site Codes, and surfaces row-level error report. |
| **FR-MDM-03** | SKU / Item Master | Unique SKU Code, Name, Category (`PV Module`, `Inverter/PCU`, `Battery`, `Data Logger`, `Cable`, `Connector`, `Protection`, `Mounting`, `Earthing`, `Consumable`), Unit of Measure (UOM: `Nos`, `Meter`, `Roll`, `Set`, `Kg`), Tracking Mode (`SERIALIZED` or `BULK`), VED Class (`Vital`, `Essential`, `Desirable`), Unit Standard Cost, GST/HSN Code, Default Warranty Months, Min/Max/Reorder Point override flags, Active/Inactive status. | Prevents changing Tracking Mode after stock ledger entries exist without admin migration. |
| **FR-MDM-04** | Serialized Asset Registry | Track individual serial numbers for `SERIALIZED` SKUs: Serial No., SKU, Batch/Lot, Vendor, PO/GRN link, Warranty Start & End Date, Current Location/Site, Lifecycle State (`In Stock`, `In Transit`, `Installed`, `Faulty`, `Under RMA`, `Scrapped`). | Duplicate serial number across active inventory is rejected; full movement history is viewable per serial. |
| **FR-MDM-05** | Vendor Master | Vendor Code, Legal Name, GSTIN, Address, Contact Person/Phone/Email, Supplied Categories, Payment Terms, Agreed Lead Time (days), Active/Blacklisted flag. | GSTIN format validation (15-char Indian format); blacklisted vendors blocked from new PO issuance. |
| **FR-MDM-06** | Storage Location Hierarchy | Support node types: `CENTRAL_WAREHOUSE` (Ranchi), `DISTRICT_HUB`, `TRANSIT_VEHICLE`, `SITE`, `QUARANTINE_RMA`, `SCRAP`. | Every inventory balance row is scoped to `(location_id, sku_id)`. |
| **FR-MDM-07** | Standard Plant BOM Templates | Define Bill of Materials (BOM) templates per plant size/type (e.g., `5 kWp Off-Grid School`, `25 kWp On-Grid Court`) to compare planned vs. actual installation consumption. | Selecting a BOM pre-populates expected material requisition quantities for new site dispatches. |

---

### Module 3: Purchase Order & Procurement Quantity Tracking (`PROC`)

| Req ID | Feature | Functional Specification | Acceptance Criteria |
| :--- | :--- | :--- | :--- |
| **FR-PROC-01** | Purchase Requisition (PR) | District/O&M/Store users submit requisitions with SKU, Qty, Required Date, Tender/Site Purpose, and Justification. System shows current Ranchi + Hub available stock and pending PO qty to avoid duplicate buying. | Approver can approve, partially adjust qty, or reject with reason; approved PR converts cleanly to PO draft. |
| **FR-PROC-02** | PO Creation & Workflow | Generate sequential PO Number (`APS/PO/FY/XXXX`), Vendor, Tender Ref (optional/stock), Delivery Location, Expected Delivery Date, Line Items (SKU, Ordered Qty, Unit Rate, Discount, GST %, Line Total). Workflow states: `Draft → Pending Approval → Approved/Issued → Partially Received → Fully Received / Short-Closed / Cancelled`. | Value-based approval routing (configurable threshold); PDF PO generation with APS Power terms. |
| **FR-PROC-03** | Goods Receipt Note (GRN) | Record deliveries against an Issued PO (supports partial multi-batch receipts). Capture: Challan/Invoice No., Invoice Date, Vehicle/Transporter, LR/e-Way Bill ref, Attachment upload, and per-line **Received Qty**, **Accepted Qty**, **Rejected Qty** (with reason), and **Serial Numbers** (if `SERIALIZED`). | `Balance Pending Qty = Ordered Qty - Cumulative Accepted Qty - Short-Closed Qty`. Blocks over-receipt above configured tolerance (default `0%`). |
| **FR-PROC-04** | PO Quantity Reconciliation View | Real-time ledger per PO & SKU showing: `Ordered Qty`, `Received Qty`, `Accepted Qty`, `Rejected Qty`, `In-Transit Vendor ETA`, `Pending Qty`, `% Fulfilled`, `Days Overdue`, and `Invoice Ref`. | Exportable to Excel/CSV; overdue open POs highlighted automatically past Expected Delivery Date. |
| **FR-PROC-05** | Short-Close & Cancel | Procurement/MD can short-close remaining balance of a partially received PO or cancel unreceived POs with mandatory reason code and audit log. | Short-closed qty is excluded from "Expected Incoming Stock" in replenishment calculations. |
| **FR-PROC-06** | Vendor Lead-Time & OTIF Tracking | Automatically compute actual lead time (`First/Final GRN Date - PO Issue Date`) and vendor OTIF % (On-Time In-Full). | Feeds both Vendor Scorecard and automated Reorder Point calculations. |

---

### Module 4: Inventory Management & Material-in-Motion (`INV`)

| Req ID | Feature | Functional Specification | Acceptance Criteria |
| :--- | :--- | :--- | :--- |
| **FR-INV-01** | Append-Only Stock Ledger | Every stock movement writes immutable ledger entry: `txn_id`, `txn_type` (`GRN`, `DISPATCH`, `RECEIPT`, `SITE_INSTALL`, `TICKET_CONSUME`, `RETURN`, `TRANSFER`, `RMA_OUT`, `RMA_IN`, `ADJUSTMENT`), `sku_id`, `from_location_id`, `to_location_id`, `qty`, `unit_cost`, `ref_doc_type/id`, `serial_list`, `performed_by`, `timestamp`. | Current stock = ledger sum (maintained atomically via DB transaction); zero negative stock allowed unless explicit admin override. |
| **FR-INV-02** | Digital Delivery Challan / Gate Pass | Create outward dispatch from Ranchi (or District Hub) to Hub/Vehicle/Site: Challan No., Tender/Site/Ticket Ref, Receiver Name/Phone, Vehicle No., Driver Phone, e-Way Bill No. (optional), Expected Arrival Date, Line Items + Serials, QR Code printable slip. | On dispatch confirmation, source stock decreases and moves to virtual `IN_TRANSIT` balance tied to that Challan. |
| **FR-INV-03** | In-Transit Receipt & Discrepancy | Receiving Hub/Tech scans Challan QR (or selects Challan ID) and confirms per-line **Received Qty** (plus damaged/short qty + photo proof). | Accepted qty moves `IN_TRANSIT → Destination`; short/damaged qty auto-opens discrepancy flag for Ranchi Store & Management review. |
| **FR-INV-04** | Material-in-Motion Tracker | Dedicated live board listing all open dispatches with origin, destination, vehicle, days in transit, items/value in motion, and status (`Packed`, `In Transit`, `Partially Received`, `Delayed > X Days`, `Closed`). | Color-coded SLA alert for consignments pending receipt > configurable threshold (default `7` days). |
| **FR-INV-05** | Surplus & Defective Return Flow | Field Tech/Hub creates Return Challan for unused site surplus (`Good`) or replaced faulty parts (`Defective / RMA Quarantine`). | Receiving Ranchi store grades each returned item into `Available`, `Repairable`, `Under RMA`, or `Scrap`. |
| **FR-INV-06** | Site Installation Consumption | Record BOM materials installed at a commissioning site (against Site ID & Tender ID). Compare `Actual Consumed` vs. `Standard BOM` and flag variances (e.g., extra cable runs). | Automatically transitions serialized assets to `Installed` status linked to Site ID. |
| **FR-INV-07** | Physical Cycle Count & Adjustments | Store managers create count sheets per warehouse/category, enter physical counts, review variance qty & value, and submit adjustment for MD/Admin approval. | Unapproved counts never alter live stock balances; approved variances create `ADJUSTMENT` ledger entry with reason code. |
| **FR-INV-08** | QR Label Generation & Scan | Generate printable QR labels (SKU Code or Asset Serial No.) for Ranchi put-away and Challan slips. Mobile web scanner reads QR to speed up GRN, dispatch, receipt, and ticket spare selection. | Works on standard Android Chrome camera without specialized handheld scanner hardware. |

---

### Module 5: Inventory Classification & Demand Analytics (`ANL`)

| Req ID | Feature | Functional Specification | Acceptance Criteria |
| :--- | :--- | :--- | :--- |
| **FR-ANL-01** | Automated FSN Classification | Nightly job computes outward consumption velocity (`SITE_INSTALL + TICKET_CONSUME`) per SKU across configurable windows (default: `90` / `180` / `365` days) and assigns: **F (Fast)**, **S (Slow)**, or **N (Non-moving)**, plus **Last Issued Date**, **Days Since Last Movement**, and **Days of Inventory on Hand (DOH)**. | Analyst can adjust window/thresholds in settings and preview impact before recalculating. Distinguishes `Non-moving + Vital` insurance spares from `Non-moving + Desirable` liquidation candidates. |
| **FR-ANL-02** | ABC & Combined Matrix | Compute annual consumption value (`Qty Consumed × Avg Unit Cost`) and classify **A** (top ~70% value), **B** (~20%), **C** (~10%). Render cross-tab **FSN × ABC × VED** matrix with capital value trapped in each cell. | Clicking any cell (e.g., `N-A`: high-value non-moving stock) drills down to exact SKUs, locations, and batch age. |
| **FR-ANL-03** | Stock Aging & Dead-Stock Report | Bucket remaining warehouse stock into age bands (`0–30`, `31–90`, `91–180`, `181–365`, `>365` days) using FIFO batch/GRN dates. | Highlights total INR capital locked in `>180` days idle stock by warehouse/district. |
| **FR-ANL-04** | Reorder Point (ROP) & PO Suggestion | For active SKUs calculate: `ROP = (Avg Daily Consumption × Vendor Lead Time) + Safety Stock`. When `Available + Pending PO + In-Transit <= ROP`, flag SKU as `Reorder Needed` and compute suggested PO quantity (`Target Stock Level - Net Available`). | Respects MOQ (Minimum Order Qty) if configured; allows Procurement to batch suggestions into one draft PO. |
| **FR-ANL-05** | Tender & District Consumption View | Analyze spare-part failure/consumption rates per district, site type (school vs. police station vs. court), inverter brand, and plant age to identify problematic batches or regions. | Supports filtering by Tender, District, Date Range, and SKU Category. |

---

### Module 6: Remote Monitoring System — Telemetry & Site Health (`RMS`)

| Req ID | Feature | Functional Specification | Acceptance Criteria |
| :--- | :--- | :--- | :--- |
| **FR-RMS-01** | Multi-Source Telemetry Ingestion | Ingestion adapters accept normalized telemetry via: (a) **Ooorja Rush Portal Adapter** (`https://rush.ooorja.com/` — Resonant Electronics authorized REST API polling + automated CSV/Excel export bridge while API access is provisioned), (b) **Additional Portal / OEM API Adapter** (pluggable for any second monitoring portal), (c) **Direct MQTT Broker** (JSON payload over TLS for future APS-managed 4G loggers), and (d) **Manual CSV / Mobile Entry** (for non-telemetered/offline sites). | Idempotent deduplication on `(site_id, device_serial, recorded_at)`; tracks `source_system` (`OOORJA_API`, `OOORJA_CSV`, `MQTT`, `MANUAL`); invalid payloads routed to dead-letter log for inspection. |
| **FR-RMS-02** | Canonical Telemetry Schema | Store timestamped readings: `ac_power_kw`, `dc_power_kw`, `energy_today_kwh`, `energy_total_kwh`, `grid_voltage_v`, `grid_freq_hz`, `grid_status`, `pv_voltage_v`, `pv_current_a`, `battery_voltage_v`, `battery_soc_pct`, `inverter_temp_c`, `fault_code`, `signal_rssi`, `source_type` (`AUTO`/`MANUAL`). | Schema handles optional fields gracefully for On-Grid (no battery) vs. Off-Grid/Hybrid sites. |
| **FR-RMS-03** | Offline Buffering & Backfill | Accept delayed historical timestamps when a site logger reconnects after cellular outage; recalculate affected daily/hourly aggregates automatically. | Zero duplicate kWh jumps when replaying buffered records; distinguishes `recorded_at` from `ingested_at`. |
| **FR-RMS-04** | Derived Solar KPI Engine | Continuous/scheduled rollups compute per site/day/month: **Daily Generation (kWh)**, **Specific Yield (`kWh / kWp / day`)**, **CUF (`%`)** = $\frac{\text{Energy (kWh)}}{\text{Capacity (kWp)} \times 24 \times \text{Days}} \times 100$, **Estimated/Actual PR (`%`)** *(uses irradiance sensor if present, else benchmark expected yield curve)*, **Uptime (`%`)** (excluding approved grid-outage/force-majeure windows). | Handles inverter meter resets/replacements cleanly using delta calculation + manual offset baseline so `energy_total_kwh` never spikes negative. |
| **FR-RMS-05** | Site Heartbeat & Data Gap Flag | Track `last_seen_at` per site/logger. Mark status: `ONLINE` (≤ 30 min), `DELAYED` (30 min–2 hrs), `OFFLINE` (> 2 hrs or configurable), `MANUAL_SITE`. | Clearly separates "Communication Offline (SIM/power)" from "Confirmed Plant Fault" on dashboard. |
| **FR-RMS-06** | Data Quality Validation | Flag/quarantine anomalous readings: negative generation deltas, stuck flatline values across active daylight hours, out-of-range voltages, future timestamps. | Quarantined rows excluded from JREDA compliance KPIs and visible in Data Analyst QA view. |
| **FR-RMS-07** | Manual Meter Fallback Form | Field Tech or Site Coordinator submits dated photo + cumulative meter reading (`kWh`) for sites lacking working loggers. | Auto-computes interval generation and labels record `MANUAL` (with photo audit trail) in compliance reports. |

---

### Module 7: Fault Detection, Alerting & Maintenance Ticketing (`CMMS`)

| Req ID | Feature | Functional Specification | Acceptance Criteria |
| :--- | :--- | :--- | :--- |
| **FR-CMMS-01** | Automated Fault Rules Engine | Configurable rules evaluate telemetry continuously: (1) Inverter OEM Fault Code reported, (2) Zero AC output for `X` min during daylight (`08:00–16:00`) while grid is OK, (3) Generation `< Y%` of expected peer/benchmark for 3 consecutive days (possible soiling/shading/string failure), (4) Low battery SoC/voltage alert, (5) High inverter temperature, (6) Logger offline `> Z` hrs. | Supports debouncing (e.g., ignore < 15 min transient glitches) and auto-suppresses duplicate tickets for an already open identical fault at the same site. |
| **FR-CMMS-02** | Ticket Lifecycle & SLA Timers | States: `Open → Assigned → En Route / In Progress → Awaiting Spare → Pending Verification → Closed` (plus `Reopened` / `Cancelled`). Priority (`Critical`, `High`, `Medium`, `Low`) attaches SLA target hours (per Tender config). | Pauses SLA timer only when explicitly marked `Awaiting Client/Grid Access` with approved reason; logs exact `MTTA` and `MTTR`. |
| **FR-CMMS-03** | External Custodian Intake | Printable site-specific QR code opens simple unauthenticated mobile page (protected with rate limit/verification code) allowing school principal / police station officer to report visible issue + phone + optional photo. | Creates `Unverified Intake` ticket routed to O&M Manager triage queue without exposing other site data. |
| **FR-CMMS-04** | Spare Request & Auto-Deduction | Inside a ticket, Tech/O&M selects required spare SKUs → triggers Dispatch/Challan from Ranchi or District Hub. Upon repair, Tech confirms exact qty & installed serial no., deducting from stock and attributing cost to `site_id` + `tender_id`. | If replacing a serialized asset, system enforces capturing **both** `Removed Serial` and `Installed Serial`. |
| **FR-CMMS-05** | OEM Warranty & RMA Tracking | When a removed asset serial is within active OEM warranty, system auto-flags `Warranty Claim Eligible`, tracks RMA ticket no., vendor dispatch, replacement receipt, and vendor SLA aging. | Warns O&M team if warranty expires within 30 days on a failing unit. |
| **FR-CMMS-06** | Preventive Maintenance (PM) | Recurring PM checklists (quarterly panel cleaning, earthing resistance check, junction box torque check, battery water level/gravity check) auto-generate scheduled tickets per district/route. | Tracks PM completion rate % per district per quarter. |
| **FR-CMMS-07** | Mobile Field Closure & Proof | Field Tech views assigned ticket offline, logs root-cause category (`Inverter`, `Battery`, `PV Panel`, `Wiring/BOS`, `Grid/Utility`, `SIM/Logger`, `Vandalism/Theft`, `Soiling`), resolution notes, before/after photo, and GPS check-in. | Offline submission queues in device storage (`IndexedDB`) and syncs cleanly with server timestamping on reconnect. |

---

### Module 8: Dashboards, BI Reporting & JREDA Exports (`RPT`)

| Req ID | Feature | Functional Specification | Acceptance Criteria |
| :--- | :--- | :--- | :--- |
| **FR-RPT-01** | Executive Control Tower | Single-screen summary: Total Installed kWp, Active/Faulty/Offline Site counts, Today/MTD/YTD Generation (kWh), Fleet Uptime %, Open Critical Tickets & SLA Breaches, Total Inventory Value, Dead Stock Value, Pending PO Qty Value, Items Stuck In Transit. | Loads in `< 2 sec` using pre-aggregated views; drill-down by Tender or District. |
| **FR-RPT-02** | Jharkhand District Map View | Interactive geographic map of Jharkhand sites color-coded by status (`Healthy`, `Underperforming`, `Fault`, `Offline`, `Grid Down`) with filters by Institution Type (`School`, `College`, `Police Station`, `Court`, `Office`), Tender, and Plant Capacity. | Clicking a site marker opens quick telemetry sparkline, open tickets, and installed asset summary. |
| **FR-RPT-03** | Data Analyst IMS/PO Suite | Visual dashboards for: **FSN × ABC Matrix**, **Stock Aging Histogram**, **PO Ordered vs. Received vs. Pending Waterfall**, **Material-in-Motion Aging**, **Top 20 Consumed/Failing Spares**, **Vendor Lead-Time Scorecard**. | Every table supports column filter, sort, and CSV/Excel download. |
| **FR-RPT-04** | JREDA Compliance Report Pack | Standardized scheduled exports (PDF + Excel): Monthly/Quarterly District-wise & Site-wise Generation, CUF %, PR %, Uptime %, Fault Log with Root Cause & MTTR, Preventive Maintenance Proof Index. | Marks `AUTO` vs. `MANUAL` telemetry coverage % for audit transparency. |
| **FR-RPT-05** | Finance & Tender Cost Export | Exports ready for Tally/Zoho reconciliation: GRN Register, PO Variance Report, Stock Valuation (Weighted Avg / FIFO), Spare Cost per Site/Tender, Scrap/RMA Ledger. | Date-range filter aligned to Indian Financial Year (`Apr–Mar`). |

---

### Module 9: Audit Trail, Notifications & External Integrations (`INT`)

| Req ID | Feature | Functional Specification | Acceptance Criteria |
| :--- | :--- | :--- | :--- |
| **FR-INT-01** | Multi-Channel Alerting | Configurable triggers for WhatsApp, SMS, Email, and In-App notifications: Critical Site Fault, SLA Warning (e.g., 75% elapsed), Prolonged Offline Logger, Low/Reorder Stock, Consignment Stuck In-Transit, Pending PO Approval, Overdue PO. | Escalation chain (e.g., Technician → O&M Manager → MD) if unacknowledged; respects quiet hours for non-critical alerts. |
| **FR-INT-02** | Immutable Audit Log | Log all create/update/delete/approve actions across Auth, MDM, PO, GRN, Stock, Challans, Tickets, and Rule Configs: `actor`, `role`, `ip`, `entity`, `entity_id`, `before_json`, `after_json`, `timestamp`. | Read-only UI for Admin/MD; zero edit/delete endpoints on audit table. |
| **FR-INT-03** | Ooorja Rush & External Portal Adapter Framework | Dedicated connector interface starting with **Ooorja Rush** (`rush.ooorja.com`, Resonant Electronics). Maintains an external-ID mapping table (`external_portal`, `external_site_id`, `external_device_id` ↔ `aps_site_code`), stores encrypted API tokens/credentials via secrets manager, supports scheduled polling with retry/backoff & rate-limit handling, and records sync job health (`last_success_at`, `rows_fetched`, `rows_rejected`, `error_msg`). Also provides a column-mapping uploader for official `rush.ooorja.com` CSV/Excel exports. | Adding a second monitoring portal requires only one adapter module + ID mapping rows without changing core telemetry tables. Sync failures > 2 consecutive runs alert Admin/Data Analyst. |

---

## 4. Conceptual Data Model (Core ER Diagram)

```mermaid
erDiagram
    TENDER ||--o{ SITE : "allocates"
    DISTRICT ||--o{ SITE : "contains"
    DISTRICT ||--o{ LOCATION : "hosts hubs"
    SITE ||--o{ ASSET_SERIAL : "installs"
    SITE ||--o{ TELEMETRY_READING : "reports"
    SITE ||--o{ FAULT_TICKET : "experiences"
    SITE ||--|| LOCATION : "represented as"

    VENDOR ||--o{ PURCHASE_ORDER : "receives"
    PURCHASE_ORDER ||--|{ PO_LINE : "contains"
    SKU ||--o{ PO_LINE : "ordered in"
    PURCHASE_ORDER ||--o{ GRN : "fulfilled by"
    GRN ||--|{ GRN_LINE : "details"
    GRN_LINE ||--o{ ASSET_SERIAL : "registers"

    SKU ||--o{ STOCK_LEDGER : "tracked in"
    LOCATION ||--o{ STOCK_LEDGER : "from/to"
    CHALLAN ||--|{ CHALLAN_LINE : "carries"
    CHALLAN ||--o{ STOCK_LEDGER : "generates"

    FAULT_TICKET ||--o{ TICKET_SPARE : "consumes"
    SKU ||--o{ TICKET_SPARE : "issued as"
    ASSET_SERIAL ||--o{ RMA_CLAIM : "claimed under"
    SKU ||--o{ FSN_SNAPSHOT : "classified daily"
```

---

## 5. Key API Endpoints & Telemetry Payload Example

### 5.1 REST API Outline (`/api/v1`)
- **Auth & Master:** `POST /auth/login`, `GET/POST /tenders`, `GET/POST /sites`, `POST /sites/import`, `GET/POST /skus`, `GET/POST /vendors`, `GET/POST /locations`, `GET /assets/{serial}/history`
- **Procurement:** `GET/POST /requisitions`, `GET/POST /purchase-orders`, `POST /purchase-orders/{id}/approve`, `POST /purchase-orders/{id}/grn`, `GET /purchase-orders/variance`
- **Inventory & Motion:** `GET /inventory/balances`, `GET /inventory/ledger`, `POST /challans`, `POST /challans/{id}/receive`, `GET /challans/in-transit`, `POST /cycle-counts`, `POST /cycle-counts/{id}/approve`
- **Analytics:** `GET /analytics/fsn`, `GET /analytics/abc-matrix`, `GET /analytics/aging`, `GET /analytics/reorder-suggestions`, `POST /analytics/recompute`
- **RMS & CMMS:** `POST /telemetry/ingest`, `POST /telemetry/import/ooorja-csv`, `POST /rms/import/ooorja-issues-csv`, `POST /telemetry/manual`, `GET /integrations/ooorja/status`, `GET/POST /integrations/device-mappings`, `GET /sites/{id}/generation`, `GET /fleet/summary`, `GET/POST /tickets`, `POST /tickets/{id}/spares`, `POST /tickets/{id}/close`, `GET/POST /rma-claims`

### 5.3 Real Ooorja Rush Issue Export Schema (Verified Dec 2026)
From the live `rush.ooorja.com` exports shared by APS Power:
- **Org Identifier:** `_.energiaa.jreda.apspower`
- **File Quirk:** Row 1 is a numeric column index (`0..10`); Row 2 is the true header row: `issueId, Title, Org, Location, Created By, Fixed By, Level, Status, Fixed At, Created At, Comments`.
- **Field Mapping:** `Location` holds the external device ID (e.g., `210700400.labrat671`), `Created By` holds the human-readable site name (e.g., `SILLI Polytechnic, Ranchi`), `Created At` uses `DD/MM/YYYY hh:mm AM/PM`, and `Level 0–3` maps to `LOW / MEDIUM / HIGH / CRITICAL`.
- **Data Cleaning Rules:** Trim trailing whitespace (`"MAINS OVER VOLTAGE "`), normalize spelling (`"OVER TEMPRATURE"` → `"OVER TEMPERATURE"`), collapse burst repeats within 30 min, exclude `MAINS OVER VOLTAGE` from equipment SLA penalty, and flag `closed` rows with blank `Fixed By` / `Fixed At = 0` as accountability/MTTR gaps.
- **Reports:** `GET /reports/jreda/monthly`, `GET /reports/finance/po-variance`, `GET /audit-logs`

### 5.2 Canonical MQTT / REST Telemetry Payload (JSON)
```json
{
  "schema_version": "1.0",
  "site_code": "JH-RNC-SCH-014",
  "device_serial": "LOG-4G-883421",
  "inverter_serial": "INV-10K-2025-0912",
  "recorded_at": "2026-12-20T09:15:00+05:30",
  "metrics": {
    "ac_power_kw": 7.42,
    "dc_power_kw": 7.85,
    "energy_today_kwh": 14.8,
    "energy_total_kwh": 18432.6,
    "grid_voltage_v": 231.5,
    "grid_freq_hz": 50.02,
    "grid_status": "UP",
    "battery_voltage_v": 52.4,
    "battery_soc_pct": 88,
    "inverter_temp_c": 41.2,
    "fault_code": null,
    "signal_rssi_dbm": -76
  }
}
```

---

## 6. Non-Functional Requirements (NFRs)

| Category | Requirement |
| :--- | :--- |
| **Performance** | Standard API list/detail responses `< 500 ms` (p95); Executive dashboard load `< 2 s` via pre-aggregated views; telemetry ingestion sustained `>= 50 msg/sec` (headroom for 10,000+ loggers at 5-min intervals). |
| **Availability & Reliability** | `99.5%` target uptime for web/API; MQTT broker durable queues prevent telemetry loss during brief backend restarts. |
| **Offline-First Resilience** | Field PWA caches assigned tickets, site info, and SKU catalog offline; queues receipt/meter/closure payloads locally and retries automatically on network recovery with conflict flagging. |
| **Security & Privacy** | TLS 1.3 for HTTPS/MQTT; per-device ingestion credentials; RBAC + row-level district scoping; secrets stored outside repo; S3 presigned URLs for document/photo access; optional IP rate limiting on public QR fault intake. |
| **Data Retention & Backup** | Raw high-frequency telemetry retained `>= 24 months` (compressed via TimescaleDB) + daily/monthly aggregates retained `>= 7 years` (covers 5-year CMC + audit); stock/PO/audit ledgers retained `>= 8 years`. Daily automated off-site encrypted backups (`RPO <= 24h`, `RTO <= 4h`). |
| **Scalability** | Architecture supports growth from ~50–100 pilot sites to 2,000+ sites across Jharkhand without database engine migration. |
| **Usability & Localization** | Responsive mobile-first design for field/warehouse flows; clean English terminology with optional Hindi labels for key field buttons/statuses; Indian date (`DD-MM-YYYY`), currency (`INR ₹`), and FY (`Apr–Mar`) formatting. |

---

## 7. Requirements Traceability Matrix (BRD → FRD)

| BRD ID | Summary | Mapped FRD IDs |
| :--- | :--- | :--- |
| **BR-01** | Master Data Single Source of Truth | `FR-MDM-01` to `FR-MDM-07` |
| **BR-02** | End-to-End PO Quantity Tracking | `FR-PROC-01` to `FR-PROC-06` |
| **BR-03** | Material-in-Motion & Challan Control | `FR-INV-01` to `FR-INV-06`, `FR-INV-08` |
| **BR-04** | Serialized Assets & Warranty Tracking | `FR-MDM-04`, `FR-PROC-03`, `FR-CMMS-04`, `FR-CMMS-05` |
| **BR-05** | FSN / ABC / VED Classification | `FR-ANL-01` to `FR-ANL-03` |
| **BR-06** | Reorder Points & PO Suggestions | `FR-ANL-04`, `FR-PROC-06` |
| **BR-07** | Physical Cycle Count & Adjustments | `FR-INV-07` |
| **BR-08** | RMS Telemetry & Backfill | `FR-RMS-01` to `FR-RMS-03`, `FR-RMS-05` to `FR-RMS-07`, `FR-INT-03` |
| **BR-09** | Solar Yield, CUF, PR Analytics | `FR-RMS-04`, `FR-RPT-01`, `FR-RPT-02` |
| **BR-10** | Fault Detection & Multi-Channel Alerts | `FR-CMMS-01`, `FR-INT-01` |
| **BR-11** | CMMS Ticketing Linked to Spare Inventory | `FR-CMMS-02`, `FR-CMMS-04`, `FR-CMMS-06`, `FR-CMMS-07` |
| **BR-12** | Offline Field Operations | `FR-RMS-07`, `FR-CMMS-07`, NFR (Offline-First) |
| **BR-13** | JREDA Compliance & Finance Reports | `FR-RPT-03` to `FR-RPT-05` |
| **BR-14** | RBAC & Immutable Audit Trail | `FR-AUTH-01` to `FR-AUTH-03`, `FR-INT-02` |
| **BR-15** | External QR Fault Intake | `FR-CMMS-03` |

---

## 8. Key UAT (User Acceptance Testing) Scenarios

1. **Partial PO Fulfillment:** Raise PO for `100` MC4 connectors → record GRN-1 for `60` accepted, `5` rejected → verify Pending = `40` and Ranchi stock increases by `60` only. Try receiving `45` on GRN-2 → verify system blocks over-receipt.
2. **Material-in-Motion Discrepancy:** Dispatch `5` inverters (serialized) from Ranchi to `Dhanbad Hub` → confirm receipt of `4` good + `1` damaged → verify `4` enter Dhanbad stock, `1` flags discrepancy/quarantine, and Ranchi stock is reduced by `5`.
3. **FSN Reclassification:** Seed SKUs with usage at 15 days, 130 days, and 220 days ago → run nightly FSN job → verify accurate `F`, `S`, and `N` buckets and `Non-moving + Vital` separation.
4. **Offline Telemetry Backfill:** Disconnect simulated logger for 3 hours, replay 36 buffered 5-minute packets (including 3 duplicates) → verify daily `kWh` matches expected total with zero duplicate inflation.
5. **Grid Cut vs. Inverter Fault:** Send zero-power packets with `grid_status: "DOWN"` at 11:00 AM → verify **no** equipment SLA penalty ticket. Send `fault_code: "E04"` with `grid_status: "UP"` → verify Critical Ticket + WhatsApp alert triggers after debounce.
6. **Fault-to-Spare-to-RMA Loop:** Technician opens assigned ticket offline, replaces faulty Inverter `SN-OLD` with `SN-NEW`, uploads photo, reconnects → verify sync closes ticket, deducts `SN-NEW` from stock, links `SN-NEW` to Site ID, and flags `SN-OLD` as `Warranty Eligible / Under RMA`.
7. **District RBAC Isolation:** Log in as `Giridih District Coordinator` → verify inability to view Ranchi central pricing or `Palamu` site tickets/stock via both UI and direct API request.
8. **JREDA Monthly Export:** Export monthly compliance pack for a Tender containing both `AUTO` and `MANUAL` sites → verify `kWh`, `CUF`, `Uptime %`, fault log, and `AUTO vs MANUAL` coverage percentages reconcile accurately against raw database queries.
