"""FastAPI application for APS Power RMS & IMS (Ranchi — JREDA Operations)."""
from __future__ import annotations

import csv
import io
from contextlib import asynccontextmanager
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, File, Header, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.adapters.ooorja_rush import OoorjaRushAPIClient, parse_ooorja_csv, parse_ooorja_issues_csv
from app.analytics.fsn_abc import LedgerEvent, SkuInfo, compute_fsn_abc
from app.analytics.solar_kpis import compute_site_kpis
from app.analytics.vendor_tender import (
    POSummaryRow,
    TenderCostRow,
    compute_tender_summary,
    compute_vendor_scorecard,
)
from app.auth import (
    ROLES,
    can_access_district,
    create_access_token,
    decode_access_token,
    has_permission,
    verify_password,
)
from app.config import PROJECT_ROOT, settings
from app.database import SessionLocal, get_db, init_db
from app.models import (
    AuditLog,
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
from app.seed import seed_database


def _ensure_utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def _compute_inventory_analytics(db: Session) -> dict[str, Any]:
    skus = db.scalars(select(SKU).where(SKU.is_active.is_(True))).all()
    ledger = db.scalars(select(StockLedger)).all()

    # Pending PO qty per SKU
    pending_po: dict[int, float] = {}
    open_pos = db.scalars(
        select(PurchaseOrder).where(
            PurchaseOrder.status.in_(["ISSUED", "PARTIALLY_RECEIVED", "PENDING_APPROVAL"])
        )
    ).all()
    for po in open_pos:
        for ln in po.lines:
            bal = max(0.0, ln.ordered_qty - ln.accepted_qty - ln.short_closed_qty)
            pending_po[ln.sku_id] = pending_po.get(ln.sku_id, 0.0) + bal

    # In-transit qty per SKU
    in_transit: dict[int, float] = {}
    open_ch = db.scalars(
        select(Challan).where(Challan.status.in_(["IN_TRANSIT", "PARTIALLY_RECEIVED", "DISCREPANCY"]))
    ).all()
    for ch in open_ch:
        for ln in ch.lines:
            bal = max(0.0, ln.dispatched_qty - ln.received_qty)
            in_transit[ln.sku_id] = in_transit.get(ln.sku_id, 0.0) + bal

    sku_infos = [
        SkuInfo(
            sku_id=s.id, sku_code=s.sku_code, name=s.name, category=s.category,
            uom=s.uom, ved_class=s.ved_class, unit_cost_inr=s.unit_cost_inr,
            lead_time_days=s.lead_time_days, safety_stock_qty=s.safety_stock_qty,
            moq=s.moq, tracking_mode=s.tracking_mode,
        )
        for s in skus
    ]
    events = [
        LedgerEvent(
            sku_id=e.sku_id, txn_type=e.txn_type, qty_delta=e.qty_delta,
            unit_cost_inr=e.unit_cost_inr, occurred_at=e.occurred_at,
        )
        for e in ledger
    ]
    return compute_fsn_abc(
        sku_infos, events, pending_po, in_transit,
        fast_days=settings.fsn_fast_days,
        slow_days=settings.fsn_slow_days,
        fast_min_qty=settings.fsn_fast_min_qty,
    )


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    with SessionLocal() as db:
        seed_database(db, force=False)
    yield


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="Remote Monitoring System (RMS) cum Inventory Management System (IMS) for APS Power, Ranchi (JREDA operations).",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.cors_origins.split(",") if o.strip()],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# -----------------------------------------------------------------------------
# Request Schemas
# -----------------------------------------------------------------------------
class POCreateLine(BaseModel):
    sku_id: int
    ordered_qty: float = Field(gt=0)
    unit_rate_inr: float | None = Field(default=None, gt=0)


class POCreateRequest(BaseModel):
    vendor_id: int
    tender_id: int | None = None
    delivery_location_id: int | None = None
    expected_delivery_date: date | None = None
    created_by: str = "Procurement"
    notes: str | None = None
    items: list[POCreateLine]


class ChallanCreateLine(BaseModel):
    sku_id: int
    dispatched_qty: float = Field(gt=0)
    serial_numbers: str | None = None


class ChallanCreateRequest(BaseModel):
    from_location_id: int | None = None
    to_location_id: int
    site_id: int | None = None
    tender_id: int | None = None
    vehicle_no: str | None = None
    driver_name: str | None = None
    driver_phone: str | None = None
    eway_bill_no: str | None = None
    created_by: str = "Ranchi Store"
    notes: str | None = None
    items: list[ChallanCreateLine]


class LoginRequest(BaseModel):
    username: str
    password: str


class TicketCreateRequest(BaseModel):
    site_code: str
    severity: str = "HIGH"
    fault_category: str = "INVERTER"
    fault_code: str | None = None
    description: str
    assigned_to: str | None = None
    source: str = "MANUAL"


class GRNCreateItem(BaseModel):
    sku_id: int
    received_qty: float = Field(gt=0)
    accepted_qty: float = Field(ge=0)
    rejected_qty: float = Field(default=0.0, ge=0)
    rejection_reason: str | None = None


class GRNCreateRequest(BaseModel):
    invoice_no: str | None = None
    eway_bill_no: str | None = None
    vehicle_no: str | None = None
    received_by: str = "Ranchi Store"
    items: list[GRNCreateItem]


class ChallanReceiveItem(BaseModel):
    sku_id: int
    received_qty: float = Field(ge=0)
    damaged_qty: float = Field(default=0.0, ge=0)


class ChallanReceiveRequest(BaseModel):
    received_by: str = "District Coordinator"
    items: list[ChallanReceiveItem]


class ManualMeterRequest(BaseModel):
    site_code: str
    recorded_at: datetime | None = None
    energy_today_kwh: float = Field(ge=0)
    energy_total_kwh: float | None = Field(default=None, ge=0)
    ac_power_kw: float | None = Field(default=None, ge=0)
    grid_status: str = "UP"


class TicketCloseRequest(BaseModel):
    root_cause: str
    removed_serial: str | None = None
    installed_serial: str | None = None
    spare_sku_id: int | None = None
    spare_qty: float = 0.0


def _current_user(authorization: str | None = Header(default=None)) -> dict[str, Any]:
    """Extract JWT user context; in dev with AUTH_ENFORCED=false defaults to local admin preview."""
    if authorization and authorization.lower().startswith("bearer "):
        token = authorization.split(" ", 1)[1].strip()
        try:
            return decode_access_token(token, settings.secret_key)
        except ValueError as exc:
            raise HTTPException(status_code=401, detail=str(exc)) from exc
    if settings.auth_enforced:
        raise HTTPException(status_code=401, detail="Missing Bearer access token.")
    return {"sub": "demo-preview", "role": "SUPER_ADMIN", "district_scope": None}


