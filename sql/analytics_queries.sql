-- =============================================================================
-- APS Power RMS + IMS — Data Analyst Portfolio SQL Pack (PostgreSQL/TimescaleDB)
-- Demonstrates: Window Functions, CTEs, FSN/ABC Classification, PO Variance,
-- Material-in-Motion Aging, and JREDA Solar KPIs (CUF %, Uptime %, MTTR).
-- =============================================================================

-- 1. FSN + ABC + VED INVENTORY CLASSIFICATION
WITH consumption AS (
    SELECT
        s.id AS sku_id,
        s.sku_code,
        s.name AS sku_name,
        s.category,
        s.ved_class,
        s.unit_cost_inr,
        COALESCE(SUM(CASE WHEN l.occurred_at >= NOW() - INTERVAL '90 days'  THEN ABS(l.qty_delta) ELSE 0 END), 0) AS qty_90d,
        COALESCE(SUM(CASE WHEN l.occurred_at >= NOW() - INTERVAL '180 days' THEN ABS(l.qty_delta) ELSE 0 END), 0) AS qty_180d,
        COALESCE(SUM(CASE WHEN l.occurred_at >= NOW() - INTERVAL '365 days' THEN ABS(l.qty_delta) ELSE 0 END), 0) AS qty_365d,
        MAX(l.occurred_at) AS last_issued_at
    FROM skus s
    LEFT JOIN stock_ledger l
      ON l.sku_id = s.id
     AND l.txn_type IN ('SITE_INSTALL', 'TICKET_CONSUME')
    GROUP BY s.id, s.sku_code, s.name, s.category, s.ved_class, s.unit_cost_inr
),
current_stock AS (
    SELECT sku_id, SUM(qty_delta) AS on_hand_qty
    FROM stock_ledger
    GROUP BY sku_id
),
abc_calc AS (
    SELECT
        c.*,
        COALESCE(cs.on_hand_qty, 0) AS on_hand_qty,
        (c.qty_365d * c.unit_cost_inr) AS annual_consumption_val,
        SUM(c.qty_365d * c.unit_cost_inr) OVER (ORDER BY c.qty_365d * c.unit_cost_inr DESC) /
            NULLIF(SUM(c.qty_365d * c.unit_cost_inr) OVER (), 0) AS cum_val_share
    FROM consumption c
    LEFT JOIN current_stock cs ON cs.sku_id = c.sku_id
)
SELECT
    sku_code,
    sku_name,
    category,
    ved_class,
    on_hand_qty,
    ROUND(on_hand_qty * unit_cost_inr, 2) AS stock_value_inr,
    qty_90d,
    qty_180d,
    qty_365d,
    CASE
        WHEN qty_90d >= 5 THEN 'F'
        WHEN qty_180d > 0 THEN 'S'
        ELSE 'N'
    END AS fsn_class,
    CASE
        WHEN annual_consumption_val = 0 THEN 'C'
        WHEN cum_val_share <= 0.70 THEN 'A'
        WHEN cum_val_share <= 0.90 THEN 'B'
        ELSE 'C'
    END AS abc_class,
    COALESCE(EXTRACT(DAY FROM (NOW() - last_issued_at))::INT, 999) AS days_since_last_move
FROM abc_calc
ORDER BY stock_value_inr DESC;


-- 2. PURCHASE ORDER (PO) QUANTITY RECONCILIATION & OVERDUE TRACKING
SELECT
    po.po_number,
    v.name AS vendor_name,
    po.order_date,
    po.expected_delivery_date,
    s.sku_code,
    s.name AS sku_name,
    pl.ordered_qty,
    pl.accepted_qty,
    pl.rejected_qty,
    pl.short_closed_qty,
    (pl.ordered_qty - pl.accepted_qty - pl.short_closed_qty) AS pending_qty,
    ROUND((pl.accepted_qty / NULLIF(pl.ordered_qty, 0)) * 100, 1) AS fulfilled_pct,
    GREATEST(0, (CURRENT_DATE - po.expected_delivery_date)) AS days_overdue,
    po.status
FROM purchase_orders po
JOIN vendors v ON v.id = po.vendor_id
JOIN po_lines pl ON pl.po_id = po.id
JOIN skus s ON s.id = pl.sku_id
WHERE po.status NOT IN ('CANCELLED')
ORDER BY days_overdue DESC, pending_qty DESC;


-- 3. MATERIAL-IN-MOTION AGING (STUCK DISPATCHES > 7 DAYS)
SELECT
    c.challan_no,
    lf.name AS from_location,
    lt.name AS to_location,
    c.vehicle_no,
    c.dispatch_date::DATE,
    (CURRENT_DATE - c.dispatch_date::DATE) AS days_in_transit,
    COUNT(cl.id) AS sku_lines,
    SUM(cl.dispatched_qty - cl.received_qty) AS pending_units,
    SUM((cl.dispatched_qty - cl.received_qty) * s.unit_cost_inr) AS value_in_transit_inr,
    c.status
FROM challans c
JOIN locations lf ON lf.id = c.from_location_id
JOIN locations lt ON lt.id = c.to_location_id
JOIN challan_lines cl ON cl.challan_id = c.id
JOIN skus s ON s.id = cl.sku_id
WHERE c.status IN ('IN_TRANSIT', 'PARTIALLY_RECEIVED', 'DISCREPANCY')
GROUP BY c.id, lf.name, lt.name
ORDER BY days_in_transit DESC;


-- 4. JREDA MONTHLY SITE GENERATION, SPECIFIC YIELD, CUF % & FAULT MTTR
SELECT
    DATE_TRUNC('month', d.day)::DATE AS month,
    dist.name AS district,
    st.site_code,
    st.name AS site_name,
    st.institution_type,
    st.capacity_kwp,
    ROUND(SUM(d.generation_kwh), 2) AS total_generation_kwh,
    ROUND(SUM(d.generation_kwh) / NULLIF(st.capacity_kwp * COUNT(DISTINCT d.day), 0), 2) AS specific_yield_kwh_kwp_day,
    ROUND((SUM(d.generation_kwh) / NULLIF(st.capacity_kwp * 24 * COUNT(DISTINCT d.day), 0)) * 100, 2) AS cuf_pct,
    ROUND(AVG(
        CASE WHEN d.reading_count > 0
             THEN ((d.reading_count - d.fault_readings)::NUMERIC / d.reading_count) * 100
        END
    ), 2) AS availability_pct
FROM daily_site_generation d
JOIN sites st ON st.id = d.site_id
JOIN districts dist ON dist.id = st.district_id
GROUP BY month, dist.name, st.site_code, st.name, st.institution_type, st.capacity_kwp
ORDER BY month DESC, district, st.site_code;
