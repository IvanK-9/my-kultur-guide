"""Unit tests for event markers and the local web mini-panel."""

from __future__ import annotations

import json
import tempfile
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

from kultur_bot.calendar_sync import set_event_mark
from kultur_bot.markers import (
    COLOR_GOING,
    COLOR_INTERESTED,
    COLOR_SKIP,
    format_marked_summary,
    parse_marked_summary,
    resolve_color_id,
    strip_markers,
)
from kultur_bot.web_server import export_static_site, make_handler, sanitize_public_text


class MarkerTests(unittest.TestCase):
    def test_parse_and_format_markers_roundtrip(self) -> None:
        marks, title = parse_marked_summary("[И👀 А✅ J👀] Fatboy")
        self.assertEqual(marks, {"ivan": "interested", "arina": "going", "jan": "interested"})
        self.assertEqual(title, "Fatboy")
        self.assertEqual(format_marked_summary(marks, title), "[И👀 А✅ J👀] Fatboy")
        self.assertEqual(strip_markers("[И✖ J✅] Weapon"), "Weapon")
        self.assertEqual(strip_markers("[Encore] Weapon"), "[Encore] Weapon")

    def test_resolve_color_priority(self) -> None:
        self.assertEqual(
            resolve_color_id({"ivan": "interested", "arina": "going", "jan": "none"}),
            COLOR_GOING,
        )
        self.assertEqual(
            resolve_color_id({"ivan": "interested", "arina": "skip", "jan": "none"}),
            COLOR_INTERESTED,
        )
        self.assertEqual(
            resolve_color_id({"ivan": "skip", "arina": "none", "jan": "none"}),
            COLOR_SKIP,
        )
        self.assertIsNone(resolve_color_id({"ivan": "none", "arina": "none", "jan": "none"}))

    def test_set_event_mark_updates_summary_and_color(self) -> None:
        calls: list[list[str]] = []
        state = {
            "id": "ev1",
            "summary": "[И👀] Fatboy",
            "description": "Площадка: Kollektivet Livet | Source: https://example.com/fatboy",
            "start": {"dateTime": "2026-11-28T19:00:00+01:00"},
            "end": {"dateTime": "2026-11-28T23:00:00+01:00"},
        }

        def fake_runner(cmd: list[str]) -> tuple[int, str, str]:
            calls.append(cmd)
            if cmd[1:3] == ["readonly", "get"]:
                return 0, json.dumps(state), ""
            if cmd[1:3] == ["mutate", "update"]:
                idx = cmd.index("--summary")
                state["summary"] = cmd[idx + 1]
                c_idx = cmd.index("--color")
                state["colorId"] = cmd[c_idx + 1]
                return 0, "Updated\n", ""
            return 1, "", "unexpected"

        updated = set_event_mark("ev1", "arina", "going", runner=fake_runner)
        self.assertEqual(updated["summary"], "[И👀 А✅] Fatboy")
        self.assertEqual(updated["colorId"], COLOR_GOING)
        updated_jan = set_event_mark("ev1", "jan", "interested", runner=fake_runner)
        self.assertEqual(updated_jan["summary"], "[И👀 А✅ J👀] Fatboy")

    def test_web_handler_get_and_mark(self) -> None:
        ev = {
            "id": "ev2",
            "summary": "Polymoon",
            "description": "Жанр/формат: Shoegaze | Source: https://example.com/poly",
            "location": "Kollektivet Livet, Stockholm",
            "start": {"dateTime": "2026-11-28T19:30:00+01:00"},
            "end": {"dateTime": "2026-11-28T22:30:00+01:00"},
            "htmlLink": "https://calendar.google.com/event?eid=2",
        }

        def fake_runner(cmd: list[str]) -> tuple[int, str, str]:
            if cmd[1:3] == ["readonly", "events"]:
                return 0, json.dumps([ev]), ""
            if cmd[1:3] == ["readonly", "get"]:
                return 0, json.dumps(ev), ""
            if cmd[1:3] == ["mutate", "update"]:
                ev["summary"] = cmd[cmd.index("--summary") + 1]
                ev["colorId"] = cmd[cmd.index("--color") + 1]
                return 0, "Updated\n", ""
            return 1, "", "unexpected"

        server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(runner=fake_runner))
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/") as resp:
                html = resp.read().decode("utf-8")
                self.assertIn("kultur — Лента афиши", html)
                self.assertIn("Возникли изменения, сохраните и отправьте другу свой выбор", html)
                self.assertIn("Unsaved changes", html)
                self.assertIn("who-jan", html)
                self.assertIn("is-dirty", html)

            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/events?days=30") as resp:
                data = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(len(data["events"]), 1)
                self.assertEqual(data["events"][0]["title"], "Polymoon")

            req = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/mark",
                data=json.dumps({"event_id": "ev2", "person": "ivan", "status": "interested"}).encode(),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req) as resp:
                marked = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(marked["event"]["summary"], "[И👀] Polymoon")
                self.assertEqual(marked["event"]["marks"]["ivan"], "interested")
        finally:
            server.shutdown()
            server.server_close()

    def test_sanitize_public_text_and_export_static_site(self) -> None:
        raw = "Zoom: https://us02web.zoom.us/j/123?pwd=SECRET | Пароль: 075895 | viktoriya.durga@gmail.com | Swish 0702486889"
        cleaned = sanitize_public_text(raw)
        self.assertNotIn("SECRET", cleaned)
        self.assertNotIn("075895", cleaned)
        self.assertNotIn("viktoriya.durga@gmail.com", cleaned)
        self.assertNotIn("0702486889", cleaned)

        ev = {
            "id": "ev3",
            "summary": "[А👀] Weapon",
            "description": "Площадка: Encore | Email: test@example.com | Source: https://example.com/w",
            "location": "Encore, Sundbyberg",
            "start": {"dateTime": "2027-01-22T19:00:00+01:00"},
            "end": {"dateTime": "2027-01-22T22:00:00+01:00"},
        }

        def fake_runner(cmd: list[str]) -> tuple[int, str, str]:
            if cmd[1:3] == ["readonly", "events"]:
                return 0, json.dumps([ev]), ""
            return 1, "", "unexpected"

        with tempfile.TemporaryDirectory() as tmp:
            out = export_static_site(Path(tmp) / "docs", source="calendar", runner=fake_runner)
            self.assertTrue((out / ".nojekyll").is_file())
            self.assertTrue((out / "index.html").is_file())
            payload = json.loads((out / "data" / "events.json").read_text(encoding="utf-8"))
            self.assertEqual(len(payload["events"]), 1)
            self.assertEqual(payload["events"][0]["title"], "Weapon")
            self.assertNotIn("test@example.com", payload["events"][0]["description"])


if __name__ == "__main__":
    unittest.main()
