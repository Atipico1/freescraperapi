"""Quota windows: which [start, end) a limit's counter belongs to at a given time."""

from __future__ import annotations

import calendar
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from freescraperapi.providers.base import Limit

PACIFIC = ZoneInfo("America/Los_Angeles")
FOREVER = (datetime(1970, 1, 1, tzinfo=UTC), datetime(9999, 1, 1, tzinfo=UTC))


def window(limit: Limit, now: datetime, anchor: datetime | None = None) -> tuple[datetime, datetime]:
    now = now.astimezone(UTC)
    match limit.period:
        case "once":
            return FOREVER
        case "minute":
            start = now.replace(second=0, microsecond=0)
            return start, start + timedelta(minutes=1)
        case "hour":
            start = now.replace(minute=0, second=0, microsecond=0)
            return start, start + timedelta(hours=1)
        case "day":
            tz = PACIFIC if limit.reset == "pacific" else UTC
            local = now.astimezone(tz)
            start = local.replace(hour=0, minute=0, second=0, microsecond=0)
            end = (start + timedelta(days=1, hours=2)).replace(hour=0)
            return start.astimezone(UTC), end.astimezone(UTC)
        case "month":
            if limit.reset == "anniversary" and anchor is not None:
                return _anniversary(anchor.astimezone(UTC), now)
            start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
            return start, _add_months(start, 1)
    raise ValueError(f"unknown period {limit.period}")


def _anniversary(anchor: datetime, now: datetime) -> tuple[datetime, datetime]:
    """Months are counted from the anchor itself so a 31st anchor still resets on the 31st when it exists."""
    k = (now.year - anchor.year) * 12 + (now.month - anchor.month)
    if _add_months(anchor, k) > now:
        k -= 1
    return _add_months(anchor, k), _add_months(anchor, k + 1)


def _add_months(dt: datetime, months: int) -> datetime:
    index = dt.month - 1 + months
    year, month = dt.year + index // 12, index % 12 + 1
    day = min(dt.day, calendar.monthrange(year, month)[1])
    return dt.replace(year=year, month=month, day=day)
