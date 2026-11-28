"""Google Calendar synchronization via the gcalendar CLI."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Any

from .markers import (
    COLOR_DEFAULT,
    MarkStatus,
    Person,
    format_marked_summary,
    parse_marked_summary,
    resolve_color_id,
    strip_markers,
)
from .models import DEFAULT_CALENDAR_ID, STOCKHOLM_TZ, ConcertEvent, normalize_text

CommandRunner = Callable[[list[str]], tuple[int, str, str]]


def default_runner(cmd: list[str]) -> tuple[int, str, str]:
    """Run an external CLI command and capture stdout/stderr."""
    resolved = list(cmd)
    if resolved:
        executable = shutil.which(resolved[0])
        if not executable:
            return 127, "", f"Command not found on PATH: {resolved[0]}"
        resolved[0] = executable
    proc = subprocess.run(
        resolved,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=30,
    )
    return proc.returncode, proc.stdout, proc.stderr


def _extract_source_url(description: str) -> str | None:
    """Extract embedded Source: URL from an existing calendar event description."""
    match = re.search(r"(?i)\bSource:\s*(\S+)", description or "")
    return match.group(1).strip() if match else None


def _parse_existing_date(raw_start: dict[str, Any]) -> str | None:
    """Extract YYYY-MM-DD in Stockholm time from a Google Calendar event start object."""
    if raw_start.get("date"):
        return str(raw_start["date"])
    dt_raw = raw_start.get("dateTime")
    if not dt_raw:
        return None
    try:
        dt = datetime.fromisoformat(str(dt_raw).replace("Z", "+00:00"))
        return dt.astimezone(STOCKHOLM_TZ).date().isoformat()
    except ValueError:
        return str(dt_raw)[:10]


@dataclass(frozen=True)
class SyncResult:
    """Summary of a calendar sync run."""

    scanned: int
    created: list[tuple[ConcertEvent, str]]
    updated: list[ConcertEvent]
    skipped: list[ConcertEvent]
    failed: list[tuple[ConcertEvent, str]]


def list_existing_events(
    calendar_id: str,
    start_day: date,
    end_day: date,
    runner: CommandRunner = default_runner,
) -> list[dict[str, Any]]:
    """Fetch existing Google Calendar events in [start_day, end_day] via gcalendar CLI."""
    start_iso = datetime.combine(start_day, time(0, 0), tzinfo=STOCKHOLM_TZ).isoformat()
    end_iso = datetime.combine(end_day, time(23, 59, 59), tzinfo=STOCKHOLM_TZ).isoformat()
    cmd = [
        "gcalendar",
        "readonly",
        "events",
        "--cal",
        calendar_id,
        "--start",
        start_iso,
        "--end",
        end_iso,
        "--max",
        "250",
        "--json",
    ]
    code, out, err = runner(cmd)
    if code != 0:
        raise RuntimeError(f"gcalendar readonly events failed ({code}): {err or out}")
    data = json.loads(out or "[]")
    return data if isinstance(data, list) else []


def build_existing_index(
    existing: list[dict[str, Any]],
) -> tuple[set[str], set[tuple[str, str]]]:
    """Index existing events by source URL and (normalized_title, start_date)."""
    source_urls: set[str] = set()
    title_dates: set[tuple[str, str]] = set()
    for item in existing:
        src = _extract_source_url(str(item.get("description") or ""))
        if src:
            source_urls.add(src)
        summary = strip_markers(str(item.get("summary") or ""))
        date_str = _parse_existing_date(item.get("start") or {})
        if summary and date_str:
            title_dates.add((normalize_text(summary), date_str))
    return source_urls, title_dates


def get_calendar_event(
    event_id: str,
    calendar_id: str = DEFAULT_CALENDAR_ID,
    runner: CommandRunner = default_runner,
) -> dict[str, Any]:
    """Fetch a single event JSON from Google Calendar."""
    cmd = ["gcalendar", "readonly", "get", event_id, "--cal", calendar_id, "--json"]
    code, out, err = runner(cmd)
    if code != 0:
        raise RuntimeError(err.strip() or out.strip() or f"exit code {code}")
    data = json.loads(out)
    if not isinstance(data, dict):
        raise RuntimeError("Unexpected JSON returned by gcalendar readonly get")
    return data


def set_event_mark(
    event_id: str,
    person: Person,
    status: MarkStatus,
    calendar_id: str = DEFAULT_CALENDAR_ID,
    runner: CommandRunner = default_runner,
) -> dict[str, Any]:
    """Update a person's status marker and event color in Google Calendar."""
    current = get_calendar_event(event_id, calendar_id=calendar_id, runner=runner)
    marks, base_title = parse_marked_summary(str(current.get("summary") or ""))
    marks[person] = status
    new_summary = format_marked_summary(marks, base_title)
    color_id = resolve_color_id(marks) or COLOR_DEFAULT

    cmd = [
        "gcalendar",
        "mutate",
        "update",
        event_id,
        "--cal",
        calendar_id,
        "--summary",
        _single_line(new_summary),
        "--color",
        color_id,
    ]
    code, out, err = runner(cmd)
    if code != 0:
        raise RuntimeError(err.strip() or out.strip() or f"exit code {code}")
    return get_calendar_event(event_id, calendar_id=calendar_id, runner=runner)


