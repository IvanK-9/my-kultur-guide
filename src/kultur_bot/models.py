"""Domain models and normalization helpers for concert events."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timedelta, tzinfo
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


def _last_sunday(year: int, month: int) -> datetime:
    """Return the last Sunday of a month at 01:00 UTC (EU DST boundary)."""
    if month == 12:
        next_first = datetime(year + 1, 1, 1)
    else:
        next_first = datetime(year, month + 1, 1)
    last_day = next_first - timedelta(days=1)
    offset_days = (last_day.weekday() + 1) % 7
    sunday = last_day - timedelta(days=offset_days)
    return sunday.replace(hour=1, minute=0, second=0, microsecond=0)


class _StockholmTzFallback(tzinfo):
    """Exact EU CET/CEST timezone fallback when Windows lacks IANA tzdata."""

    def _is_dst(self, dt: datetime | None) -> bool:
        if dt is None:
            return False
        naive_utc = dt.replace(tzinfo=None) - timedelta(hours=1)
        dst_start = _last_sunday(dt.year, 3)
        dst_end = _last_sunday(dt.year, 10)
        return dst_start <= naive_utc < dst_end

    def utcoffset(self, dt: datetime | None) -> timedelta:
        return timedelta(hours=2 if self._is_dst(dt) else 1)

    def dst(self, dt: datetime | None) -> timedelta:
        return timedelta(hours=1 if self._is_dst(dt) else 0)

    def tzname(self, dt: datetime | None) -> str:
        return "CEST" if self._is_dst(dt) else "CET"

    def fromutc(self, dt: datetime) -> datetime:
        naive = dt.replace(tzinfo=None)
        dst_start = _last_sunday(naive.year, 3)
        dst_end = _last_sunday(naive.year, 10)
        offset = timedelta(hours=2 if dst_start <= naive < dst_end else 1)
        return (naive + offset).replace(tzinfo=self)


def _load_stockholm_tz() -> tzinfo:
    try:
        return ZoneInfo("Europe/Stockholm")
    except ZoneInfoNotFoundError:
        return _StockholmTzFallback()


STOCKHOLM_TZ: tzinfo = _load_stockholm_tz()

DEFAULT_CALENDAR_ID = (
    "c22d50f63018ae01eb995dc48aedbdcafe1d1793ad04982b895d3b30540334fd"
    "@group.calendar.google.com"
)


def normalize_text(value: str) -> str:
    """Normalize text for case-insensitive deduplication."""
    collapsed = re.sub(r"\s+", " ", value.strip().lower())
    return re.sub(r"[^\w\s]", "", collapsed)


@dataclass(frozen=True)
class ConcertEvent:
    """Normalized concert or cultural event scraped from a venue."""

    venue: str
    title: str
    start: datetime
    end: datetime
    location: str
    url: str
    ticket_url: str | None = None
    details: str | None = None

    @property
    def source_marker(self) -> str:
        """Canonical source line embedded in calendar event descriptions."""
        return f"Source: {self.url}"

    @property
    def dedup_key(self) -> tuple[str, str]:
        """Fallback deduplication key using normalized title and local start date."""
        local_date = self.start.astimezone(STOCKHOLM_TZ).date().isoformat()
        return (normalize_text(self.title), local_date)

    def format_description(self) -> str:
        """Build a single-line description safe for Windows CLI wrappers."""
        parts = [f"Площадка: {self.venue}"]
        if self.details:
            clean_details = re.sub(r"[\r\n]+", " | ", self.details).strip()
            if clean_details:
                parts.append(clean_details)
        if self.ticket_url and self.ticket_url != self.url:
            parts.append(f"Билеты: {self.ticket_url}")
        parts.append(self.source_marker)
        return " | ".join(parts)
