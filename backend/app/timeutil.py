"""Time helpers for the query layer, the AI tools and MCP: parse what a person or a model writes, print local time."""

import re
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

TZ = ZoneInfo("America/New_York")

_RELATIVE = re.compile(r"(\d+)\s*([mhd])")
_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
_UNITS = {"m": "minutes", "h": "hours", "d": "days"}


def parse_when(value: str, now: datetime, *, end: bool = False) -> datetime:
    """'now', '90m', '3h', '2d', 'today', 'yesterday', 'YYYY-MM-DD' (start of that local day, or its end when
    end=True), or ISO 8601 (naive means America/New_York). Returns an aware UTC datetime. ValueError on junk."""
    text = value.strip().lower()
    if text == "now":
        return now.astimezone(UTC)
    if match := _RELATIVE.fullmatch(text):
        return (now - timedelta(**{_UNITS[match[2]]: int(match[1])})).astimezone(UTC)
    local_today = now.astimezone(TZ).date()
    if text == "today":
        return _local_day(local_today, end)
    if text == "yesterday":
        return _local_day(local_today - timedelta(days=1), end)
    if _DATE.fullmatch(text):
        try:
            return _local_day(date.fromisoformat(text), end)
        except ValueError:
            pass  # 2026-02-30: falls through to the error below
    else:
        try:
            parsed = datetime.fromisoformat(value.strip())
        except ValueError:
            pass
        else:
            return parsed.replace(tzinfo=TZ).astimezone(UTC) if parsed.tzinfo is None else parsed.astimezone(UTC)
    raise ValueError(f"cannot read {value!r} as a time: use now, 90m, 3h, 2d, today, yesterday, YYYY-MM-DD or ISO 8601")


def _local_day(day: date, end: bool) -> datetime:
    """Local midnight starting `day`, or the one ending it (the next local midnight, so DST days are 23 or 25 h)."""
    if end:
        day += timedelta(days=1)
    return datetime.combine(day, time.min, tzinfo=TZ).astimezone(UTC)


def local_iso(dt: datetime) -> str:
    """Local time with offset, to the second: "2026-11-22T14:05:09-05:00". Naive values are UTC."""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(TZ).isoformat(timespec="seconds")


def to_db(dt: datetime) -> datetime:
    """Aware -> naive UTC, as stored in recording.started_at."""
    return dt.astimezone(UTC).replace(tzinfo=None)