def _require_perm(user: dict[str, Any], perm: str) -> None:
    if not has_permission(user.get("role", ""), perm):
        raise HTTPException(status_code=403, detail=f"Role {user.get('role')} lacks permission '{perm}'.")


# -----------------------------------------------------------------------------
# Auth & Health
# -----------------------------------------------------------------------------
@app.post("/api/v1/auth/login")
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    user = db.scalar(select(User).where(User.username == payload.username.strip()))
    if not user or not user.is_active or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid username or password.")
    token = create_access_token(user.username, user.role, user.district_scope, settings.secret_key)
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {
            "username": user.username,
            "full_name": user.full_name,
            "role": user.role,
            "district_scope": user.district_scope,
            "permissions": ROLES.get(user.role, {}),
        },
    }


@app.get("/api/v1/auth/me")
def auth_me(user: dict[str, Any] = Depends(_current_user)) -> dict[str, Any]:
    return {
        "username": user.get("sub"),
        "role": user.get("role"),
        "district_scope": user.get("district_scope"),
        "permissions": ROLES.get(user.get("role", ""), {}),
        "auth_enforced": settings.auth_enforced,
    }


@app.get("/api/v1/health")
def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "app": settings.app_name,
        "version": settings.app_version,
        "database_backend": "sqlite" if settings.database_url.startswith("sqlite") else "postgresql",
    }


@app.get("/api/v1/reference-data")
def reference_data(db: Session = Depends(get_db)) -> dict[str, Any]:
    """Dropdown master lists for interactive PO, GRN, Challan, and Ticket forms."""
    vendors = db.scalars(select(Vendor).where(Vendor.is_blacklisted.is_(False))).all()
    tenders = db.scalars(select(Tender)).all()
    locs = db.scalars(select(Location).where(Location.is_active.is_(True))).all()
    skus = db.scalars(select(SKU).where(SKU.is_active.is_(True))).all()
    sites = db.scalars(select(Site)).all()
    return {
        "vendors": [{"id": v.id, "code": v.vendor_code, "name": v.name} for v in vendors],
        "tenders": [{"id": t.id, "code": t.tender_code, "title": t.title} for t in tenders],
        "locations": [{"id": l.id, "code": l.code, "name": l.name, "type": l.location_type} for l in locs],
        "skus": [{"id": s.id, "code": s.sku_code, "name": s.name, "uom": s.uom, "unit_cost_inr": s.unit_cost_inr} for s in skus],
        "sites": [{"id": s.id, "site_code": s.site_code, "name": s.name} for s in sites],
    }


