"""Core relational & telemetry ORM models mirroring infra/schema_timescaledb.sql."""
from __future__ import annotations

from datetime import date, datetime, timezone

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class District(Base):
    __tablename__ = "districts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(10), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    region: Mapped[str] = mapped_column(String(60), default="South Chotanagpur")


class Tender(Base):
    __tablename__ = "tenders"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    tender_code: Mapped[str] = mapped_column(String(60), unique=True, nullable=False)
    work_order_no: Mapped[str | None] = mapped_column(String(80))
    title: Mapped[str] = mapped_column(String(250), nullable=False)
    allocated_kwp: Mapped[float] = mapped_column(Float, default=0.0)
    cmc_years: Mapped[int] = mapped_column(Integer, default=5)
    sla_uptime_pct: Mapped[float] = mapped_column(Float, default=98.0)
    sla_pr_pct: Mapped[float] = mapped_column(Float, default=75.0)
    max_mttr_hours: Mapped[int] = mapped_column(Integer, default=24)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="ACTIVE")


class Location(Base):
    __tablename__ = "locations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    location_type: Mapped[str] = mapped_column(String(30), nullable=False)
    district_id: Mapped[int | None] = mapped_column(ForeignKey("districts.id"))
    contact_name: Mapped[str | None] = mapped_column(String(120))
    contact_phone: Mapped[str | None] = mapped_column(String(20))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class Site(Base):
    __tablename__ = "sites"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    site_code: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(220), nullable=False)
    institution_type: Mapped[str] = mapped_column(String(40), nullable=False)
    tender_id: Mapped[int | None] = mapped_column(ForeignKey("tenders.id"))
    district_id: Mapped[int] = mapped_column(ForeignKey("districts.id"), nullable=False)
    location_id: Mapped[int | None] = mapped_column(ForeignKey("locations.id"), unique=True)
    block_name: Mapped[str | None] = mapped_column(String(120))
    latitude: Mapped[float | None] = mapped_column(Float)
    longitude: Mapped[float | None] = mapped_column(Float)
    plant_type: Mapped[str] = mapped_column(String(20), nullable=False)  # ON_GRID/OFF_GRID/HYBRID
    capacity_kwp: Mapped[float] = mapped_column(Float, nullable=False)
    battery_capacity_kwh: Mapped[float] = mapped_column(Float, default=0.0)
    expected_specific_yield: Mapped[float] = mapped_column(Float, default=4.2)
    commissioning_date: Mapped[date | None] = mapped_column(Date)
    custodian_name: Mapped[str | None] = mapped_column(String(120))
    custodian_phone: Mapped[str | None] = mapped_column(String(20))
    connectivity_status: Mapped[str] = mapped_column(String(25), default="ONLINE")
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    district: Mapped[District] = relationship()
    tender: Mapped[Tender | None] = relationship()


