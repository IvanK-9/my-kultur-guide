"""Venue scrapers and pure HTML/JSON parsers for the four tracked venues."""

from __future__ import annotations

import html
import json
import re
import urllib.error
import urllib.request
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, time, timedelta
from typing import Any

from .models import STOCKHOLM_TZ, ConcertEvent

USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) kultur-concert-bot/0.1"

SWEDISH_MONTHS = {
    "januari": 1,
    "jan": 1,
    "februari": 2,
    "feb": 2,
    "mars": 3,
    "mar": 3,
    "april": 4,
    "apr": 4,
    "maj": 5,
    "juni": 6,
    "jun": 6,
    "juli": 7,
    "jul": 7,
    "augusti": 8,
    "aug": 8,
    "september": 9,
    "sep": 9,
    "oktober": 10,
    "okt": 10,
    "november": 11,
    "nov": 11,
    "december": 12,
    "dec": 12,
}


def http_get(url: str, timeout: int = 20) -> tuple[str, dict[str, str]]:
    """Fetch UTF-8 text and lowercased response headers from a URL."""
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        body = resp.read().decode("utf-8", errors="replace")
        headers = {k.lower(): v for k, v in resp.headers.items()}
        return body, headers


def _strip_tags(raw: str) -> str:
    """Convert HTML fragment to clean plain text."""
    text = re.sub(r"<br\s*/?>", "\n", raw, flags=re.IGNORECASE)
    text = re.sub(r"<[^>]+>", " ", text)
    text = html.unescape(text)
    lines = [re.sub(r"\s+", " ", line).strip() for line in text.splitlines()]
    return "\n".join(line for line in lines if line)


def _parse_hhmm(raw: str | None, default: time) -> time:
    """Parse HH:MM or HH:MM:SS into a time object."""
    if not raw:
        return default
    match = re.search(r"(\d{1,2}):(\d{2})", raw)
    if not match:
        return default
    hour, minute = int(match.group(1)), int(match.group(2))
    if 0 <= hour <= 23 and 0 <= minute <= 59:
        return time(hour, minute)
    return default


def parse_encore_events(items: list[dict[str, Any]]) -> list[ConcertEvent]:
    """Parse WordPress REST API items from encoresundbyberg.se."""
    events: list[ConcertEvent] = []
    for item in items:
        acf = item.get("acf")
        if not isinstance(acf, dict):
            continue
        raw_date = str(acf.get("event_start") or "").strip()
        if not re.fullmatch(r"\d{8}", raw_date):
            continue
        event_date = datetime.strptime(raw_date, "%Y%m%d").date()

        doors_raw = str(acf.get("doors_open") or "").strip()
        show_raw = str(acf.get("show_start") or "").strip()
        start_t = _parse_hhmm(doors_raw or show_raw, time(19, 0))
        start_dt = datetime.combine(event_date, start_t, tzinfo=STOCKHOLM_TZ)
        end_dt = start_dt + timedelta(hours=3)

        title = html.unescape(str((item.get("title") or {}).get("rendered") or "")).strip()
        url = str(item.get("link") or "").strip()
        if not title or not url:
            continue

        detail_parts: list[str] = []
        if acf.get("intro_text"):
            detail_parts.append(_strip_tags(str(acf["intro_text"])))
        if acf.get("support_act"):
            detail_parts.append(f"Förband: {html.unescape(str(acf['support_act'])).strip()}")
        if doors_raw:
            detail_parts.append(f"Dörrar: {doors_raw[:5]}")
        if show_raw:
            detail_parts.append(f"På scen: {show_raw[:5]}")
        if acf.get("ticket_price"):
            detail_parts.append(f"Pris: {acf['ticket_price']} SEK")

        ticket_url = str(acf.get("ticket_url") or "").strip() or None
        events.append(
            ConcertEvent(
                venue="Encore",
                title=title,
                start=start_dt,
                end=end_dt,
                location="Encore, Sundbyberg",
                url=url,
                ticket_url=ticket_url,
                details="\n".join(detail_parts) or None,
            )
        )
    return events


