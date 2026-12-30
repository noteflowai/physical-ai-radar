"""Industry events of the week: funding, deployment and policy posts the daily shortlist has no room for.

The daily picks stay as they are. Every post (never a paper) that passes the topic gates and whose TITLE names a
funding, deployment or policy event is kept for `KEEP_DAYS` in radar/events.json and listed on the weekly page.
The title must say it: a word in the summary ("listed", 上市 in passing) does not make a post an event.
"""
from __future__ import annotations

import json
import re
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Iterable

from .config import Item
from .distill import same_story, story_terms, url_key

FILE = "events.json"
SCHEMA = "pairadar-events-1"
KEEP_DAYS = 30
MAX_AGE_DAYS = 7  # the section sits on a weekly page: older news is not this week's
MAX_PER_KIND = 6

KINDS = {
    "policy": r"\btariffs?\b|\bexport controls?\b|\bantitrust\b|\bsection 232\b|\bregulat(?:ion|or|ors|ory)\b|关税|反垄断|出口管制|监管",
    "funding": r"\bfunding\b|\bseed round\b|\bseries [a-f]\b|\bvaluation\b|\bipo\b|\bspac\b|\bgo(?:es)? public\b"
               r"|\bacquires?\b|\bto acquire\b|\bacquisition\b|\bacquired by\b|\bmerger\b|\braises?d? (?:us)?\$\s?\d"
               r"|\binvests?\b.{0,20}\$\s?\d|融资|估值|收购|并购|上市|独角兽",
    # verbs and counted goods only: "deployment" or "delivery" alone is an essay or an application, not an event
    "deployment": r"\bmass production\b|\b(?:starts?|begins?|began|ramps?)\b.{0,40}\bproduction\b"
                  r"|\bdeploy(?:s|ed)\b|\bshipments?\b|\bships\b|\bdeliver(?:s|ed)\b|\bdeliver(?:y update|ies (?:begin|began|start))\b"
                  r"|量产|下线|出货|交付|订单",
}
_KINDS = {kind: re.compile(pattern, re.I) for kind, pattern in KINDS.items()}


def kind_of(title: str) -> str | None:
    """The first kind the title names, or None."""
    return next((kind for kind, pattern in _KINDS.items() if pattern.search(title)), None)


def load(path: Path) -> list[dict[str, Any]]:
    """The stored events; a missing or unreadable file starts empty."""
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    if not isinstance(payload, dict) or payload.get("schema") != SCHEMA:
        return []
    return [entry for entry in payload.get("events", []) if isinstance(entry, dict)]


def upsert(stored: Iterable[dict[str, Any]], candidates: Iterable[Item], day: str, min_score: float) -> list[dict[str, Any]]:
    """Replace `day`'s events with today's. A link or story already listed on another day is not listed again."""
    horizon = (date.fromisoformat(day) - timedelta(days=KEEP_DAYS)).isoformat()
    kept = [entry for entry in stored if horizon < entry["date"] != day]
    links = {url_key(entry["url"]) for entry in kept}
    oldest = (date.fromisoformat(day) - timedelta(days=MAX_AGE_DAYS)).isoformat()
    told = [story_terms(entry["title"]) for entry in kept]
    for item in candidates:
        kind = kind_of(item.title)
        # A funding or policy headline rarely names a lane word, so no lane is required: only that it is about
        # Physical AI (a robotics-only source, or an anchor word) and clears the score.
        on_topic = item.topical or item.anchor_hits >= 1
        if item.evidence == "R" or kind is None or not on_topic or item.score < min_score or item.published < oldest:
            continue
        terms = story_terms(item.title)
        if url_key(item.url) in links or any(same_story(terms, other) for other in told):
            continue
        links.add(url_key(item.url))
        told.append(terms)
        kept.append({"date": day, "kind": kind, "title": item.title, "url": item.url, "evidence": item.evidence,
                     "publisher": item.publisher or item.source_id, "published": item.published})
    return sorted(kept, key=lambda entry: entry["date"], reverse=True)


def save(path: Path, entries: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"schema": SCHEMA, "events": entries}, ensure_ascii=False, indent=1) + "\n",
                    encoding="utf-8")
