"""Deterministic sanitized Jharkhand seed dataset for APS Power RMS + IMS.

Uses realistic public-sector site structures, INR pricing, and JREDA-style tender
configurations — NO real credentials, private vendor pricing, or confidential GPS data.
"""
from __future__ import annotations

import csv
import random
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import BASE_DIR
from app.auth import hash_password
from app.models import (
    AssetSerial,
    Challan,
    ChallanLine,
    District,
    ExternalDeviceMapping,
    FaultTicket,
    GRN,
    GRNLine,
    Location,
    POLine,
    PurchaseOrder,
    SKU,
    Site,
    StockLedger,
    SyncJob,
    TelemetryReading,
    Tender,
    TicketSpare,
    User,
    Vendor,
)


DISTRICTS = [
    ("RNC", "Ranchi", "South Chotanagpur", 23.3441, 85.3096),
    ("DHN", "Dhanbad", "North Chotanagpur", 23.7957, 86.4304),
    ("ESB", "East Singhbhum", "Kolhan", 22.8046, 86.2029),
    ("BOK", "Bokaro", "North Chotanagpur", 23.6693, 86.1511),
    ("HZB", "Hazaribagh", "North Chotanagpur", 23.9925, 85.3637),
    ("GRD", "Giridih", "North Chotanagpur", 24.1913, 86.3009),
    ("DEO", "Deoghar", "Santhal Pargana", 24.4852, 86.6948),
    ("PLM", "Palamu", "Palamu", 24.0419, 84.0725),
    ("DMK", "Dumka", "Santhal Pargana", 24.2676, 87.2497),
    ("RMG", "Ramgarh", "North Chotanagpur", 23.6307, 85.5193),
    ("WSB", "West Singhbhum", "Kolhan", 22.5562, 85.8042),
    ("GML", "Gumla", "South Chotanagpur", 23.0434, 84.5396),
]

TENDERS = [
    ("JREDA/2025/GCRTS/LOT-1", "WO-JR-2025-114", "Grid-Connected Rooftop Solar — Schools & Colleges (Lot 1)", 420.0, 5, 98.0, 75.0, 24, date(2025, 4, 1)),
    ("JREDA/2025/OFFGRID/LOT-2", "WO-JR-2025-208", "Hybrid/Off-Grid Solar — Police Stations & Outposts", 210.0, 5, 97.5, 72.0, 18, date(2025, 6, 15)),
    ("JREDA/2026/INST/LOT-3", "WO-JR-2026-019", "Public Buildings Solar — District Courts & Govt Offices", 360.0, 5, 98.5, 76.0, 24, date(2026, 1, 10)),
]

