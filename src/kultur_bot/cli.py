"""CLI entry point for kultur-concert-bot."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

from .calendar_sync import create_weekly_recurring_event, sync_events
from .models import DEFAULT_CALENDAR_ID, STOCKHOLM_TZ
from .scrapers import fetch_all_venues
from .web_server import export_static_site, serve_web


def build_parser() -> argparse.ArgumentParser:
    """Build argument parser for sync and weekly recurring commands."""
    parser = argparse.ArgumentParser(
        prog="kultur-bot",
        description="Track Stockholm concert venues and sync events to Google Calendar.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    sync_cmd = sub.add_parser("sync", help="Scrape venues and sync upcoming events to calendar.")
    sync_cmd.add_argument("--cal", default=DEFAULT_CALENDAR_ID, help="Target Google Calendar ID.")
    sync_cmd.add_argument("--days", type=int, default=180, help="Lookahead horizon in days.")
    sync_cmd.add_argument("--dry-run", action="store_true", help="Preview changes without writing.")
    sync_cmd.add_argument(
        "--update-existing",
        action="store_true",
        help="Update descriptions on already-synced events when details change.",
    )
    sync_cmd.add_argument("--json", action="store_true", help="Output structured JSON summary.")

    weekly_cmd = sub.add_parser("weekly", help="Create a weekly recurring event in the calendar.")
    weekly_cmd.add_argument("--cal", default=DEFAULT_CALENDAR_ID, help="Target Google Calendar ID.")
    weekly_cmd.add_argument("--summary", required=True, help="Event title.")
    weekly_cmd.add_argument("--start", required=True, help="First occurrence start (RFC3339).")
    weekly_cmd.add_argument("--end", required=True, help="First occurrence end (RFC3339).")
    weekly_cmd.add_argument(
        "--rrule",
        default="FREQ=WEEKLY",
        help="Recurrence rule (e.g. FREQ=WEEKLY;BYDAY=FR).",
    )
    weekly_cmd.add_argument("--location", default=None, help="Optional location.")
    weekly_cmd.add_argument("--description", default=None, help="Optional description.")

    web_cmd = sub.add_parser("web", help="Run local mini-panel UI for browsing and marking events.")
    web_cmd.add_argument("--cal", default=DEFAULT_CALENDAR_ID, help="Target Google Calendar ID.")
    web_cmd.add_argument("--host", default="127.0.0.1", help="Bind host.")
    web_cmd.add_argument("--port", type=int, default=8765, help="Bind port.")

    export_cmd = sub.add_parser("export-static", help="Export static GitHub Pages bundle to docs/.")
    export_cmd.add_argument("--cal", default=DEFAULT_CALENDAR_ID, help="Target Google Calendar ID.")
    export_cmd.add_argument("--out", default="docs", help="Output directory (default: docs).")
    export_cmd.add_argument("--days", type=int, default=180, help="Lookahead horizon in days.")
    export_cmd.add_argument(
        "--source",
        choices=["auto", "calendar", "scrapers"],
        default="auto",
        help="Event source: calendar, scrapers, or auto.",
    )
    return parser


def _run_sync(args: argparse.Namespace) -> int:
    today = datetime.now(STOCKHOLM_TZ).date()
    events, scrape_errors = fetch_all_venues(horizon_days=args.days)
    result = sync_events(
        events,
        calendar_id=args.cal,
        dry_run=args.dry_run,
        update_existing=args.update_existing,
        today=today,
        horizon_days=args.days,
    )

    if args.json:
        payload = {
            "scanned": result.scanned,
            "created": [
                {
                    "venue": ev.venue,
                    "title": ev.title,
                    "start": ev.start.isoformat(),
                    "end": ev.end.isoformat(),
                    "location": ev.location,
                    "url": ev.url,
                    "link": link,
                }
                for ev, link in result.created
            ],
            "updated": len(result.updated),
            "skipped": len(result.skipped),
            "failed": [{"title": ev.title, "error": err} for ev, err in result.failed],
            "scrape_errors": scrape_errors,
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        mode = "DRY-RUN" if args.dry_run else "SYNC"
        print(
            f"[{mode}] scanned={result.scanned} created={len(result.created)} "
            f"updated={len(result.updated)} skipped={len(result.skipped)} "
            f"failed={len(result.failed)}"
        )
        for ev, link in result.created:
            print(f"  + {ev.start:%Y-%m-%d %H:%M} | {ev.venue} | {ev.title} -> {link}")
        for ev in result.updated:
            print(f"  ~ {ev.start:%Y-%m-%d %H:%M} | {ev.venue} | {ev.title}")
        for ev, err in result.failed:
            print(f"  ! FAILED {ev.title}: {err}", file=sys.stderr)
        for err in scrape_errors:
            print(f"  ! SCRAPE ERROR {err}", file=sys.stderr)

    return 1 if (result.failed or scrape_errors) else 0


def main(argv: list[str] | None = None) -> int:
    """Execute CLI subcommand."""
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "sync":
        return _run_sync(args)

    if args.command == "weekly":
        link = create_weekly_recurring_event(
            summary=args.summary,
            start_iso=args.start,
            end_iso=args.end,
            rrule=args.rrule,
            calendar_id=args.cal,
            location=args.location,
            description=args.description,
        )
        print(f"Created recurring event: {link}")
        return 0

    if args.command == "web":
        serve_web(host=args.host, port=args.port, calendar_id=args.cal)
        return 0

    if args.command == "export-static":
        out = export_static_site(
            out_dir=Path(args.out),
            days=args.days,
            calendar_id=args.cal,
            source=args.source,
        )
        print(f"Exported static bundle to {out}")
        return 0

    return 2
