"""Simulated clock and date helpers. All stored timestamps are ISO-8601 UTC strings."""
from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

# Day 1 of the fictional replay: Monday 7 December 2026, 09:00 UTC.
DAY1 = datetime(2026, 12, 7, 9, 0, tzinfo=UTC)


def day_to_dt(day: int) -> datetime:
    return DAY1 + timedelta(days=day - 1)


def iso(dt: datetime) -> str:
    return dt.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_utc(value: str) -> datetime:
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


def parse_date(value: str | None) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(value[:10])
    except ValueError:
        return None


def add_business_days(start: date, n: int) -> date:
    d = start
    added = 0
    while added < n:
        d += timedelta(days=1)
        if d.weekday() < 5:
            added += 1
    return d


def days_remaining(deadline: date, as_of: datetime) -> int:
    return (deadline - as_of.date()).days


def label_clock(as_of: datetime) -> str:
    day = (as_of.date() - DAY1.date()).days + 1
    return f"Day {day} · {as_of:%a %d %b %Y %H:%M} UTC"