# (sku_code, name, category, uom, tracking, ved, cost_inr, warranty_mo, lead_d, safety, moq, profile)
# profile: "FAST", "SLOW", "NON_MOVING", "INSURANCE"
SKUS = [
    ("SKU-MC4-01", "MC4 Connector Pair (IP68, 1000V)", "Connector", "Nos", "BULK", "VITAL", 110, 12, 5, 40, 50, "FAST"),
    ("SKU-CBL-DC4", "Solar DC Cable 4 sq.mm (Red/Black)", "Cable", "Meter", "BULK", "VITAL", 58, 24, 7, 200, 100, "FAST"),
    ("SKU-CBL-DC6", "Solar DC Cable 6 sq.mm (Red/Black)", "Cable", "Meter", "BULK", "VITAL", 86, 24, 7, 150, 100, "FAST"),
    ("SKU-CBL-AC10", "Armoured AC Cable 10 sq.mm 4-Core", "Cable", "Meter", "BULK", "ESSENTIAL", 245, 24, 10, 80, 50, "FAST"),
    ("SKU-FUS-15A", "DC String Fuse 15A 1000V gPV", "Protection", "Nos", "BULK", "VITAL", 95, 6, 5, 25, 20, "FAST"),
    ("SKU-SPD-DC", "DC Surge Protection Device (Type 2)", "Protection", "Nos", "BULK", "VITAL", 1350, 24, 8, 8, 5, "FAST"),
    ("SKU-SPD-AC", "AC Surge Protection Device 3-Phase", "Protection", "Nos", "BULK", "VITAL", 1850, 24, 8, 6, 4, "FAST"),
    ("SKU-MCB-32", "AC MCB 32A Double Pole", "Protection", "Nos", "BULK", "ESSENTIAL", 420, 18, 5, 12, 10, "FAST"),
    ("SKU-MCB-63", "DC Circuit Breaker 63A 2-Pole", "Protection", "Nos", "BULK", "VITAL", 1650, 18, 7, 8, 5, "FAST"),
    ("SKU-LUG-16", "Copper Cable Lug 16 sq.mm (Pack)", "Consumable", "Nos", "BULK", "DESIRABLE", 35, 0, 4, 50, 50, "FAST"),
    ("SKU-EAR-CMP", "Earthing Backfill Compound (25 kg)", "Earthing", "Nos", "BULK", "ESSENTIAL", 620, 0, 6, 15, 10, "FAST"),
    ("SKU-CLG-KIT", "PV Panel Cleaning Brush + Rod Kit", "Consumable", "Set", "BULK", "DESIRABLE", 1450, 6, 7, 6, 4, "FAST"),
    ("SKU-LOG-4G", "Ooorja-Compatible 4G Modbus Data Logger", "Data Logger", "Nos", "SERIALIZED", "VITAL", 7800, 24, 14, 4, 2, "FAST"),
    ("SKU-INV-5K", "Solar PCU / Hybrid Inverter 5 kVA", "Inverter/PCU", "Nos", "SERIALIZED", "VITAL", 46500, 60, 18, 2, 1, "FAST"),
    ("SKU-INV-10K", "On-Grid String Inverter 10 kW", "Inverter/PCU", "Nos", "SERIALIZED", "VITAL", 58000, 60, 18, 2, 1, "FAST"),
    ("SKU-PV-550", "Mono PERC Bifacial PV Module 550 Wp", "PV Module", "Nos", "SERIALIZED", "VITAL", 13200, 120, 15, 10, 8, "FAST"),
    ("SKU-BAT-150", "Solar Tubular Battery 12V 150Ah C10", "Battery", "Nos", "SERIALIZED", "VITAL", 14800, 60, 12, 8, 4, "FAST"),
    ("SKU-LA-ESE", "Lightning Arrestor (Copper Conventional)", "Earthing", "Nos", "BULK", "ESSENTIAL", 2600, 36, 10, 4, 2, "SLOW"),
    ("SKU-INV-25K", "On-Grid String Inverter 25 kW 3-Phase", "Inverter/PCU", "Nos", "SERIALIZED", "VITAL", 122000, 60, 21, 1, 1, "SLOW"),
    ("SKU-AJB-4", "DC Array Junction Box (4-in / 1-out)", "Protection", "Nos", "BULK", "ESSENTIAL", 4900, 24, 10, 3, 2, "SLOW"),
    ("SKU-ACDB-3P", "AC Distribution Box 3-Phase IP65", "Protection", "Nos", "BULK", "ESSENTIAL", 7400, 24, 10, 2, 1, "SLOW"),
    ("SKU-MTR-NET", "Bi-Directional Smart Net Meter 3-Phase", "Data Logger", "Nos", "SERIALIZED", "VITAL", 6800, 36, 16, 2, 2, "SLOW"),
    ("SKU-EAR-ROD", "Copper Bonded Earthing Electrode 3m", "Earthing", "Nos", "BULK", "ESSENTIAL", 1950, 36, 8, 6, 4, "SLOW"),
    ("SKU-STR-CLM", "Mid/End Module Clamp Set (Anodized)", "Mounting", "Set", "BULK", "DESIRABLE", 180, 36, 7, 25, 20, "SLOW"),
    ("SKU-MNT-R1", "GI Hot-Dip Mounting Rail 2.4m", "Mounting", "Nos", "BULK", "ESSENTIAL", 1350, 60, 14, 10, 10, "SLOW"),
    ("SKU-INV-50K", "Utility String Inverter 50 kW (Legacy)", "Inverter/PCU", "Nos", "SERIALIZED", "VITAL", 215000, 60, 30, 1, 1, "INSURANCE"),
    ("SKU-PV-330", "Poly PV Module 330 Wp (Legacy Lot)", "PV Module", "Nos", "SERIALIZED", "DESIRABLE", 8400, 120, 21, 0, 1, "NON_MOVING"),
    ("SKU-BAT-200G", "Gel VRLA Battery 12V 200Ah (Old Spec)", "Battery", "Nos", "SERIALIZED", "DESIRABLE", 21500, 36, 21, 0, 1, "NON_MOVING"),
    ("SKU-PWM-60", "PWM Charge Controller 48V 60A (Legacy)", "Inverter/PCU", "Nos", "BULK", "DESIRABLE", 9200, 12, 15, 0, 1, "NON_MOVING"),
    ("SKU-INV-2K-OLD", "Off-Grid Inverter 2 kVA (Discontinued)", "Inverter/PCU", "Nos", "SERIALIZED", "DESIRABLE", 22000, 24, 25, 0, 1, "NON_MOVING"),
    ("SKU-CAB-PVC", "PVC Flexible Conduit 25mm Roll", "Consumable", "Roll", "BULK", "DESIRABLE", 890, 0, 6, 4, 2, "SLOW"),
    ("SKU-SIM-IND", "M2M Industrial 4G SIM Card (Annual)", "Data Logger", "Nos", "BULK", "VITAL", 650, 12, 5, 10, 10, "FAST"),
    ("SKU-MNT-BOLT", "SS304 Fastener & Nut-Bolt Kit", "Mounting", "Set", "BULK", "DESIRABLE", 410, 24, 5, 15, 10, "FAST"),
    ("SKU-THM-PST", "Inverter Heatsink Thermal Paste", "Consumable", "Nos", "BULK", "DESIRABLE", 380, 0, 5, 4, 5, "NON_MOVING"),
    ("SKU-CAB-ALU35", "Aluminium Armoured Cable 35 sq.mm", "Cable", "Meter", "BULK", "DESIRABLE", 310, 12, 14, 0, 25, "NON_MOVING"),
]

