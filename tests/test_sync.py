"""Unit tests for calendar sync deduplication and gcalendar invocation."""

from __future__ import annotations

import json
import unittest
from datetime import date, datetime

from kultur_bot.calendar_sync import create_weekly_recurring_event, sync_events
from kultur_bot.models import STOCKHOLM_TZ, ConcertEvent


class SyncTests(unittest.TestCase):
    def _sample_event(self, title: str, day: int, url: str) -> ConcertEvent:
        return ConcertEvent(
            venue="Encore",
            title=title,
            start=datetime(2026, 12, day, 19, 0, tzinfo=STOCKHOLM_TZ),
            end=datetime(2026, 12, day, 22, 0, tzinfo=STOCKHOLM_TZ),
            location="Encore, Sundbyberg",
            url=url,
        )

    def test_sync_deduplicates_by_source_and_title_date(self) -> None:
        existing_payload = [
            {
                "id": "e1",
                "summary": "Existing By URL",
                "description": "Площадка: Encore | Source: https://example.com/1",
                "start": {"dateTime": "2026-12-05T19:00:00+01:00"},
            },
            {
                "id": "e2",
                "summary": "Sister",
                "description": "Added manually",
                "start": {"dateTime": "2026-12-05T20:00:00+01:00"},
            },
        ]
        calls: list[list[str]] = []

        def fake_runner(cmd: list[str]) -> tuple[int, str, str]:
            calls.append(cmd)
            if cmd[1:3] == ["readonly", "events"]:
                return 0, json.dumps(existing_payload), ""
            if cmd[1:3] == ["mutate", "create"]:
                return 0, "Created\nID: abc123\nLink: https://calendar.google.com/event?eid=1\n", ""
            return 1, "", "unexpected command"

        events = [
            self._sample_event("Different Title Same URL", 10, "https://example.com/1"),
            self._sample_event("Sister!", 5, "https://example.com/2"),
            self._sample_event("New Gig", 12, "https://example.com/3"),
        ]
        result = sync_events(
            events,
            calendar_id="kultur@group.calendar.google.com",
            runner=fake_runner,
            today=date(2026, 11, 28),
        )
        self.assertEqual(result.scanned, 3)
        self.assertEqual(len(result.skipped), 2)
        self.assertEqual(len(result.created), 1)
        self.assertEqual(result.created[0][0].title, "New Gig")
        self.assertEqual(result.created[0][1], "https://calendar.google.com/event?eid=1")
        self.assertEqual(len(calls), 2)

    def test_create_weekly_recurring_with_location(self) -> None:
        calls: list[list[str]] = []

        def fake_runner(cmd: list[str]) -> tuple[int, str, str]:
            calls.append(cmd)
            if cmd[1:3] == ["mutate", "recurring"]:
                return (
                    0,
                    "Created: Jazz Jam (ID: ser1)\nLink: https://calendar.google.com/event?eid=ser1\n",
                    "",
                )
            if cmd[1:3] == ["mutate", "update"]:
                return 0, "Updated\n", ""
            return 1, "", "unexpected"

        link = create_weekly_recurring_event(
            summary="Jazz Jam",
            start_iso="2026-12-03T19:00:00+01:00",
            end_iso="2026-12-03T22:00:00+01:00",
            rrule="FREQ=WEEKLY;BYDAY=TH",
            location="Encore, Sundbyberg",
            runner=fake_runner,
        )
        self.assertEqual(link, "https://calendar.google.com/event?eid=ser1")
        self.assertEqual(calls[0][1:4], ["mutate", "recurring", "Jazz Jam"])
        self.assertEqual(calls[1][1:4], ["mutate", "update", "ser1"])

    def test_single_line_sanitizes_quotes_and_newlines(self) -> None:
        ev = ConcertEvent(
            venue="Encore",
            title='Weapon "Live"',
            start=datetime(2027, 1, 22, 19, 0, tzinfo=STOCKHOLM_TZ),
            end=datetime(2027, 1, 22, 22, 0, tzinfo=STOCKHOLM_TZ),
            location="Encore, Sundbyberg",
            url="https://example.com/weapon",
            details='Album "Strength & Honour"\nDoors 19:00',
        )
        captured: list[list[str]] = []

        def fake_runner(cmd: list[str]) -> tuple[int, str, str]:
            captured.append(cmd)
            if cmd[1:3] == ["readonly", "events"]:
                return 0, "[]", ""
            return 0, "Link: https://calendar.google.com/event?eid=w1\n", ""

        res = sync_events([ev], runner=fake_runner, today=date(2026, 11, 28))
        self.assertEqual(len(res.created), 1)
        create_cmd = captured[1]
        for arg in create_cmd:
            self.assertNotIn("\n", arg)
            self.assertNotIn('"', arg)

    def test_sync_update_existing_updates_changed_description(self) -> None:
        ev = ConcertEvent(
            venue="Kollektivet Livet",
            title="Polymoon",
            start=datetime(2026, 11, 28, 19, 30, tzinfo=STOCKHOLM_TZ),
            end=datetime(2026, 11, 28, 22, 30, tzinfo=STOCKHOLM_TZ),
            location="Kollektivet Livet (Lilla Scen), Stockholm",
            url="https://kollektivetlivet.se/event/polymoon/",
            details="Жанр/формат: Konsert, Shoegaze",
        )
        existing_payload = [
            {
                "id": "ev_poly",
                "summary": "Polymoon",
                "description": "Площадка: Kollektivet Livet | Source: https://kollektivetlivet.se/event/polymoon/",
                "start": {"dateTime": "2026-11-28T19:30:00+01:00"},
            }
        ]
        calls: list[list[str]] = []

        def fake_runner(cmd: list[str]) -> tuple[int, str, str]:
            calls.append(cmd)
            if cmd[1:3] == ["readonly", "events"]:
                return 0, json.dumps(existing_payload), ""
            if cmd[1:3] == ["mutate", "update"]:
                return 0, "Updated: Polymoon\n", ""
            return 1, "", "unexpected"

        res = sync_events(
            [ev],
            update_existing=True,
            runner=fake_runner,
            today=date(2026, 11, 28),
        )
        self.assertEqual(len(res.created), 0)
        self.assertEqual(len(res.updated), 1)
        self.assertEqual(calls[1][1:4], ["mutate", "update", "ev_poly"])


if __name__ == "__main__":
    unittest.main()
