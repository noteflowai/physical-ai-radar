"""Weekly list of where hands-on users get stuck: at most ten rows, for picking a practice topic.

    python3 -m pairadar.handson --date 2026-01-05

Reads new releases, the most commented recent issues of three robotics repositories and the most viewed recent
questions of Robotics Stack Exchange, through their public APIs. Only the title, the link and one number are kept;
who asked is never read into a row. scripts/publish_daily.sh runs it on Mondays.
"""

from __future__ import annotations

import argparse
import html
import json
import re
import urllib.parse
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from .config import ROOT, md_text, md_url
from .fetch import ALLOW, GITHUB_API, RobotsCache, github_get, http_get, polite, read_github_releases

REPOS = (("LeRobot", "huggingface/lerobot"), ("MuJoCo", "google-deepmind/mujoco"), ("Isaac Lab", "isaac-sim/IsaacLab"))
SITE = "robotics.stackexchange.com"
ROWS = 10
ISSUE_DAYS = 90         # issues and questions opened in this window
QUESTION_DAYS = 180     # the Stack Exchange site is quiet, so a longer one
RELEASE_DAYS = 7


def clean(title: str) -> str:
    """A stranger's title as one line of plain Markdown table text: no markup, link, HTML or Liquid survives."""
    text = re.sub(r"[\[\]<>|`*\\]+", " ", html.unescape(title))
    return md_text(" ".join(text.split())[:120])


def issue_url(repo: str, since: str) -> str:
    query = urllib.parse.urlencode({"q": f"repo:{repo} is:issue created:>={since}", "sort": "comments",
                                    "order": "desc", "per_page": 10})
    return f"https://api.github.com/search/issues?{query}"


def question_url(since: date) -> str:
    start = int(datetime(since.year, since.month, since.day, tzinfo=timezone.utc).timestamp())
    query = urllib.parse.urlencode({"site": "robotics", "fromdate": start, "sort": "creation", "order": "desc",
                                    "pagesize": 100})
    return f"https://api.stackexchange.com/2.3/questions?{query}"


def rows_from(payload: bytes | None, key: str, prefix: str, kind: str) -> list[tuple[str, str, str, int]] | None:
    """(kind, title, link, number) from an API reply; None when it cannot be read. A link elsewhere is dropped."""
    number = "comments" if key == "items" and SITE not in prefix else "view_count"
    link = "html_url" if number == "comments" else "link"
    try:
        rows = [(kind, clean(str(item["title"])), str(item[link]), int(item[number]))
                for item in json.loads(payload.decode("utf-8"))[key]]
    except (AttributeError, KeyError, TypeError, ValueError):
        return None
    safe = [row for row in rows if row[2].startswith(prefix) and not re.search(r"[\s()<>|{}\\]", row[2])]
    return sorted(safe, key=lambda row: row[3], reverse=True)


def collect(day: date, robots: RobotsCache | None = None) -> tuple[list[tuple[str, str, str, int | None]], list[str]]:
    """(rows, names of sources that could not be read)."""
    robots = robots or RobotsCache()
    missed: list[str] = []
    releases: list[tuple[str, str, str, int | None]] = []
    issues: list[list] = []
    questions: list = []

    def allowed(url: str) -> bool:
        if robots.verdict(url) != ALLOW:
            return False
        polite(url)
        return True

    for name, repo in REPOS:
        feed = {"kind": "github-releases", "repo": repo, "url": GITHUB_API.format(repo=repo)}
        entries = read_github_releases(feed)[0] if allowed(feed["url"]) else None
        if entries is None:
            missed.append(f"{name} releases")
        elif entries and entries[0][3] >= (day - timedelta(days=RELEASE_DAYS)).isoformat():
            title, link = entries[0][0], entries[0][1]
            releases.append((f"{name} release", clean(title), link, None))
        url = issue_url(repo, (day - timedelta(days=ISSUE_DAYS)).isoformat())
        found = rows_from(github_get(url, {}) if allowed(url) else None, "items",
                          f"https://github.com/{repo}/issues/", f"{name} issue")
        # The API spells a repository its own way (isaac-sim/IsaacLab); the prefix above is that spelling.
        if found is None:
            missed.append(f"{name} issues")
        else:
            issues.append(found)
    url = question_url(day - timedelta(days=QUESTION_DAYS))
    found = rows_from(http_get(url) if allowed(url) else None, "items",
                      f"https://{SITE}/questions/", "Stack Exchange")
    if found is None:
        missed.append("Stack Exchange")
    else:
        questions = found[:2]
    rows = releases + questions
    for rank in range(ROWS):
        rows += [found[rank] for found in issues if rank < len(found) and len(rows) < ROWS]
    return rows[:ROWS], missed


def render(day: date, rows: list, missed: list[str]) -> str:
    lines = [f"# Hands-on questions, week of {day.isoformat()}", "",
             "Where people building robots got stuck: comments for GitHub issues (opened in the last "
             f"{ISSUE_DAYS} days), views for Robotics Stack Exchange questions ({QUESTION_DAYS} days).", "",
             "| from | title | comments or views |", "|---|---|---|"]
    lines += [f"| {kind} | [{title}]({md_url(link)}) | {'' if number is None else number} |"
              for kind, title, link, number in rows]
    if missed:
        lines += ["", f"Not read this time: {', '.join(missed)}."]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--date", dest="day", default=None)
    parser.add_argument("--out", type=Path, default=ROOT)
    args = parser.parse_args(argv)
    day = date.fromisoformat(args.day) if args.day else datetime.now(timezone.utc).date()
    rows, missed = collect(day)
    if not rows:
        print("[handson] nothing read; the previous list stays")
        return 1
    path = args.out/"radar"/"hands-on.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render(day, rows, missed), encoding="utf-8")
    print(f"[handson] {len(rows)} rows -> {path}; not read: {', '.join(missed) or 'none'}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