VENDORS = [
    ("VND-001", "Jharkhand Solar Components Pvt. Ltd.", "20AABCJ1234F1Z5", "Rakesh Verma", "9835011223", "sales@jhsolar.example", "Cable,Connector,Protection", 6),
    ("VND-002", "Resonant Electronics Pvt. Ltd.", "07AABCR5566K1Z2", "Ooorja Support", "8595037951", "query@resonant-sys.com", "Data Logger,RMS", 14),
    ("VND-003", "Eastern Power Inverters Ltd.", "19AABCE7788M1Z9", "Sanjay Ghosh", "9830099112", "orders@easterninv.example", "Inverter/PCU", 17),
    ("VND-004", "Chotanagpur PV Modules LLP", "20AADCC2345N1Z1", "Anita Mahato", "9431122334", "dispatch@cpvmodules.example", "PV Module", 14),
    ("VND-005", "Bharat Energy Storage Corp.", "27AABCB9900P1Z7", "Deepak Nair", "9820044556", "b2b@bharatstorage.example", "Battery", 12),
    ("VND-006", "Ranchi Steel & Structures", "20AAHCR3412Q1Z3", "Manoj Singh", "9771455667", "supply@ranchisteel.example", "Mounting,Earthing", 10),
    ("VND-007", "Kaveri Switchgear Solutions", "20AABCK6789R1Z8", "Pooja Kumari", "9934011998", "sales@kaverisg.example", "Protection,Consumable", 7),
    ("VND-008", "Metro M2M Connectivity", "07AADCM8811S1Z4", "Vikram Joshi", "9811022887", "iot@metrom2m.example", "Data Logger,SIM", 5),
]


def _generate_sample_ooorja_csv(sites: list[Site], mappings: list[ExternalDeviceMapping], now: datetime) -> Path:
    """Write a realistic downloadable sample CSV matching Ooorja Rush export bridge."""
    data_dir = BASE_DIR / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    csv_path = data_dir / "sample_ooorja_export.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow([
            "timestamp", "device_id", "site_code", "ac_power_kw", "energy_today_kwh",
            "energy_total_kwh", "grid_voltage_v", "grid_status", "inverter_temp_c", "fault_code", "rssi_dbm",
        ])
        for site, mp in list(zip(sites, mappings))[:8]:
            for h in (9, 12, 15):
                ts = (now - timedelta(days=1)).replace(hour=h, minute=0, second=0, microsecond=0)
                pwr = round(site.capacity_kwp * (0.45 if h != 12 else 0.72), 2)
                e_today = round(site.capacity_kwp * (1.1 if h == 9 else 2.6 if h == 12 else 4.1), 2)
                writer.writerow([
                    ts.strftime("%Y-%m-%d %H:%M:%S"), mp.external_device_id, site.site_code,
                    pwr, e_today, round(12000 + e_today, 2), 232.0, "UP", 42.5, "", -74,
                ])
    return csv_path