def delete_calendar_event(
    event_id: str,
    calendar_id: str = DEFAULT_CALENDAR_ID,
    runner: CommandRunner = default_runner,
) -> None:
    """Delete a calendar event by ID."""
    cmd = ["gcalendar", "mutate", "delete", event_id, "--cal", calendar_id]
    code, out, err = runner(cmd)
    if code != 0:
        raise RuntimeError(err.strip() or out.strip() or f"exit code {code}")


def _single_line(value: str) -> str:
    """Make CLI text safe for Windows .cmd wrappers (no newlines or inner double quotes)."""
    cleaned = re.sub(r"[\r\n]+", " ", value).strip()
    return cleaned.replace('"', "'")


def create_calendar_event(
    event: ConcertEvent,
    calendar_id: str = DEFAULT_CALENDAR_ID,
    runner: CommandRunner = default_runner,
) -> str:
    """Create a single event on the target calendar and return its Calendar UI link."""
    cmd = [
        "gcalendar",
        "mutate",
        "create",
        "--cal",
        calendar_id,
        "--start",
        event.start.astimezone(STOCKHOLM_TZ).isoformat(),
        "--end",
        event.end.astimezone(STOCKHOLM_TZ).isoformat(),
        "--summary",
        _single_line(event.title),
        "--location",
        _single_line(event.location),
        "--description",
        _single_line(event.format_description()),
    ]
    code, out, err = runner(cmd)
    if code != 0:
        raise RuntimeError(err.strip() or out.strip() or f"exit code {code}")
    link_match = re.search(r"(?im)^Link:\s*(\S+)", out)
    return link_match.group(1) if link_match else ""


def create_weekly_recurring_event(
    summary: str,
    start_iso: str,
    end_iso: str,
    rrule: str,
    calendar_id: str = DEFAULT_CALENDAR_ID,
    location: str | None = None,
    description: str | None = None,
    runner: CommandRunner = default_runner,
) -> str:
    """Create a recurring series via gcalendar mutate recurring (+ optional location update)."""
    cmd = [
        "gcalendar",
        "mutate",
        "recurring",
        _single_line(summary),
        "--cal",
        calendar_id,
        "--start",
        start_iso,
        "--end",
        end_iso,
        "--rrule",
        rrule,
    ]
    if description:
        cmd.extend(["--description", _single_line(description)])
    code, out, err = runner(cmd)
    if code != 0:
        raise RuntimeError(err.strip() or out.strip() or f"exit code {code}")

    link_match = re.search(r"(?im)^Link:\s*(\S+)", out)
    id_match = re.search(r"(?im)(?:^ID:\s*(\S+)|\(ID:\s*([^)\s]+)\))", out)
    series_id = (id_match.group(1) or id_match.group(2)) if id_match else None
    if location and series_id:
        upd_cmd = [
            "gcalendar",
            "mutate",
            "update",
            series_id,
            "--cal",
            calendar_id,
            "--location",
            _single_line(location),
        ]
        u_code, u_out, u_err = runner(upd_cmd)
        if u_code != 0:
            raise RuntimeError(f"Created series but location update failed: {u_err or u_out}")
    return link_match.group(1) if link_match else ""