@app.get("/api/v1/inventory/ledger")
def list_stock_ledger(
    limit: int = Query(default=60, ge=1, le=500),
    sku_code: str | None = None,
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    skus = {s.id: s for s in db.scalars(select(SKU)).all()}
    locs = {l.id: l.name for l in db.scalars(select(Location)).all()}
    q = select(StockLedger).order_by(StockLedger.occurred_at.desc(), StockLedger.id.desc())
    if sku_code:
        sk = db.scalar(select(SKU).where(SKU.sku_code == sku_code))
        if sk:
            q = q.where(StockLedger.sku_id == sk.id)
    rows = db.scalars(q.limit(limit)).all()
    return [
        {
            "id": r.id,
            "txn_type": r.txn_type,
            "sku_code": skus[r.sku_id].sku_code if r.sku_id in skus else str(r.sku_id),
            "sku_name": skus[r.sku_id].name if r.sku_id in skus else "",
            "location": locs.get(r.location_id, str(r.location_id)),
            "qty_delta": r.qty_delta,
            "unit_cost_inr": r.unit_cost_inr,
            "ref_doc_type": r.ref_doc_type,
            "ref_doc_id": r.ref_doc_id,
            "performed_by": r.performed_by,
            "occurred_at": r.occurred_at.isoformat(),
        }
        for r in rows
    ]


@app.get("/api/v1/audit-logs")
def list_audit_logs(limit: int = Query(default=50, ge=1, le=200), db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    rows = db.scalars(select(AuditLog).order_by(AuditLog.occurred_at.desc()).limit(limit)).all()
    return [
        {
            "id": r.id,
            "actor": r.actor,
            "action": r.action,
            "entity_type": r.entity_type,
            "entity_id": r.entity_id,
            "details": r.details,
            "occurred_at": r.occurred_at.isoformat(),
        }
        for r in rows
    ]


@app.get("/api/v1/dashboard/summary")
def dashboard_summary(db: Session = Depends(get_db)) -> dict[str, Any]:
    inv = _compute_inventory_analytics(db)
    sites = db.scalars(select(Site)).all()
    total_kwp = round(sum(s.capacity_kwp for s in sites), 1)
    conn_counts = {"ONLINE": 0, "DELAYED": 0, "OFFLINE": 0, "MANUAL_SITE": 0}
    for s in sites:
        conn_counts[s.connectivity_status] = conn_counts.get(s.connectivity_status, 0) + 1

    # 30-day generation & fleet KPIs
    rows = db.scalars(select(TelemetryReading).where(TelemetryReading.is_valid.is_(True))).all()
    total_gen_30d = round(sum((r.energy_today_kwh or 0.0) for r in rows), 1)
    fault_intervals = sum(1 for r in rows if r.fault_code)
    grid_down = sum(1 for r in rows if r.grid_status == "DOWN")
    eligible = max(1, len(rows) - grid_down)
    fleet_uptime = round(((eligible - fault_intervals) / eligible) * 100.0, 2)
    avg_cuf = round((total_gen_30d / max(1.0, total_kwp * 24.0 * 30.0)) * 100.0, 2)

    # Daily generation trend (last 14 days)
    by_day: dict[str, float] = {}
    for r in rows:
        day_key = _ensure_utc(r.recorded_at).strftime("%Y-%m-%d")
        by_day[day_key] = round(by_day.get(day_key, 0.0) + (r.energy_today_kwh or 0.0), 1)
    daily_trend = [{"date": k, "generation_kwh": by_day[k]} for k in sorted(by_day.keys())[-14:]]

    # PO summary
    pos = db.scalars(select(PurchaseOrder)).all()
    pending_po_value = 0.0
    overdue_pos = 0
    today = date.today()
    for po in pos:
        if po.status in ("ISSUED", "PARTIALLY_RECEIVED"):
            if po.expected_delivery_date and po.expected_delivery_date < today:
                overdue_pos += 1
            for ln in po.lines:
                bal = max(0.0, ln.ordered_qty - ln.accepted_qty - ln.short_closed_qty)
                pending_po_value += bal * ln.unit_rate_inr

    # Challans in transit
    open_ch = db.scalars(
        select(Challan).where(Challan.status.in_(["IN_TRANSIT", "PARTIALLY_RECEIVED", "DISCREPANCY"]))
    ).all()
    now = datetime.now(timezone.utc)
    delayed_challans = sum(
        1 for c in open_ch if (now - _ensure_utc(c.dispatch_date)).days >= settings.transit_aging_alert_days
    )

    # Open tickets & MTTR
    tickets = db.scalars(select(FaultTicket)).all()
    open_tickets = [t for t in tickets if t.status != "CLOSED" and t.status != "CANCELLED"]
    critical_open = sum(1 for t in open_tickets if t.severity == "CRITICAL")
    closed_hours = [
        (_ensure_utc(t.closed_at) - _ensure_utc(t.opened_at)).total_seconds() / 3600.0
        for t in tickets if t.closed_at and t.fault_category != "GRID"
    ]
    avg_mttr = round(sum(closed_hours) / len(closed_hours), 1) if closed_hours else 0.0

    # District breakdown
    districts = {d.id: d.name for d in db.scalars(select(District)).all()}
    gen_by_site: dict[int, float] = {}
    for r in rows:
        gen_by_site[r.site_id] = gen_by_site.get(r.site_id, 0.0) + (r.energy_today_kwh or 0.0)
    dist_stats: dict[str, dict[str, Any]] = {}
    for s in sites:
        dn = districts.get(s.district_id, "Unknown")
        entry = dist_stats.setdefault(dn, {"district": dn, "sites": 0, "capacity_kwp": 0.0, "generation_30d_kwh": 0.0, "offline": 0})
        entry["sites"] += 1
        entry["capacity_kwp"] = round(entry["capacity_kwp"] + s.capacity_kwp, 1)
        entry["generation_30d_kwh"] = round(entry["generation_30d_kwh"] + gen_by_site.get(s.id, 0.0), 1)
        if s.connectivity_status == "OFFLINE":
            entry["offline"] += 1

    ooorja = OoorjaRushAPIClient(settings.ooorja_base_url, settings.ooorja_api_key, settings.ooorja_api_token)
    return {
        "fleet": {
            "total_sites": len(sites),
            "total_capacity_kwp": total_kwp,
            "connectivity": conn_counts,
            "generation_30d_kwh": total_gen_30d,
            "avg_cuf_pct": avg_cuf,
            "uptime_pct": fleet_uptime,
            "daily_trend": daily_trend,
        },
        "inventory": {
            "total_skus": inv["total_skus"],
            "total_stock_value_inr": inv["total_stock_value_inr"],
            "dead_stock_value_inr": inv["dead_stock_value_inr"],
            "dead_stock_pct": inv["dead_stock_pct"],
            "fsn_counts": inv["fsn_counts"],
            "reorder_alert_count": inv["reorder_alert_count"],
        },
        "procurement": {
            "total_pos": len(pos),
            "overdue_pos": overdue_pos,
            "pending_po_value_inr": round(pending_po_value, 2),
        },
        "motion": {
            "open_challans": len(open_ch),
            "delayed_challans": delayed_challans,
        },
        "maintenance": {
            "open_tickets": len(open_tickets),
            "critical_open": critical_open,
            "avg_mttr_hours": avg_mttr,
        },
        "districts": sorted(dist_stats.values(), key=lambda x: x["generation_30d_kwh"], reverse=True),
        "ooorja": ooorja.status_summary(),
    }


# -----------------------------------------------------------------------------
# Analytics: FSN, ABC, Aging, Reorder Suggestions
# -----------------------------------------------------------------------------
@app.get("/api/v1/analytics/fsn")
def get_fsn_analytics(
    fsn: str | None = Query(default=None, description="Filter by F, S, or N"),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    res = _compute_inventory_analytics(db)
    if fsn:
        fsn_u = fsn.upper()
        res["items"] = [i for i in res["items"] if i["fsn_class"] == fsn_u]
    return res


@app.get("/api/v1/analytics/reorder-suggestions")
def get_reorder_suggestions(db: Session = Depends(get_db)) -> dict[str, Any]:
    res = _compute_inventory_analytics(db)
    return {"count": len(res["reorder_suggestions"]), "items": res["reorder_suggestions"]}


@app.get("/api/v1/analytics/vendor-scorecard")
def get_vendor_scorecard(db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    pos = db.scalars(select(PurchaseOrder)).all()
    grns = db.scalars(select(GRN)).all()
    first_grn: dict[int, date] = {}
    for g in grns:
        prev = first_grn.get(g.po_id)
        if prev is None or g.received_date < prev:
            first_grn[g.po_id] = g.received_date
    rows = [
        POSummaryRow(
            po_number=po.po_number,
            vendor_id=po.vendor_id,
            vendor_name=po.vendor.name,
            order_date=po.order_date,
            expected_delivery_date=po.expected_delivery_date,
            first_grn_date=first_grn.get(po.id),
            status=po.status,
            ordered_qty=sum(ln.ordered_qty for ln in po.lines),
            accepted_qty=sum(ln.accepted_qty for ln in po.lines),
            rejected_qty=sum(ln.rejected_qty for ln in po.lines),
            order_value_inr=sum(ln.ordered_qty * ln.unit_rate_inr for ln in po.lines),
        )
        for po in pos
    ]
    return compute_vendor_scorecard(rows)


@app.get("/api/v1/analytics/tender-costs")
def get_tender_costs(db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    tenders = db.scalars(select(Tender)).all()
    sites = db.scalars(select(Site)).all()
    pos = db.scalars(select(PurchaseOrder)).all()
    ledger = db.scalars(select(StockLedger).where(StockLedger.txn_type.in_(["SITE_INSTALL", "TICKET_CONSUME"]))).all()
    tels = db.scalars(select(TelemetryReading).where(TelemetryReading.is_valid.is_(True))).all()
    tickets = db.scalars(select(FaultTicket)).all()

    site_tender = {s.id: s.tender_id for s in sites}
    rows = []
    for t in tenders:
        tsites = [s for s in sites if s.tender_id == t.id]
        po_val = sum(ln.ordered_qty * ln.unit_rate_inr for po in pos if po.tender_id == t.id for ln in po.lines)
        spare_val = sum(abs(e.qty_delta) * e.unit_cost_inr for e in ledger if e.tender_id == t.id)
        gen = sum((r.energy_today_kwh or 0.0) for r in tels if site_tender.get(r.site_id) == t.id)
        open_tk = sum(1 for tk in tickets if tk.tender_id == t.id and tk.status not in ("CLOSED", "CANCELLED"))
        rows.append(
            TenderCostRow(
                tender_code=t.tender_code,
                title=t.title,
                allocated_kwp=t.allocated_kwp,
                sites_count=len(tsites),
                installed_kwp=sum(s.capacity_kwp for s in tsites),
                generation_30d_kwh=gen,
                po_committed_inr=po_val,
                spare_consumed_inr=spare_val,
                open_tickets=open_tk,
            )
        )
    return compute_tender_summary(rows)


# -----------------------------------------------------------------------------
# Sites & Fleet RMS
# -----------------------------------------------------------------------------
@app.get("/api/v1/sites")
def list_sites(
    district: str | None = None,
    institution_type: str | None = None,
    db: Session = Depends(get_db),
    user: dict[str, Any] = Depends(_current_user),
) -> list[dict[str, Any]]:
    sites = db.scalars(select(Site)).all()
    districts = {d.id: d for d in db.scalars(select(District)).all()}
    tenders = {t.id: t for t in db.scalars(select(Tender)).all()}
    mappings = {m.site_id: m for m in db.scalars(select(ExternalDeviceMapping)).all()}

    # Pre-aggregate 30d telemetry
    rows = db.scalars(select(TelemetryReading)).all()
    grouped: dict[int, list[TelemetryReading]] = {}
    for r in rows:
        grouped.setdefault(r.site_id, []).append(r)

    out = []
    for s in sites:
        d = districts.get(s.district_id)
        if d and not can_access_district(user.get("role", ""), user.get("district_scope"), d.name):
            continue
        if district and d and d.name.lower() != district.lower():
            continue
        if institution_type and s.institution_type.lower() != institution_type.lower():
            continue
        sr = grouped.get(s.id, [])
        kpis = compute_site_kpis(
            capacity_kwp=s.capacity_kwp,
            expected_specific_yield=s.expected_specific_yield,
            daily_generation_kwh=[r.energy_today_kwh or 0.0 for r in sr],
            fault_intervals=sum(1 for r in sr if r.fault_code),
            total_intervals=len(sr),
            grid_down_intervals=sum(1 for r in sr if r.grid_status == "DOWN"),
        )
        mp = mappings.get(s.id)
        t = tenders.get(s.tender_id) if s.tender_id else None
        out.append({
            "id": s.id,
            "site_code": s.site_code,
            "name": s.name,
            "institution_type": s.institution_type,
            "district": d.name if d else "",
            "tender_code": t.tender_code if t else "",
            "plant_type": s.plant_type,
            "capacity_kwp": s.capacity_kwp,
            "latitude": s.latitude,
            "longitude": s.longitude,
            "connectivity_status": s.connectivity_status,
            "ooorja_device_id": mp.external_device_id if mp else None,
            "last_seen_at": s.last_seen_at.isoformat() if s.last_seen_at else None,
            **kpis,
        })
    return out


# -----------------------------------------------------------------------------
# Purchase Orders & GRN (with Over-Receipt Guard)
# -----------------------------------------------------------------------------
@app.get("/api/v1/purchase-orders")
def list_purchase_orders(db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    pos = db.scalars(select(PurchaseOrder).order_by(PurchaseOrder.order_date.desc())).all()
    today = date.today()
    out = []
    for po in pos:
        total_ord = sum(ln.ordered_qty for ln in po.lines)
        total_acc = sum(ln.accepted_qty for ln in po.lines)
        total_rej = sum(ln.rejected_qty for ln in po.lines)
        total_pen = sum(max(0.0, ln.ordered_qty - ln.accepted_qty - ln.short_closed_qty) for ln in po.lines)
        val_total = sum(ln.ordered_qty * ln.unit_rate_inr for ln in po.lines)
        overdue_days = (
            max(0, (today - po.expected_delivery_date).days)
            if po.expected_delivery_date and po.status in ("ISSUED", "PARTIALLY_RECEIVED")
            else 0
        )
        out.append({
            "id": po.id,
            "po_number": po.po_number,
            "vendor_name": po.vendor.name,
            "order_date": po.order_date.isoformat(),
            "expected_delivery_date": po.expected_delivery_date.isoformat() if po.expected_delivery_date else None,
            "status": po.status,
            "total_ordered_qty": round(total_ord, 2),
            "total_accepted_qty": round(total_acc, 2),
            "total_rejected_qty": round(total_rej, 2),
            "total_pending_qty": round(total_pen, 2),
            "fulfilled_pct": round((total_acc / total_ord) * 100, 1) if total_ord > 0 else 0.0,
            "order_value_inr": round(val_total, 2),
            "days_overdue": overdue_days,
            "lines": [
                {
                    "sku_id": ln.sku_id,
                    "sku_code": ln.sku.sku_code,
                    "sku_name": ln.sku.name,
                    "ordered_qty": ln.ordered_qty,
                    "accepted_qty": ln.accepted_qty,
                    "rejected_qty": ln.rejected_qty,
                    "pending_qty": max(0.0, ln.ordered_qty - ln.accepted_qty - ln.short_closed_qty),
                    "unit_rate_inr": ln.unit_rate_inr,
                }
                for ln in po.lines
            ],
        })
    return out


@app.post("/api/v1/purchase-orders")
def create_purchase_order(
    payload: POCreateRequest,
    db: Session = Depends(get_db),
    user: dict[str, Any] = Depends(_current_user),
) -> dict[str, Any]:
    _require_perm(user, "can_write_po")
    if not payload.items:
        raise HTTPException(status_code=400, detail="PO must contain at least one SKU line.")
    vendor = db.get(Vendor, payload.vendor_id)
    if not vendor or vendor.is_blacklisted:
        raise HTTPException(status_code=400, detail="Invalid or blacklisted vendor.")
    delivery_loc_id = payload.delivery_location_id
    if not delivery_loc_id:
        wh = db.scalar(select(Location).where(Location.location_type == "CENTRAL_WAREHOUSE"))
        if not wh:
            raise HTTPException(status_code=400, detail="No central warehouse configured.")
        delivery_loc_id = wh.id

    seq = (db.scalar(select(func.count(PurchaseOrder.id))) or 0) + 1
    po_no = f"APS/PO/26-27/{seq:03d}"
    while db.scalar(select(PurchaseOrder.id).where(PurchaseOrder.po_number == po_no)):
        seq += 1
        po_no = f"APS/PO/26-27/{seq:03d}"

    po = PurchaseOrder(
        po_number=po_no,
        vendor_id=vendor.id,
        tender_id=payload.tender_id,
        delivery_location_id=delivery_loc_id,
        order_date=date.today(),
        expected_delivery_date=payload.expected_delivery_date,
        status="ISSUED",
        notes=payload.notes,
        created_by=payload.created_by,
    )
    db.add(po)
    db.flush()

    seen_skus: set[int] = set()
    for ln in payload.items:
        if ln.sku_id in seen_skus:
            raise HTTPException(status_code=400, detail=f"Duplicate SKU {ln.sku_id} in PO.")
        seen_skus.add(ln.sku_id)
        sk = db.get(SKU, ln.sku_id)
        if not sk:
            raise HTTPException(status_code=404, detail=f"SKU {ln.sku_id} not found.")
        db.add(POLine(
            po_id=po.id, sku_id=sk.id, ordered_qty=ln.ordered_qty,
            unit_rate_inr=ln.unit_rate_inr or sk.unit_cost_inr, gst_pct=sk.gst_pct,
        ))
    db.add(AuditLog(actor=payload.created_by, action="CREATE_PO", entity_type="PO", entity_id=po.po_number, details=f"Vendor: {vendor.name}"))
    db.commit()
    return {"id": po.id, "po_number": po.po_number, "status": po.status}


@app.post("/api/v1/purchase-orders/{po_id}/grn")
def record_grn(po_id: int, payload: GRNCreateRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    po = db.get(PurchaseOrder, po_id)
    if not po:
        raise HTTPException(status_code=404, detail="Purchase Order not found")
    if po.status in ("CANCELLED", "FULLY_RECEIVED", "SHORT_CLOSED"):
        raise HTTPException(status_code=400, detail=f"Cannot receive goods on PO with status {po.status}")

    line_map = {ln.sku_id: ln for ln in po.lines}
    tol = settings.po_over_receipt_tolerance_pct / 100.0
    grn = GRN(
        grn_number=f"GRN-{po.po_number[-6:]}-{int(datetime.now().timestamp()) % 10000}",
        po_id=po.id,
        invoice_no=payload.invoice_no,
        eway_bill_no=payload.eway_bill_no,
        vehicle_no=payload.vehicle_no,
        received_date=date.today(),
        received_by=payload.received_by,
    )
    db.add(grn)
    db.flush()

    for item in payload.items:
        ln = line_map.get(item.sku_id)
        if not ln:
            raise HTTPException(status_code=400, detail=f"SKU {item.sku_id} not in PO {po.po_number}")
        if abs((item.accepted_qty + item.rejected_qty) - item.received_qty) > 1e-6:
            raise HTTPException(status_code=400, detail="accepted_qty + rejected_qty must equal received_qty")
        max_allowed = (ln.ordered_qty * (1.0 + tol)) - ln.accepted_qty - ln.short_closed_qty
        if item.accepted_qty > max_allowed + 1e-6:
            raise HTTPException(
                status_code=400,
                detail=f"Over-receipt blocked for {ln.sku.sku_code}: accepted {item.accepted_qty} exceeds pending {round(max_allowed, 2)}",
            )

        ln.received_qty += item.received_qty
        ln.accepted_qty += item.accepted_qty
        ln.rejected_qty += item.rejected_qty
        db.add(GRNLine(
            grn_id=grn.id, po_line_id=ln.id, sku_id=ln.sku_id,
            received_qty=item.received_qty, accepted_qty=item.accepted_qty,
            rejected_qty=item.rejected_qty, rejection_reason=item.rejection_reason,
        ))
        if item.accepted_qty > 0:
            db.add(StockLedger(
                txn_type="GRN", sku_id=ln.sku_id, location_id=po.delivery_location_id,
                qty_delta=item.accepted_qty, unit_cost_inr=ln.unit_rate_inr,
                ref_doc_type="GRN", ref_doc_id=grn.grn_number, tender_id=po.tender_id,
                performed_by=payload.received_by,
            ))

    all_done = all(ln.accepted_qty + ln.short_closed_qty >= ln.ordered_qty for ln in po.lines)
    po.status = "FULLY_RECEIVED" if all_done else "PARTIALLY_RECEIVED"
    db.add(AuditLog(actor=payload.received_by, action="RECORD_GRN", entity_type="PO", entity_id=po.po_number, details=grn.grn_number))
    db.commit()
    return {"grn_number": grn.grn_number, "po_status": po.status}


# -----------------------------------------------------------------------------
# Material-in-Motion (Delivery Challans)
# -----------------------------------------------------------------------------
@app.get("/api/v1/challans")
def list_challans(db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    locs = {loc.id: loc.name for loc in db.scalars(select(Location)).all()}
    challans = db.scalars(select(Challan).order_by(Challan.dispatch_date.desc())).all()
    now = datetime.now(timezone.utc)
    out = []
    for ch in challans:
        days_in_transit = (
            max(0, (now - _ensure_utc(ch.dispatch_date)).days)
            if ch.status != "CLOSED"
            else 0
        )
        pending_val = sum(
            max(0.0, ln.dispatched_qty - ln.received_qty) * ln.sku.unit_cost_inr
            for ln in ch.lines
        )
        out.append({
            "id": ch.id,
            "challan_no": ch.challan_no,
            "from_location": locs.get(ch.from_location_id, ""),
            "to_location": locs.get(ch.to_location_id, ""),
            "vehicle_no": ch.vehicle_no,
            "eway_bill_no": ch.eway_bill_no,
            "dispatch_date": ch.dispatch_date.isoformat(),
            "days_in_transit": days_in_transit,
            "is_delayed": ch.status != "CLOSED" and days_in_transit >= settings.transit_aging_alert_days,
            "status": ch.status,
            "value_in_transit_inr": round(pending_val, 2),
            "lines": [
                {
                    "sku_id": ln.sku_id,
                    "sku_code": ln.sku.sku_code,
                    "sku_name": ln.sku.name,
                    "dispatched_qty": ln.dispatched_qty,
                    "received_qty": ln.received_qty,
                    "damaged_qty": ln.damaged_qty,
                }
                for ln in ch.lines
            ],
        })
    return out


@app.post("/api/v1/challans")
def create_challan(
    payload: ChallanCreateRequest,
    db: Session = Depends(get_db),
    user: dict[str, Any] = Depends(_current_user),
) -> dict[str, Any]:
    _require_perm(user, "can_dispatch")
    if not payload.items:
        raise HTTPException(status_code=400, detail="Challan must contain at least one SKU line.")
    from_loc_id = payload.from_location_id
    if not from_loc_id:
        wh = db.scalar(select(Location).where(Location.location_type == "CENTRAL_WAREHOUSE"))
        if not wh:
            raise HTTPException(status_code=400, detail="No central warehouse configured.")
        from_loc_id = wh.id
    to_loc = db.get(Location, payload.to_location_id)
    if not to_loc:
        raise HTTPException(status_code=404, detail="Destination location not found.")

    seq = (db.scalar(select(func.count(Challan.id))) or 0) + 1
    challan_no = f"DC/26/{seq:03d}"
    while db.scalar(select(Challan.id).where(Challan.challan_no == challan_no)):
        seq += 1
        challan_no = f"DC/26/{seq:03d}"

    # Verify available stock at origin before deducting (prevents negative stock)
    for item in payload.items:
        sk = db.get(SKU, item.sku_id)
        if not sk:
            raise HTTPException(status_code=404, detail=f"SKU {item.sku_id} not found.")
        avail = db.scalar(
            select(func.coalesce(func.sum(StockLedger.qty_delta), 0.0)).where(
                StockLedger.sku_id == sk.id, StockLedger.location_id == from_loc_id
            )
        ) or 0.0
        if item.dispatched_qty > float(avail) + 1e-6:
            raise HTTPException(
                status_code=400,
                detail=f"Insufficient stock for {sk.sku_code} at origin (avail {avail}, requested {item.dispatched_qty}).",
            )

    ch = Challan(
        challan_no=challan_no, from_location_id=from_loc_id, to_location_id=to_loc.id,
        site_id=payload.site_id, tender_id=payload.tender_id,
        vehicle_no=payload.vehicle_no, driver_name=payload.driver_name,
        driver_phone=payload.driver_phone, eway_bill_no=payload.eway_bill_no,
        dispatch_date=datetime.now(timezone.utc), status="IN_TRANSIT",
        created_by=payload.created_by, notes=payload.notes,
    )
    db.add(ch)
    db.flush()

    for item in payload.items:
        sk = db.get(SKU, item.sku_id)
        db.add(ChallanLine(
            challan_id=ch.id, sku_id=sk.id, dispatched_qty=item.dispatched_qty,
            received_qty=0.0, serial_numbers=item.serial_numbers,
        ))
        db.add(StockLedger(
            txn_type="DISPATCH", sku_id=sk.id, location_id=from_loc_id,
            qty_delta=-abs(item.dispatched_qty), unit_cost_inr=sk.unit_cost_inr,
            ref_doc_type="CHALLAN", ref_doc_id=ch.challan_no,
            site_id=payload.site_id, tender_id=payload.tender_id,
            performed_by=payload.created_by,
        ))

    db.add(AuditLog(actor=payload.created_by, action="DISPATCH_CHALLAN", entity_type="CHALLAN", entity_id=ch.challan_no, details=f"To: {to_loc.name}"))
    db.commit()
    return {"id": ch.id, "challan_no": ch.challan_no, "status": ch.status}


@app.post("/api/v1/challans/{challan_id}/receive")
def receive_challan(challan_id: int, payload: ChallanReceiveRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    ch = db.get(Challan, challan_id)
    if not ch:
        raise HTTPException(status_code=404, detail="Challan not found")
    line_map = {ln.sku_id: ln for ln in ch.lines}
    has_discrepancy = False
    for item in payload.items:
        ln = line_map.get(item.sku_id)
        if not ln:
            raise HTTPException(status_code=400, detail=f"SKU {item.sku_id} not in challan")
        ln.received_qty = min(ln.dispatched_qty, ln.received_qty + item.received_qty)
        ln.damaged_qty += item.damaged_qty
        if item.damaged_qty > 0:
            has_discrepancy = True
        if item.received_qty > 0:
            db.add(StockLedger(
                txn_type="RECEIPT", sku_id=ln.sku_id, location_id=ch.to_location_id,
                qty_delta=item.received_qty, unit_cost_inr=ln.sku.unit_cost_inr,
                ref_doc_type="CHALLAN", ref_doc_id=ch.challan_no, performed_by=payload.received_by,
            ))
    all_rec = all(ln.received_qty >= ln.dispatched_qty for ln in ch.lines)
    if has_discrepancy:
        ch.status = "DISCREPANCY"
    elif all_rec:
        ch.status = "CLOSED"
        ch.received_at = datetime.now(timezone.utc)
    else:
        ch.status = "PARTIALLY_RECEIVED"
    ch.received_by = payload.received_by
    db.commit()
    return {"challan_no": ch.challan_no, "status": ch.status}


# -----------------------------------------------------------------------------
# Ooorja Rush Integration & Manual Fallback
# -----------------------------------------------------------------------------
@app.get("/api/v1/integrations/ooorja/status")
def ooorja_status(db: Session = Depends(get_db)) -> dict[str, Any]:
    client = OoorjaRushAPIClient(settings.ooorja_base_url, settings.ooorja_api_key, settings.ooorja_api_token)
    jobs = db.scalars(select(SyncJob).order_by(SyncJob.started_at.desc()).limit(10)).all()
    mapped_count = db.scalar(select(func.count(ExternalDeviceMapping.id))) or 0
    return {
        **client.status_summary(),
        "mapped_devices": mapped_count,
        "recent_syncs": [
            {
                "id": j.id,
                "sync_mode": j.sync_mode,
                "status": j.status,
                "rows_fetched": j.rows_fetched,
                "rows_inserted": j.rows_inserted,
                "rows_skipped_dup": j.rows_skipped_dup,
                "rows_rejected": j.rows_rejected,
                "started_at": j.started_at.isoformat(),
            }
            for j in jobs
        ],
    }


@app.post("/api/v1/rms/import/ooorja-csv")
async def import_ooorja_csv(file: UploadFile = File(...), db: Session = Depends(get_db)) -> dict[str, Any]:
    raw_bytes = await file.read()
    try:
        text = raw_bytes.decode("utf-8")
    except UnicodeDecodeError:
        text = raw_bytes.decode("latin-1")

    parsed = parse_ooorja_csv(text)
    mappings = {m.external_device_id: m.site_id for m in db.scalars(select(ExternalDeviceMapping)).all()}
    sites_by_code = {s.site_code: s.id for s in db.scalars(select(Site)).all()}

    inserted = 0
    skipped_dup = 0
    rejected_count = len(parsed["rejected"])
    for rec in parsed["records"]:
        site_id = mappings.get(rec["external_device_id"]) or sites_by_code.get(rec["site_code"])
        if not site_id:
            rejected_count += 1
            continue
        exists = db.scalar(
            select(TelemetryReading.id).where(
                TelemetryReading.site_id == site_id,
                TelemetryReading.device_serial == rec["external_device_id"],
                TelemetryReading.recorded_at == rec["recorded_at"],
            )
        )
        if exists:
            skipped_dup += 1
            continue
        db.add(TelemetryReading(
            recorded_at=rec["recorded_at"],
            site_id=site_id,
            device_serial=rec["external_device_id"],
            source_system="OOORJA_CSV",
            ac_power_kw=rec["ac_power_kw"],
            dc_power_kw=rec["dc_power_kw"],
            energy_today_kwh=rec["energy_today_kwh"],
            energy_total_kwh=rec["energy_total_kwh"],
            grid_voltage_v=rec["grid_voltage_v"],
            grid_freq_hz=rec["grid_freq_hz"],
            grid_status=rec["grid_status"],
            battery_soc_pct=rec["battery_soc_pct"],
            inverter_temp_c=rec["inverter_temp_c"],
            fault_code=rec["fault_code"],
            signal_rssi_dbm=rec["signal_rssi_dbm"],
            is_valid=True,
        ))
        inserted += 1

    job = SyncJob(
        portal_name="OOORJA_RUSH", sync_mode="CSV_IMPORT",
        status="SUCCESS" if rejected_count == 0 else "PARTIAL",
        rows_fetched=len(parsed["records"]) + len(parsed["rejected"]),
        rows_inserted=inserted,
        rows_skipped_dup=skipped_dup + parsed["duplicates_in_file"],
        rows_rejected=rejected_count,
        finished_at=datetime.now(timezone.utc),
    )
    db.add(job)
    db.commit()
    return {
        "status": job.status,
        "mapped_headers": parsed["mapped_headers"],
        "rows_inserted": inserted,
        "rows_skipped_duplicate": job.rows_skipped_dup,
        "rows_rejected": rejected_count,
    }


@app.post("/api/v1/rms/import/ooorja-issues-csv")
async def import_ooorja_issues_csv(
    file: UploadFile = File(...),
    skip_burst_repeats: bool = Query(default=True, description="Collapse repeated alerts within 30 min"),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Ingest real Ooorja Rush issue/fault CSV exports into CMMS fault_tickets."""
    raw_bytes = await file.read()
    try:
        text = raw_bytes.decode("utf-8")
    except UnicodeDecodeError:
        text = raw_bytes.decode("latin-1")

    parsed = parse_ooorja_issues_csv(text)
    mappings = {m.external_device_id: m.site_id for m in db.scalars(select(ExternalDeviceMapping)).all()}
    sites_by_id = {s.id: s for s in db.scalars(select(Site)).all()}
    inserted = 0
    skipped_dup = 0
    skipped_burst = 0
    unmapped_devices: set[str] = set()

    for rec in parsed["records"]:
        if skip_burst_repeats and rec["is_burst_repeat"] and rec["status"] == "CLOSED":
            skipped_burst += 1
            continue
        exists = db.scalar(select(FaultTicket.id).where(FaultTicket.ticket_no == rec["ticket_no"]))
        if exists:
            skipped_dup += 1
            continue
        site_id = mappings.get(rec["external_device_id"])
        if not site_id:
            unmapped_devices.add(f"{rec['external_device_id']} ({rec['site_name']})")
            continue
        site = sites_by_id[site_id]
        db.add(FaultTicket(
            ticket_no=rec["ticket_no"],
            site_id=site_id,
            tender_id=site.tender_id,
            source="OOORJA_ISSUE_CSV",
            severity=rec["severity"],
            fault_category=rec["fault_category"],
            fault_code=rec["title"],
            description=(
                f"{rec['title']} [{rec['level']}] — Org: {rec['org']}. "
                f"Suggested spares: {', '.join(rec['suggested_spare_skus']) or 'Check site'}"
            ),
            status="CLOSED" if rec["status"] == "CLOSED" else "OPEN",
            assigned_to=rec["fixed_by"],
            opened_at=rec["created_at"],
            closed_at=rec["fixed_at"],
        ))
        inserted += 1

    db.add(SyncJob(
        portal_name="OOORJA_RUSH",
        sync_mode="ISSUE_CSV",
        status="SUCCESS" if not unmapped_devices else "PARTIAL",
        rows_fetched=parsed["rows_parsed"] + len(parsed["rejected"]),
        rows_inserted=inserted,
        rows_skipped_dup=skipped_dup + skipped_burst,
        rows_rejected=len(parsed["rejected"]) + len(unmapped_devices),
        finished_at=datetime.now(timezone.utc),
    ))
    db.commit()
    return {
        "rows_inserted": inserted,
        "rows_skipped_duplicate": skipped_dup,
        "rows_collapsed_burst": skipped_burst,
        "unmapped_devices": sorted(unmapped_devices),
        "qa_summary": parsed["summary"],
    }


@app.post("/api/v1/rms/manual")
def submit_manual_meter(payload: ManualMeterRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    site = db.scalar(select(Site).where(Site.site_code == payload.site_code))
    if not site:
        raise HTTPException(status_code=404, detail=f"Site {payload.site_code} not found")
    ts = _ensure_utc(payload.recorded_at or datetime.now(timezone.utc))
    db.add(TelemetryReading(
        recorded_at=ts, site_id=site.id, device_serial="MANUAL-METER",
        source_system="MANUAL", ac_power_kw=payload.ac_power_kw,
        energy_today_kwh=payload.energy_today_kwh, energy_total_kwh=payload.energy_total_kwh,
        grid_status=payload.grid_status, is_valid=True,
    ))
    site.last_seen_at = ts
    db.commit()
    return {"status": "recorded", "site_code": site.site_code, "source_system": "MANUAL"}


# -----------------------------------------------------------------------------
# CMMS Fault Tickets
# -----------------------------------------------------------------------------
@app.get("/api/v1/tickets")
def list_tickets(
    status: str | None = None,
    db: Session = Depends(get_db),
    user: dict[str, Any] = Depends(_current_user),
) -> list[dict[str, Any]]:
    sites = {s.id: s for s in db.scalars(select(Site)).all()}
    districts = {d.id: d.name for d in db.scalars(select(District)).all()}
    q = select(FaultTicket).order_by(FaultTicket.opened_at.desc())
    if status:
        q = q.where(FaultTicket.status == status.upper())
    tickets = db.scalars(q).all()
    out = []
    for t in tickets:
        s = sites.get(t.site_id)
        d_name = districts.get(s.district_id, "") if s else ""
        if d_name and not can_access_district(user.get("role", ""), user.get("district_scope"), d_name):
            continue
        end_ts = _ensure_utc(t.closed_at) if t.closed_at else datetime.now(timezone.utc)
        age_hrs = round((end_ts - _ensure_utc(t.opened_at)).total_seconds() / 3600.0, 1)
        out.append({
            "id": t.id,
            "ticket_no": t.ticket_no,
            "site_code": s.site_code if s else "",
            "site_name": s.name if s else "",
            "district": districts.get(s.district_id, "") if s else "",
            "severity": t.severity,
            "fault_category": t.fault_category,
            "fault_code": t.fault_code,
            "description": t.description,
            "status": t.status,
            "assigned_to": t.assigned_to,
            "warranty_eligible": t.warranty_eligible,
            "removed_serial": t.removed_serial,
            "installed_serial": t.installed_serial,
            "sla_target_hours": t.sla_target_hours,
            "age_or_mttr_hours": age_hrs,
            "sla_breached": t.fault_category != "GRID" and age_hrs > t.sla_target_hours and t.status != "CLOSED",
            "opened_at": t.opened_at.isoformat(),
            "closed_at": t.closed_at.isoformat() if t.closed_at else None,
        })
    return out


@app.post("/api/v1/tickets")
def create_ticket(payload: TicketCreateRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    site = db.scalar(select(Site).where(Site.site_code == payload.site_code))
    if not site:
        raise HTTPException(status_code=404, detail=f"Site {payload.site_code} not found.")
    seq = (db.scalar(select(func.count(FaultTicket.id))) or 0) + 101
    t_no = f"TKT-2026-{seq}"
    while db.scalar(select(FaultTicket.id).where(FaultTicket.ticket_no == t_no)):
        seq += 1
        t_no = f"TKT-2026-{seq}"

    tk = FaultTicket(
        ticket_no=t_no, site_id=site.id, tender_id=site.tender_id,
        source=payload.source.upper(), severity=payload.severity.upper(),
        fault_category=payload.fault_category.upper(), fault_code=payload.fault_code,
        description=payload.description, status="ASSIGNED" if payload.assigned_to else "OPEN",
        assigned_to=payload.assigned_to, opened_at=datetime.now(timezone.utc),
    )
    db.add(tk)
    db.add(AuditLog(actor=payload.assigned_to or "O&M", action="CREATE_TICKET", entity_type="TICKET", entity_id=t_no, details=f"{site.site_code} · {payload.fault_category}"))
    db.commit()
    return {"id": tk.id, "ticket_no": tk.ticket_no, "status": tk.status}


@app.post("/api/v1/tickets/{ticket_id}/close")
def close_ticket(ticket_id: int, payload: TicketCloseRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    tk = db.get(FaultTicket, ticket_id)
    if not tk:
        raise HTTPException(status_code=404, detail="Ticket not found")
    tk.status = "CLOSED"
    tk.root_cause = payload.root_cause
    tk.removed_serial = payload.removed_serial
    tk.installed_serial = payload.installed_serial
    tk.closed_at = datetime.now(timezone.utc)

    if payload.spare_sku_id and payload.spare_qty > 0:
        sk = db.get(SKU, payload.spare_sku_id)
        if not sk:
            raise HTTPException(status_code=400, detail="Invalid spare SKU")
        ranchi_wh = db.scalar(select(Location).where(Location.location_type == "CENTRAL_WAREHOUSE"))
        db.add(TicketSpare(
            ticket_id=tk.id, sku_id=sk.id, qty_used=payload.spare_qty,
            unit_cost_inr=sk.unit_cost_inr,
            installed_serial=payload.installed_serial, removed_serial=payload.removed_serial,
        ))
        if ranchi_wh:
            db.add(StockLedger(
                txn_type="TICKET_CONSUME", sku_id=sk.id, location_id=ranchi_wh.id,
                qty_delta=-abs(payload.spare_qty), unit_cost_inr=sk.unit_cost_inr,
                ref_doc_type="TICKET", ref_doc_id=tk.ticket_no,
                site_id=tk.site_id, tender_id=tk.tender_id, performed_by="O&M",
            ))
    db.commit()
    return {"ticket_no": tk.ticket_no, "status": tk.status}


# -----------------------------------------------------------------------------
# JREDA Compliance Monthly CSV Export
# -----------------------------------------------------------------------------
@app.get("/api/v1/reports/jreda/monthly")
def export_jreda_monthly(db: Session = Depends(get_db)):
    sites_data = list_sites(db=db)
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([
        "Site Code", "Site Name", "District", "Institution Type", "Tender Code",
        "Plant Type", "Capacity (kWp)", "Connectivity", "30d Generation (kWh)",
        "Specific Yield (kWh/kWp/d)", "CUF (%)", "PR Proxy (%)", "Uptime (%)",
        "Grid Down Intervals", "Ooorja Device ID",
    ])
    for s in sites_data:
        writer.writerow([
            s["site_code"], s["name"], s["district"], s["institution_type"], s["tender_code"],
            s["plant_type"], s["capacity_kwp"], s["connectivity_status"], s["total_generation_kwh"],
            s["specific_yield_kwh_kwp_day"], s["cuf_pct"], s["pr_proxy_pct"], s["uptime_pct"],
            s["grid_down_intervals"], s["ooorja_device_id"] or "",
        ])
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="APS_Power_JREDA_Monthly_Report.csv"'},
    )


# -----------------------------------------------------------------------------
# Serve Interactive Web Dashboard (Zero-Build Control Tower UI)
# -----------------------------------------------------------------------------
FRONTEND_STATIC = PROJECT_ROOT / "frontend"
if FRONTEND_STATIC.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_STATIC)), name="static")

    @app.get("/")
    def serve_dashboard():
        index = FRONTEND_STATIC / "index.html"
        if index.exists():
            return FileResponse(str(index))
        return {"message": "APS Power RMS & IMS API running. Visit /docs for OpenAPI."}

    @app.get("/{asset_name}")
    def serve_frontend_asset(asset_name: str):
        if asset_name in ("styles.css", "app.js", "demo_data.js"):
            asset = FRONTEND_STATIC / asset_name
            if asset.exists():
                return FileResponse(str(asset))
        raise HTTPException(status_code=404, detail="Not found")