class Vendor(Base):
    __tablename__ = "vendors"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    vendor_code: Mapped[str] = mapped_column(String(30), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    gstin: Mapped[str | None] = mapped_column(String(15))
    contact_name: Mapped[str | None] = mapped_column(String(120))
    phone: Mapped[str | None] = mapped_column(String(20))
    email: Mapped[str | None] = mapped_column(String(150))
    categories: Mapped[str | None] = mapped_column(Text)
    avg_lead_time_days: Mapped[int] = mapped_column(Integer, default=10)
    is_blacklisted: Mapped[bool] = mapped_column(Boolean, default=False)


class SKU(Base):
    __tablename__ = "skus"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    sku_code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    category: Mapped[str] = mapped_column(String(60), nullable=False)
    uom: Mapped[str] = mapped_column(String(20), nullable=False)
    tracking_mode: Mapped[str] = mapped_column(String(15), nullable=False)  # SERIALIZED / BULK
    ved_class: Mapped[str] = mapped_column(String(12), nullable=False)  # VITAL / ESSENTIAL / DESIRABLE
    hsn_code: Mapped[str | None] = mapped_column(String(12))
    gst_pct: Mapped[float] = mapped_column(Float, default=18.0)
    unit_cost_inr: Mapped[float] = mapped_column(Float, nullable=False)
    warranty_months: Mapped[int] = mapped_column(Integer, default=12)
    lead_time_days: Mapped[int] = mapped_column(Integer, default=10)
    safety_stock_qty: Mapped[float] = mapped_column(Float, default=0.0)
    moq: Mapped[float] = mapped_column(Float, default=1.0)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class AssetSerial(Base):
    __tablename__ = "asset_serials"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    serial_no: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    sku_id: Mapped[int] = mapped_column(ForeignKey("skus.id"), nullable=False)
    vendor_id: Mapped[int | None] = mapped_column(ForeignKey("vendors.id"))
    current_location_id: Mapped[int | None] = mapped_column(ForeignKey("locations.id"))
    installed_site_id: Mapped[int | None] = mapped_column(ForeignKey("sites.id"))
    purchase_date: Mapped[date | None] = mapped_column(Date)
    warranty_end_date: Mapped[date | None] = mapped_column(Date)
    lifecycle_state: Mapped[str] = mapped_column(String(25), default="IN_STOCK")


class PurchaseOrder(Base):
    __tablename__ = "purchase_orders"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    po_number: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    vendor_id: Mapped[int] = mapped_column(ForeignKey("vendors.id"), nullable=False)
    tender_id: Mapped[int | None] = mapped_column(ForeignKey("tenders.id"))
    delivery_location_id: Mapped[int] = mapped_column(ForeignKey("locations.id"), nullable=False)
    order_date: Mapped[date] = mapped_column(Date, nullable=False)
    expected_delivery_date: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(25), default="ISSUED")
    notes: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[str] = mapped_column(String(100), default="Procurement")

    vendor: Mapped[Vendor] = relationship()
    lines: Mapped[list[POLine]] = relationship(back_populates="po", cascade="all, delete-orphan")


