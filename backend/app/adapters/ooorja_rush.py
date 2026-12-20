"""Ooorja Rush (https://rush.ooorja.com/) adapter — Resonant Electronics Pvt. Ltd.

Supports two authorized integration modes:
1. Tier 1 (Live API): Authorized REST polling once API credentials & docs are provided
   by Resonant Electronics. Never hardcode credentials or bypass authentication.
2. Tier 2 (CSV Bridge): Parses official CSV exports downloaded from rush.ooorja.com,
   auto-maps common header variants, validates values, and enforces idempotent dedup.
"""
from __future__ import annotations

import csv
import io
from datetime import datetime, timezone
from typing import Any


# Flexible alias map so official portal exports with slightly varied headers parse cleanly
COLUMN_ALIASES: dict[str, tuple[str, ...]] = {
    "recorded_at": ("timestamp", "recorded_at", "date_time", "datetime", "time", "date"),
    "external_device_id": ("device_id", "external_device_id", "logger_id", "imei", "device_serial", "serial_no"),
    "site_code": ("site_code", "plant_code", "site_id", "plant_name", "location"),
    "ac_power_kw": ("ac_power_kw", "ac_power", "active_power_kw", "power_kw", "output_kw"),
    "dc_power_kw": ("dc_power_kw", "dc_power", "pv_power_kw"),
    "energy_today_kwh": ("energy_today_kwh", "daily_energy_kwh", "today_gen_kwh", "generation_kwh", "e_today", "kwh_today"),
    "energy_total_kwh": ("energy_total_kwh", "total_energy_kwh", "cumulative_kwh", "e_total", "total_gen_kwh"),
    "grid_voltage_v": ("grid_voltage_v", "grid_voltage", "ac_voltage", "voltage_v"),
    "grid_freq_hz": ("grid_freq_hz", "frequency_hz", "freq_hz", "grid_freq"),
    "grid_status": ("grid_status", "grid_state", "mains_status"),
    "battery_soc_pct": ("battery_soc_pct", "battery_soc", "soc_pct", "soc"),
    "inverter_temp_c": ("inverter_temp_c", "temperature_c", "temp_c", "inv_temp"),
    "fault_code": ("fault_code", "alarm_code", "error_code", "fault"),
    "signal_rssi_dbm": ("signal_rssi_dbm", "rssi", "signal_dbm"),
}

TIMESTAMP_FORMATS = (
    "%d/%m/%Y %I:%M %p",
    "%d/%m/%Y %I:%M:%S %p",
    "%d-%m-%Y %I:%M %p",
    "%Y-%m-%dT%H:%M:%S%z",
    "%Y-%m-%dT%H:%M:%S",
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%d %H:%M",
    "%d-%m-%Y %H:%M:%S",
    "%d-%m-%Y %H:%M",
    "%d/%m/%Y %H:%M:%S",
    "%d/%m/%Y %H:%M",
    "%Y-%m-%d",
    "%d-%m-%Y",
)

# Real Ooorja Rush issue title normalization (fixes trailing spaces & known typos)
ISSUE_TITLE_NORMALIZATION: dict[str, str] = {
    "OVER TEMPRATURE": "OVER TEMPERATURE",
    "OVER TEMPERATURE": "OVER TEMPERATURE",
    "MAINS OVER VOLTAGE": "MAINS OVER VOLTAGE",
    "INVERTER OVER VOLTAGE": "INVERTER OVER VOLTAGE",
    "INVERTER CURRENT LIMIT": "INVERTER CURRENT LIMIT",
    "INVERTER OVER LOAD": "INVERTER OVER LOAD",
    "INVERTER OVER CURRENT": "INVERTER OVER CURRENT",
    "DC OVER VOLTAGE": "DC OVER VOLTAGE",
    "HEATSINK 1 SENSING FAULT": "HEATSINK 1 SENSING FAULT",
    "HEATSINK 2 SENSING FAULT": "HEATSINK 2 SENSING FAULT",
    "INTERNAL COMMS FAILURE": "INTERNAL COMMS FAILURE",
    "REVERSE POWER": "REVERSE POWER",
    "MAINS RELAY FAILURE": "MAINS RELAY FAILURE",
}

