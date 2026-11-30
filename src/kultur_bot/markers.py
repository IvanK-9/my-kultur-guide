"""Event status markers ([И👀 А✅ J👀]) and Google Calendar color mapping."""

from __future__ import annotations

import re
from typing import Literal

Person = Literal["ivan", "arina", "jan"]
MarkStatus = Literal["none", "interested", "going", "skip"]

PERSON_TAGS: dict[Person, str] = {
    "ivan": "И",
    "arina": "А",
    "jan": "J",
}
TAG_TO_PERSON: dict[str, Person] = {v: k for k, v in PERSON_TAGS.items()}

STATUS_TO_ICON: dict[MarkStatus, str] = {
    "none": "",
    "interested": "👀",
    "going": "✅",
    "skip": "✖",
}
ICON_TO_STATUS: dict[str, MarkStatus] = {
    "👀": "interested",
    "✅": "going",
    "✖": "skip",
    "❌": "skip",
}

# Google Calendar event color IDs (from `gcalendar readonly colors`)
COLOR_INTERESTED = "5"  # Banana (#fbd75b)
COLOR_GOING = "10"      # Basil (#51b749)
COLOR_SKIP = "8"        # Graphite (#e1e1e1)
COLOR_DEFAULT = "6"     # Tangerine (#ffb878) fallback when clearing

_PREFIX_RE = re.compile(r"^\s*\[([^\]]+)\]\s*(.*)$")
_TOKEN_RE = re.compile(r"([ИАJ])\s*([👀✅✖❌])")


def parse_marked_summary(summary: str) -> tuple[dict[Person, MarkStatus], str]:
    """Extract per-person statuses and clean base title from a calendar summary."""
    marks: dict[Person, MarkStatus] = {"ivan": "none", "arina": "none", "jan": "none"}
    match = _PREFIX_RE.match(summary.strip())
    if not match:
        return marks, summary.strip()

    bracket_body, rest = match.groups()
    tokens = _TOKEN_RE.findall(bracket_body)
    if not tokens:
        # Unrecognized bracket prefix (e.g., [Encore]); preserve entire title
        return marks, summary.strip()

    for tag, icon in tokens:
        person = TAG_TO_PERSON.get(tag)
        status = ICON_TO_STATUS.get(icon)
        if person and status:
            marks[person] = status
    return marks, rest.strip()


def strip_markers(summary: str) -> str:
    """Return the clean event title without [И... А... J...] markers."""
    _, base_title = parse_marked_summary(summary)
    return base_title


def format_marked_summary(marks: dict[Person, MarkStatus], base_title: str) -> str:
    """Format calendar summary with ordered [И... А... J...] marker prefix."""
    tokens: list[str] = []
    for person in ("ivan", "arina", "jan"):
        status = marks.get(person, "none")
        icon = STATUS_TO_ICON.get(status, "")
        if icon:
            tokens.append(f"{PERSON_TAGS[person]}{icon}")
    clean_title = base_title.strip()
    if not tokens:
        return clean_title
    return f"[{' '.join(tokens)}] {clean_title}"


def resolve_color_id(marks: dict[Person, MarkStatus]) -> str | None:
    """Choose Google Calendar event colorId from combined statuses."""
    statuses = {
        marks.get("ivan", "none"),
        marks.get("arina", "none"),
        marks.get("jan", "none"),
    }
    if "going" in statuses:
        return COLOR_GOING
    if "interested" in statuses:
        return COLOR_INTERESTED
    if "skip" in statuses:
        return COLOR_SKIP
    return None
