# kultur-concert-bot

Automated concert scraper and Google Calendar sync bot for the `kultur` calendar (`Europe/Stockholm`).

## Tracked Venues
- **Encore Sundbyberg** (`https://www.encoresundbyberg.se/`) via WP REST API
- **Kollektivet Livet** (`https://kollektivetlivet.se/evenemang-biljetter/`)
- **Klubb Fredagsmangel** (`https://fredagsmangel.se/`)
- **Gárbo teater / Nortic 2801** (`https://tickets.nortic.se/ticket/organizer/2801`)
- **Stockholm Polyglots (Meetup)** (`https://www.meetup.com/stockholm-polyglot-meetup-group/events/`)

## Usage
Preview upcoming events without modifying Google Calendar:
```powershell
$env:PYTHONPATH = "src"
python -m kultur_bot sync --dry-run
```

Sync upcoming events into `kultur` (deduplicates by `Source:` URL and normalized title + date):
```powershell
$env:PYTHONPATH = "src"
python -m kultur_bot sync
```

Create a weekly recurring event:
```powershell
$env:PYTHONPATH = "src"
python -m kultur_bot weekly --summary "Weekly Event" --start "2026-12-04T19:00:00+01:00" --end "2026-12-04T21:00:00+01:00" --rrule "FREQ=WEEKLY;BYDAY=FR"
```

Launch the local web mini-panel (`http://127.0.0.1:8765`) for browsing and marking events:
```powershell
$env:PYTHONPATH = "src"
python -m kultur_bot web --port 8765
```

Export static GitHub Pages bundle (`docs/index.html` + `docs/data/events.json`):
```powershell
$env:PYTHONPATH = "src"
python -m kultur_bot export-static --out docs
```
Enable GitHub Pages in repository **Settings → Pages → Deploy from a branch (`main` / `/docs`)**.