def update_calendar_event_description(
    event_id: str,
    event: ConcertEvent,
    calendar_id: str = DEFAULT_CALENDAR_ID,
    runner: CommandRunner = default_runner,
) -> None:
    """Update an existing calendar event's description."""
    cmd = [
        "gcalendar",
        "mutate",
        "update",
        event_id,
        "--cal",
        calendar_id,
        "--description",
        _single_line(event.format_description()),
    ]
    code, out, err = runner(cmd)
    if code != 0:
        raise RuntimeError(err.strip() or out.strip() or f"exit code {code}")


def sync_events(
    events: list[ConcertEvent],
    calendar_id: str = DEFAULT_CALENDAR_ID,
    dry_run: bool = False,
    update_existing: bool = False,
    runner: CommandRunner = default_runner,
    today: date | None = None,
    horizon_days: int = 180,
) -> SyncResult:
    """Deduplicate scraped events against kultur calendar and create/update entries."""
    current_day = today or datetime.now(STOCKHOLM_TZ).date()
    end_day = current_day + timedelta(days=horizon_days + 1)

    existing = list_existing_events(calendar_id, current_day, end_day, runner=runner)
    known_urls, known_title_dates = build_existing_index(existing)

    existing_by_url: dict[str, dict[str, Any]] = {}
    existing_by_key: dict[tuple[str, str], dict[str, Any]] = {}
    for item in existing:
        src = _extract_source_url(str(item.get("description") or ""))
        if src:
            existing_by_url[src] = item
        summary = strip_markers(str(item.get("summary") or ""))
        date_str = _parse_existing_date(item.get("start") or {})
        if summary and date_str:
            existing_by_key[(normalize_text(summary), date_str)] = item

    created: list[tuple[ConcertEvent, str]] = []
    updated: list[ConcertEvent] = []
    skipped: list[ConcertEvent] = []
    failed: list[tuple[ConcertEvent, str]] = []

    for ev in events:
        if ev.url in known_urls or ev.dedup_key in known_title_dates:
            matched = existing_by_url.get(ev.url) or existing_by_key.get(ev.dedup_key)
            if update_existing and matched and matched.get("id"):
                desired_desc = _single_line(ev.format_description())
                current_desc = _single_line(str(matched.get("description") or ""))
                if desired_desc != current_desc:
                    if dry_run:
                        updated.append(ev)
                    else:
                        try:
                            update_calendar_event_description(
                                str(matched["id"]),
                                ev,
                                calendar_id=calendar_id,
                                runner=runner,
                            )
                            updated.append(ev)
                        except Exception as exc:  # noqa: BLE001
                            failed.append((ev, str(exc)))
                    continue
            skipped.append(ev)
            continue
        known_urls.add(ev.url)
        known_title_dates.add(ev.dedup_key)

        if dry_run:
            created.append((ev, "(dry-run)"))
            continue

        try:
            link = create_calendar_event(ev, calendar_id=calendar_id, runner=runner)
            created.append((ev, link))
        except Exception as exc:  # noqa: BLE001
            failed.append((ev, str(exc)))

    return SyncResult(
        scanned=len(events),
        created=created,
        updated=updated,
        skipped=skipped,
        failed=failed,
    )
