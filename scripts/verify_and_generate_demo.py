"""Zero-dependency verification suite & offline dashboard snapshot builder.

Runs the EXACT production analytics & Ooorja Rush CSV adapter modules using only
the Python standard library (so it works before pip install too!) and writes
frontend/demo_data.js so frontend/index.html opens immediately with rich data.
"""
from __future__ import annotations

import csv
import json
import random
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BACKEND = ROOT / "backend"
sys.path.insert(0, str(BACKEND))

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


def run_unit_checks() -> None:
    now = datetime(2026, 12, 20, tzinfo=timezone.utc)
    skus = [
        SkuInfo(1, "MC4", "MC4 Connector", "Connector", "Nos", "VITAL", 100.0, 10, 20.0, 50.0),
        SkuInfo(2, "AJB", "Array Junction Box", "Protection", "Nos", "ESSENTIAL", 5000.0, 10, 2.0, 1.0),
        SkuInfo(3, "OLD", "Legacy Controller", "Inverter", "Nos", "DESIRABLE", 9000.0, 15, 0.0, 1.0),
        SkuInfo(4, "INS", "50kW Insurance Inverter", "Inverter", "Nos", "VITAL", 200000.0, 30, 1.0, 1.0),
    ]
    ledger = [
        LedgerEvent(1, "OPENING", 50.0, 100.0, now - timedelta(days=200)),
        LedgerEvent(1, "TICKET_CONSUME", -35.0, 100.0, now - timedelta(days=20)),
        LedgerEvent(2, "OPENING", 6.0, 5000.0, now - timedelta(days=200)),
        LedgerEvent(2, "SITE_INSTALL", -2.0, 5000.0, now - timedelta(days=130)),
        LedgerEvent(3, "OPENING", 4.0, 9000.0, now - timedelta(days=260)),
        LedgerEvent(4, "OPENING", 1.0, 200000.0, now - timedelta(days=300)),
    ]
    res = compute_fsn_abc(skus, ledger, as_of=now)
    by_code = {item["sku_code"]: item for item in res["items"]}
    assert by_code["MC4"]["fsn_class"] == "F"
    assert by_code["MC4"]["needs_reorder"] is True
    assert by_code["AJB"]["fsn_class"] == "S"
    assert by_code["OLD"]["fsn_class"] == "N"
    assert by_code["INS"]["action_tag"] == "Insurance Spare (Retain)"
    assert res["dead_stock_value_inr"] == 36000.0

    kpis = compute_site_kpis(10.0, 4.2, [42.0] * 10, fault_intervals=1, total_intervals=20, grid_down_intervals=10)
    assert kpis["cuf_pct"] == 17.5 and kpis["uptime_pct"] == 90.0

    midday = datetime(2026, 12, 20, 6, 30, tzinfo=timezone.utc)
    g_alerts = evaluate_fault_rules(TelemetryPoint(midday, 0.0, 0.0, grid_status="DOWN"), 10.0)
    assert g_alerts[0]["fault_category"] == "GRID" and g_alerts[0]["sla_impact"] is False
    i_alerts = evaluate_fault_rules(TelemetryPoint(midday, 0.0, 0.0, grid_status="UP", fault_code="E04"), 10.0)
    assert any(a["fault_category"] == "INVERTER" and a["sla_impact"] is True for a in i_alerts)

    parsed = parse_ooorja_csv(
        "Timestamp,Device ID,Site Code,AC Power (kW),Today Gen (kWh),Grid State,Alarm Code\n"
        "2026-12-19 12:00:00,RO-C485-4001,JH-RNC-SCH-001,7.5,24.2,UP,OK\n"
        "2026-12-19 12:00:00,RO-C485-4001,JH-RNC-SCH-001,7.5,24.2,UP,OK\n"
        "2026-12-19 15:00:00,RO-C485-4002,JH-DHN-POL-002,0.0,-5.0,DOWN,E04\n"
        "bad-date,RO-C485-4003,JH-BOK-COL-003,3.0,10.0,UP,\n"
    )
    assert parsed["rows_parsed"] == 1 and parsed["duplicates_in_file"] == 1 and len(parsed["rejected"]) == 2

    real_issues = (
        "0,1,2,3,4,5,6,7,8,9,10\n"
        "issueId,Title,Org,Location,Created By,Fixed By,Level,Status,Fixed At,Created At,Comments\n"
        "3a5c44,MAINS OVER VOLTAGE ,_.energiaa.jreda.apspower,210700400.labrat671,\"SILLI Polytechnic, Ranchi\",,Level 0,closed,0,02/02/2026 12:50 PM,\n"
        "b2de24,MAINS OVER VOLTAGE ,_.energiaa.jreda.apspower,210700400.labrat671,\"SILLI Polytechnic, Ranchi\",,Level 1,closed,0,02/02/2026 01:05 PM,\n"
        "c8d302,OVER TEMPRATURE,_.energiaa.jreda.apspower,201100206.labrat336,Meral Block,,Level 0,closed,0,01/06/2024 12:17 PM,\n"
        "de805f,MAINS RELAY FAILURE,_.energiaa.jreda.apspower,210700415.labrat716,Krishi Bhawan Ranchi,,Level 3,open,0,06/05/2024 01:42 PM,\n"
    )
    ip = parse_ooorja_issues_csv(real_issues, debounce_minutes=30)
    assert ip["rows_parsed"] == 4 and ip["summary"]["burst_repeats_collapsible"] == 1
    assert ip["summary"]["accountability_gaps_closed_without_owner"] == 3

    pw_hash = hash_password("Test@1234")
    assert verify_password("Test@1234", pw_hash) is True
    assert verify_password("bad", pw_hash) is False
    tok = create_access_token("dhanbad_coord", "DISTRICT_COORD", "Dhanbad", "test-secret", 300)
    claims = decode_access_token(tok, "test-secret")
    assert can_access_district(claims["role"], claims["district_scope"], "Dhanbad") is True
    assert can_access_district(claims["role"], claims["district_scope"], "Ranchi") is False
    assert has_permission("SUPER_ADMIN", "can_write_po") is True
    assert has_permission("JREDA_VIEWER", "can_dispatch") is False

    vc = compute_vendor_scorecard([
        POSummaryRow("PO-1", 1, "Good Vendor", date(2026, 11, 1), date(2026, 11, 10), date(2026, 11, 8), "FULLY_RECEIVED", 100, 100, 0, 50000),
        POSummaryRow("PO-2", 2, "Slow Vendor", date(2026, 11, 1), date(2026, 11, 15), None, "ISSUED", 20, 0, 0, 100000),
    ], as_of=date(2026, 12, 20))
    assert vc[0]["vendor_name"] == "Slow Vendor" and vc[1]["tier"] == "PREFERRED"
    print("[PASS] All FSN/ABC/ROP, Solar KPI, Fault Rule, Ooorja Adapters, Auth/RBAC, and Vendor/Tender checks passed!")


