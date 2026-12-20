"""Unit tests for APS Power RMS + IMS analytics engines and Ooorja Rush CSV adapter."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from app.adapters.ooorja_rush import parse_ooorja_csv, parse_ooorja_issues_csv
from app.analytics.fsn_abc import LedgerEvent, SkuInfo, compute_fsn_abc
from app.analytics.solar_kpis import TelemetryPoint, compute_site_kpis, evaluate_fault_rules
from app.analytics.vendor_tender import (
    POSummaryRow,
    TenderCostRow,
    compute_tender_summary,
    compute_vendor_scorecard,
)
from app.auth import (
    can_access_district,
    create_access_token,
    decode_access_token,
    has_permission,
    hash_password,
    verify_password,
)


def test_fsn_abc_and_rop_classification():
    now = datetime(2026, 12, 20, tzinfo=timezone.utc)
    skus = [
        SkuInfo(1, "MC4", "MC4 Connector", "Connector", "Nos", "VITAL", 100.0, 10, 20.0, 50.0),
        SkuInfo(2, "AJB", "Array Junction Box", "Protection", "Nos", "ESSENTIAL", 5000.0, 10, 2.0, 1.0),
        SkuInfo(3, "OLD", "Legacy Controller", "Inverter", "Nos", "DESIRABLE", 9000.0, 15, 0.0, 1.0),
        SkuInfo(4, "INS", "50kW Insurance Inverter", "Inverter", "Nos", "VITAL", 200000.0, 30, 1.0, 1.0),
    ]
    ledger = [
        # Fast-moving low stock -> Reorder alert
        LedgerEvent(1, "OPENING", 50.0, 100.0, now - timedelta(days=200)),
        LedgerEvent(1, "TICKET_CONSUME", -35.0, 100.0, now - timedelta(days=20)),
        # Slow-moving
        LedgerEvent(2, "OPENING", 6.0, 5000.0, now - timedelta(days=200)),
        LedgerEvent(2, "SITE_INSTALL", -2.0, 5000.0, now - timedelta(days=130)),
        # Non-moving dead stock
        LedgerEvent(3, "OPENING", 4.0, 9000.0, now - timedelta(days=260)),
        # Non-moving vital insurance spare (must NOT be counted as dead stock!)
        LedgerEvent(4, "OPENING", 1.0, 200000.0, now - timedelta(days=300)),
    ]
    res = compute_fsn_abc(skus, ledger, as_of=now)
    by_code = {item["sku_code"]: item for item in res["items"]}

    assert by_code["MC4"]["fsn_class"] == "F"
    assert by_code["MC4"]["needs_reorder"] is True
    assert by_code["MC4"]["suggested_po_qty"] >= 50.0
    assert by_code["AJB"]["fsn_class"] == "S"
    assert by_code["OLD"]["fsn_class"] == "N"
    assert by_code["INS"]["fsn_class"] == "N"
    assert by_code["INS"]["action_tag"] == "Insurance Spare (Retain)"
    # Only OLD (4 * 9000 = 36000) counts as dead stock, not INS (200000)
    assert res["dead_stock_value_inr"] == 36000.0


def test_solar_kpis_exclude_grid_down_from_uptime():
    kpis = compute_site_kpis(
        capacity_kwp=10.0,
        expected_specific_yield=4.2,
        daily_generation_kwh=[42.0] * 10,
        fault_intervals=1,
        total_intervals=20,
        grid_down_intervals=10,
    )
    assert kpis["total_generation_kwh"] == 420.0
    assert kpis["specific_yield_kwh_kwp_day"] == 4.2
    assert kpis["cuf_pct"] == 17.5
    assert kpis["pr_proxy_pct"] == 100.0
    # 10 eligible intervals (20 - 10 grid down), 1 fault => 90% uptime
    assert kpis["uptime_pct"] == 90.0


def test_fault_rules_distinguish_grid_outage_from_inverter_fault():
    midday_ist_in_utc = datetime(2026, 12, 20, 6, 30, tzinfo=timezone.utc)  # 12:00 IST
    grid_down_pt = TelemetryPoint(midday_ist_in_utc, ac_power_kw=0.0, energy_today_kwh=0.0, grid_status="DOWN")
    alerts_grid = evaluate_fault_rules(grid_down_pt, capacity_kwp=10.0)
    assert len(alerts_grid) == 1
    assert alerts_grid[0]["fault_category"] == "GRID"
    assert alerts_grid[0]["sla_impact"] is False

    real_fault_pt = TelemetryPoint(midday_ist_in_utc, ac_power_kw=0.0, energy_today_kwh=0.0, grid_status="UP", fault_code="E04")
    alerts_inv = evaluate_fault_rules(real_fault_pt, capacity_kwp=10.0)
    assert any(a["fault_category"] == "INVERTER" and a["sla_impact"] is True for a in alerts_inv)


def test_ooorja_csv_parser_dedup_and_validation():
    csv_data = (
        "Timestamp,Device ID,Site Code,AC Power (kW),Today Gen (kWh),Grid State,Alarm Code\n"
        "2026-12-19 12:00:00,RO-C485-4001,JH-RNC-SCH-001,7.5,24.2,UP,OK\n"
        "2026-12-19 12:00:00,RO-C485-4001,JH-RNC-SCH-001,7.5,24.2,UP,OK\n"
        "2026-12-19 15:00:00,RO-C485-4002,JH-DHN-POL-002,0.0,-5.0,DOWN,E04\n"
        "bad-date,RO-C485-4003,JH-BOK-COL-003,3.0,10.0,UP,\n"
    )
    parsed = parse_ooorja_csv(csv_data)
    assert parsed["rows_parsed"] == 1
    assert parsed["duplicates_in_file"] == 1
    assert len(parsed["rejected"]) == 2
    assert parsed["records"][0]["fault_code"] is None
    assert parsed["records"][0]["energy_today_kwh"] == 24.2


def test_ooorja_real_issues_export_parser():
    # Mirrors the exact real sheet format from rush.ooorja.com (_.energiaa.jreda.apspower)
    real_sample = (
        "0,1,2,3,4,5,6,7,8,9,10\n"
        "issueId,Title,Org,Location,Created By,Fixed By,Level,Status,Fixed At,Created At,Comments\n"
        "3a5c44,MAINS OVER VOLTAGE ,_.energiaa.jreda.apspower,210700400.labrat671,\"SILLI Polytechnic, Ranchi\",,Level 0,closed,0,02/02/2026 12:50 PM,\n"
        "b2de24,MAINS OVER VOLTAGE ,_.energiaa.jreda.apspower,210700400.labrat671,\"SILLI Polytechnic, Ranchi\",,Level 1,closed,0,02/02/2026 01:05 PM,\n"
        "c8d302,OVER TEMPRATURE,_.energiaa.jreda.apspower,201100206.labrat336,Meral Block,,Level 0,closed,0,01/06/2024 12:17 PM,\n"
        "de805f,MAINS RELAY FAILURE,_.energiaa.jreda.apspower,210700415.labrat716,Krishi Bhawan Ranchi,,Level 3,open,0,06/05/2024 01:42 PM,\n"
    )
    parsed = parse_ooorja_issues_csv(real_sample, debounce_minutes=30)
    assert parsed["rows_parsed"] == 4
    assert len(parsed["rejected"]) == 0
    recs = {r["issue_id"]: r for r in parsed["records"]}
    # Trailing space trimmed & grid event excluded from SLA
    assert recs["3a5c44"]["title"] == "MAINS OVER VOLTAGE"
    assert recs["3a5c44"]["sla_impact"] is False
    # Burst repeat within 30 min flagged
    assert recs["b2de24"]["is_burst_repeat"] is True
    # Typo normalized
    assert recs["c8d302"]["title"] == "OVER TEMPERATURE"
    # Closed row with blank Fixed By & Fixed At=0 flagged as accountability gap
    assert recs["3a5c44"]["has_accountability_gap"] is True
    # Open Level 3 hardware failure -> CRITICAL, SLA impacted, linked spare SKUs
    assert recs["de805f"]["severity"] == "CRITICAL"
    assert recs["de805f"]["sla_impact"] is True
    assert recs["de805f"]["status"] == "OPEN"
    assert len(recs["de805f"]["suggested_spare_skus"]) > 0


def test_auth_scrypt_jwt_and_district_rbac():
    pw_hash = hash_password("StrongPass!99")
    assert verify_password("StrongPass!99", pw_hash) is True
    assert verify_password("wrong", pw_hash) is False

    secret = "unit-test-secret"
    tok = create_access_token("dhanbad_coord", "DISTRICT_COORD", "Dhanbad", secret, expires_seconds=300)
    claims = decode_access_token(tok, secret)
    assert claims["sub"] == "dhanbad_coord"
    assert claims["role"] == "DISTRICT_COORD"
    assert can_access_token_district(claims, "Dhanbad") is True
    assert can_access_token_district(claims, "Ranchi") is False
    assert has_permission("PROCUREMENT", "can_write_po") is True
    assert has_permission("JREDA_VIEWER", "can_write_po") is False


def can_access_token_district(claims: dict, dist: str) -> bool:
    return can_access_district(claims["role"], claims["district_scope"], dist)


def test_vendor_scorecard_and_tender_summary():
    today = date(2026, 12, 20)
    rows = [
        POSummaryRow("PO-1", 1, "Good Vendor", today - timedelta(days=30), today - timedelta(days=20), today - timedelta(days=22), "FULLY_RECEIVED", 100, 100, 0, 50000),
        POSummaryRow("PO-2", 2, "Slow Vendor", today - timedelta(days=40), today - timedelta(days=10), today - timedelta(days=5), "PARTIALLY_RECEIVED", 50, 20, 4, 250000),
    ]
    sc = compute_vendor_scorecard(rows, as_of=today)
    by_name = {x["vendor_name"]: x for x in sc}
    assert by_name["Good Vendor"]["otif_pct"] == 100.0
    assert by_name["Good Vendor"]["tier"] == "PREFERRED"
    assert by_name["Slow Vendor"]["overdue_open_pos"] == 1
    assert by_name["Slow Vendor"]["tier"] == "WATCHLIST"

    tc = compute_tender_summary([
        TenderCostRow("JREDA/LOT-1", "Schools", 420.0, 10, 200.0, 25000.0, 900000.0, 45000.0, 2)
    ])
    assert tc[0]["cost_per_kwp_inr"] == 4500.0
    assert tc[0]["spare_cost_per_kwh_inr"] == 1.8

