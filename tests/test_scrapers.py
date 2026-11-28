"""Unit tests for venue HTML/JSON parsers."""

from __future__ import annotations

import unittest
from datetime import datetime, time, timedelta

from kultur_bot.models import STOCKHOLM_TZ
from kultur_bot.scrapers import (
    parse_encore_events,
    parse_fredagsmangel_cards,
    parse_kollektivet_cards,
    parse_kollektivet_detail,
    parse_meetup_apollo_events,
    parse_nortic_event_time,
    parse_nortic_organizer_cards,
)


class ScraperTests(unittest.TestCase):
    def test_parse_encore_events(self) -> None:
        items = [
            {
                "title": {"rendered": "Backlash &#8211; 50 år av punk"},
                "link": "https://www.encoresundbyberg.se/events/backlash/",
                "acf": {
                    "event_start": "20270109",
                    "doors_open": "19:00:00",
                    "show_start": "20:00:00",
                    "support_act": "Guest &amp; Friends",
                    "ticket_price": "200",
                    "ticket_url": "https://secure.tickster.com/abc",
                    "intro_text": "<p>Klassisk punkkväll!</p>",
                },
            },
            {"title": {"rendered": "Invalid"}, "link": "https://example.com", "acf": {}},
        ]
        events = parse_encore_events(items)
        self.assertEqual(len(events), 1)
        ev = events[0]
        self.assertEqual(ev.title, "Backlash – 50 år av punk")
        self.assertEqual(ev.location, "Encore, Sundbyberg")
        self.assertEqual(ev.start, datetime(2027, 1, 9, 19, 0, tzinfo=STOCKHOLM_TZ))
        self.assertEqual(ev.end, datetime(2027, 1, 9, 22, 0, tzinfo=STOCKHOLM_TZ))
        self.assertEqual(ev.ticket_url, "https://secure.tickster.com/abc")
        self.assertIn("Förband: Guest & Friends", ev.details or "")

    def test_parse_kollektivet_cards(self) -> None:
        sample = """
        <div class="ongoing event">
          <a href="https://kollektivetlivet.se/event/klubb-i-slottet-10/"><img src="x.jpg" /></a>
          <div class="content">
            <div class="time-location">
              <time datetime="2026-11-27T22:00" data-endtime="2026-11-28T03:00">Igår</time>
              <div class="location">Hallen</div>
            </div>
            <h3><a href="https://kollektivetlivet.se/event/klubb-i-slottet-10/">Klubb i Slottet</a></h3>
          </div>
        </div>
        <div class="event">
          <a href="https://kollektivetlivet.se/event/fatboy/"><img src="y.jpg" /></a>
          <div class="content">
            <div class="time-location">
              <time datetime="2026-11-28T19:00" data-endtime="">lör 28 nov.</time>
            </div>
            <h3><a href="https://kollektivetlivet.se/event/fatboy/">Fatboy</a></h3>
          </div>
        </div>
        """
        events = parse_kollektivet_cards(sample)
        self.assertEqual(len(events), 2)
        self.assertEqual(events[0].location, "Kollektivet Livet (Hallen), Stockholm")
        self.assertEqual(events[0].end, datetime(2026, 11, 28, 3, 0, tzinfo=STOCKHOLM_TZ))
        self.assertEqual(events[1].location, "Kollektivet Livet, Stockholm")
        self.assertEqual(events[1].end, datetime(2026, 11, 28, 22, 0, tzinfo=STOCKHOLM_TZ))

    def test_parse_fredagsmangel_cards(self) -> None:
        sample = """
        <div class="project-card">
          <h3>261204</h3>
          <p>
            Orobas (BD/DK) Blackened Death Metal, 22:30<br>
            Atomic Spitfire (SWE) Death n´ Roll, 21:15<br>
            Mutated Infection (SWE) Prog. Blackened Death Metal, 20:15
          </p>
          <p><a href="https://www.nortic.se/ticket/event/77170" target="_blank">Visa evenemang</a></p>
        </div>
        """
        events = parse_fredagsmangel_cards(sample)
        self.assertEqual(len(events), 1)
        ev = events[0]
        self.assertEqual(ev.title, "Orobas + Atomic Spitfire + Mutated Infection")
        self.assertEqual(ev.start, datetime(2026, 12, 4, 20, 15, tzinfo=STOCKHOLM_TZ))
        self.assertEqual(ev.url, "https://www.nortic.se/ticket/event/77170")

    def test_parse_nortic_organizer_and_time(self) -> None:
        cards_html = """
        <div class="grid-item" data-filtertags="«Служебный роман»||Scenen||2026-12-06||december||Stockholm||Комедия">
          <div data-event="84061" class="card"></div>
        </div>
        """
        page_html = "<p>6 december 18:00 - 19:30</p>"
        self.assertEqual(parse_nortic_event_time(page_html), (time(18, 0), time(19, 30)))

        events = parse_nortic_organizer_cards(
            cards_html,
            time_lookup=lambda _: parse_nortic_event_time(page_html),
        )
        self.assertEqual(len(events), 1)
        ev = events[0]
        self.assertEqual(ev.title, "«Служебный роман»")
        self.assertEqual(ev.location, "Scenen, Stockholm (Gárbo teater)")
        self.assertEqual(ev.start, datetime(2026, 12, 6, 18, 0, tzinfo=STOCKHOLM_TZ))
        self.assertEqual(ev.end, datetime(2026, 12, 6, 19, 30, tzinfo=STOCKHOLM_TZ))

    def test_stockholm_tz_dst_offsets(self) -> None:
        winter = datetime(2026, 12, 5, 20, 0, tzinfo=STOCKHOLM_TZ)
        summer = datetime(2027, 5, 16, 19, 0, tzinfo=STOCKHOLM_TZ)
        self.assertEqual(winter.utcoffset(), timedelta(hours=1))
        self.assertEqual(summer.utcoffset(), timedelta(hours=2))

    def test_parse_meetup_apollo_events(self) -> None:
        sample = """
        <html><head>
        <script id="__NEXT_DATA__" type="application/json">{
          "props": {"pageProps": {"__APOLLO_STATE__": {
            "Venue:1": {
              "name": "Trolls Hornsgatan",
              "address": "Hornsgatan 66b, 118 21 Stockholm",
              "city": "Stockholm"
            },
            "Event:317105747": {
              "id": "317105747",
              "title": "Polyglot Evening",
              "eventUrl": "https://www.meetup.com/stockholm-polyglot-meetup-group/events/317105747/",
              "dateTime": "2026-12-08T19:00:00+01:00",
              "endTime": "2026-12-08T21:30:00+01:00",
              "status": "ACTIVE",
              "venue": {"__ref": "Venue:1"},
              "description": "Language mingle downstairs."
            },
            "Event:999": {
              "id": "999",
              "title": "Cancelled Meetup",
              "eventUrl": "https://www.meetup.com/stockholm-polyglot-meetup-group/events/999/",
              "dateTime": "2026-12-15T19:00:00+01:00",
              "status": "CANCELLED"
            }
          }}}
        }</script>
        </head></html>
        """
        events = parse_meetup_apollo_events(sample)
        self.assertEqual(len(events), 1)
        ev = events[0]
        self.assertEqual(ev.title, "Polyglot Evening")
        self.assertEqual(ev.location, "Trolls Hornsgatan, Hornsgatan 66b, 118 21 Stockholm")
        self.assertEqual(ev.start, datetime(2026, 12, 8, 19, 0, tzinfo=STOCKHOLM_TZ))
        self.assertEqual(ev.end, datetime(2026, 12, 8, 21, 30, tzinfo=STOCKHOLM_TZ))
        self.assertIn("Разговорный клуб", ev.details or "")

    def test_parse_kollektivet_detail(self) -> None:
        html_page = """
        <html><head>
          <meta name="description" content="Finska Polymoon spelar psychedelic post-gaze!">
        </head><body>
          <table>
            <tr><td class="key">Pris</td><td class="value">Fri Entré</td></tr>
            <tr><td class="key">Vad</td><td class="value">Konsert, Psykedelisk rock, Shoegaze</td></tr>
          </table>
          <a class="buy-ticket Available" href="https://tickets.nortic.se/ticket/show/12345">Köp</a>
        </body></html>
        """
        details, ticket_url = parse_kollektivet_detail(html_page)
        self.assertIn("Жанр/формат: Konsert, Psykedelisk rock, Shoegaze", details or "")
        self.assertIn("Цена: Fri Entré", details or "")
        self.assertIn("Finska Polymoon", details or "")
        self.assertEqual(ticket_url, "https://tickets.nortic.se/ticket/show/12345")


if __name__ == "__main__":
    unittest.main()