def scrape_encore(fetch: Callable[[str], tuple[str, dict[str, str]]] = http_get) -> list[ConcertEvent]:
    """Fetch all pages of Encore Sundbyberg events from WP REST API."""
    all_items: list[dict[str, Any]] = []
    page = 1
    total_pages = 1
    while page <= total_pages and page <= 10:
        url = f"https://www.encoresundbyberg.se/wp-json/wp/v2/events?per_page=100&page={page}"
        body, headers = fetch(url)
        total_pages = int(headers.get("x-wp-totalpages", "1") or "1")
        chunk = json.loads(body)
        if not isinstance(chunk, list) or not chunk:
            break
        all_items.extend(chunk)
        page += 1
    return parse_encore_events(all_items)


def _parse_iso_local(raw: str) -> datetime | None:
    """Parse ISO-like timestamp string into Stockholm-aware datetime."""
    cleaned = raw.strip()
    if not cleaned:
        return None
    try:
        dt = datetime.fromisoformat(cleaned)
    except ValueError:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=STOCKHOLM_TZ)
    return dt.astimezone(STOCKHOLM_TZ)


def parse_kollektivet_cards(html_text: str) -> list[ConcertEvent]:
    """Parse event cards from kollektivetlivet.se/evenemang-biljetter/."""
    events: list[ConcertEvent] = []
    # Match each <div class="... event"> card up to its outer closing block
    pattern = re.compile(
        r'<div\s+class="(?:ongoing\s+)?event">\s*'
        r'.*?<time\s+datetime="([^"]+)"(?:\s+data-endtime="([^"]*)")?[^>]*>.*?</time>'
        r'(?:\s*<div\s+class="location">(.*?)</div>)?'
        r'.*?<h3><a[^>]+href="([^"]+)"[^>]*>(.*?)</a></h3>',
        re.DOTALL | re.IGNORECASE,
    )
    for match in pattern.finditer(html_text):
        start_raw, end_raw, stage_raw, url, title_raw = match.groups()
        start_dt = _parse_iso_local(start_raw)
        if start_dt is None:
            continue
        end_dt = _parse_iso_local(end_raw or "")
        if end_dt is None or end_dt <= start_dt:
            end_dt = start_dt + timedelta(hours=3)

        title = _strip_tags(title_raw)
        stage = _strip_tags(stage_raw or "")
        location = f"Kollektivet Livet ({stage}), Stockholm" if stage else "Kollektivet Livet, Stockholm"
        if not title or not url:
            continue

        events.append(
            ConcertEvent(
                venue="Kollektivet Livet",
                title=title,
                start=start_dt,
                end=end_dt,
                location=location,
                url=url.strip(),
            )
        )
    return events


def parse_kollektivet_detail(html_text: str) -> tuple[str | None, str | None]:
    """Extract genre/summary and ticket URL from a Kollektivet Livet event page."""
    parts: list[str] = []

    vad_match = re.search(
        r'<td[^>]*class="key"[^>]*>\s*Vad\s*</td>\s*<td[^>]*class="value"[^>]*>(.*?)</td>',
        html_text,
        re.DOTALL | re.IGNORECASE,
    )
    if vad_match:
        genres = _strip_tags(vad_match.group(1))
        if genres:
            parts.append(f"Genre: {genres}")

    price_match = re.search(
        r'<td[^>]*class="key"[^>]*>\s*Pris\s*</td>\s*<td[^>]*class="value"[^>]*>(.*?)</td>',
        html_text,
        re.DOTALL | re.IGNORECASE,
    )
    if price_match:
        price = _strip_tags(price_match.group(1))
        if price:
            parts.append(f"Price: {price}")

    meta_match = re.search(
        r'<meta[^>]+name=["\']description["\'][^>]+content=["\']([^"\']+)["\']',
        html_text,
        re.IGNORECASE,
    )
    if meta_match:
        summary = re.sub(r"\s+", " ", html.unescape(meta_match.group(1))).strip()
        if summary:
            parts.append(summary[:220])

    ticket_match = re.search(
        r'class="buy-ticket[^"]*"[^>]+href="(https?://[^"]+)"',
        html_text,
        re.IGNORECASE,
    )
    ticket_url = ticket_match.group(1).strip() if ticket_match else None
    return (" | ".join(parts) or None), ticket_url