# Maps normalized Ooorja issue titles -> (category, sla_impact, suggested_spare_skus)
ISSUE_CLASSIFICATION_MAP: dict[str, tuple[str, bool, list[str]]] = {
    "MAINS OVER VOLTAGE": ("GRID", False, ["SKU-SPD-AC"]),
    "DC OVER VOLTAGE": ("PV_PANEL", True, ["SKU-SPD-DC", "SKU-FUS-15A"]),
    "INVERTER OVER VOLTAGE": ("INVERTER", True, ["SKU-SPD-DC", "SKU-SPD-AC", "SKU-INV-10K"]),
    "INVERTER CURRENT LIMIT": ("INVERTER", True, ["SKU-MCB-63", "SKU-INV-10K"]),
    "INVERTER OVER LOAD": ("INVERTER", True, ["SKU-MCB-32", "SKU-ACDB-3P"]),
    "INVERTER OVER CURRENT": ("INVERTER", True, ["SKU-FUS-15A", "SKU-INV-10K"]),
    "OVER TEMPERATURE": ("THERMAL", True, ["SKU-THM-PST", "SKU-INV-10K"]),
    "HEATSINK 1 SENSING FAULT": ("SENSOR", True, ["SKU-THM-PST", "SKU-INV-10K"]),
    "HEATSINK 2 SENSING FAULT": ("SENSOR", True, ["SKU-THM-PST", "SKU-INV-10K"]),
    "INTERNAL COMMS FAILURE": ("LOGGER_OFFLINE", True, ["SKU-LOG-4G", "SKU-SIM-IND"]),
    "REVERSE POWER": ("PROTECTION", True, ["SKU-MTR-NET", "SKU-ACDB-3P"]),
    "MAINS RELAY FAILURE": ("INVERTER", True, ["SKU-MCB-32", "SKU-INV-10K"]),
}

LEVEL_TO_SEVERITY: dict[str, str] = {
    "LEVEL 0": "LOW",
    "LEVEL 1": "MEDIUM",
    "LEVEL 2": "HIGH",
    "LEVEL 3": "CRITICAL",
}


def _norm_header(h: str) -> str:
    return h.strip().lower().replace(" ", "_").replace("(", "").replace(")", "").replace("/", "_")


def _parse_float(val: Any) -> float | None:
    if val is None:
        return None
    s = str(val).strip()
    if s in ("", "-", "NA", "N/A", "null", "None"):
        return None
    try:
        return float(s.replace(",", ""))
    except ValueError:
        return None


def _parse_timestamp(raw: Any) -> datetime | None:
    if raw is None:
        return None
    s = str(raw).strip()
    if not s:
        return None
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    for fmt in TIMESTAMP_FORMATS:
        try:
            dt = datetime.strptime(s, fmt)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt.astimezone(timezone.utc)
        except ValueError:
            continue
    try:
        dt = datetime.fromisoformat(s)
        return dt.astimezone(timezone.utc) if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def parse_ooorja_csv(csv_text: str) -> dict[str, Any]:
    """Parse an Ooorja Rush CSV export into canonical telemetry records + QA summary."""
    reader = csv.DictReader(io.StringIO(csv_text.lstrip("\ufeff")))
    if not reader.fieldnames:
        return {"records": [], "rejected": [{"row": 0, "reason": "Empty CSV or missing headers"}]}

    header_map: dict[str, str] = {}
    normalized_fields = {_norm_header(f): f for f in reader.fieldnames if f}
    for canonical, aliases in COLUMN_ALIASES.items():
        for alias in aliases:
            if alias in normalized_fields:
                header_map[canonical] = normalized_fields[alias]
                break

    records: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []
    seen_keys: set[tuple[str, str, str]] = set()
    duplicates_in_file = 0

    for idx, raw_row in enumerate(reader, start=2):
        def get(key: str) -> str | None:
            col = header_map.get(key)
            return raw_row.get(col) if col else None

        ts = _parse_timestamp(get("recorded_at"))
        dev = (get("external_device_id") or "").strip()
        site_code = (get("site_code") or "").strip()

        if not ts:
            rejected.append({"row": idx, "reason": f"Invalid or missing timestamp: {get('recorded_at')!r}"})
            continue
        if not dev and not site_code:
            rejected.append({"row": idx, "reason": "Missing both device_id and site_code"})
            continue

        dedup_key = (site_code or dev, dev or site_code, ts.isoformat())
        if dedup_key in seen_keys:
            duplicates_in_file += 1
            continue
        seen_keys.add(dedup_key)

        energy_today = _parse_float(get("energy_today_kwh"))
        if energy_today is not None and energy_today < 0:
            rejected.append({"row": idx, "reason": f"Negative energy_today_kwh rejected: {energy_today}"})
            continue

        grid_raw = (get("grid_status") or "UP").strip().upper()
        grid_status = "DOWN" if grid_raw in ("DOWN", "OFF", "0", "FAIL", "OUTAGE") else "UP"
        fault_raw = (get("fault_code") or "").strip()
        fault_code = fault_raw if fault_raw not in ("", "-", "OK", "NONE", "0", "NORMAL") else None

        records.append(
            {
                "recorded_at": ts,
                "external_device_id": dev or site_code,
                "site_code": site_code,
                "source_system": "OOORJA_CSV",
                "ac_power_kw": _parse_float(get("ac_power_kw")),
                "dc_power_kw": _parse_float(get("dc_power_kw")),
                "energy_today_kwh": energy_today,
                "energy_total_kwh": _parse_float(get("energy_total_kwh")),
                "grid_voltage_v": _parse_float(get("grid_voltage_v")),
                "grid_freq_hz": _parse_float(get("grid_freq_hz")),
                "grid_status": grid_status,
                "battery_soc_pct": _parse_float(get("battery_soc_pct")),
                "inverter_temp_c": _parse_float(get("inverter_temp_c")),
                "fault_code": fault_code,
                "signal_rssi_dbm": int(_parse_float(get("signal_rssi_dbm")))
                if _parse_float(get("signal_rssi_dbm")) is not None
                else None,
            }
        )

    return {
        "mapped_headers": header_map,
        "rows_parsed": len(records),
        "duplicates_in_file": duplicates_in_file,
        "rejected": rejected,
        "records": records,
    }


