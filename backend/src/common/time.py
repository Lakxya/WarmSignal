"""UTC clock utilities and injectable time source for deterministic testing."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Callable

ASSIGNMENT_ACCEPT_MINUTES = 15
TIMESTAMP_FORMAT = "%Y-%m-%dT%H:%M:%SZ"

ClockFn = Callable[[], datetime]


def _system_utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


_current_clock: ClockFn = _system_utc_now


def set_clock(clock_fn: ClockFn) -> None:
    """Override the active UTC clock provider (primarily for tests)."""
    global _current_clock
    _current_clock = clock_fn


def reset_clock() -> None:
    """Restore the default system UTC clock provider."""
    global _current_clock
    _current_clock = _system_utc_now


def utc_now() -> datetime:
    """Return the current UTC datetime truncated to second precision."""
    dt = _current_clock()
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    else:
        dt = dt.astimezone(timezone.utc)
    return dt.replace(microsecond=0)


def format_utc(dt: datetime) -> str:
    """Format a datetime as UTC ISO-8601 `YYYY-MM-DDTHH:MM:SSZ`."""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    else:
        dt = dt.astimezone(timezone.utc)
    return dt.replace(microsecond=0).strftime(TIMESTAMP_FORMAT)


def utc_now_str() -> str:
    """Return the current UTC timestamp formatted as `YYYY-MM-DDTHH:MM:SSZ`."""
    return format_utc(utc_now())


def parse_utc(value: str) -> datetime:
    """Parse a `YYYY-MM-DDTHH:MM:SSZ` UTC timestamp string into an aware datetime."""
    if value.endswith("Z"):
        value = value[:-1] + "+00:00"
    dt = datetime.fromisoformat(value)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).replace(microsecond=0)


def add_minutes_str(base: datetime | str, minutes: int) -> str:
    """Add `minutes` to a datetime or UTC string and return formatted UTC string."""
    dt = parse_utc(base) if isinstance(base, str) else base
    return format_utc(dt + timedelta(minutes=minutes))
