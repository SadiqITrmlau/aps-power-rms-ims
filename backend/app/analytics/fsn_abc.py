"""Inventory analytics engine: FSN, ABC, VED matrix, stock aging, DOH, and Reorder Point."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from math import ceil
from typing import Iterable


CONSUMPTION_TXN_TYPES = {"SITE_INSTALL", "TICKET_CONSUME"}


@dataclass
class LedgerEvent:
    sku_id: int
    txn_type: str
    qty_delta: float
    unit_cost_inr: float
    occurred_at: datetime


@dataclass
class SkuInfo:
    sku_id: int
    sku_code: str
    name: str
    category: str
    uom: str
    ved_class: str
    unit_cost_inr: float
    lead_time_days: int
    safety_stock_qty: float
    moq: float
    tracking_mode: str = "BULK"


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def compute_fsn_abc(
    skus: Iterable[SkuInfo],
    ledger: Iterable[LedgerEvent],
    pending_po_qty_by_sku: dict[int, float] | None = None,
    in_transit_qty_by_sku: dict[int, float] | None = None,
    as_of: datetime | None = None,
    fast_days: int = 90,
    slow_days: int = 180,
    fast_min_qty: float = 5.0,
) -> dict:
    """Compute FSN, ABC, VED matrix, DOH, aging bucket, and Reorder Point recommendations."""
    now = _ensure_utc(as_of or datetime.now(timezone.utc))
    pending_po_qty_by_sku = pending_po_qty_by_sku or {}
    in_transit_qty_by_sku = in_transit_qty_by_sku or {}

    sku_map = {s.sku_id: s for s in skus}
    on_hand: dict[int, float] = {sid: 0.0 for sid in sku_map}
    qty_fast_win: dict[int, float] = {sid: 0.0 for sid in sku_map}
    qty_slow_win: dict[int, float] = {sid: 0.0 for sid in sku_map}
    qty_365: dict[int, float] = {sid: 0.0 for sid in sku_map}
    last_issue: dict[int, datetime | None] = {sid: None for sid in sku_map}
    last_inflow: dict[int, datetime | None] = {sid: None for sid in sku_map}
    issue_events_fast: dict[int, int] = {sid: 0 for sid in sku_map}

    for ev in ledger:
        if ev.sku_id not in sku_map:
            continue
        ts = _ensure_utc(ev.occurred_at)
        age_days = max(0.0, (now - ts).total_seconds() / 86400.0)
        on_hand[ev.sku_id] += float(ev.qty_delta)

        if ev.qty_delta > 0 and ev.txn_type in {"OPENING", "GRN", "RETURN", "RMA_IN"}:
            prev_in = last_inflow[ev.sku_id]
            if prev_in is None or ts > prev_in:
                last_inflow[ev.sku_id] = ts

        if ev.txn_type in CONSUMPTION_TXN_TYPES and ev.qty_delta < 0:
            consumed = abs(float(ev.qty_delta))
            prev = last_issue[ev.sku_id]
            if prev is None or ts > prev:
                last_issue[ev.sku_id] = ts
            if age_days <= fast_days:
                qty_fast_win[ev.sku_id] += consumed
                issue_events_fast[ev.sku_id] += 1
            if age_days <= slow_days:
                qty_slow_win[ev.sku_id] += consumed
            if age_days <= 365:
                qty_365[ev.sku_id] += consumed

    rows = []
    total_annual_val = 0.0
    for sid, s in sku_map.items():
        annual_val = qty_365[sid] * s.unit_cost_inr
        total_annual_val += annual_val
        stock_qty = max(0.0, round(on_hand[sid], 2))
        stock_val = round(stock_qty * s.unit_cost_inr, 2)

        li = last_issue[sid]
        days_since_move = int((now - li).days) if li else 999
        # Aging uses last issue if never stale, else last inflow
        ref_dt = li or last_inflow[sid]
        aging_days = int((now - ref_dt).days) if ref_dt else 999

        if aging_days <= 30:
            aging_bucket = "0-30d"
        elif aging_days <= 90:
            aging_bucket = "31-90d"
        elif aging_days <= 180:
            aging_bucket = "91-180d"
        elif aging_days <= 365:
            aging_bucket = "181-365d"
        else:
            aging_bucket = ">365d"

        if qty_fast_win[sid] >= fast_min_qty or (
            qty_fast_win[sid] > 0 and issue_events_fast[sid] >= 3
        ):
            fsn = "F"
        elif qty_slow_win[sid] > 0:
            fsn = "S"
        else:
            fsn = "N"

        avg_daily = qty_365[sid] / 365.0
        doh = round(stock_qty / avg_daily, 1) if avg_daily > 0 else 999.0

        # Reorder Point (ROP) = (Avg Daily * Lead Time) + Safety Stock
        rop = round((avg_daily * s.lead_time_days) + s.safety_stock_qty, 2)
        pending_po = round(pending_po_qty_by_sku.get(sid, 0.0), 2)
        in_transit = round(in_transit_qty_by_sku.get(sid, 0.0), 2)
        net_available = stock_qty + pending_po + in_transit
        target_level = rop + (avg_daily * 30.0)  # 30 days cycle cover
        needs_reorder = fsn != "N" and net_available <= rop
        raw_suggested = max(0.0, target_level - net_available) if needs_reorder else 0.0
        suggested_po_qty = (
            float(max(s.moq, ceil(raw_suggested))) if raw_suggested > 0 else 0.0
        )

        # Actionable insight tag
        if fsn == "N" and s.ved_class == "VITAL":
            action_tag = "Insurance Spare (Retain)"
        elif fsn == "N" and stock_val > 0:
            action_tag = "Dead / Non-Moving (Review)"
        elif needs_reorder:
            action_tag = "Reorder Now"
        elif fsn == "F" and doh < 20:
            action_tag = "Stockout Risk"
        else:
            action_tag = "Healthy"

        rows.append(
            {
                "sku_id": sid,
                "sku_code": s.sku_code,
                "name": s.name,
                "category": s.category,
                "uom": s.uom,
                "tracking_mode": s.tracking_mode,
                "ved_class": s.ved_class,
                "unit_cost_inr": round(s.unit_cost_inr, 2),
                "on_hand_qty": stock_qty,
                "stock_value_inr": stock_val,
                "qty_90d": round(qty_fast_win[sid], 2),
                "qty_180d": round(qty_slow_win[sid], 2),
                "qty_365d": round(qty_365[sid], 2),
                "annual_consumption_value_inr": round(annual_val, 2),
                "fsn_class": fsn,
                "days_since_last_move": days_since_move,
                "aging_days": aging_days,
                "aging_bucket": aging_bucket,
                "doh": doh,
                "lead_time_days": s.lead_time_days,
                "safety_stock_qty": s.safety_stock_qty,
                "rop_qty": rop,
                "pending_po_qty": pending_po,
                "in_transit_qty": in_transit,
                "net_available_qty": round(net_available, 2),
                "needs_reorder": needs_reorder,
                "suggested_po_qty": suggested_po_qty,
                "action_tag": action_tag,
            }
        )

    # Sort descending by annual consumption value to assign ABC Pareto tiers
    rows.sort(key=lambda r: r["annual_consumption_value_inr"], reverse=True)
    cum = 0.0
    for r in rows:
        val = r["annual_consumption_value_inr"]
        if val <= 0 or total_annual_val <= 0:
            r["abc_class"] = "C"
            r["cum_value_share_pct"] = 100.0 if total_annual_val > 0 else 0.0
        else:
            prev_share = cum / total_annual_val
            cum += val
            cur_share = cum / total_annual_val
            r["cum_value_share_pct"] = round(cur_share * 100, 1)
            if prev_share < 0.70:
                r["abc_class"] = "A"
            elif prev_share < 0.90:
                r["abc_class"] = "B"
            else:
                r["abc_class"] = "C"

    # Build FSN x ABC matrix and aging summary
    matrix = {
        f: {a: {"count": 0, "stock_value_inr": 0.0} for a in ("A", "B", "C")}
        for f in ("F", "S", "N")
    }
    aging_summary = {
        b: {"count": 0, "stock_value_inr": 0.0}
        for b in ("0-30d", "31-90d", "91-180d", "181-365d", ">365d")
    }
    fsn_counts = {"F": 0, "S": 0, "N": 0}
    total_stock_val = 0.0
    dead_stock_val = 0.0

    for r in rows:
        f, a = r["fsn_class"], r["abc_class"]
        matrix[f][a]["count"] += 1
        matrix[f][a]["stock_value_inr"] = round(
            matrix[f][a]["stock_value_inr"] + r["stock_value_inr"], 2
        )
        b = r["aging_bucket"]
        aging_summary[b]["count"] += 1
        aging_summary[b]["stock_value_inr"] = round(
            aging_summary[b]["stock_value_inr"] + r["stock_value_inr"], 2
        )
        fsn_counts[f] += 1
        total_stock_val += r["stock_value_inr"]
        if f == "N" and r["ved_class"] != "VITAL":
            dead_stock_val += r["stock_value_inr"]

    reorder_items = [r for r in rows if r["needs_reorder"]]
    reorder_items.sort(key=lambda r: r["doh"])

    return {
        "as_of": now.isoformat(),
        "total_skus": len(rows),
        "total_stock_value_inr": round(total_stock_val, 2),
        "dead_stock_value_inr": round(dead_stock_val, 2),
        "dead_stock_pct": round((dead_stock_val / total_stock_val) * 100, 1)
        if total_stock_val > 0
        else 0.0,
        "fsn_counts": fsn_counts,
        "reorder_alert_count": len(reorder_items),
        "matrix": matrix,
        "aging_summary": aging_summary,
        "reorder_suggestions": reorder_items,
        "items": rows,
    }
