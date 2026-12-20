-- =============================================================================
-- APS Power RMS + IMS — Production PostgreSQL 16 + TimescaleDB Schema
-- Aligned with BRD (APS-BRD-2026-001) & FRD (APS-FRD-2026-001)
-- Client: APS Power, Ranchi (Jharkhand — JREDA Solar Tender Operations)
-- External RMS Source: Ooorja Rush (https://rush.ooorja.com/)
-- =============================================================================

CREATE EXTENSION IF NOT EXISTS timescaledb;
CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- -----------------------------------------------------------------------------
-- 1. MASTER DATA (MDM)
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS districts (
    id              SERIAL PRIMARY KEY,
    code            VARCHAR(10) UNIQUE NOT NULL,        -- e.g., RNC, DHN, ESB
    name            VARCHAR(100) UNIQUE NOT NULL,       -- Jharkhand district name
    region          VARCHAR(50) NOT NULL DEFAULT 'South Chotanagpur'
);

CREATE TABLE IF NOT EXISTS tenders (
    id                  SERIAL PRIMARY KEY,
    tender_code         VARCHAR(60) UNIQUE NOT NULL,    -- e.g., JREDA/2025/ROOFTOP/LOT-1
    work_order_no       VARCHAR(80),
    title               VARCHAR(250) NOT NULL,
    allocated_kwp       NUMERIC(10, 2) NOT NULL DEFAULT 0,
    cmc_years           INTEGER NOT NULL DEFAULT 5,
    sla_uptime_pct      NUMERIC(5, 2) NOT NULL DEFAULT 98.00,
    sla_pr_pct          NUMERIC(5, 2) NOT NULL DEFAULT 75.00,
    max_mttr_hours      INTEGER NOT NULL DEFAULT 24,
    start_date          DATE NOT NULL,
    end_date            DATE,
    status              VARCHAR(30) NOT NULL DEFAULT 'ACTIVE',
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS locations (
    id              SERIAL PRIMARY KEY,
    code            VARCHAR(40) UNIQUE NOT NULL,        -- e.g., WH-RANCHI, HUB-DHN, TRN-01, JH-RNC-SCH-001
    name            VARCHAR(200) NOT NULL,
    location_type   VARCHAR(30) NOT NULL CHECK (
                        location_type IN ('CENTRAL_WAREHOUSE','DISTRICT_HUB','TRANSIT_VEHICLE','SITE','QUARANTINE_RMA','SCRAP')
                    ),
    district_id     INTEGER REFERENCES districts(id),
    address         TEXT,
    contact_name    VARCHAR(120),
    contact_phone   VARCHAR(20),
    is_active       BOOLEAN NOT NULL DEFAULT TRUE,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS sites (
    id                      SERIAL PRIMARY KEY,
    site_code               VARCHAR(50) UNIQUE NOT NULL,
    name                    VARCHAR(220) NOT NULL,
    institution_type        VARCHAR(40) NOT NULL CHECK (
                                institution_type IN ('SCHOOL','COLLEGE','POLICE_STATION','DISTRICT_COURT','GOVT_OFFICE','OTHER')
                            ),
    tender_id               INTEGER REFERENCES tenders(id),
    district_id             INTEGER NOT NULL REFERENCES districts(id),
    location_id             INTEGER UNIQUE REFERENCES locations(id),
    block_name              VARCHAR(120),
    latitude                NUMERIC(9, 6),
    longitude               NUMERIC(9, 6),
    plant_type              VARCHAR(20) NOT NULL CHECK (plant_type IN ('ON_GRID','OFF_GRID','HYBRID')),
    capacity_kwp            NUMERIC(8, 2) NOT NULL,
    battery_capacity_kwh    NUMERIC(8, 2) DEFAULT 0,
    expected_specific_yield NUMERIC(5, 2) NOT NULL DEFAULT 4.20,  -- kWh / kWp / day benchmark
    commissioning_date      DATE,
    custodian_name          VARCHAR(120),
    custodian_phone         VARCHAR(20),
    connectivity_status     VARCHAR(25) NOT NULL DEFAULT 'ONLINE' CHECK (
                                connectivity_status IN ('ONLINE','DELAYED','OFFLINE','MANUAL_SITE')
                            ),
    last_seen_at            TIMESTAMPTZ,
    created_at              TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS vendors (
    id                  SERIAL PRIMARY KEY,
    vendor_code         VARCHAR(30) UNIQUE NOT NULL,
    name                VARCHAR(200) NOT NULL,
    gstin               VARCHAR(15),
    contact_name        VARCHAR(120),
    phone               VARCHAR(20),
    email               VARCHAR(150),
    categories          TEXT,
    avg_lead_time_days  INTEGER NOT NULL DEFAULT 10,
    is_blacklisted      BOOLEAN NOT NULL DEFAULT FALSE,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS skus (
    id                  SERIAL PRIMARY KEY,
    sku_code            VARCHAR(40) UNIQUE NOT NULL,
    name                VARCHAR(200) NOT NULL,
    category            VARCHAR(60) NOT NULL,
    uom                 VARCHAR(20) NOT NULL,           -- Nos, Meter, Roll, Set, Kg
    tracking_mode       VARCHAR(15) NOT NULL CHECK (tracking_mode IN ('SERIALIZED','BULK')),
    ved_class           VARCHAR(12) NOT NULL CHECK (ved_class IN ('VITAL','ESSENTIAL','DESIRABLE')),
    hsn_code            VARCHAR(12),
    gst_pct             NUMERIC(5, 2) NOT NULL DEFAULT 18.00,
    unit_cost_inr       NUMERIC(12, 2) NOT NULL,
    warranty_months     INTEGER NOT NULL DEFAULT 12,
    lead_time_days      INTEGER NOT NULL DEFAULT 10,
    safety_stock_qty    NUMERIC(12, 2) NOT NULL DEFAULT 0,
    moq                 NUMERIC(12, 2) NOT NULL DEFAULT 1,
    is_active           BOOLEAN NOT NULL DEFAULT TRUE,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS asset_serials (
    id                  SERIAL PRIMARY KEY,
    serial_no           VARCHAR(100) UNIQUE NOT NULL,
    sku_id              INTEGER NOT NULL REFERENCES skus(id),
    vendor_id           INTEGER REFERENCES vendors(id),
    current_location_id INTEGER REFERENCES locations(id),
    installed_site_id   INTEGER REFERENCES sites(id),
    purchase_date       DATE,
    warranty_end_date   DATE,
    lifecycle_state     VARCHAR(25) NOT NULL CHECK (
                            lifecycle_state IN ('IN_STOCK','IN_TRANSIT','INSTALLED','FAULTY','UNDER_RMA','SCRAPPED')
                        ),
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- -----------------------------------------------------------------------------
-- 2. PROCUREMENT & PO QUANTITY TRACKING
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS purchase_orders (
    id                      SERIAL PRIMARY KEY,
    po_number               VARCHAR(50) UNIQUE NOT NULL,
    vendor_id               INTEGER NOT NULL REFERENCES vendors(id),
    tender_id               INTEGER REFERENCES tenders(id),
    delivery_location_id    INTEGER NOT NULL REFERENCES locations(id),
    order_date              DATE NOT NULL,
    expected_delivery_date  DATE,
    status                  VARCHAR(25) NOT NULL CHECK (
                                status IN ('DRAFT','PENDING_APPROVAL','ISSUED','PARTIALLY_RECEIVED','FULLY_RECEIVED','SHORT_CLOSED','CANCELLED')
                            ),
    notes                   TEXT,
    created_by              VARCHAR(100),
    approved_by             VARCHAR(100),
    created_at              TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS po_lines (
    id                  SERIAL PRIMARY KEY,
    po_id               INTEGER NOT NULL REFERENCES purchase_orders(id) ON DELETE CASCADE,
    sku_id              INTEGER NOT NULL REFERENCES skus(id),
    ordered_qty         NUMERIC(12, 2) NOT NULL CHECK (ordered_qty > 0),
    received_qty        NUMERIC(12, 2) NOT NULL DEFAULT 0,
    accepted_qty        NUMERIC(12, 2) NOT NULL DEFAULT 0,
    rejected_qty        NUMERIC(12, 2) NOT NULL DEFAULT 0,
    short_closed_qty    NUMERIC(12, 2) NOT NULL DEFAULT 0,
    unit_rate_inr       NUMERIC(12, 2) NOT NULL,
    gst_pct             NUMERIC(5, 2) NOT NULL DEFAULT 18.00,
    UNIQUE (po_id, sku_id)
);

CREATE TABLE IF NOT EXISTS grns (
    id              SERIAL PRIMARY KEY,
    grn_number      VARCHAR(50) UNIQUE NOT NULL,
    po_id           INTEGER NOT NULL REFERENCES purchase_orders(id),
    invoice_no      VARCHAR(60),
    eway_bill_no    VARCHAR(60),
    vehicle_no      VARCHAR(30),
    received_date   DATE NOT NULL,
    received_by     VARCHAR(100),
    remarks         TEXT,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS grn_lines (
    id              SERIAL PRIMARY KEY,
    grn_id          INTEGER NOT NULL REFERENCES grns(id) ON DELETE CASCADE,
    po_line_id      INTEGER NOT NULL REFERENCES po_lines(id),
    sku_id          INTEGER NOT NULL REFERENCES skus(id),
    received_qty    NUMERIC(12, 2) NOT NULL,
    accepted_qty    NUMERIC(12, 2) NOT NULL,
    rejected_qty    NUMERIC(12, 2) NOT NULL DEFAULT 0,
    rejection_reason TEXT
);

-- -----------------------------------------------------------------------------
-- 3. MATERIAL-IN-MOTION (CHALLANS) & APPEND-ONLY STOCK LEDGER
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS challans (
    id                  SERIAL PRIMARY KEY,
    challan_no          VARCHAR(50) UNIQUE NOT NULL,
    from_location_id    INTEGER NOT NULL REFERENCES locations(id),
    to_location_id      INTEGER NOT NULL REFERENCES locations(id),
    tender_id           INTEGER REFERENCES tenders(id),
    site_id             INTEGER REFERENCES sites(id),
    vehicle_no          VARCHAR(30),
    driver_name         VARCHAR(100),
    driver_phone        VARCHAR(20),
    eway_bill_no        VARCHAR(60),
    dispatch_date       TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    expected_arrival    DATE,
    received_at         TIMESTAMPTZ,
    status              VARCHAR(25) NOT NULL CHECK (
                            status IN ('IN_TRANSIT','PARTIALLY_RECEIVED','DISCREPANCY','CLOSED','RETURNED')
                        ),
    created_by          VARCHAR(100),
    received_by         VARCHAR(100),
    notes               TEXT
);

CREATE TABLE IF NOT EXISTS challan_lines (
    id              SERIAL PRIMARY KEY,
    challan_id      INTEGER NOT NULL REFERENCES challans(id) ON DELETE CASCADE,
    sku_id          INTEGER NOT NULL REFERENCES skus(id),
    dispatched_qty  NUMERIC(12, 2) NOT NULL CHECK (dispatched_qty > 0),
    received_qty    NUMERIC(12, 2) NOT NULL DEFAULT 0,
    damaged_qty     NUMERIC(12, 2) NOT NULL DEFAULT 0,
    serial_numbers  TEXT
);

CREATE TABLE IF NOT EXISTS stock_ledger (
    id                  BIGSERIAL PRIMARY KEY,
    txn_type            VARCHAR(25) NOT NULL CHECK (
                            txn_type IN ('OPENING','GRN','DISPATCH','RECEIPT','SITE_INSTALL','TICKET_CONSUME','RETURN','TRANSFER','RMA_OUT','RMA_IN','ADJUSTMENT')
                        ),
    sku_id              INTEGER NOT NULL REFERENCES skus(id),
    location_id         INTEGER NOT NULL REFERENCES locations(id),
    qty_delta           NUMERIC(12, 2) NOT NULL,        -- +ve inflow, -ve outflow
    unit_cost_inr       NUMERIC(12, 2) NOT NULL,
    ref_doc_type        VARCHAR(30),
    ref_doc_id          VARCHAR(60),
    site_id             INTEGER REFERENCES sites(id),
    tender_id           INTEGER REFERENCES tenders(id),
    serial_no           VARCHAR(100),
    performed_by        VARCHAR(100) NOT NULL DEFAULT 'SYSTEM',
    notes               TEXT,
    occurred_at         TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_ledger_sku_time ON stock_ledger (sku_id, occurred_at DESC);
CREATE INDEX IF NOT EXISTS idx_ledger_loc_sku ON stock_ledger (location_id, sku_id);

-- -----------------------------------------------------------------------------
-- 4. EXTERNAL PORTAL MAPPING (OOORJA RUSH) & TIMESCALEDB TELEMETRY
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS external_device_mappings (
    id                  SERIAL PRIMARY KEY,
    portal_name         VARCHAR(40) NOT NULL DEFAULT 'OOORJA_RUSH',  -- rush.ooorja.com
    external_site_id    VARCHAR(100) NOT NULL,
    external_device_id  VARCHAR(100) NOT NULL,
    site_id             INTEGER NOT NULL REFERENCES sites(id),
    inverter_serial     VARCHAR(100),
    is_active           BOOLEAN NOT NULL DEFAULT TRUE,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (portal_name, external_device_id)
);

CREATE TABLE IF NOT EXISTS telemetry_readings (
    recorded_at         TIMESTAMPTZ NOT NULL,
    site_id             INTEGER NOT NULL REFERENCES sites(id),
    device_serial       VARCHAR(100) NOT NULL,
    source_system       VARCHAR(25) NOT NULL CHECK (
                            source_system IN ('OOORJA_API','OOORJA_CSV','MQTT','MANUAL')
                        ),
    ac_power_kw         NUMERIC(10, 3),
    dc_power_kw         NUMERIC(10, 3),
    energy_today_kwh    NUMERIC(12, 3),
    energy_total_kwh    NUMERIC(14, 3),
    grid_voltage_v      NUMERIC(8, 2),
    grid_freq_hz        NUMERIC(6, 2),
    grid_status         VARCHAR(15) DEFAULT 'UP',       -- UP / DOWN / UNKNOWN
    battery_voltage_v   NUMERIC(8, 2),
    battery_soc_pct     NUMERIC(5, 2),
    inverter_temp_c     NUMERIC(6, 2),
    fault_code          VARCHAR(40),
    signal_rssi_dbm     INTEGER,
    is_valid            BOOLEAN NOT NULL DEFAULT TRUE,
    ingested_at         TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (site_id, device_serial, recorded_at)
);

-- Convert telemetry_readings into a TimescaleDB hypertable
SELECT create_hypertable('telemetry_readings', 'recorded_at', if_not_exists => TRUE);

-- Enable compression for historical rows older than 14 days (saves ~85-95% storage)
ALTER TABLE telemetry_readings SET (
    timescaledb.compress,
    timescaledb.compress_segmentby = 'site_id, device_serial'
);
SELECT add_compression_policy('telemetry_readings', INTERVAL '14 days', if_not_exists => TRUE);

-- Daily site generation continuous aggregate for fast JREDA & Executive dashboards
CREATE MATERIALIZED VIEW IF NOT EXISTS daily_site_generation
WITH (timescaledb.continuous) AS
SELECT
    time_bucket('1 day', recorded_at) AS day,
    site_id,
    MAX(energy_today_kwh)             AS generation_kwh,
    AVG(ac_power_kw)                  AS avg_ac_power_kw,
    MAX(ac_power_kw)                  AS peak_ac_power_kw,
    COUNT(*)                          AS reading_count,
    COUNT(*) FILTER (WHERE grid_status = 'DOWN') AS grid_down_readings,
    COUNT(*) FILTER (WHERE fault_code IS NOT NULL AND fault_code <> '') AS fault_readings
FROM telemetry_readings
WHERE is_valid = TRUE
GROUP BY time_bucket('1 day', recorded_at), site_id
WITH NO DATA;

SELECT add_continuous_aggregate_policy('daily_site_generation',
    start_offset => INTERVAL '7 days',
    end_offset   => INTERVAL '1 hour',
    schedule_interval => INTERVAL '1 hour',
    if_not_exists => TRUE
);

-- -----------------------------------------------------------------------------
-- 5. FAULTS, CMMS TICKETS, SPARE LINKAGE & SYNC LOGS
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS fault_tickets (
    id                  SERIAL PRIMARY KEY,
    ticket_no           VARCHAR(50) UNIQUE NOT NULL,
    site_id             INTEGER NOT NULL REFERENCES sites(id),
    tender_id           INTEGER REFERENCES tenders(id),
    source              VARCHAR(25) NOT NULL DEFAULT 'RMS_AUTO',    -- RMS_AUTO, CUSTODIAN_QR, PM_SCHEDULE, MANUAL
    severity            VARCHAR(15) NOT NULL CHECK (severity IN ('CRITICAL','HIGH','MEDIUM','LOW')),
    fault_category      VARCHAR(40) NOT NULL,                       -- INVERTER, BATTERY, PV_PANEL, WIRING, GRID, LOGGER_OFFLINE, SOILING
    fault_code          VARCHAR(40),
    description         TEXT NOT NULL,
    status              VARCHAR(25) NOT NULL CHECK (
                            status IN ('OPEN','ASSIGNED','IN_PROGRESS','AWAITING_SPARE','CLOSED','CANCELLED')
                        ),
    sla_target_hours    INTEGER NOT NULL DEFAULT 24,
    assigned_to         VARCHAR(100),
    root_cause          TEXT,
    removed_serial      VARCHAR(100),
    installed_serial    VARCHAR(100),
    warranty_eligible   BOOLEAN NOT NULL DEFAULT FALSE,
    opened_at           TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    acknowledged_at     TIMESTAMPTZ,
    closed_at           TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS ticket_spares (
    id              SERIAL PRIMARY KEY,
    ticket_id       INTEGER NOT NULL REFERENCES fault_tickets(id) ON DELETE CASCADE,
    sku_id          INTEGER NOT NULL REFERENCES skus(id),
    qty_used        NUMERIC(12, 2) NOT NULL,
    unit_cost_inr   NUMERIC(12, 2) NOT NULL,
    installed_serial VARCHAR(100),
    removed_serial  VARCHAR(100)
);

CREATE TABLE IF NOT EXISTS sync_jobs (
    id              SERIAL PRIMARY KEY,
    portal_name     VARCHAR(40) NOT NULL,
    sync_mode       VARCHAR(20) NOT NULL,               -- API_POLL, CSV_IMPORT
    status          VARCHAR(20) NOT NULL,               -- SUCCESS, PARTIAL, FAILED
    rows_fetched    INTEGER NOT NULL DEFAULT 0,
    rows_inserted   INTEGER NOT NULL DEFAULT 0,
    rows_skipped_dup INTEGER NOT NULL DEFAULT 0,
    rows_rejected   INTEGER NOT NULL DEFAULT 0,
    error_message   TEXT,
    started_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    finished_at     TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS audit_logs (
    id              BIGSERIAL PRIMARY KEY,
    actor           VARCHAR(100) NOT NULL,
    role            VARCHAR(40),
    action          VARCHAR(60) NOT NULL,
    entity_type     VARCHAR(40) NOT NULL,
    entity_id       VARCHAR(80) NOT NULL,
    details_json    JSONB,
    occurred_at     TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