def build_demo_snapshot() -> None:
    """Compute realistic sanitized snapshot using the real analytics engines."""
    rng = random.Random(20261220)
    now = datetime.now(timezone.utc)
    today = date.today()

    districts = [
        ("RNC", "Ranchi", 23.3441, 85.3096),
        ("DHN", "Dhanbad", 23.7957, 86.4304),
        ("ESB", "East Singhbhum", 22.8046, 86.2029),
        ("BOK", "Bokaro", 23.6693, 86.1511),
        ("HZB", "Hazaribagh", 23.9925, 85.3637),
        ("GRD", "Giridih", 24.1913, 86.3009),
        ("DEO", "Deoghar", 24.4852, 86.6948),
        ("PLM", "Palamu", 24.0419, 84.0725),
        ("DMK", "Dumka", 24.2676, 87.2497),
        ("RMG", "Ramgarh", 23.6307, 85.5193),
        ("WSB", "West Singhbhum", 22.5562, 85.8042),
        ("GML", "Gumla", 23.0434, 84.5396),
    ]

    sku_defs = [
        (1, "SKU-MC4-01", "MC4 Connector Pair (IP68)", "Connector", "Nos", "VITAL", 110, 5, 40, 50, "BULK", "FAST"),
        (2, "SKU-CBL-DC4", "Solar DC Cable 4 sq.mm", "Cable", "Meter", "VITAL", 58, 7, 200, 100, "BULK", "FAST"),
        (3, "SKU-CBL-DC6", "Solar DC Cable 6 sq.mm", "Cable", "Meter", "VITAL", 86, 7, 150, 100, "BULK", "FAST"),
        (4, "SKU-FUS-15A", "DC String Fuse 15A gPV", "Protection", "Nos", "VITAL", 95, 5, 25, 20, "BULK", "FAST"),
        (5, "SKU-SPD-DC", "DC Surge Protection Device", "Protection", "Nos", "VITAL", 1350, 8, 8, 5, "BULK", "FAST"),
        (6, "SKU-MCB-63", "DC Circuit Breaker 63A", "Protection", "Nos", "VITAL", 1650, 7, 8, 5, "BULK", "FAST"),
        (7, "SKU-LOG-4G", "Ooorja 4G Modbus Logger", "Data Logger", "Nos", "VITAL", 7800, 14, 4, 2, "SERIALIZED", "FAST"),
        (8, "SKU-INV-10K", "On-Grid Inverter 10 kW", "Inverter/PCU", "Nos", "VITAL", 58000, 18, 2, 1, "SERIALIZED", "FAST"),
        (9, "SKU-INV-5K", "Hybrid PCU 5 kVA", "Inverter/PCU", "Nos", "VITAL", 46500, 18, 2, 1, "SERIALIZED", "FAST"),
        (10, "SKU-PV-550", "Mono PERC Module 550 Wp", "PV Module", "Nos", "VITAL", 13200, 15, 10, 8, "SERIALIZED", "FAST"),
        (11, "SKU-BAT-150", "Solar Tubular Battery 150Ah", "Battery", "Nos", "VITAL", 14800, 12, 8, 4, "SERIALIZED", "FAST"),
        (12, "SKU-SIM-IND", "M2M 4G SIM Card (Annual)", "Data Logger", "Nos", "VITAL", 650, 5, 10, 10, "BULK", "FAST"),
        (13, "SKU-EAR-CMP", "Earthing Compound 25kg", "Earthing", "Nos", "ESSENTIAL", 620, 6, 15, 10, "BULK", "FAST"),
        (14, "SKU-CLG-KIT", "Panel Cleaning Brush Kit", "Consumable", "Set", "DESIRABLE", 1450, 7, 6, 4, "BULK", "FAST"),
        (15, "SKU-AJB-4", "DC Array Junction Box 4-in", "Protection", "Nos", "ESSENTIAL", 4900, 10, 3, 2, "BULK", "SLOW"),
        (16, "SKU-ACDB-3P", "ACDB 3-Phase IP65", "Protection", "Nos", "ESSENTIAL", 7400, 10, 2, 1, "BULK", "SLOW"),
        (17, "SKU-INV-25K", "String Inverter 25 kW", "Inverter/PCU", "Nos", "VITAL", 122000, 21, 1, 1, "SERIALIZED", "SLOW"),
        (18, "SKU-MTR-NET", "Bi-Directional Net Meter", "Data Logger", "Nos", "VITAL", 6800, 16, 2, 2, "SERIALIZED", "SLOW"),
        (19, "SKU-LA-ESE", "Lightning Arrestor Copper", "Earthing", "Nos", "ESSENTIAL", 2600, 10, 4, 2, "BULK", "SLOW"),
        (20, "SKU-MNT-R1", "GI Mounting Rail 2.4m", "Mounting", "Nos", "ESSENTIAL", 1350, 14, 10, 10, "BULK", "SLOW"),
        (21, "SKU-INV-50K", "50 kW Inverter (Emergency)", "Inverter/PCU", "Nos", "VITAL", 215000, 30, 1, 1, "SERIALIZED", "INSURANCE"),
        (22, "SKU-PV-330", "Poly Module 330 Wp (Legacy)", "PV Module", "Nos", "DESIRABLE", 8400, 21, 0, 1, "SERIALIZED", "NON_MOVING"),
        (23, "SKU-BAT-200G", "Gel VRLA 200Ah (Old Spec)", "Battery", "Nos", "DESIRABLE", 21500, 21, 0, 1, "SERIALIZED", "NON_MOVING"),
        (24, "SKU-PWM-60", "PWM Controller 60A Legacy", "Inverter/PCU", "Nos", "DESIRABLE", 9200, 15, 0, 1, "BULK", "NON_MOVING"),
        (25, "SKU-CAB-ALU35", "Alu Armoured Cable 35mm", "Cable", "Meter", "DESIRABLE", 310, 14, 0, 25, "BULK", "NON_MOVING"),
    ]

    skus = [SkuInfo(r[0], r[1], r[2], r[3], r[4], r[5], float(r[6]), r[7], float(r[8]), float(r[9]), r[10]) for r in sku_defs]
    events = []
    for r in sku_defs:
        sid, cost, safety, prof = r[0], float(r[6]), float(r[8]), r[11]
        if prof == "FAST":
            op = max(safety * 2.2, 14.0)
            if r[1] in ("SKU-MC4-01", "SKU-FUS-15A", "SKU-LOG-4G", "SKU-SPD-DC"):
                op *= 0.85
            events.append(LedgerEvent(sid, "OPENING", round(op), cost, now - timedelta(days=340)))
            used = round(op * rng.uniform(0.55, 0.78))
            for k in range(4):
                events.append(LedgerEvent(sid, "TICKET_CONSUME" if k % 2 == 0 else "SITE_INSTALL", -max(1.0, round(used / 4)), cost, now - timedelta(days=rng.randint(8, 75))))
        elif prof == "SLOW":
            events.append(LedgerEvent(sid, "OPENING", 8.0, cost, now - timedelta(days=320)))
            events.append(LedgerEvent(sid, "SITE_INSTALL", -2.0, cost, now - timedelta(days=rng.randint(110, 160))))
        elif prof == "INSURANCE":
            events.append(LedgerEvent(sid, "OPENING", 2.0, cost, now - timedelta(days=390)))
        else:
            q = 220.0 if r[1] == "SKU-CAB-ALU35" else float(rng.randint(6, 16))
            events.append(LedgerEvent(sid, "OPENING", q, cost, now - timedelta(days=rng.randint(240, 410))))

    pending_po = {1: 0, 2: 300, 3: 250, 7: 8, 8: 3, 9: 3, 10: 20, 11: 24}
    in_transit = {1: 30, 5: 4, 7: 2, 8: 1, 10: 6, 11: 4}
    fsn = compute_fsn_abc(skus, events, pending_po, in_transit, as_of=now)

    # Sites & 30-day generation
    inst_specs = [
        ("SCHOOL", "Govt. High School", "ON_GRID", 10.0),
        ("COLLEGE", "Govt. Degree College", "ON_GRID", 25.0),
        ("POLICE_STATION", "Police Station", "HYBRID", 7.5),
        ("DISTRICT_COURT", "District Court", "ON_GRID", 30.0),
        ("GOVT_OFFICE", "Collectorate Office", "ON_GRID", 15.0),
        ("SCHOOL", "KGBV Residential School", "OFF_GRID", 5.0),
    ]
    sites = []
    by_day = {}
    dist_map = {}
    conn_counts = {"ONLINE": 0, "DELAYED": 0, "OFFLINE": 0, "MANUAL_SITE": 0}
    total_faults = 0
    total_grid_down = 0
    total_intervals = 0
    for i in range(30):
        dcode, dname, blat, blng = districts[i % len(districts)]
        it, ilab, pt, cap = inst_specs[i % len(inst_specs)]
        conn = "OFFLINE" if i in (6, 17, 25) else "DELAYED" if i in (11, 22) else "MANUAL_SITE" if i == 29 else "ONLINE"
        conn_counts[conn] += 1
        gens = []
        faults = 0
        gdown = 0
        for d_off in range(29, -1, -1):
            day_k = (now - timedelta(days=d_off)).strftime("%Y-%m-%d")
            gd = (pt == "ON_GRID") and (rng.random() < 0.06)
            fl = (d_off == 0 and i in (2, 13)) or (d_off == 1 and i == 19)
            g = round(cap * 4.2 * (rng.uniform(0.1, 0.35) if (gd or fl) else rng.uniform(0.80, 1.07)), 1)
            gens.append(g)
            by_day[day_k] = round(by_day.get(day_k, 0.0) + g, 1)
            if gd:
                gdown += 1
            if fl:
                faults += 1
        total_faults += faults
        total_grid_down += gdown
        total_intervals += 30
        kpis = compute_site_kpis(cap, 4.2, gens, faults, 30, gdown)
        sites.append({
            "site_code": f"JH-{dcode}-{it[:3]}-{i+1:03d}",
            "name": f"{dname} {ilab} {i//12+1}",
            "institution_type": it,
            "district": dname,
            "plant_type": pt,
            "capacity_kwp": cap,
            "latitude": round(blat + rng.uniform(-0.14, 0.14), 5),
            "longitude": round(blng + rng.uniform(-0.14, 0.14), 5),
            "connectivity_status": conn,
            "ooorja_device_id": f"RO-C485-{4001+i}",
            **kpis,
        })
        dm = dist_map.setdefault(dname, {"district": dname, "sites": 0, "capacity_kwp": 0.0, "generation_30d_kwh": 0.0, "offline": 0})
        dm["sites"] += 1
        dm["capacity_kwp"] = round(dm["capacity_kwp"] + cap, 1)
        dm["generation_30d_kwh"] = round(dm["generation_30d_kwh"] + kpis["total_generation_kwh"], 1)
        if conn == "OFFLINE":
            dm["offline"] += 1

    total_kwp = round(sum(s["capacity_kwp"] for s in sites), 1)
    total_gen = round(sum(s["total_generation_kwh"] for s in sites), 1)
    uptime = round((((total_intervals - total_grid_down) - total_faults) / max(1, total_intervals - total_grid_down)) * 100.0, 2)

    pos = [
        {"po_number": "APS/PO/25-26/001", "vendor_name": "Jharkhand Solar Components", "order_date": str(today - timedelta(days=95)), "expected_delivery_date": str(today - timedelta(days=88)), "status": "FULLY_RECEIVED", "total_ordered_qty": 280, "total_accepted_qty": 280, "total_rejected_qty": 0, "total_pending_qty": 0, "fulfilled_pct": 100.0, "order_value_inr": 29600, "days_overdue": 0},
        {"po_number": "APS/PO/25-26/002", "vendor_name": "Eastern Power Inverters Ltd.", "order_date": str(today - timedelta(days=68)), "expected_delivery_date": str(today - timedelta(days=48)), "status": "PARTIALLY_RECEIVED", "total_ordered_qty": 18, "total_accepted_qty": 12, "total_rejected_qty": 1, "total_pending_qty": 6, "fulfilled_pct": 66.7, "order_value_inr": 952000, "days_overdue": 48},
        {"po_number": "APS/PO/25-26/003", "vendor_name": "Resonant Electronics Pvt. Ltd.", "order_date": str(today - timedelta(days=42)), "expected_delivery_date": str(today - timedelta(days=25)), "status": "PARTIALLY_RECEIVED", "total_ordered_qty": 60, "total_accepted_qty": 52, "total_rejected_qty": 0, "total_pending_qty": 8, "fulfilled_pct": 86.7, "order_value_inr": 182000, "days_overdue": 25},
        {"po_number": "APS/PO/25-26/004", "vendor_name": "Chotanagpur PV Modules LLP", "order_date": str(today - timedelta(days=35)), "expected_delivery_date": str(today - timedelta(days=12)), "status": "PARTIALLY_RECEIVED", "total_ordered_qty": 60, "total_accepted_qty": 40, "total_rejected_qty": 2, "total_pending_qty": 20, "fulfilled_pct": 66.7, "order_value_inr": 792000, "days_overdue": 12},
        {"po_number": "APS/PO/25-26/005", "vendor_name": "Bharat Energy Storage Corp.", "order_date": str(today - timedelta(days=28)), "expected_delivery_date": str(today - timedelta(days=5)), "status": "ISSUED", "total_ordered_qty": 24, "total_accepted_qty": 0, "total_rejected_qty": 0, "total_pending_qty": 24, "fulfilled_pct": 0.0, "order_value_inr": 355200, "days_overdue": 5},
        {"po_number": "APS/PO/25-26/006", "vendor_name": "Jharkhand Solar Components", "order_date": str(today - timedelta(days=21)), "expected_delivery_date": str(today + timedelta(days=4)), "status": "PARTIALLY_RECEIVED", "total_ordered_qty": 1400, "total_accepted_qty": 850, "total_rejected_qty": 0, "total_pending_qty": 550, "fulfilled_pct": 60.7, "order_value_inr": 98000, "days_overdue": 0},
    ]

    challans = [
        {"challan_no": "DC/26/001", "from_location": "Ranchi Central Warehouse", "to_location": "Dhanbad District Hub", "vehicle_no": "JH01CD4412", "eway_bill_no": "EWB88314510", "days_in_transit": 14, "is_delayed": True, "status": "IN_TRANSIT", "value_in_transit_inr": 18900, "lines": [{"sku_code": "SKU-LOG-4G", "dispatched_qty": 2, "received_qty": 0}, {"sku_code": "SKU-MC4-01", "dispatched_qty": 30, "received_qty": 0}]},
        {"challan_no": "DC/26/002", "from_location": "Ranchi Central Warehouse", "to_location": "Hazaribagh Hub", "vehicle_no": "JH10EF8821", "eway_bill_no": "EWB77492104", "days_in_transit": 10, "is_delayed": True, "status": "DISCREPANCY", "value_in_transit_inr": 58000, "lines": [{"sku_code": "SKU-INV-10K", "dispatched_qty": 2, "received_qty": 1}, {"sku_code": "SKU-SPD-DC", "dispatched_qty": 4, "received_qty": 4}]},
        {"challan_no": "DC/26/003", "from_location": "Ranchi Central Warehouse", "to_location": "East Singhbhum Hub", "vehicle_no": "JH05GH2190", "eway_bill_no": "EWB55612098", "days_in_transit": 6, "is_delayed": False, "status": "IN_TRANSIT", "value_in_transit_inr": 66160, "lines": [{"sku_code": "SKU-BAT-150", "dispatched_qty": 4, "received_qty": 0}, {"sku_code": "SKU-CBL-DC4", "dispatched_qty": 120, "received_qty": 0}]},
        {"challan_no": "DC/26/004", "from_location": "Ranchi Central Warehouse", "to_location": "Bokaro District Hub", "vehicle_no": "JH09JK5503", "eway_bill_no": "EWB44190812", "days_in_transit": 3, "is_delayed": False, "status": "IN_TRANSIT", "value_in_transit_inr": 86080, "lines": [{"sku_code": "SKU-PV-550", "dispatched_qty": 6, "received_qty": 0}, {"sku_code": "SKU-CBL-DC6", "dispatched_qty": 80, "received_qty": 0}]},
        {"challan_no": "DC/26/005", "from_location": "Ranchi Central Warehouse", "to_location": "Giridih Hub", "vehicle_no": "JH11NP3310", "eway_bill_no": "EWB22984122", "days_in_transit": 0, "is_delayed": False, "status": "CLOSED", "value_in_transit_inr": 0, "lines": [{"sku_code": "SKU-CLG-KIT", "dispatched_qty": 4, "received_qty": 4}]},
    ]

    tickets = [
        {"ticket_no": "TKT-2026-101", "site_code": sites[2]["site_code"], "site_name": sites[2]["name"], "district": sites[2]["district"], "severity": "CRITICAL", "fault_category": "INVERTER", "fault_code": "E04_DC_OVERVOLT", "description": "DC surge detected during afternoon peak.", "assigned_to": None, "age_or_mttr_hours": 6.2, "sla_breached": False, "warranty_eligible": False, "status": "OPEN"},
        {"ticket_no": "TKT-2026-102", "site_code": sites[13]["site_code"], "site_name": sites[13]["name"], "district": sites[13]["district"], "severity": "HIGH", "fault_category": "INVERTER", "fault_code": "E12_GRID_FAULT", "description": "Frequent tripping after feeder fluctuation.", "assigned_to": "Anil Mahto", "age_or_mttr_hours": 18.4, "sla_breached": False, "warranty_eligible": False, "status": "ASSIGNED"},
        {"ticket_no": "TKT-2026-103", "site_code": sites[6]["site_code"], "site_name": sites[6]["name"], "district": sites[6]["district"], "severity": "MEDIUM", "fault_category": "LOGGER_OFFLINE", "fault_code": "COMM_TIMEOUT", "description": "Ooorja 4G gateway offline.", "assigned_to": "Ravi Kumar", "age_or_mttr_hours": 34.0, "sla_breached": True, "warranty_eligible": False, "status": "IN_PROGRESS"},
        {"ticket_no": "TKT-2026-105", "site_code": sites[19]["site_code"], "site_name": sites[19]["name"], "district": sites[19]["district"], "severity": "HIGH", "fault_category": "WIRING", "fault_code": "E08_ISO_LOW", "description": "MC4 connector burnt; awaiting spare.", "assigned_to": "Deepak Oraon", "age_or_mttr_hours": 42.1, "sla_breached": True, "warranty_eligible": False, "status": "AWAITING_SPARE"},
        {"ticket_no": "TKT-2026-106", "site_code": sites[1]["site_code"], "site_name": sites[1]["name"], "district": sites[1]["district"], "severity": "CRITICAL", "fault_category": "INVERTER", "fault_code": "E02_IGBT_FAIL", "description": "IGBT replaced under OEM warranty.", "assigned_to": "Anil Mahto", "age_or_mttr_hours": 18.0, "sla_breached": False, "warranty_eligible": True, "status": "CLOSED"},
        {"ticket_no": "TKT-2026-109", "site_code": sites[4]["site_code"], "site_name": sites[4]["name"], "district": sites[4]["district"], "severity": "LOW", "fault_category": "GRID", "fault_code": "GRID_DOWN", "description": "Feeder outage (excluded from SLA).", "assigned_to": "System", "age_or_mttr_hours": 5.0, "sla_breached": False, "warranty_eligible": False, "status": "CLOSED"},
    ]

    snapshot = {
        "summary": {
            "fleet": {
                "total_sites": len(sites),
                "total_capacity_kwp": total_kwp,
                "connectivity": conn_counts,
                "generation_30d_kwh": total_gen,
                "avg_cuf_pct": round((total_gen / (total_kwp * 24.0 * 30.0)) * 100.0, 2),
                "uptime_pct": uptime,
                "daily_trend": [{"date": k, "generation_kwh": by_day[k]} for k in sorted(by_day.keys())[-14:]],
            },
            "inventory": {
                "total_skus": fsn["total_skus"],
                "total_stock_value_inr": fsn["total_stock_value_inr"],
                "dead_stock_value_inr": fsn["dead_stock_value_inr"],
                "dead_stock_pct": fsn["dead_stock_pct"],
                "fsn_counts": fsn["fsn_counts"],
                "reorder_alert_count": fsn["reorder_alert_count"],
            },
            "procurement": {"total_pos": len(pos), "overdue_pos": sum(1 for p in pos if p["days_overdue"] > 0), "pending_po_value_inr": 1076000},
            "motion": {"open_challans": sum(1 for c in challans if c["status"] != "CLOSED"), "delayed_challans": sum(1 for c in challans if c["is_delayed"])},
            "maintenance": {"open_tickets": sum(1 for t in tickets if t["status"] != "CLOSED"), "critical_open": 1, "avg_mttr_hours": 18.0},
            "districts": sorted(dist_map.values(), key=lambda x: x["generation_30d_kwh"], reverse=True),
        },
        "fsn": fsn,
        "pos": pos,
        "challans": challans,
        "sites": sites,
        "tickets": tickets,
        "ooorja": {
            "portal_name": "Ooorja Rush (Resonant Electronics)",
            "portal_url": "https://rush.ooorja.com",
            "api_configured": False,
            "active_mode": "CSV_BRIDGE_READY",
            "mapped_devices": len(sites),
            "note": "Awaiting authorized API credentials from Resonant Electronics. Use CSV export bridge until live keys are added to .env.",
        },
        "ledger": [
            {"id": idx + 1, "txn_type": ev.txn_type, "sku_code": skus[ev.sku_id - 1].sku_code, "sku_name": skus[ev.sku_id - 1].name, "location": "Ranchi Central Warehouse (HO)", "qty_delta": ev.qty_delta, "unit_cost_inr": ev.unit_cost_inr, "ref_doc_type": ev.txn_type, "ref_doc_id": f"DOC-{1000 + idx}", "performed_by": "SYSTEM", "occurred_at": ev.occurred_at.isoformat()}
            for idx, ev in enumerate(sorted(events, key=lambda x: x.occurred_at, reverse=True)[:35])
        ],
        "vendors_scorecard": compute_vendor_scorecard([
            POSummaryRow(p["po_number"], idx % 5 + 1, p["vendor_name"], date.fromisoformat(p["order_date"]), date.fromisoformat(p["expected_delivery_date"]), date.fromisoformat(p["order_date"]) + timedelta(days=7 if idx != 1 else 22) if p["total_accepted_qty"] > 0 else None, p["status"], p["total_ordered_qty"], p["total_accepted_qty"], p["total_rejected_qty"], p["order_value_inr"])
            for idx, p in enumerate(pos)
        ], as_of=today),
        "tender_costs": compute_tender_summary([
            TenderCostRow("JREDA/2025/GCRTS/LOT-1", "Schools & Colleges (Lot 1)", 420.0, 12, 210.0, round(total_gen * 0.45, 1), 1150000.0, 84500.0, 2),
            TenderCostRow("JREDA/2025/OFFGRID/LOT-2", "Police Stations & Outposts", 210.0, 8, 95.0, round(total_gen * 0.22, 1), 620000.0, 56200.0, 2),
            TenderCostRow("JREDA/2026/INST/LOT-3", "District Courts & Govt Offices", 360.0, 10, 175.0, round(total_gen * 0.33, 1), 980000.0, 41800.0, 1),
        ]),
        "ref": {
            "vendors": [
                {"id": 1, "name": "Jharkhand Solar Components Pvt. Ltd."},
                {"id": 2, "name": "Resonant Electronics Pvt. Ltd."},
                {"id": 3, "name": "Eastern Power Inverters Ltd."},
                {"id": 4, "name": "Chotanagpur PV Modules LLP"},
                {"id": 5, "name": "Bharat Energy Storage Corp."},
            ],
            "locations": [
                {"id": 1, "name": "Ranchi Central Warehouse (HO)", "type": "CENTRAL_WAREHOUSE"},
                {"id": 2, "name": "Dhanbad District Store Hub", "type": "DISTRICT_HUB"},
                {"id": 3, "name": "Hazaribagh District Store Hub", "type": "DISTRICT_HUB"},
                {"id": 4, "name": "East Singhbhum District Hub", "type": "DISTRICT_HUB"},
                {"id": 5, "name": "Bokaro District Store Hub", "type": "DISTRICT_HUB"},
            ],
            "skus": [
                {"id": s.sku_id, "code": s.sku_code, "name": s.name, "unit_cost_inr": s.unit_cost_inr}
                for s in skus
            ],
        },
    }

    out_path = ROOT / "frontend" / "demo_data.js"
    out_path.write_text("window.APS_DEMO_DATA = " + json.dumps(snapshot, indent=2) + ";\n", encoding="utf-8")

    # Also write sample CSV export matching Ooorja Rush bridge
    data_dir = BACKEND / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    csv_path = data_dir / "sample_ooorja_export.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["timestamp", "device_id", "site_code", "ac_power_kw", "energy_today_kwh", "energy_total_kwh", "grid_voltage_v", "grid_status", "inverter_temp_c", "fault_code", "rssi_dbm"])
        for s in sites[:8]:
            for hr in (9, 12, 15):
                ts = (now - timedelta(days=1)).replace(hour=hr, minute=0, second=0, microsecond=0)
                pwr = round(s["capacity_kwp"] * (0.45 if hr != 12 else 0.72), 2)
                et = round(s["capacity_kwp"] * (1.1 if hr == 9 else 2.6 if hr == 12 else 4.1), 2)
                w.writerow([ts.strftime("%Y-%m-%d %H:%M:%S"), s["ooorja_device_id"], s["site_code"], pwr, et, round(12000 + et, 2), 232.0, "UP", 42.5, "", -74])

    # Also write sanitized sample Ooorja Issues CSV matching exact real 11-column export schema
    issues_csv_path = data_dir / "sample_ooorja_issues.csv"
    with issues_csv_path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(list(range(11)))
        w.writerow(["issueId", "Title", "Org", "Location", "Created By", "Fixed By", "Level", "Status", "Fixed At", "Created At", "Comments"])
        w.writerow(["demo01", "MAINS OVER VOLTAGE ", "_.demo.jreda.apspower", "RO-C485-4001", "Sample Polytechnic Ranchi", "", "Level 0", "closed", "0", "02/02/2026 12:50 PM", ""])
        w.writerow(["demo02", "MAINS OVER VOLTAGE ", "_.demo.jreda.apspower", "RO-C485-4001", "Sample Polytechnic Ranchi", "", "Level 1", "closed", "0", "02/02/2026 01:05 PM", ""])
        w.writerow(["demo03", "OVER TEMPRATURE", "_.demo.jreda.apspower", "RO-C485-4002", "Sample Block Office", "", "Level 1", "closed", "0", "01/06/2026 12:17 PM", ""])
        w.writerow(["demo04", "MAINS RELAY FAILURE", "_.demo.jreda.apspower", "RO-C485-4003", "Sample Govt Building", "", "Level 3", "open", "0", "06/05/2026 01:42 PM", ""])
        w.writerow(["demo05", "INTERNAL COMMS FAILURE", "_.demo.jreda.apspower", "RO-C485-4004", "Sample Govt Building", "", "Level 3", "open", "0", "15/05/2026 01:13 PM", ""])

    print(f"[PASS] Generated {out_path} ({len(sites)} sites, {fsn['total_skus']} SKUs, {fsn['reorder_alert_count']} reorder alerts)")
    print(f"[PASS] Generated {csv_path}")
    print(f"[PASS] Generated {issues_csv_path}")


if __name__ == "__main__":
    run_unit_checks()
    build_demo_snapshot()