def scrape_kollektivet(
    fetch: Callable[[str], tuple[str, dict[str, str]]] = http_get,
    max_pages: int = 8,
    fetch_details: bool = True,
) -> list[ConcertEvent]:
    """Fetch paginated event cards from Kollektivet Livet and enrich with page details."""
    seen_urls: set[str] = set()
    collected: list[ConcertEvent] = []
    offset = 0
    for _ in range(max_pages):
        page_url = (
            "https://kollektivetlivet.se/evenemang-biljetter/"
            if offset == 0
            else f"https://kollektivetlivet.se/evenemang-biljetter/?offset={offset}"
        )
        body, _ = fetch(page_url)
        page_events = parse_kollektivet_cards(body)
        if not page_events:
            break
        new_count = 0
        for ev in page_events:
            if ev.url not in seen_urls:
                seen_urls.add(ev.url)
                collected.append(ev)
                new_count += 1
        if new_count == 0:
            break
        offset += len(page_events)

    if not fetch_details or not collected:
        return collected

    def _enrich(ev: ConcertEvent) -> ConcertEvent:
        try:
            page_html, _ = fetch(ev.url)
            details, ticket_url = parse_kollektivet_detail(page_html)
            if details or ticket_url:
                return ConcertEvent(
                    venue=ev.venue,
                    title=ev.title,
                    start=ev.start,
                    end=ev.end,
                    location=ev.location,
                    url=ev.url,
                    ticket_url=ticket_url,
                    details=details,
                )
        except Exception:  # noqa: BLE001
            pass
        return ev

    with ThreadPoolExecutor(max_workers=8) as pool:
        return list(pool.map(_enrich, collected))


def parse_fredagsmangel_cards(html_text: str) -> list[ConcertEvent]:
    """Parse upcoming/listed event cards from fredagsmangel.se."""
    events: list[ConcertEvent] = []
    for card in re.findall(r'<div\s+class="project-card">(.*?)</div>', html_text, re.DOTALL | re.IGNORECASE):
        date_match = re.search(r"<h3>\s*(\d{6})(?:-(\d{2}))?\s*</h3>", card, re.IGNORECASE)
        if not date_match:
            continue
        yymmdd = date_match.group(1)
        end_day_raw = date_match.group(2)
        start_date = datetime.strptime(f"20{yymmdd}", "%Y%m%d").date()

        paragraphs = re.findall(r"<p>(.*?)</p>", card, re.DOTALL | re.IGNORECASE)
        if not paragraphs:
            continue
        desc_text = _strip_tags(paragraphs[0])
        if not desc_text:
            continue
        lines = [line.strip() for line in desc_text.splitlines() if line.strip()]

        ticket_match = re.search(r'href="(https?://(?:www\.)?nortic\.se/ticket/event/\d+)"', card)
        ticket_url = ticket_match.group(1) if ticket_match else None
        # Only cards with ticket links or upcoming dates are active concerts; keep all parsed cleanly
        times_found = re.findall(r"\b(\d{1,2}:\d{2})\b", desc_text)
        parsed_times = [_parse_hhmm(t, time(20, 0)) for t in times_found]
        start_t = min(parsed_times) if parsed_times else time(20, 0)

        start_dt = datetime.combine(start_date, start_t, tzinfo=STOCKHOLM_TZ)
        if end_day_raw:
            end_date = start_date.replace(day=int(end_day_raw))
            end_dt = datetime.combine(end_date, time(23, 59), tzinfo=STOCKHOLM_TZ)
        else:
            end_dt = datetime.combine(start_date, time(23, 59), tzinfo=STOCKHOLM_TZ)
            if end_dt <= start_dt:
                end_dt = start_dt + timedelta(hours=3)

        # Build concise title from band names (strip trailing genre/time annotations where clear)
        band_names: list[str] = []
        for line in lines:
            if line.lower().startswith("guest-dj"):
                continue
            head = re.split(r"\s*\(", line, maxsplit=1)[0].strip()
            if head and not head.lower().startswith(("visa ", "fredag", "lördag")):
                band_names.append(head)
        title = " + ".join(band_names[:4]) if band_names else lines[0]

        event_url = ticket_url or f"https://fredagsmangel.se/#{yymmdd}"
        events.append(
            ConcertEvent(
                venue="Klubb Fredagsmangel",
                title=title,
                start=start_dt,
                end=end_dt,
                location="Klubb Fredagsmangel, Jakobsberg",
                url=event_url,
                ticket_url=ticket_url,
                details=desc_text,
            )
        )
    return events


def scrape_fredagsmangel(
    fetch: Callable[[str], tuple[str, dict[str, str]]] = http_get,
) -> list[ConcertEvent]:
    """Fetch Klubb Fredagsmangel homepage event cards."""
    body, _ = fetch("https://fredagsmangel.se/")
    return parse_fredagsmangel_cards(body)