def seed_database(db: Session, force: bool = False) -> dict:
    """Populate database with deterministic sanitized Jharkhand operational data."""
    existing = db.scalar(select(func.count(District.id))) or 0
    if existing > 0 and not force:
        return {"seeded": False, "message": "Database already populated."}

    rng = random.Random(20261220)
    now = datetime.now(timezone.utc)
    today = date.today()

    # 1. Districts
    district_objs: list[District] = []
    dist_coords: dict[int, tuple[float, float]] = {}
    for code, name, region, lat, lng in DISTRICTS:
        d = District(code=code, name=name, region=region)
        db.add(d)
        db.flush()
        district_objs.append(d)
        dist_coords[d.id] = (lat, lng)

    # 2. Tenders
    tender_objs: list[Tender] = []
    for row in TENDERS:
        t = Tender(
            tender_code=row[0], work_order_no=row[1], title=row[2],
            allocated_kwp=row[3], cmc_years=row[4], sla_uptime_pct=row[5],
            sla_pr_pct=row[6], max_mttr_hours=row[7], start_date=row[8],
        )
        db.add(t)
        db.flush()
        tender_objs.append(t)

    # 3. Warehouses & District Hubs
    ranchi_wh = Location(
        code="WH-RANCHI", name="Ranchi Central Warehouse (HO)",
        location_type="CENTRAL_WAREHOUSE", district_id=district_objs[0].id,
        contact_name="Suresh Prasad", contact_phone="9431010001",
    )
    rma_loc = Location(
        code="QRT-RMA", name="Ranchi RMA / Warranty Quarantine",
        location_type="QUARANTINE_RMA", district_id=district_objs[0].id,
        contact_name="Suresh Prasad", contact_phone="9431010001",
    )
    db.add_all([ranchi_wh, rma_loc])
    db.flush()

    hub_locs: list[Location] = []
    for d in district_objs[:6]:
        hub = Location(
            code=f"HUB-{d.code}", name=f"{d.name} District Store Hub",
            location_type="DISTRICT_HUB", district_id=d.id,
            contact_name=f"{d.name} Coordinator", contact_phone=f"94310{rng.randint(10000,99999)}",
        )
        db.add(hub)
        db.flush()
        hub_locs.append(hub)

    # 4. 30 Public Solar Sites across Jharkhand
    inst_specs = [
        ("SCHOOL", "Govt. High School", "ON_GRID", 10.0, 0),
        ("COLLEGE", "Govt. Degree College", "ON_GRID", 25.0, 0),
        ("POLICE_STATION", "Police Station", "HYBRID", 7.5, 1),
        ("DISTRICT_COURT", "District Court Complex", "ON_GRID", 30.0, 2),
        ("GOVT_OFFICE", "Block / Collectorate Office", "ON_GRID", 15.0, 2),
        ("SCHOOL", "Kasturba Gandhi Balika Vidyalaya", "OFF_GRID", 5.0, 1),
    ]
    site_objs: list[Site] = []
    mappings: list[ExternalDeviceMapping] = []
    for i in range(30):
        d = district_objs[i % len(district_objs)]
        inst_type, inst_label, plant_type, cap, t_idx = inst_specs[i % len(inst_specs)]
        site_code = f"JH-{d.code}-{inst_type[:3]}-{i+1:03d}"
        base_lat, base_lng = dist_coords[d.id]
        site_loc = Location(
            code=site_code, name=f"{inst_label} ({d.name} #{i//len(district_objs)+1})",
            location_type="SITE", district_id=d.id,
        )
        db.add(site_loc)
        db.flush()

        # Simulate realistic connectivity distribution
        conn = "ONLINE"
        last_seen = now - timedelta(minutes=rng.randint(4, 22))
        if i in (6, 17, 25):
            conn = "OFFLINE"
            last_seen = now - timedelta(hours=rng.randint(6, 38))
        elif i in (11, 22):
            conn = "DELAYED"
            last_seen = now - timedelta(minutes=rng.randint(45, 95))
        elif i == 29:
            conn = "MANUAL_SITE"
            last_seen = now - timedelta(hours=18)

        site = Site(
            site_code=site_code,
            name=f"{d.name} {inst_label} {i//len(district_objs)+1}",
            institution_type=inst_type,
            tender_id=tender_objs[t_idx].id,
            district_id=d.id,
            location_id=site_loc.id,
            block_name=f"{d.name} Sadar",
            latitude=round(base_lat + rng.uniform(-0.14, 0.14), 5),
            longitude=round(base_lng + rng.uniform(-0.14, 0.14), 5),
            plant_type=plant_type,
            capacity_kwp=cap,
            battery_capacity_kwh=round(cap * 2.4, 1) if plant_type != "ON_GRID" else 0.0,
            expected_specific_yield=4.25 if d.region != "Santhal Pargana" else 4.10,
            commissioning_date=today - timedelta(days=rng.randint(120, 540)),
            custodian_name=f"Officer In-Charge {d.name}",
            custodian_phone=f"9835{rng.randint(100000,999999)}",
            connectivity_status=conn,
            last_seen_at=last_seen,
        )
        db.add(site)
        db.flush()
        site_objs.append(site)

        mp = ExternalDeviceMapping(
            portal_name="OOORJA_RUSH",
            external_site_id=f"ORJ-S-{1001+i}",
            external_device_id=f"RO-C485-{4001+i}",
            site_id=site.id,
            inverter_serial=f"INV-{d.code}-{202500+i}",
        )
        db.add(mp)
        mappings.append(mp)

    # 5. Vendors & SKUs
    vendor_objs: list[Vendor] = []
    for row in VENDORS:
        v = Vendor(
            vendor_code=row[0], name=row[1], gstin=row[2], contact_name=row[3],
            phone=row[4], email=row[5], categories=row[6], avg_lead_time_days=row[7],
        )
        db.add(v)
        db.flush()
        vendor_objs.append(v)

    sku_objs: list[SKU] = []
    sku_profile: dict[int, str] = {}
    for row in SKUS:
        s = SKU(
            sku_code=row[0], name=row[1], category=row[2], uom=row[3],
            tracking_mode=row[4], ved_class=row[5], unit_cost_inr=float(row[6]),
            warranty_months=row[7], lead_time_days=row[8], safety_stock_qty=float(row[9]),
            moq=float(row[10]),
        )
        db.add(s)
        db.flush()
        sku_objs.append(s)
        sku_profile[s.id] = row[11]

    # 6. Opening stock + 365 days of realistic consumption driving crisp F, S, N buckets
    for s in sku_objs:
        prof = sku_profile[s.id]
        if prof == "FAST":
            opening = max(s.safety_stock_qty * 3.0, 20.0) if s.tracking_mode == "BULK" else 14.0
            if s.sku_code in ("SKU-MC4-01", "SKU-FUS-15A", "SKU-LOG-4G", "SKU-SPD-DC"):
                opening *= 0.55  # deliberately tight so ROP reorder alerts trigger realistically!
            db.add(StockLedger(
                txn_type="OPENING", sku_id=s.id, location_id=ranchi_wh.id,
                qty_delta=round(opening), unit_cost_inr=s.unit_cost_inr,
                ref_doc_type="OPENING", ref_doc_id="OP-FY25-26",
                occurred_at=now - timedelta(days=340),
            ))
            # Frequent consumption over last 300 days including recent 90 days
            events = 8 if s.tracking_mode == "BULK" else 5
            total_issued = 0.0
            for e_idx in range(events):
                days_ago = rng.randint(4, 85) if e_idx < events - 2 else rng.randint(100, 260)
                q = rng.randint(6, 24) if s.safety_stock_qty >= 25 else rng.randint(1, 3)
                if total_issued + q >= opening - 1:
                    q = max(1, int(opening - total_issued - 2)) if opening - total_issued > 2 else 0
                if q <= 0:
                    continue
                total_issued += q
                target_site = rng.choice(site_objs)
                db.add(StockLedger(
                    txn_type="TICKET_CONSUME" if e_idx % 2 == 0 else "SITE_INSTALL",
                    sku_id=s.id, location_id=ranchi_wh.id,
                    qty_delta=-float(q), unit_cost_inr=s.unit_cost_inr,
                    ref_doc_type="TICKET" if e_idx % 2 == 0 else "BOM",
                    ref_doc_id=f"REF-{s.sku_code}-{e_idx}",
                    site_id=target_site.id, tender_id=target_site.tender_id,
                    occurred_at=now - timedelta(days=days_ago),
                ))
        elif prof == "SLOW":
            opening = 10.0 if s.tracking_mode == "BULK" else 4.0
            db.add(StockLedger(
                txn_type="OPENING", sku_id=s.id, location_id=ranchi_wh.id,
                qty_delta=opening, unit_cost_inr=s.unit_cost_inr,
                ref_doc_type="OPENING", ref_doc_id="OP-FY25-26",
                occurred_at=now - timedelta(days=340),
            ))
            db.add(StockLedger(
                txn_type="SITE_INSTALL", sku_id=s.id, location_id=ranchi_wh.id,
                qty_delta=-2.0 if opening > 4 else -1.0, unit_cost_inr=s.unit_cost_inr,
                ref_doc_type="BOM", ref_doc_id=f"BOM-{s.sku_code}",
                site_id=rng.choice(site_objs).id,
                occurred_at=now - timedelta(days=rng.randint(105, 165)),
            ))
        elif prof == "INSURANCE":
            db.add(StockLedger(
                txn_type="OPENING", sku_id=s.id, location_id=ranchi_wh.id,
                qty_delta=2.0, unit_cost_inr=s.unit_cost_inr,
                ref_doc_type="OPENING", ref_doc_id="OP-INS-01",
                notes="Strategic emergency spare for 50kW installations",
                occurred_at=now - timedelta(days=390),
            ))
        else:  # NON_MOVING / dead stock
            qty = rng.randint(5, 18) if s.sku_code != "SKU-CAB-ALU35" else 220
            db.add(StockLedger(
                txn_type="OPENING", sku_id=s.id, location_id=ranchi_wh.id,
                qty_delta=float(qty), unit_cost_inr=s.unit_cost_inr,
                ref_doc_type="OPENING", ref_doc_id="OP-OLD-01",
                notes="Legacy stock awaiting liquidation / reuse review",
                occurred_at=now - timedelta(days=rng.randint(240, 420)),
            ))

    # 7. Serialized asset samples (installed + in-stock + under RMA)
    serial_skus = [s for s in sku_objs if s.tracking_mode == "SERIALIZED"]
    for idx, site in enumerate(site_objs[:20]):
        inv_sku = sku_objs[14] if site.plant_type == "ON_GRID" else sku_objs[13]
        db.add(AssetSerial(
            serial_no=f"INV-{site.site_code[-7:]}-A",
            sku_id=inv_sku.id, vendor_id=vendor_objs[2].id,
            current_location_id=site.location_id, installed_site_id=site.id,
            purchase_date=today - timedelta(days=rng.randint(150, 500)),
            warranty_end_date=today + timedelta(days=rng.randint(360, 1400)),
            lifecycle_state="INSTALLED",
        ))
    # One warranty-eligible faulty inverter under RMA
    db.add(AssetSerial(
        serial_no="INV-DHN-002-OLD", sku_id=serial_skus[0].id, vendor_id=vendor_objs[2].id,
        current_location_id=rma_loc.id, purchase_date=today - timedelta(days=410),
        warranty_end_date=today + timedelta(days=1415), lifecycle_state="UNDER_RMA",
    ))

    # 8. Purchase Orders (14 realistic POs: Fully Received, Partially Received, Overdue, Issued)
    po_specs = [
        ("APS/PO/25-26/001", 0, 0, -95, -88, "FULLY_RECEIVED", [(0, 200, 200, 0), (4, 80, 80, 0)]),
        ("APS/PO/25-26/002", 2, 0, -68, -48, "PARTIALLY_RECEIVED", [(14, 10, 7, 1), (13, 8, 5, 0)]),
        ("APS/PO/25-26/003", 1, 1, -42, -25, "PARTIALLY_RECEIVED", [(12, 20, 12, 0), (31, 40, 40, 0)]),
        ("APS/PO/25-26/004", 3, 2, -35, -12, "PARTIALLY_RECEIVED", [(15, 60, 40, 2)]),
        ("APS/PO/25-26/005", 4, 1, -28, -5, "ISSUED", [(16, 24, 0, 0)]),  # overdue!
        ("APS/PO/25-26/006", 0, 2, -21, -2, "PARTIALLY_RECEIVED", [(1, 800, 500, 0), (2, 600, 350, 0)]),
        ("APS/PO/25-26/007", 6, 0, -14, 4, "ISSUED", [(5, 25, 0, 0), (6, 20, 0, 0)]),
        ("APS/PO/25-26/008", 5, 2, -10, 8, "ISSUED", [(24, 40, 0, 0), (22, 20, 0, 0)]),
        ("APS/PO/25-26/009", 2, 2, -50, -30, "FULLY_RECEIVED", [(18, 4, 4, 0)]),
        ("APS/PO/25-26/010", 7, 0, -19, -4, "PARTIALLY_RECEIVED", [(31, 50, 30, 0)]),
    ]
    for po_no, v_idx, t_idx, od_off, ed_off, status, lines in po_specs:
        po = PurchaseOrder(
            po_number=po_no, vendor_id=vendor_objs[v_idx].id,
            tender_id=tender_objs[t_idx].id, delivery_location_id=ranchi_wh.id,
            order_date=today + timedelta(days=od_off),
            expected_delivery_date=today + timedelta(days=ed_off),
            status=status,
        )
        db.add(po)
        db.flush()
        grn_needed = any(acc > 0 for _, _, acc, _ in lines)
        grn = None
        if grn_needed:
            grn = GRN(
                grn_number=f"GRN-{po_no[-7:]}", po_id=po.id,
                invoice_no=f"INV/{po_no[-3:]}/26", eway_bill_no=f"EWB{rng.randint(10000000,99999999)}",
                vehicle_no=f"JH01AB{rng.randint(1000,9999)}",
                received_date=today + timedelta(days=max(od_off + 7, ed_off - 1)),
            )
            db.add(grn)
            db.flush()

        for sku_i, ordered, accepted, rejected in lines:
            sk = sku_objs[sku_i]
            pl = POLine(
                po_id=po.id, sku_id=sk.id, ordered_qty=float(ordered),
                received_qty=float(accepted + rejected), accepted_qty=float(accepted),
                rejected_qty=float(rejected), unit_rate_inr=sk.unit_cost_inr, gst_pct=sk.gst_pct,
            )
            db.add(pl)
            db.flush()
            if grn and (accepted + rejected) > 0:
                db.add(GRNLine(
                    grn_id=grn.id, po_line_id=pl.id, sku_id=sk.id,
                    received_qty=float(accepted + rejected), accepted_qty=float(accepted),
                    rejected_qty=float(rejected),
                    rejection_reason="Transit packaging damage" if rejected > 0 else None,
                ))
                db.add(StockLedger(
                    txn_type="GRN", sku_id=sk.id, location_id=ranchi_wh.id,
                    qty_delta=float(accepted), unit_cost_inr=sk.unit_cost_inr,
                    ref_doc_type="GRN", ref_doc_id=grn.grn_number,
                    tender_id=tender_objs[t_idx].id,
                    occurred_at=datetime.combine(grn.received_date, datetime.min.time(), tzinfo=timezone.utc),
                ))

    # 9. Material-in-Motion (Delivery Challans)
    challan_specs = [
        ("DC/26/001", 0, -14, "IN_TRANSIT", [(12, 2, 0), (0, 30, 0)], "JH01CD4412"),   # delayed > 7d!
        ("DC/26/002", 1, -10, "DISCREPANCY", [(14, 2, 1), (5, 4, 4)], "JH10EF8821"),  # damaged/short
        ("DC/26/003", 2, -6, "IN_TRANSIT", [(16, 4, 0), (1, 120, 0)], "JH05GH2190"),
        ("DC/26/004", 3, -3, "IN_TRANSIT", [(15, 6, 0), (2, 80, 0)], "JH09JK5503"),
        ("DC/26/005", 4, -2, "PARTIALLY_RECEIVED", [(4, 25, 15), (7, 8, 8)], "JH02LM7741"),
        ("DC/26/006", 5, -19, "CLOSED", [(11, 4, 4), (9, 40, 40)], "JH11NP3310"),
        ("DC/26/007", 0, -12, "CLOSED", [(13, 1, 1), (31, 6, 6)], "JH01QR9012"),
    ]
    for c_no, h_idx, d_off, status, items, veh in challan_specs:
        hub = hub_locs[h_idx]
        ch = Challan(
            challan_no=c_no, from_location_id=ranchi_wh.id, to_location_id=hub.id,
            site_id=site_objs[h_idx].id, tender_id=site_objs[h_idx].tender_id,
            vehicle_no=veh, driver_name=f"Driver {h_idx+1}", driver_phone=f"98351{rng.randint(10000,99999)}",
            eway_bill_no=f"EWB{rng.randint(20000000,99999999)}",
            dispatch_date=now + timedelta(days=d_off),
            expected_arrival=today + timedelta(days=d_off + 3),
            received_at=now + timedelta(days=d_off + 2) if status == "CLOSED" else None,
            status=status,
        )
        db.add(ch)
        db.flush()
        for sku_i, disp, rec in items:
            sk = sku_objs[sku_i]
            db.add(ChallanLine(
                challan_id=ch.id, sku_id=sk.id, dispatched_qty=float(disp),
                received_qty=float(rec),
                damaged_qty=1.0 if status == "DISCREPANCY" and sku_i == 14 else 0.0,
            ))

    # 10. 30 Days of Solar Telemetry (incl. grid outages & faults)
    for d_off in range(29, -1, -1):
        day_dt = (now - timedelta(days=d_off)).replace(hour=12, minute=0, second=0, microsecond=0)
        for idx, site in enumerate(site_objs):
            if site.connectivity_status == "OFFLINE" and d_off < 2:
                continue
            mp = mappings[idx]
            weather_factor = rng.uniform(0.76, 1.08)
            grid_down = (site.plant_type == "ON_GRID") and (rng.random() < 0.06)
            fault_code = None
            if d_off == 0 and idx in (2, 13):
                fault_code = "E04_DC_OVERVOLT" if idx == 2 else "E12_GRID_FAULT"
            elif d_off == 1 and idx == 19:
                fault_code = "E08_ISO_LOW"

            if fault_code or grid_down:
                e_today = round(site.capacity_kwp * site.expected_specific_yield * rng.uniform(0.05, 0.35), 2)
                ac_pwr = 0.0
            else:
                e_today = round(site.capacity_kwp * site.expected_specific_yield * weather_factor, 2)
                ac_pwr = round(site.capacity_kwp * rng.uniform(0.58, 0.84), 2)

            db.add(TelemetryReading(
                recorded_at=day_dt, site_id=site.id, device_serial=mp.external_device_id,
                source_system="MANUAL" if site.connectivity_status == "MANUAL_SITE" else "OOORJA_API",
                ac_power_kw=ac_pwr, dc_power_kw=round(ac_pwr * 1.05, 2),
                energy_today_kwh=e_today, energy_total_kwh=round(10000 + (30 - d_off) * e_today, 2),
                grid_voltage_v=0.0 if grid_down else round(rng.uniform(222, 240), 1),
                grid_freq_hz=0.0 if grid_down else round(rng.uniform(49.8, 50.2), 2),
                grid_status="DOWN" if grid_down else "UP",
                battery_soc_pct=round(rng.uniform(52, 96), 1) if site.plant_type != "ON_GRID" else None,
                inverter_temp_c=round(rng.uniform(36, 51), 1),
                fault_code=fault_code,
                signal_rssi_dbm=rng.randint(-88, -62),
                is_valid=True,
            ))

    # 11. CMMS Fault Tickets (Open, Awaiting Spare, In Progress, Closed w/ Warranty Swap)
    ticket_specs = [
        ("TKT-2026-101", 2, "CRITICAL", "INVERTER", "E04_DC_OVERVOLT", "OPEN", -6, None, False, None, None, "DC surge detected during afternoon peak."),
        ("TKT-2026-102", 13, "HIGH", "INVERTER", "E12_GRID_FAULT", "ASSIGNED", -18, None, False, "Anil Mahto", None, "Frequent inverter tripping after feeder fluctuation."),
        ("TKT-2026-103", 6, "MEDIUM", "LOGGER_OFFLINE", "COMM_TIMEOUT", "IN_PROGRESS", -34, None, False, "Ravi Kumar", None, "Ooorja 4G gateway offline — SIM recharge/antenna check."),
        ("TKT-2026-104", 17, "MEDIUM", "LOGGER_OFFLINE", "COMM_TIMEOUT", "OPEN", -11, None, False, None, None, "No telemetry packets received in 11+ hours."),
        ("TKT-2026-105", 19, "HIGH", "WIRING", "E08_ISO_LOW", "AWAITING_SPARE", -42, None, False, "Deepak Oraon", None, "MC4 connector burnt; awaiting spare dispatch from Ranchi."),
        ("TKT-2026-106", 1, "CRITICAL", "INVERTER", "E02_IGBT_FAIL", "CLOSED", -160, -142, True, "Anil Mahto", "INV-DHN-002-OLD", "Failed IGBT module replaced under OEM warranty."),
        ("TKT-2026-107", 8, "HIGH", "PROTECTION", "SPD_TRIP", "CLOSED", -220, -210, False, "Ravi Kumar", None, "Lightning strike damaged DC SPD; replaced unit."),
        ("TKT-2026-108", 21, "LOW", "SOILING", None, "CLOSED", -120, -116, False, "Manoj Yadav", None, "Scheduled panel washing restored yield by +14%."),
        ("TKT-2026-109", 4, "LOW", "GRID", "GRID_DOWN", "CLOSED", -72, -67, False, "System", None, "Utility feeder outage (excluded from SLA penalty)."),
        ("TKT-2026-110", 25, "HIGH", "BATTERY", "LOW_SOC", "OPEN", -8, None, False, None, None, "Battery bank SoC dropped below 20% overnight."),
    ]
    for t_no, s_i, sev, cat, fcode, status, open_h, close_h, war, tech, rem_sn, desc in ticket_specs:
        site = site_objs[s_i]
        tk = FaultTicket(
            ticket_no=t_no, site_id=site.id, tender_id=site.tender_id,
            source="RMS_AUTO" if fcode else "PM_SCHEDULE",
            severity=sev, fault_category=cat, fault_code=fcode, description=desc,
            status=status, sla_target_hours=24, assigned_to=tech,
            removed_serial=rem_sn,
            installed_serial=f"INV-{site.site_code[-7:]}-NEW" if rem_sn else None,
            warranty_eligible=war,
            opened_at=now + timedelta(hours=open_h),
            closed_at=now + timedelta(hours=close_h) if close_h is not None else None,
            root_cause=desc if status == "CLOSED" else None,
        )
        db.add(tk)
        db.flush()
        if t_no == "TKT-2026-107":
            db.add(TicketSpare(ticket_id=tk.id, sku_id=sku_objs[5].id, qty_used=1.0, unit_cost_inr=sku_objs[5].unit_cost_inr))
        if t_no == "TKT-2026-106":
            db.add(TicketSpare(
                ticket_id=tk.id, sku_id=sku_objs[14].id, qty_used=1.0,
                unit_cost_inr=sku_objs[14].unit_cost_inr,
                removed_serial="INV-DHN-002-OLD", installed_serial=tk.installed_serial,
            ))

    # 12. Initial Sync Job log
    db.add(SyncJob(
        portal_name="OOORJA_RUSH", sync_mode="CSV_IMPORT", status="SUCCESS",
        rows_fetched=870, rows_inserted=870, rows_skipped_dup=0, rows_rejected=0,
        started_at=now - timedelta(minutes=18), finished_at=now - timedelta(minutes=17),
    ))

    # 13. Demo RBAC users (DEMO ONLY — rotate passwords via admin before production!)
    demo_users = [
        ("admin", "APS Power Admin", "Admin@123", "SUPER_ADMIN", None),
        ("analyst", "Data Analyst (HO)", "Analyst@123", "DATA_ANALYST", None),
        ("procurement", "Procurement Manager", "Procure@123", "PROCUREMENT", None),
        ("ranchi_store", "Ranchi Warehouse Manager", "Store@123", "RANCHI_STORE", None),
        ("dhanbad_coord", "Dhanbad District Coordinator", "District@123", "DISTRICT_COORD", "Dhanbad"),
        ("jreda_viewer", "JREDA Nodal Auditor", "Jreda@123", "JREDA_VIEWER", None),
    ]
    for uname, fname, pwd, role, dscope in demo_users:
        db.add(User(
            username=uname, full_name=fname,
            password_hash=hash_password(pwd), role=role, district_scope=dscope,
        ))

    db.commit()
    csv_path = _generate_sample_ooorja_csv(site_objs, mappings, now)
    return {
        "seeded": True,
        "districts": len(district_objs),
        "tenders": len(tender_objs),
        "sites": len(site_objs),
        "skus": len(sku_objs),
        "vendors": len(vendor_objs),
        "purchase_orders": len(po_specs),
        "challans": len(challan_specs),
        "tickets": len(ticket_specs),
        "sample_csv": str(csv_path),
    }