class POLine(Base):
    __tablename__ = "po_lines"
    __table_args__ = (UniqueConstraint("po_id", "sku_id", name="uq_po_sku"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    po_id: Mapped[int] = mapped_column(ForeignKey("purchase_orders.id"), nullable=False)
    sku_id: Mapped[int] = mapped_column(ForeignKey("skus.id"), nullable=False)
    ordered_qty: Mapped[float] = mapped_column(Float, nullable=False)
    received_qty: Mapped[float] = mapped_column(Float, default=0.0)
    accepted_qty: Mapped[float] = mapped_column(Float, default=0.0)
    rejected_qty: Mapped[float] = mapped_column(Float, default=0.0)
    short_closed_qty: Mapped[float] = mapped_column(Float, default=0.0)
    unit_rate_inr: Mapped[float] = mapped_column(Float, nullable=False)
    gst_pct: Mapped[float] = mapped_column(Float, default=18.0)

    po: Mapped[PurchaseOrder] = relationship(back_populates="lines")
    sku: Mapped[SKU] = relationship()


class GRN(Base):
    __tablename__ = "grns"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    grn_number: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    po_id: Mapped[int] = mapped_column(ForeignKey("purchase_orders.id"), nullable=False)
    invoice_no: Mapped[str | None] = mapped_column(String(60))
    eway_bill_no: Mapped[str | None] = mapped_column(String(60))
    vehicle_no: Mapped[str | None] = mapped_column(String(30))
    received_date: Mapped[date] = mapped_column(Date, nullable=False)
    received_by: Mapped[str] = mapped_column(String(100), default="Ranchi Store")
    remarks: Mapped[str | None] = mapped_column(Text)


class GRNLine(Base):
    __tablename__ = "grn_lines"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    grn_id: Mapped[int] = mapped_column(ForeignKey("grns.id"), nullable=False)
    po_line_id: Mapped[int] = mapped_column(ForeignKey("po_lines.id"), nullable=False)
    sku_id: Mapped[int] = mapped_column(ForeignKey("skus.id"), nullable=False)
    received_qty: Mapped[float] = mapped_column(Float, nullable=False)
    accepted_qty: Mapped[float] = mapped_column(Float, nullable=False)
    rejected_qty: Mapped[float] = mapped_column(Float, default=0.0)
    rejection_reason: Mapped[str | None] = mapped_column(Text)


class Challan(Base):
    __tablename__ = "challans"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    challan_no: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    from_location_id: Mapped[int] = mapped_column(ForeignKey("locations.id"), nullable=False)
    to_location_id: Mapped[int] = mapped_column(ForeignKey("locations.id"), nullable=False)
    tender_id: Mapped[int | None] = mapped_column(ForeignKey("tenders.id"))
    site_id: Mapped[int | None] = mapped_column(ForeignKey("sites.id"))
    vehicle_no: Mapped[str | None] = mapped_column(String(30))
    driver_name: Mapped[str | None] = mapped_column(String(100))
    driver_phone: Mapped[str | None] = mapped_column(String(20))
    eway_bill_no: Mapped[str | None] = mapped_column(String(60))
    dispatch_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    expected_arrival: Mapped[date | None] = mapped_column(Date)
    received_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(25), default="IN_TRANSIT")
    created_by: Mapped[str] = mapped_column(String(100), default="Ranchi Store")
    received_by: Mapped[str | None] = mapped_column(String(100))
    notes: Mapped[str | None] = mapped_column(Text)

    lines: Mapped[list[ChallanLine]] = relationship(back_populates="challan", cascade="all, delete-orphan")


class ChallanLine(Base):
    __tablename__ = "challan_lines"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    challan_id: Mapped[int] = mapped_column(ForeignKey("challans.id"), nullable=False)
    sku_id: Mapped[int] = mapped_column(ForeignKey("skus.id"), nullable=False)
    dispatched_qty: Mapped[float] = mapped_column(Float, nullable=False)
    received_qty: Mapped[float] = mapped_column(Float, default=0.0)
    damaged_qty: Mapped[float] = mapped_column(Float, default=0.0)
    serial_numbers: Mapped[str | None] = mapped_column(Text)

    challan: Mapped[Challan] = relationship(back_populates="lines")
    sku: Mapped[SKU] = relationship()


class StockLedger(Base):
    """Append-only double-entry stock movement ledger."""

    __tablename__ = "stock_ledger"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    txn_type: Mapped[str] = mapped_column(String(25), nullable=False)
    sku_id: Mapped[int] = mapped_column(ForeignKey("skus.id"), nullable=False, index=True)
    location_id: Mapped[int] = mapped_column(ForeignKey("locations.id"), nullable=False, index=True)
    qty_delta: Mapped[float] = mapped_column(Float, nullable=False)
    unit_cost_inr: Mapped[float] = mapped_column(Float, nullable=False)
    ref_doc_type: Mapped[str | None] = mapped_column(String(30))
    ref_doc_id: Mapped[str | None] = mapped_column(String(60))
    site_id: Mapped[int | None] = mapped_column(ForeignKey("sites.id"))
    tender_id: Mapped[int | None] = mapped_column(ForeignKey("tenders.id"))
    serial_no: Mapped[str | None] = mapped_column(String(100))
    performed_by: Mapped[str] = mapped_column(String(100), default="SYSTEM")
    notes: Mapped[str | None] = mapped_column(Text)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


class ExternalDeviceMapping(Base):
    __tablename__ = "external_device_mappings"
    __table_args__ = (
        UniqueConstraint("portal_name", "external_device_id", name="uq_portal_device"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    portal_name: Mapped[str] = mapped_column(String(40), default="OOORJA_RUSH")
    external_site_id: Mapped[str] = mapped_column(String(100), nullable=False)
    external_device_id: Mapped[str] = mapped_column(String(100), nullable=False)
    site_id: Mapped[int] = mapped_column(ForeignKey("sites.id"), nullable=False)
    inverter_serial: Mapped[str | None] = mapped_column(String(100))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class TelemetryReading(Base):
    __tablename__ = "telemetry_readings"
    __table_args__ = (
        UniqueConstraint("site_id", "device_serial", "recorded_at", name="uq_site_dev_time"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    site_id: Mapped[int] = mapped_column(ForeignKey("sites.id"), nullable=False, index=True)
    device_serial: Mapped[str] = mapped_column(String(100), nullable=False)
    source_system: Mapped[str] = mapped_column(String(25), default="OOORJA_CSV")
    ac_power_kw: Mapped[float | None] = mapped_column(Float)
    dc_power_kw: Mapped[float | None] = mapped_column(Float)
    energy_today_kwh: Mapped[float | None] = mapped_column(Float)
    energy_total_kwh: Mapped[float | None] = mapped_column(Float)
    grid_voltage_v: Mapped[float | None] = mapped_column(Float)
    grid_freq_hz: Mapped[float | None] = mapped_column(Float)
    grid_status: Mapped[str] = mapped_column(String(15), default="UP")
    battery_voltage_v: Mapped[float | None] = mapped_column(Float)
    battery_soc_pct: Mapped[float | None] = mapped_column(Float)
    inverter_temp_c: Mapped[float | None] = mapped_column(Float)
    fault_code: Mapped[str | None] = mapped_column(String(40))
    signal_rssi_dbm: Mapped[int | None] = mapped_column(Integer)
    is_valid: Mapped[bool] = mapped_column(Boolean, default=True)
    ingested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class FaultTicket(Base):
    __tablename__ = "fault_tickets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ticket_no: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    site_id: Mapped[int] = mapped_column(ForeignKey("sites.id"), nullable=False)
    tender_id: Mapped[int | None] = mapped_column(ForeignKey("tenders.id"))
    source: Mapped[str] = mapped_column(String(25), default="RMS_AUTO")
    severity: Mapped[str] = mapped_column(String(15), default="HIGH")
    fault_category: Mapped[str] = mapped_column(String(40), nullable=False)
    fault_code: Mapped[str | None] = mapped_column(String(40))
    description: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(25), default="OPEN")
    sla_target_hours: Mapped[int] = mapped_column(Integer, default=24)
    assigned_to: Mapped[str | None] = mapped_column(String(100))
    root_cause: Mapped[str | None] = mapped_column(Text)
    removed_serial: Mapped[str | None] = mapped_column(String(100))
    installed_serial: Mapped[str | None] = mapped_column(String(100))
    warranty_eligible: Mapped[bool] = mapped_column(Boolean, default=False)
    opened_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class TicketSpare(Base):
    __tablename__ = "ticket_spares"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ticket_id: Mapped[int] = mapped_column(ForeignKey("fault_tickets.id"), nullable=False)
    sku_id: Mapped[int] = mapped_column(ForeignKey("skus.id"), nullable=False)
    qty_used: Mapped[float] = mapped_column(Float, nullable=False)
    unit_cost_inr: Mapped[float] = mapped_column(Float, nullable=False)
    installed_serial: Mapped[str | None] = mapped_column(String(100))
    removed_serial: Mapped[str | None] = mapped_column(String(100))


class SyncJob(Base):
    __tablename__ = "sync_jobs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    portal_name: Mapped[str] = mapped_column(String(40), default="OOORJA_RUSH")
    sync_mode: Mapped[str] = mapped_column(String(20), nullable=False)  # API_POLL / CSV_IMPORT
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    rows_fetched: Mapped[int] = mapped_column(Integer, default=0)
    rows_inserted: Mapped[int] = mapped_column(Integer, default=0)
    rows_skipped_dup: Mapped[int] = mapped_column(Integer, default=0)
    rows_rejected: Mapped[int] = mapped_column(Integer, default=0)
    error_message: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(60), unique=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(200), nullable=False)
    role: Mapped[str] = mapped_column(String(30), nullable=False, default="DATA_ANALYST")
    district_scope: Mapped[str | None] = mapped_column(String(200))  # comma-separated districts for DISTRICT_COORD
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    actor: Mapped[str] = mapped_column(String(100), nullable=False)
    action: Mapped[str] = mapped_column(String(60), nullable=False)
    entity_type: Mapped[str] = mapped_column(String(40), nullable=False)
    entity_id: Mapped[str] = mapped_column(String(80), nullable=False)
    details: Mapped[str | None] = mapped_column(Text)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