def parse_nortic_event_time(html_text: str) -> tuple[time, time | None]:
    """Extract start and optional end time from a Nortic event page."""
    match = re.search(
        r"\b\d{1,2}\s+[a-zåäö]+\s+(\d{1,2}:\d{2})(?:\s*-\s*(\d{1,2}:\d{2}))?",
        html_text,
        re.IGNORECASE,
    )
    if not match:
        return time(19, 0), None
    start_t = _parse_hhmm(match.group(1), time(19, 0))
    end_t = _parse_hhmm(match.group(2), start_t) if match.group(2) else None
    return start_t, end_t


def parse_nortic_organizer_cards(
    html_text: str,
    organizer_id: str = "2801",
    venue_label: str = "Gárbo teater",
    time_lookup: Callable[[str], tuple[time, time | None]] | None = None,
) -> list[ConcertEvent]:
    """Parse Nortic organizer AJAX eventcards HTML."""
    events: list[ConcertEvent] = []
    item_pattern = re.compile(
        r'<div\s+class="grid-item"\s+data-filtertags="([^"]+)">\s*'
        r'<div[^>]+data-event="(\d+)"',
        re.DOTALL | re.IGNORECASE,
    )
    for match in item_pattern.finditer(html_text):
        raw_tags, event_id = match.groups()
        parts = [html.unescape(p).strip() for p in raw_tags.split("||")]
        if len(parts) < 3:
            continue
        title = parts[0]
        stage = parts[1] if len(parts) > 1 else ""
        iso_date = parts[2] if len(parts) > 2 else ""
        city = parts[4] if len(parts) > 4 else "Stockholm"
        subtitle = parts[5] if len(parts) > 5 else ""

        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", iso_date):
            continue
        event_date = date.fromisoformat(iso_date)
        event_url = f"https://tickets.nortic.se/ticket/event/{event_id}"

        start_t, end_t = time_lookup(event_url) if time_lookup else (time(19, 0), None)
        start_dt = datetime.combine(event_date, start_t, tzinfo=STOCKHOLM_TZ)
        if end_t:
            end_dt = datetime.combine(event_date, end_t, tzinfo=STOCKHOLM_TZ)
            if end_dt <= start_dt:
                end_dt += timedelta(days=1)
        else:
            end_dt = start_dt + timedelta(hours=2)

        loc_parts = [p for p in [stage, city] if p]
        location = f"{', '.join(loc_parts)} ({venue_label})" if loc_parts else venue_label
        detail_text = (
            f"Theatre in Russian ({venue_label}): {subtitle}"
            if subtitle
            else f"Theatre in Russian ({venue_label})"
        )

        events.append(
            ConcertEvent(
                venue=f"{venue_label} (Nortic {organizer_id})",
                title=title,
                start=start_dt,
                end=end_dt,
                location=location,
                url=event_url,
                ticket_url=event_url,
                details=detail_text,
            )
        )
    return events


def scrape_nortic_organizer(
    organizer_id: str = "2801",
    venue_label: str = "Gárbo teater",
    fetch: Callable[[str], tuple[str, dict[str, str]]] = http_get,
) -> list[ConcertEvent]:
    """Fetch Nortic organizer cards and resolve each event's start/end time."""
    cards_url = f"https://tickets.nortic.se/dagny/ajax/organizer/eventcards/{organizer_id}"
    body, _ = fetch(cards_url)

    def _lookup_time(event_url: str) -> tuple[time, time | None]:
        try:
            page_html, _ = fetch(event_url)
            return parse_nortic_event_time(page_html)
        except (urllib.error.URLError, TimeoutError):
            return time(19, 0), None

    return parse_nortic_organizer_cards(
        body,
        organizer_id=organizer_id,
        venue_label=venue_label,
        time_lookup=_lookup_time,
    )


