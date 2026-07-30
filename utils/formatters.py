from __future__ import annotations

from datetime import datetime
from typing import Any

import pandas as pd


def display_value(value: Any, unit: str = "", empty: str = "Not Recorded") -> str:
    if value is None or value == "" or str(value).lower() in {"nan", "none", "nat"}:
        return empty
    return f"{value}{(' ' + unit) if unit else ''}"


def risk_color(level: str) -> str:
    return {
        "Low": "#17875d",
        "Moderate": "#d88915",
        "High": "#d94841",
        "Critical": "#a71919",
        "Assessment Pending": "#667085",
        "Insufficient Data": "#667085",
    }.get(str(level), "#667085")


def parse_datetime(value: Any) -> pd.Timestamp | None:
    """Parse ISO, microsecond and mixed date strings without raising UI errors."""
    if value is None or value == "" or str(value).lower() in {"nan", "none", "nat"}:
        return None
    parsed = pd.to_datetime(value, format="mixed", errors="coerce")
    if pd.isna(parsed):
        parsed = pd.to_datetime(value, format="ISO8601", errors="coerce")
    return None if pd.isna(parsed) else parsed


def parse_datetime_series(series: pd.Series) -> pd.Series:
    """Vectorized parser for database columns containing mixed ISO precision."""
    return pd.to_datetime(series, format="mixed", errors="coerce")


def format_dt(value: Any, language: str = "en") -> str:
    parsed = parse_datetime(value)
    if parsed is None:
        return "उपलब्ध नहीं" if language == "hi" else "Not available"
    # Pandas Timestamp supports strftime and safely handles microseconds/time-zone values.
    return parsed.strftime("%d %b %Y, %I:%M %p")


def format_date(value: Any, language: str = "en") -> str:
    parsed = parse_datetime(value)
    if parsed is None:
        return "उपलब्ध नहीं" if language == "hi" else "Not available"
    return parsed.strftime("%d %b %Y")


def masked_account(value: str) -> str:
    digits = "".join(ch for ch in str(value) if ch.isdigit())
    return ("XXXXXX" + digits[-4:]) if digits else "Not provided"


def percentage(value: Any, empty: str = "Pending") -> str:
    try:
        return f"{float(value):.0%}"
    except (TypeError, ValueError):
        return empty
