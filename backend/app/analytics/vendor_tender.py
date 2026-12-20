"""Vendor OTIF (On-Time In-Full) Scorecard & JREDA Tender Cost Analytics."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Iterable


@dataclass
class POSummaryRow:
    po_number: str
    vendor_id: int
    vendor_name: str
    order_date: date
    expected_delivery_date: date | None
    first_grn_date: date | None
    status: str
    ordered_qty: float
    accepted_qty: float
    rejected_qty: float
    order_value_inr: float


@dataclass
class TenderCostRow:
    tender_code: str
    title: str
    allocated_kwp: float
    sites_count: int
    installed_kwp: float
    generation_30d_kwh: float
    po_committed_inr: float
    spare_consumed_inr: float
    open_tickets: int


def compute_vendor_scorecard(rows: Iterable[POSummaryRow], as_of: date | None = None) -> list[dict]:
    """Compute vendor OTIF %, rejection rate %, average lead time, and pending value."""
    today = as_of or date.today()
    agg: dict[int, dict] = {}

    for r in rows:
        if r.status == "CANCELLED":
            continue
        entry = agg.setdefault(
            r.vendor_id,
            {
                "vendor_id": r.vendor_id,
                "vendor_name": r.vendor_name,
                "total_pos": 0,
                "completed_pos": 0,
                "on_time_pos": 0,
                "in_full_pos": 0,
                "otif_pos": 0,
                "overdue_open_pos": 0,
                "ordered_qty": 0.0,
                "accepted_qty": 0.0,
                "rejected_qty": 0.0,
                "total_value_inr": 0.0,
                "lead_times": [],
            },
        )
        entry["total_pos"] += 1
        entry["ordered_qty"] += r.ordered_qty
        entry["accepted_qty"] += r.accepted_qty
        entry["rejected_qty"] += r.rejected_qty
        entry["total_value_inr"] += r.order_value_inr

        in_full = r.ordered_qty > 0 and r.accepted_qty >= r.ordered_qty
        on_time = False
        if r.first_grn_date and r.expected_delivery_date:
            on_time = r.first_grn_date <= r.expected_delivery_date
            entry["lead_times"].append(max(0, (r.first_grn_date - r.order_date).days))
        elif r.first_grn_date:
            entry["lead_times"].append(max(0, (r.first_grn_date - r.order_date).days))

        if r.status == "FULLY_RECEIVED":
            entry["completed_pos"] += 1
            if on_time:
                entry["on_time_pos"] += 1
            if in_full:
                entry["in_full_pos"] += 1
            if on_time and in_full:
                entry["otif_pos"] += 1
        elif r.status in ("ISSUED", "PARTIALLY_RECEIVED"):
            if r.expected_delivery_date and r.expected_delivery_date < today:
                entry["overdue_open_pos"] += 1

    out = []
    for e in agg.values():
        denom = max(1, e["total_pos"])
        total_rec = e["accepted_qty"] + e["rejected_qty"]
        rej_rate = round((e["rejected_qty"] / total_rec) * 100.0, 2) if total_rec > 0 else 0.0
        fill_rate = round((e["accepted_qty"] / e["ordered_qty"]) * 100.0, 1) if e["ordered_qty"] > 0 else 0.0
        otif_pct = round((e["otif_pos"] / e["completed_pos"]) * 100.0, 1) if e["completed_pos"] > 0 else 0.0
        avg_lt = round(sum(e["lead_times"]) / len(e["lead_times"]), 1) if e["lead_times"] else None

        # Vendor performance tier
        if e["overdue_open_pos"] >= 2 or rej_rate >= 5.0:
            tier = "WATCHLIST"
        elif otif_pct >= 90.0 or (fill_rate >= 95.0 and e["overdue_open_pos"] == 0):
            tier = "PREFERRED"
        else:
            tier = "STANDARD"

        out.append(
            {
                "vendor_id": e["vendor_id"],
                "vendor_name": e["vendor_name"],
                "total_pos": e["total_pos"],
                "completed_pos": e["completed_pos"],
                "overdue_open_pos": e["overdue_open_pos"],
                "ordered_qty": round(e["ordered_qty"], 1),
                "accepted_qty": round(e["accepted_qty"], 1),
                "rejected_qty": round(e["rejected_qty"], 1),
                "fill_rate_pct": fill_rate,
                "rejection_rate_pct": rej_rate,
                "otif_pct": otif_pct,
                "avg_lead_time_days": avg_lt,
                "total_value_inr": round(e["total_value_inr"], 2),
                "tier": tier,
            }
        )
    out.sort(key=lambda x: (-x["overdue_open_pos"], x["fill_rate_pct"]))
    return out


def compute_tender_summary(rows: Iterable[TenderCostRow]) -> list[dict]:
    """Summarize cost-per-kWp, utilization, and O&M spare spend per JREDA tender."""
    out = []
    for r in rows:
        cost_per_kwp = round(r.po_committed_inr / r.installed_kwp, 0) if r.installed_kwp > 0 else 0.0
        om_cost_per_kwh = (
            round(r.spare_consumed_inr / r.generation_30d_kwh, 2)
            if r.generation_30d_kwh > 0
            else 0.0
        )
        completion_pct = round((r.installed_kwp / r.allocated_kwp) * 100.0, 1) if r.allocated_kwp > 0 else 0.0
        out.append(
            {
                "tender_code": r.tender_code,
                "title": r.title,
                "allocated_kwp": round(r.allocated_kwp, 1),
                "installed_kwp": round(r.installed_kwp, 1),
                "completion_pct": completion_pct,
                "sites_count": r.sites_count,
                "generation_30d_kwh": round(r.generation_30d_kwh, 1),
                "po_committed_inr": round(r.po_committed_inr, 2),
                "spare_consumed_inr": round(r.spare_consumed_inr, 2),
                "cost_per_kwp_inr": cost_per_kwp,
                "spare_cost_per_kwh_inr": om_cost_per_kwh,
                "open_tickets": r.open_tickets,
            }
        )
    return out