def parse_meetup_apollo_events(
    html_text: str,
    group_label: str = "Stockholm Polyglots (Meetup)",
) -> list[ConcertEvent]:
    """Parse Meetup group events from Next.js __NEXT_DATA__ Apollo state."""
    match = re.search(
        r'<script[^>]*id="__NEXT_DATA__"[^>]*>(.*?)</script>',
        html_text,
        re.DOTALL | re.IGNORECASE,
    )
    if not match:
        return []
    payload = json.loads(match.group(1))
    apollo = (
        payload.get("props", {})
        .get("pageProps", {})
        .get("__APOLLO_STATE__")
        or {}
    )
    if not isinstance(apollo, dict):
        return []

    events: list[ConcertEvent] = []
    for key, obj in apollo.items():
        if not key.startswith("Event:") or not isinstance(obj, dict):
            continue
        status = str(obj.get("status") or "ACTIVE").upper()
        if status in {"CANCELLED", "CANCELED", "DRAFT"}:
            continue

        title = str(obj.get("title") or "").strip()
        url = str(obj.get("eventUrl") or "").strip()
        start_dt = _parse_iso_local(str(obj.get("dateTime") or ""))
        if not title or not url or start_dt is None:
            continue
        end_dt = _parse_iso_local(str(obj.get("endTime") or ""))
        if end_dt is None or end_dt <= start_dt:
            end_dt = start_dt + timedelta(hours=2)

        venue_ref = (obj.get("venue") or {}).get("__ref") if isinstance(obj.get("venue"), dict) else None
        venue_obj = apollo.get(venue_ref) if venue_ref else None
        if isinstance(venue_obj, dict):
            loc_parts = [
                str(venue_obj.get(field) or "").strip()
                for field in ("name", "address", "city")
            ]
            # Avoid repeating city if already included in address
            deduped_loc: list[str] = []
            for part in loc_parts:
                if part and not any(part.lower() in existing.lower() for existing in deduped_loc):
                    deduped_loc.append(part)
            location = ", ".join(deduped_loc) or "Stockholm"
        elif obj.get("isOnline"):
            location = "Online (Meetup)"
        else:
            location = "Stockholm"

        raw_desc = str(obj.get("description") or "").strip()
        clean_desc = re.sub(r"[*_`]+", "", raw_desc)
        clean_desc = re.sub(r"\s+", " ", clean_desc).strip()
        summary_desc = (
            f"Language exchange & social meetup (Stockholm Polyglots). {clean_desc[:200]}"
            if clean_desc
            else "Language exchange & social meetup (Stockholm Polyglots)."
        )
        events.append(
            ConcertEvent(
                venue=group_label,
                title=title,
                start=start_dt,
                end=end_dt,
                location=location,
                url=url,
                details=summary_desc,
            )
        )
    return events


def scrape_meetup_group(
    group_slug: str = "stockholm-polyglot-meetup-group",
    group_label: str = "Stockholm Polyglots (Meetup)",
    fetch: Callable[[str], tuple[str, dict[str, str]]] = http_get,
) -> list[ConcertEvent]:
    """Fetch upcoming events from a Meetup group's events page."""
    body, _ = fetch(f"https://www.meetup.com/{group_slug}/events/")
    return parse_meetup_apollo_events(body, group_label=group_label)


def fetch_all_venues(
    today: date | None = None,
    horizon_days: int = 180,
    now: datetime | None = None,
) -> tuple[list[ConcertEvent], list[str]]:
    """Scrape all configured venues and filter to upcoming events within horizon."""
    current_now = now or datetime.now(STOCKHOLM_TZ)
    current_day = today or current_now.date()
    cutoff_day = current_day + timedelta(days=horizon_days)

    scrapers: list[tuple[str, Callable[[], list[ConcertEvent]]]] = [
        ("Encore", scrape_encore),
        ("Kollektivet Livet", scrape_kollektivet),
        ("Klubb Fredagsmangel", scrape_fredagsmangel),
        ("Gárbo teater (Nortic 2801)", lambda: scrape_nortic_organizer("2801", "Gárbo teater")),
        ("Stockholm Polyglots (Meetup)", scrape_meetup_group),
    ]

    upcoming: list[ConcertEvent] = []
    errors: list[str] = []
    with ThreadPoolExecutor(max_workers=len(scrapers)) as pool:
        futures = {name: pool.submit(fn) for name, fn in scrapers}
        for name, fut in futures.items():
            try:
                items = fut.result()
            except Exception as exc:  # noqa: BLE001 - isolate individual venue failures
                errors.append(f"{name}: {exc}")
                continue
            for ev in items:
                ev_end = ev.end.astimezone(STOCKHOLM_TZ)
                ev_start_day = ev.start.astimezone(STOCKHOLM_TZ).date()
                if today is not None:
                    is_active = ev_end.date() >= current_day
                else:
                    is_active = ev_end >= current_now
                if is_active and ev_start_day <= cutoff_day:
                    upcoming.append(ev)

    upcoming.sort(key=lambda e: (e.start, e.venue, e.title))
    return upcoming, errors