def _strip_ooorja_index_row(rows: list[list[str]]) -> list[list[str]]:
    """Ooorja Rush exports often put a numeric index row (0,1,2,...,10) as row 1."""
    if len(rows) >= 2 and rows[0]:
        non_empty = [c.strip() for c in rows[0] if c.strip() != ""]
        if non_empty and all(c.isdigit() for c in non_empty):
            return rows[1:]
    return rows


def parse_ooorja_issues_csv(
    csv_text: str,
    debounce_minutes: int = 30,
) -> dict[str, Any]:
    """Parse real Ooorja Rush issue/fault export sheets (_.energiaa.jreda.apspower).

    Expected real columns:
        issueId, Title, Org, Location, Created By, Fixed By, Level, Status,
        Fixed At, Created At, Comments

    Handles:
    - Optional leading numeric index row (0, 1, 2, ..., 10)
    - Trailing whitespace & typos (e.g., 'OVER TEMPRATURE' -> 'OVER TEMPERATURE')
    - DD/MM/YYYY hh:mm AM/PM timestamps
    - Utility grid outage SLA tagging (MAINS OVER VOLTAGE -> sla_impact=False)
    - Accountability audit gap flags (closed rows with blank Fixed By / Fixed At=0)
    - Alarm burst collapsing within `debounce_minutes` per (device_id, title)
    """
    raw_rows = list(csv.reader(io.StringIO(csv_text.lstrip("\ufeff"))))
    raw_rows = [r for r in raw_rows if any(c.strip() for c in r)]
    if not raw_rows:
        return {"records": [], "rejected": [{"row": 0, "reason": "Empty CSV"}], "summary": {}}

    data_rows = _strip_ooorja_index_row(raw_rows)
    headers = [h.strip() for h in data_rows[0]]
    h_idx = {_norm_header(h): i for i, h in enumerate(headers) if h}

    def get_col(row: list[str], *aliases: str) -> str:
        for a in aliases:
            pos = h_idx.get(a)
            if pos is not None and pos < len(row):
                return (row[pos] or "").strip()
        return ""

    records: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    by_site: dict[str, int] = {}
    by_title: dict[str, int] = {}
    by_status: dict[str, int] = {}
    last_burst_ts: dict[tuple[str, str], datetime] = {}
    accountability_gaps = 0
    burst_duplicates = 0
    grid_utility_events = 0

    for row_num, row in enumerate(data_rows[1:], start=2):
        issue_id = get_col(row, "issueid", "issue_id")
        if not issue_id:
            rejected.append({"row": row_num, "reason": "Missing issueId"})
            continue
        if issue_id in seen_ids:
            continue
        seen_ids.add(issue_id)

        raw_title = " ".join(get_col(row, "title").upper().split())
        title = ISSUE_TITLE_NORMALIZATION.get(raw_title, raw_title or "UNKNOWN")
        org = get_col(row, "org")
        device_id = get_col(row, "location", "device_id", "external_device_id")
        site_name = get_col(row, "created_by", "site_name")
        fixed_by = get_col(row, "fixed_by")
        level_raw = " ".join(get_col(row, "level").upper().split())
        status = get_col(row, "status").upper() or "OPEN"
        fixed_at_raw = get_col(row, "fixed_at")
        created_at = _parse_timestamp(get_col(row, "created_at"))
        comments = get_col(row, "comments")

        if not created_at:
            rejected.append({"row": row_num, "reason": f"Invalid Created At for {issue_id}: {get_col(row, 'created_at')!r}"})
            continue

        fixed_at = None if fixed_at_raw in ("", "0", "-", "NA", "N/A") else _parse_timestamp(fixed_at_raw)
        has_accountability_gap = status == "CLOSED" and (not fixed_by or fixed_at is None)
        if has_accountability_gap:
            accountability_gaps += 1

        category, sla_impact, spare_skus = ISSUE_CLASSIFICATION_MAP.get(
            title, ("INVERTER", True, [])
        )
        if not sla_impact:
            grid_utility_events += 1

        severity = LEVEL_TO_SEVERITY.get(level_raw, "MEDIUM")
        burst_key = (device_id or site_name, title)
        prev_ts = last_burst_ts.get(burst_key)
        is_burst_repeat = False
        if prev_ts is not None and abs((created_at - prev_ts).total_seconds()) <= debounce_minutes * 60:
            is_burst_repeat = True
            burst_duplicates += 1
        else:
            last_burst_ts[burst_key] = created_at

        by_site[site_name or device_id] = by_site.get(site_name or device_id, 0) + 1
        by_title[title] = by_title.get(title, 0) + 1
        by_status[status] = by_status.get(status, 0) + 1

        records.append(
            {
                "issue_id": issue_id,
                "ticket_no": f"ORJ-{issue_id}",
                "title": title,
                "raw_title": raw_title,
                "org": org,
                "external_device_id": device_id,
                "site_name": site_name,
                "fixed_by": fixed_by or None,
                "level": level_raw or "LEVEL 0",
                "severity": severity,
                "status": status,
                "fixed_at": fixed_at,
                "created_at": created_at,
                "comments": comments or None,
                "fault_category": category,
                "sla_impact": sla_impact,
                "suggested_spare_skus": spare_skus,
                "has_accountability_gap": has_accountability_gap,
                "is_burst_repeat": is_burst_repeat,
            }
        )

    return {
        "rows_parsed": len(records),
        "rejected": rejected,
        "summary": {
            "by_status": by_status,
            "by_site": dict(sorted(by_site.items(), key=lambda x: x[1], reverse=True)),
            "by_title": dict(sorted(by_title.items(), key=lambda x: x[1], reverse=True)),
            "grid_utility_events": grid_utility_events,
            "burst_repeats_collapsible": burst_duplicates,
            "accountability_gaps_closed_without_owner": accountability_gaps,
        },
        "records": records,
    }


class OoorjaRushAPIClient:
    """Client skeleton for authorized Ooorja Rush REST API integration.

    Configure OOORJA_BASE_URL, OOORJA_API_KEY, and OOORJA_API_TOKEN via environment
    variables once provided by Resonant Electronics Pvt. Ltd.
    """

    def __init__(self, base_url: str, api_key: str = "", api_token: str = "", timeout: int = 20):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.api_token = api_token
        self.timeout = timeout

    @property
    def is_configured(self) -> bool:
        return bool(self.api_key or self.api_token)

    def status_summary(self) -> dict[str, Any]:
        return {
            "portal_name": "Ooorja Rush (Resonant Electronics)",
            "portal_url": self.base_url,
            "api_configured": self.is_configured,
            "active_mode": "API_POLL" if self.is_configured else "CSV_BRIDGE_READY",
            "note": (
                "Authorized API credentials detected."
                if self.is_configured
                else "Awaiting authorized API keys from Resonant Electronics. Use CSV export bridge in the meantime."
            ),
        }
