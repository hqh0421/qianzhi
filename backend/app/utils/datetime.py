"""Datetime helpers for API serialization."""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

from app.config import settings

APP_TZ = ZoneInfo(settings.app_timezone)


def format_datetime(value: datetime | None) -> str:
    """Serialize datetimes in the configured application timezone."""
    if value is None:
        return ""
    if value.tzinfo is None:
        value = value.replace(tzinfo=APP_TZ)
    return value.astimezone(APP_TZ).isoformat()


def format_datetime_or_none(value: datetime | None) -> str | None:
    if value is None:
        return None
    return format_datetime(value)
