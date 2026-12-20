"""Solar RMS KPI calculations (CUF, Specific Yield, PR, Uptime) and Fault Rules Engine."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone


@dataclass
class TelemetryPoint:
    recorded_at: datetime
    ac_power_kw: float | None
    energy_today_kwh: float | None
    grid_status: str = "UP"
    battery_soc_pct: float | None = None
    inverter_temp_c: float | None = None
    fault_code: str | None = None
    is_valid: bool = True


def compute_site_kpis(
    capacity_kwp: float,
    expected_specific_yield: float,
    daily_generation_kwh: list[float],
    fault_intervals: int = 0,
    total_intervals: int = 0,
    grid_down_intervals: int = 0,
) -> dict:
    """Compute solar performance KPIs aligned with JREDA reporting formulas.

    Note: Grid-down intervals are excluded from APS Power's equipment-fault uptime %.
    """
    days = max(1, len(daily_generation_kwh))
    total_kwh = round(sum(max(0.0, g) for g in daily_generation_kwh), 2)
    specific_yield = (
        round(total_kwh / (capacity_kwp * days), 2) if capacity_kwp > 0 else 0.0
    )
    # CUF % = Energy (kWh) / (Capacity (kWp) * 24 * Days) * 100
    cuf_pct = (
        round((total_kwh / (capacity_kwp * 24.0 * days)) * 100.0, 2)
        if capacity_kwp > 0
        else 0.0
    )
    # Proxy PR % when irradiance sensor is unavailable: actual vs benchmark expected yield
    expected_total_kwh = capacity_kwp * expected_specific_yield * days
    pr_proxy_pct = (
        round(min(100.0, (total_kwh / expected_total_kwh) * 100.0), 1)
        if expected_total_kwh > 0
        else 0.0
    )
    eligible_intervals = max(0, total_intervals - grid_down_intervals)
    uptime_pct = (
        round(((eligible_intervals - fault_intervals) / eligible_intervals) * 100.0, 2)
        if eligible_intervals > 0
        else 100.0
    )
    return {
        "days": days,
        "total_generation_kwh": total_kwh,
        "expected_generation_kwh": round(expected_total_kwh, 2),
        "specific_yield_kwh_kwp_day": specific_yield,
        "cuf_pct": cuf_pct,
        "pr_proxy_pct": pr_proxy_pct,
        "uptime_pct": max(0.0, min(100.0, uptime_pct)),
        "grid_down_intervals": grid_down_intervals,
    }


def evaluate_fault_rules(
    point: TelemetryPoint,
    capacity_kwp: float,
    last_seen_minutes_ago: float = 0.0,
    offline_threshold_minutes: float = 120.0,
    daylight_start_hour: int = 8,
    daylight_end_hour: int = 16,
) -> list[dict]:
    """Evaluate a telemetry reading against O&M fault rules.

    Crucially distinguishes utility grid outage (no SLA penalty) from equipment faults.
    """
    alerts: list[dict] = []

    if last_seen_minutes_ago > offline_threshold_minutes:
        alerts.append(
            {
                "severity": "MEDIUM",
                "fault_category": "LOGGER_OFFLINE",
                "fault_code": "COMM_TIMEOUT",
                "sla_impact": False,
                "description": f"Data logger silent for {int(last_seen_minutes_ago)} minutes (check SIM/power).",
            }
        )
        return alerts

    if point.fault_code:
        alerts.append(
            {
                "severity": "CRITICAL",
                "fault_category": "INVERTER",
                "fault_code": point.fault_code,
                "sla_impact": True,
                "description": f"Inverter reported fault code {point.fault_code}.",
            }
        )

    # Convert to IST (+05:30) heuristically for daylight window check
    ts = point.recorded_at
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=timezone.utc)
    ist_hour = (ts.utctimetuple().tm_hour + 5 + (ts.utctimetuple().tm_min + 30) // 60) % 24
    is_daylight = daylight_start_hour <= ist_hour < daylight_end_hour

    if is_daylight and (point.ac_power_kw is not None and point.ac_power_kw <= 0.05):
        if point.grid_status == "DOWN":
            alerts.append(
                {
                    "severity": "LOW",
                    "fault_category": "GRID",
                    "fault_code": "GRID_DOWN",
                    "sla_impact": False,
                    "description": "Zero AC output due to utility grid outage (excluded from SLA penalty).",
                }
            )
        elif not point.fault_code:
            alerts.append(
                {
                    "severity": "HIGH",
                    "fault_category": "INVERTER",
                    "fault_code": "ZERO_GEN_DAYLIGHT",
                    "sla_impact": True,
                    "description": f"Zero AC generation during daylight with grid UP on {capacity_kwp:.1f} kWp plant.",
                }
            )

    if point.battery_soc_pct is not None and point.battery_soc_pct < 20.0:
        alerts.append(
            {
                "severity": "HIGH",
                "fault_category": "BATTERY",
                "fault_code": "LOW_SOC",
                "sla_impact": True,
                "description": f"Battery bank SoC critically low at {point.battery_soc_pct:.1f}%.",
            }
        )

    if point.inverter_temp_c is not None and point.inverter_temp_c >= 65.0:
        alerts.append(
            {
                "severity": "HIGH",
                "fault_category": "INVERTER",
                "fault_code": "OVER_TEMP",
                "sla_impact": True,
                "description": f"Inverter temperature elevated at {point.inverter_temp_c:.1f} C.",
            }
        )

    return alerts
