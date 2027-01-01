"""Fetch layer: arXiv API plus Atom/RSS feeds, standard library only.

Design rules:
- every network call is timeout-bounded and failure-tolerant; one dead source must
  never fail the daily run;
- no HTML scraping, only declared machine-readable endpoints;
- output is normalised into `Item` objects so downstream code never sees feed quirks.

One bounded exception, `page_watch` (`fetch_page_watch`): an official, first-party
source that publishes no feed at all (Figure, 1X, Physical Intelligence, Unitree, and
the pages in `standards_watch`) may be read as a page, and only through a self-hosted
Firecrawl listening on a loopback address (127.0.0.1, localhost or ::1), or, for an
entry that says `"fetcher": "static"`, through `pairadar.static_fetch` (see there and
docs/METHODOLOGY.md). The Firecrawl path never requests those pages itself, never follows a redirect off the loopback service,
ignores proxy settings for it, and refuses any other endpoint. Media and research
sources, arXiv and every feed above are unchanged: if a source has a feed, the feed is
what is read. robots.txt is honoured for every watched page. What a page says is
untrusted text: it is reduced to plain text, cut to length and then passes through the
same relevance gate, evidence scoring, deduplication and editorial review as a feed
entry. When the local Firecrawl does not answer, the channel is skipped and recorded as
unavailable; the run goes on.
"""
from __future__ import annotations

import hashlib
import html
import http.client
import json
import os
import re
import time
import urllib.robotparser
import zlib
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta, timezone
from dataclasses import dataclass, field, replace
from email.utils import parsedate_to_datetime
from typing import Any, Iterable

from .config import Config, Item
from . import host_policy, robots_rules, static_extract, static_fetch

USER_AGENT = "physical-ai-radar/1.0 (+https://github.com/noteflowai/physical-ai-radar)"
ATOM = "{http://www.w3.org/2005/Atom}"
# RSS 1.0 (RDF): Nature's journal feeds. Items are siblings of the channel, in their own
# namespace, dated by Dublin Core.
RSS1 = "{http://purl.org/rss/1.0/}"
DC = "{http://purl.org/dc/elements/1.1/}"
CONTENT = "{http://purl.org/rss/1.0/modules/content/}"
# The product token robots.txt rules are matched against (the start of USER_AGENT).
ROBOTS_TOKEN = "physical-ai-radar"
# Two requests to one host are at least this far apart (GitHub serves three release feeds).
HOST_SPACING = 1.0
ARXIV_NS = "{http://arxiv.org/schemas/atom}"
TIMEOUT = 25
# arXiv asks API callers to leave about three seconds between requests; six
# queries fired back to back is exactly the burst that earns a rate-limit reply.
ARXIV_ENDPOINT = "https://export.arxiv.org/api/query"
ARXIV_RSS = "https://rss.arxiv.org/rss"
ARXIV_DELAY = 3.0
# Every category-feed description opens with "arXiv:2609.01234v1 Announce Type: new
# Abstract:". The announce type decides whether the paper is new at all, and the rest
# is boilerplate that would otherwise lead every excerpt in the digest.
_ANNOUNCE = re.compile(r"^\s*arXiv:\S+\s+Announce Type:\s*(\S+)\s*(?:Abstract:\s*)?", re.I)
RETRIES = 2
MAX_INFLATED_BYTES = 32 * 1024 * 1024
# At least arXiv's spacing, so a retry is never the burst that earned the refusal.
RETRY_DELAY = 3.0
MAX_RETRY_AFTER = 30.0
# A 4xx other than these is an answer, not a hiccup: arXiv's 406 comes back the same
# on every attempt, and retrying it only doubled the requests that earned it.
RETRYABLE_STATUS = {408, 425, 429}
# Trade-press feeds ship the whole article as the description -- IEEE Spectrum's run to
# 8,000 characters -- while official blogs send a paragraph or nothing. Scoring every
# keyword in a full article let a "Video Friday" round-up outscore a focused post, and
# stored the article in radar/latest.json. About an arXiv abstract's length is kept.
MAX_SUMMARY_CHARS = 2000
# A Chinese or Japanese character carries about what three English letters do, so the
# same number of characters would hold three times the keywords.
CJK_SUMMARY_CHARS = MAX_SUMMARY_CHARS // 3

_WS = re.compile(r"\s+")
_TAGS = re.compile(r"<[^>]+>")


def clean_text(raw: str | None) -> str:
    """Strip markup, decode entities once and collapse whitespace.

    Tags go first, then entities: decoding first turned an escaped `&lt;details&gt;`
    -- text about a tag -- into a tag, and it was stripped or, worse, published. The
    result is plain text; whatever writes it into Markdown escapes it there.
    """
    if not raw:
        return ""
    text = html.unescape(_TAGS.sub(" ", raw))
    return _WS.sub(" ", text).strip()


def _retry_after(exc: urllib.error.HTTPError) -> float:
    try:
        wait = float((exc.headers or {}).get("Retry-After", ""))
    except (TypeError, ValueError):
        return RETRY_DELAY
    return min(max(wait, RETRY_DELAY), MAX_RETRY_AFTER)


class HostNotRequested(urllib.error.URLError):
    """A request, or a redirect hop, that `host_policy` refuses: it is not sent."""

    def __init__(self, url: str, why: str) -> None:
        super().__init__(f"{why}: not requested")
        self.url, self.why = url, why


class _GuardedRedirect(urllib.request.HTTPRedirectHandler):
    """urllib's own redirect handling, except that a hop `host_policy` refuses is never sent.

    `redirect_request` runs on every hop (301, 302, 303, 307, 308) with the absolute target, before urllib builds the
    next request, so the check cannot be skipped by a longer chain or by a relative `Location`."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: ANN001 - urllib's signature
        for target in dict.fromkeys((newurl, newurl.replace(" ", "%20"))):
            why = host_policy.refusal(target)
            if why:
                fp.close()
                raise HostNotRequested(target, why)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_OPENER = urllib.request.build_opener(_GuardedRedirect)


def _urlopen(request: urllib.request.Request, timeout: float | None = None):
    """What `http_get` opens a URL with: urllib's default opener with the guarded redirect handler."""
    return _OPENER.open(request, timeout=timeout)


def _inflate(body: bytes) -> bytes:
    """A body that starts with the gzip magic, decompressed; any other body unchanged.

    deepmind.google answers some requests with gzip although none was asked for, and the compressed bytes read as a
    broken feed or an unjudgeable robots.txt. A cut or oversized stream, or one with bytes after its end, is a failed reply.
    """
    if not body.startswith(b"\x1f\x8b"):
        return body
    stream = zlib.decompressobj(16 + zlib.MAX_WBITS)
    plain = stream.decompress(body, MAX_INFLATED_BYTES)
    # Bytes left after the first member would be dropped unread, and a robots.txt could lose its Disallow lines.
    if not stream.eof or stream.unused_data:
        raise ValueError("gzip body is cut short, too large or has more after its end")
    return plain


def http_get(url: str, retries: int = RETRIES, report: dict[str, Any] | None = None) -> bytes | None:
    """Fetch a URL, retrying transient failures; never raise into the caller.

    Feeds and the arXiv API both fail intermittently, and a single timeout or
    rate-limit reply used to drop a whole source for the day on first contact.
    `report`, when given, receives the final HTTP `status` (None when no HTTP answer
    came at all): robots.txt handling depends on it. A 2xx answer also puts the URL it
    came from after any redirect (`final_url`) and its media type (`content_type`, None
    when the answer named none) there: a robots.txt is only a robots.txt if that is what
    came back.

    A URL whose host `host_policy` refuses (a switched-off page_watch entry's host, or any host when the policy cannot
    be read) is not requested, and neither is a redirect hop to one: the answer is the same as for no answer at all. The
    policy is asked again before every attempt, a retry after the wait included, so a host switched off while the first
    attempt or the wait was under way is not asked a second time.
    """
    request: urllib.request.Request | None = None
    last: Exception | None = None
    for attempt in range(1, max(1, retries) + 1):
        why = host_policy.refusal(url)
        if why:
            print(f"[fetch] skip {url}: {why}, not requested")
            if report is not None:
                report["status"] = None
            return None
        if request is None:
            # after the policy has answered: a URL the policy refuses (one that cannot be read as an address is one) is
            # answered "no answer" above and never gets here. One that gets here and still cannot be made into a request is
            # the same answer, and is not retried: it will not become readable.
            try:
                request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            except ValueError as exc:
                print(f"[fetch] skip {url}: {exc}")
                if report is not None:
                    report["status"] = None
                return None
        delay = RETRY_DELAY
        try:
            with _urlopen(request, timeout=TIMEOUT) as response:
                if report is not None:
                    report["status"] = getattr(response, "status", 200)
                    report["final_url"] = response.geturl()
                    report["content_type"] = _media_type(response.headers.get("Content-Type"))
                return _inflate(response.read())
        except HostNotRequested as exc:
            # a redirect to a host that is off: the answer will be the same on every retry, so there is no retry
            last = exc
            if report is not None:
                report["status"] = None
            break
        except urllib.error.HTTPError as exc:
            last = exc
            if report is not None:
                # GitHub says "limit reached" with a 403. To whoever reads `status` that is "wait", not "forbidden".
                used_up = exc.code == 403 and exc.headers is not None and exc.headers.get("X-RateLimit-Remaining") == "0"
                report["status"] = 429 if used_up else exc.code
            if 400 <= exc.code < 500 and exc.code not in RETRYABLE_STATUS:
                break
            delay = _retry_after(exc)
        # http.client raises its own family for a garbled status line or a body cut
        # short, and none of it is an OSError; one such reply used to end the whole run.
        except (urllib.error.URLError, http.client.HTTPException, TimeoutError, OSError,
                ValueError, zlib.error) as exc:
            last = exc
            if report is not None:
                report["status"] = None
        if attempt < retries:
            print(f"[fetch] retry {url}: {last}")
            time.sleep(delay)
    print(f"[fetch] skip {url}: {last}")
    return None


def _utc_day(moment: datetime) -> str:
    if moment.tzinfo is not None:
        moment = moment.astimezone(timezone.utc)
    return moment.date().isoformat()


def parse_date(raw: str | None) -> str:
    """Normalise a feed date to its UTC day, YYYY-MM-DD; "" when it cannot be read.

    RFC 822 dates come in many shapes -- named zones such as PST, no seconds, no
    weekday -- and an unreadable one used to become today: a post from August was
    published as fresh news with full recency. An empty date is dropped by prefilter
    instead. Offsets are folded to UTC, the zone every window on the page is stated in.
    """
    candidate = (raw or "").strip()
    if not candidate:
        return ""
    try:
        return _utc_day(datetime.fromisoformat(re.sub(r"Z$", "+00:00", candidate)))
    except ValueError:
        pass
    try:
        return _utc_day(parsedate_to_datetime(candidate))
    except (TypeError, ValueError, IndexError):
        pass
    match = re.search(r"(\d{4})-(\d{2})-(\d{2})", candidate)
    if match:
        try:
            return date(*map(int, match.groups())).isoformat()
        except ValueError:
            return ""
    return ""


_ARXIV_ID = re.compile(r"(\d{4}\.\d{4,5})(?:v\d+)?$")


def arxiv_identity(link: str) -> tuple[str, str]:
    """(versionless id, canonical abstract URL) for an arXiv link.

    The API reports `http://arxiv.org/abs/2609.01234v1`, the category feeds
    `https://arxiv.org/abs/2609.01234`. Both paths now name a paper the same way, so
    its id and link are stable whichever one answered that day.
    """
    tail = link.rstrip("/").split("/")[-1]
    match = _ARXIV_ID.search(tail)
    short_id = match.group(1) if match else tail
    return short_id, f"https://arxiv.org/abs/{short_id}"


def fetch_arxiv(config: Config, reference: date | None = None,
                report: "FetchReport | None" = None) -> tuple[list[Item], bool]:
    """Query the arXiv Atom API for each configured search string.

    Returns the items and whether any query answered, so a total arXiv outage is
    reported rather than looking like a quiet day. When the category feeds stand in
    for the API, `report.fallback` says so: the day is served, but the API is down.

    The cutoff counts back from `reference`, the day being generated, so a rerun of
    an earlier day looks at that day's papers rather than today's.
    """
    cfg = config.sources.get("arxiv", {})
    if not cfg.get("enabled", False):
        return [], True
    per_query = max(1, int(cfg.get("max_results", 60)) // max(1, len(cfg.get("queries", []))))
    reference = reference or datetime.now(timezone.utc).date()
    cutoff = reference - timedelta(days=int(cfg.get("lookback_days", 3)))
    items: list[Item] = []
    failures = 0
    for index, query in enumerate(cfg.get("queries", [])):
        if index:
            time.sleep(ARXIV_DELAY)
        params = urllib.parse.urlencode(
            {
                "search_query": query,
                "sortBy": "submittedDate",
                "sortOrder": "descending",
                "max_results": per_query,
            }
        )
        payload = http_get(f"{ARXIV_ENDPOINT}?{params}")
        if not payload:
            failures += 1
            continue
        try:
            root = ET.fromstring(payload)
        except ET.ParseError as exc:
            # A rate-limit or maintenance page comes back as HTML with a 200; it is
            # no answer, and counting it as one kept the category feeds from taking over.
            print(f"[fetch] arxiv parse error: {exc}")
            failures += 1
            continue
        # The API reports a bad query as an entry whose id is .../api/errors#...,
        # and a query sorted by submission date always has recent papers: an empty
        # or error-only reply is a failure, not a quiet day.
        entries = [entry for entry in root.findall(f"{ATOM}entry")
                   if "/abs/" in (entry.findtext(f"{ATOM}id") or "")]
        if not entries:
            print(f"[fetch] arxiv: query {index + 1} returned no papers")
            failures += 1
            continue
        for entry in entries:
            arxiv_id = clean_text(entry.findtext(f"{ATOM}id"))
            title = clean_text(entry.findtext(f"{ATOM}title"))
            summary = clean_text(entry.findtext(f"{ATOM}summary"))
            published = parse_date(entry.findtext(f"{ATOM}published"))
            if not title or not arxiv_id or not published:
                continue
            if date.fromisoformat(published) < cutoff:
                continue
            short_id, link = arxiv_identity(arxiv_id)
            items.append(
                Item(
                    id=f"arxiv:{short_id}",
                    title=title,
                    url=link,
                    publisher=f"arXiv {short_id}",
                    source_id="arxiv",
                    evidence=cfg.get("evidence", "R"),
                    published=published,
                    summary=summary,
                    # Every configured query is scoped to cat:cs.RO.
                    topical=True,
                )
            )
    queries = len(cfg.get("queries", []))
    if failures:
        print(f"[fetch] arxiv: {failures}/{queries} queries unanswered")
    if queries and failures == queries:
        # The keyword API is gone from this host's point of view. Category feeds carry
        # no query, so precision now comes from the lane keywords downstream, which
        # already require a hit before anything is picked.
        rss_items, rss_answered = fetch_arxiv_rss(cfg, cutoff)
        if rss_answered:
            # A feed that answers with nothing is arXiv being closed, not arXiv being
            # broken: it declares skipDays for Saturday and Sunday. Reporting a weekend
            # as a failed source would make health.py cry outage every week.
            print(f"[fetch] arxiv: {len(rss_items)} items from the category feeds instead")
            if report is not None:
                report.fallback.append("arxiv")
            return rss_items, True
    return items, failures < queries


def fetch_arxiv_rss(cfg: dict, cutoff: date) -> tuple[list[Item], bool]:
    """Read the arXiv category RSS feeds, used when the Atom API answers nothing.

    Returns the items and whether any feed answered at all, because an empty feed on a
    Saturday is a closed archive rather than a broken source.
    """
    items: dict[str, Item] = {}
    answered = False
    topical = set(cfg.get("rss_topical", ["cs.RO"]))
    for index, category in enumerate(cfg.get("rss_categories", [])):
        if index:
            time.sleep(ARXIV_DELAY)
        payload = http_get(f"{ARXIV_RSS}/{category}")
        if not payload:
            continue
        try:
            root = ET.fromstring(payload)
        except ET.ParseError as exc:
            print(f"[fetch] arxiv rss parse error ({category}): {exc}")
            continue
        answered = True
        channel_date = root.findtext("./channel/pubDate")
        for entry in root.findall(".//item"):
            link = clean_text(entry.findtext("link"))
            title = clean_text(entry.findtext("title"))
            summary = clean_text(entry.findtext("description"))
            announce = clean_text(entry.findtext(f"{ARXIV_NS}announce_type"))
            match = _ANNOUNCE.match(summary)
            if match:
                announce = announce or match.group(1)
                summary = summary[match.end():]
            # "replace" and "replace-cross" re-announce a revised version of an old
            # paper. The API path never saw them, because it reads the first-version
            # date; here they would carry today's date and pass as news.
            if announce.lower().startswith("replace"):
                continue
            # Items may carry no date of their own; the channel speaks for the
            # announcement day.
            published = parse_date(entry.findtext("pubDate")) or parse_date(channel_date)
            if not title or not link or not published:
                continue
            if date.fromisoformat(published) < cutoff:
                continue
            short_id, link = arxiv_identity(link)
            if short_id in items:
                # A cross-list arrives once per category; it is on-topic if any of
                # them is a Physical AI category.
                items[short_id].topical = items[short_id].topical or category in topical
                continue
            items[short_id] = Item(
                id=f"arxiv:{short_id}",
                title=title,
                url=link,
                publisher=f"arXiv {short_id}",
                source_id="arxiv",
                evidence=cfg.get("evidence", "R"),
                published=published,
                summary=summary,
                # cs.AI and cs.LG carry far more chatbots than robots; papers from
                # those listings have to name an anchor term to count as on-topic.
                topical=category in topical,
            )
    return list(items.values()), answered


def link_digest(link: str) -> str:
    """Stable short id for a feed entry.

    Python randomises str.hash per process, so hashing the link with the builtin
    produced a different id on every run: the same article could never be
    recognised across days, and radar/latest.json churned even when nothing
    changed. sha1 here is an identity, not a security boundary.
    """
    return hashlib.sha1(link.encode("utf-8")).hexdigest()[:12]


def _feed_entries(root: ET.Element) -> Iterable[tuple[str, str, str, str]]:
    """Yield (title, url, summary, date) for Atom, RSS 2.0 or RSS 1.0 (RDF) documents."""
    rdf_items = root.findall(f"{RSS1}item")
    if rdf_items:
        for item in rdf_items:
            summary = item.findtext(f"{RSS1}description") or item.findtext(f"{CONTENT}encoded") or ""
            yield (
                clean_text(item.findtext(f"{RSS1}title") or item.findtext(f"{DC}title")),
                clean_text(item.findtext(f"{RSS1}link")),
                clean_text(summary),
                parse_date(item.findtext(f"{DC}date")),
            )
        return
    entries = root.findall(f"{ATOM}entry")
    if entries:
        for entry in entries:
            link = ""
            for candidate in entry.findall(f"{ATOM}link"):
                rel = candidate.get("rel", "alternate")
                if rel == "alternate":
                    link = candidate.get("href", "")
                    break
            summary = entry.findtext(f"{ATOM}summary") or entry.findtext(f"{ATOM}content") or ""
            published = entry.findtext(f"{ATOM}published") or entry.findtext(f"{ATOM}updated")
            yield (
                clean_text(entry.findtext(f"{ATOM}title")),
                link,
                clean_text(summary),
                parse_date(published),
            )
        return
    for item in root.findall(".//item"):
        summary = item.findtext("description") or ""
        yield (
            clean_text(item.findtext("title")),
            clean_text(item.findtext("link")),
            clean_text(summary),
            parse_date(item.findtext("pubDate")),
        )


_LAST_REQUEST: dict[str, float] = {}


def polite(url: str) -> None:
    """Leave HOST_SPACING seconds between two requests to the same host."""
    host = urllib.parse.urlsplit(url).netloc.lower()
    wait = _LAST_REQUEST.get(host, -HOST_SPACING) + HOST_SPACING - time.monotonic()
    if wait > 0:
        time.sleep(wait)
    _LAST_REQUEST[host] = time.monotonic()


ALLOW, DISALLOW, FORBIDDEN, UNREACHABLE = "allow", "disallowed", "forbidden", "unreachable"
UNSUPPORTED_URL = "unsupported-url"     # this URL cannot be judged against any rules (an invalid percent escape in it)
# The 4xx answers to a robots.txt request that are not "there are no rules": the host is forbidden (401, 403) or
# asked us to wait (429). `RobotsCache.verdict` (the feeds) spells out the same three; `_robots_allows` (the pages)
# uses this tuple. A test pins the two paths to the same outcome for every status.
ROBOTS_REFUSED_4XX = (401, 403, 429)
# Why a host is `unreachable`: `robots_detail`, beside `robots_reasons` and never instead of it. `no-answer`: no HTTP answer
# at all; `http-429` and `http-5xx`: the host asked us to wait or failed; `not-robots-txt`: a 2xx answer that is not the host's
# robots.txt (an HTML page, another address, a content type other than text/plain); `unjudgeable`: a 2xx robots.txt that
# cannot be judged completely (not UTF-8, too long, too many or too long rules, an invalid escape in a rule); `other`:
# anything else that is not a file (a 3xx or 1xx status, a 2xx without a body).
ROBOTS_DETAILS = ("no-answer", "http-429", "http-5xx", "not-robots-txt", "unjudgeable", "other")


def _media_type(value: Any) -> str | None:
    """The media type of a Content-Type value, lower-cased and without parameters; None when there is none.
    A value that is not text is returned as "?" so that it never matches anything."""
    if value is None:
        return None
    if not isinstance(value, str):
        return "?"
    return value.split(";", 1)[0].strip().lower()


def _is_robots_reply(origin: str, final_url: Any, content_type: Any) -> bool:
    """Whether a 2xx answer to the request for `origin`/robots.txt is the robots.txt itself, and not a login page, a
    challenge or the page a redirect led to. The URL it came from, after any redirect, must be the same origin's
    `/robots.txt`; a different path or host is not (RFC 9309 allows redirects, but what they lead to is only a robots.txt
    when it is at that address). The media type must be `text/plain` or absent; `text/html`, or anything else, is not.
    An address that cannot be parsed, or any other failure to read the identity, is "not confirmed": False, never raised."""
    try:
        if not isinstance(final_url, str):
            return False
        parts = urllib.parse.urlsplit(final_url)
        return (f"{parts.scheme}://{parts.netloc}".lower() == origin and parts.path == "/robots.txt"
                and content_type in (None, "text/plain"))
    except Exception:  # noqa: BLE001 -- urlsplit raises ValueError for `https://[bad/...`; whatever else fails is the same answer
        return False


_HTML_MARKS = ("<html", "<!doctype", "<head", "<body")


def _looks_like_html(body: bytes | str) -> bool:
    """Whether a body is an HTML page and not a robots.txt, whatever its Content-Type says (or does not say): after a byte
    order mark and leading white space it starts with `<`, or it contains an HTML marker in any case. A page a site answers
    in place of a missing robots.txt, or a login page, is not a robots.txt; an empty file is."""
    text = body.decode("utf-8", "replace") if isinstance(body, (bytes, bytearray)) else body
    text = text.lstrip("\ufeff \t\r\n\f\v")
    if text.startswith("<"):
        return True
    lowered = text.lower()
    return any(mark in lowered for mark in _HTML_MARKS)


def _robots_get(url: str) -> tuple[int | None, bytes | None, dict[str, Any]]:
    """(status, body, where the answer came from): `{"url": final URL, "content_type": media type or None}`. A reader that
    reported no final URL (a replacement `http_get` in a test) is taken to have been answered at the URL it asked."""
    report: dict[str, Any] = {}
    body = http_get(url, report=report)
    return (report.get("status", 200 if body is not None else None), body,
            {"url": report.get("final_url", url), "content_type": report.get("content_type")})


class RobotsCache:
    """robots.txt, read once per host per run, for every feed and signal endpoint.

    The outcome follows RFC 9309 section 2.3.1:
    - 2xx: the rules decide, read by `robots_rules` (groups merged, `*` and a final `$` in a rule, the longest match
      wins): a rule that names this agent or `*` and disallows the URL keeps it from being requested (the Science
      Robotics eTOC is under `/action/`; github.com disallows `/*.atom$`, which `urllib.robotparser` cannot read).
      A file that cannot be judged completely (not UTF-8, longer than `MAX_ROBOTS_CHARS`, too many or too long rules,
      an invalid percent-escape in a rule) is not cut or guessed: the host is `unreachable`;
    - 401 or 403: everything on the host is `forbidden`;
    - any other 4xx (404, 410...): there are no rules, everything is allowed;
    - 5xx, 429 after its retry, no HTTP answer at all, or anything else that cannot be classified: the host is
      `unreachable` and nothing on it is requested this run.
    `verdict()` returns `allow` or the reason a URL is refused (`disallowed` by a rule,
    `forbidden`, `unreachable`). Every refused feed is `robots_skipped` with its reason,
    never `failed`: the source-repair job cannot fix a robots.txt (01's decision,
    2026-10-25); `pairadar.health` reports the reasons on their own.
    `getter(url) -> (status, body)` is injectable for tests.
    """

    def __init__(self, getter=None, store: Any = None):
        self.getter = getter or _robots_get
        self.hosts: dict[str, Any] = {}
        # Why a host is `unreachable` (one of ROBOTS_DETAILS), for the hosts that are; it decides nothing.
        self.details: dict[str, str] = {}
        # What the reader before `robots_rules` (urllib.robotparser) made of each 2xx file, only to say which refusals are
        # new (`previously_allowed`). Transitional: it decides nothing and goes once the first runs have been read back.
        self.legacy: dict[str, urllib.robotparser.RobotFileParser] = {}
        self.store = store                  # a RobotsStore: the files read are kept there (record_text), nothing else

    def previously_allowed(self, url: str) -> bool:
        """True when the reader before `robots_rules` would have let this URL through (the file was read, and its rules
        allowed it). Only a file that was read can differ between the two readers; any other answer is False."""
        parts = urllib.parse.urlsplit(url)
        parser = self.legacy.get(f"{parts.scheme}://{parts.netloc}".lower())
        return parser is not None and parser.can_fetch(ROBOTS_TOKEN, url)

    def detail(self, url: str) -> str | None:
        """Why the host of this URL is `unreachable` (one of ROBOTS_DETAILS); None for any other verdict or a host not asked."""
        parts = urllib.parse.urlsplit(url)
        return self.details.get(f"{parts.scheme}://{parts.netloc}".lower())

    def verdict(self, url: str) -> str:
        parts = urllib.parse.urlsplit(url)
        origin = f"{parts.scheme}://{parts.netloc}".lower()
        if origin not in self.hosts:
            polite(origin)
            answer = self.getter(origin + "/robots.txt")
            status, body = answer[0], answer[1]
            # Where the answer came from (see `_robots_get`). A replacement getter that says nothing about it (a test) gets
            # no such check; the default getter always says.
            where = answer[2] if len(answer) > 2 else None
            if status is not None and 200 <= status < 300 and body is not None:
                legacy = urllib.robotparser.RobotFileParser()
                legacy.parse(body[:MAX_ROBOTS_CHARS].decode("utf-8", "replace").splitlines())
                self.legacy[origin] = legacy
                if _looks_like_html(body) or (where is not None
                                              and not _is_robots_reply(origin, where.get("url"), where.get("content_type"))):
                    # A login page, a challenge or the page a redirect led to is not a robots.txt: it says nothing about
                    # what is allowed, so nothing on the host is requested, and the body is not kept as one
                    print(f"[fetch] robots.txt for {origin} answered {status} but not as a robots.txt: host not requested this run")
                    self.hosts[origin] = UNREACHABLE
                    self.details[origin] = "not-robots-txt"
                else:
                    if self.store is not None:
                        self.store.record_text(origin, body)
                    try:
                        if len(body) > MAX_ROBOTS_CHARS:
                            raise robots_rules.RobotsUnsupported("file too large")
                        self.hosts[origin] = robots_rules.parse(body.decode("utf-8"), ROBOTS_TOKEN)
                    except (UnicodeDecodeError, robots_rules.RobotsUnsupported) as error:
                        print(f"[fetch] robots.txt for {origin} cannot be judged completely ({error}): host not requested this run")
                        self.hosts[origin] = UNREACHABLE
                        self.details[origin] = "unjudgeable"
            elif status in (401, 403):
                print(f"[fetch] robots.txt for {origin} answered {status}: host forbidden")
                self.hosts[origin] = FORBIDDEN
            elif status is not None and 400 <= status < 500 and status != 429:
                self.hosts[origin] = ALLOW
            else:
                print(f"[fetch] robots.txt for {origin} unreachable ({status}): host not requested this run")
                self.hosts[origin] = UNREACHABLE
                self.details[origin] = ("no-answer" if status is None else "http-429" if status == 429
                                        else "http-5xx" if 500 <= status < 600 else "other")
        rule = self.hosts[origin]
        if isinstance(rule, str):
            return rule
        try:
            return ALLOW if rule.allowed(url) else DISALLOW
        except robots_rules.RobotsUnsupported:
            # A URL the matcher cannot judge (a `%` that is not an escape): this URL is refused, nothing else on the host is
            return UNSUPPORTED_URL

    def allows(self, url: str) -> bool:
        return self.verdict(url) == ALLOW


def _on_topic(title: str, summary: str, feed: dict[str, Any], config: Config) -> bool:
    """The feed's own `keywords`, else (with `require_anchor`) the taxonomy anchors."""
    from .distill import count_terms  # distill imports this module
    terms = feed.get("keywords") or config.taxonomy.get("anchors", [])
    return count_terms(f"{title}. {summary}", terms) > 0


def enabled_feeds(sources: dict[str, Any]) -> list[dict[str, Any]]:
    """The feeds the radar reads: the ones whose `enabled` is true or absent.

    Anything else, including a spelling such as "false", 0 or null, switches the feed off: a feed that is meant to be off
    must not be read because its switch was mistyped. A disabled feed stays in `data/sources.json` with a
    `disabled_reason`; it is not requested, not asked about in robots.txt, and not reported as attempted or failed."""
    return [feed for feed in sources.get("feeds", []) if feed.get("enabled", True) is True]


GITHUB_RELEASES = "github-releases"       # a feed's `kind`: the newest releases of `repo`, read from the GitHub API
GITHUB_API = "https://api.github.com/repos/{repo}/releases?per_page=1"
_GITHUB_REPO = re.compile(r"^[A-Za-z0-9_.-]{1,100}/[A-Za-z0-9_.-]{1,100}$")
MAX_API_BYTES = 1_000_000
MAX_RELEASES_KEPT = 30            # the request asks for one; of a longer reply the first of these are kept, all are checked
# Why a GitHub release read gave nothing: the fixed codes of `FetchReport.failed_reasons`. `moved` is an answer of 301, 302,
# 307 or 308 (the repository was renamed or moved): it is never followed, the configuration needs the new owner/repo.
GITHUB_FAILURES = ("moved", "rate-limited", "forbidden", "not-found", "unavailable", "bad-reply", "bad-config")
_NOT_A_NAME = (".", "..")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None


def github_get(url: str, report: dict[str, Any], max_bytes: int = MAX_API_BYTES) -> bytes | None:
    """One read of `url` with the radar's User-Agent: one attempt, no redirect followed, at most MAX_API_BYTES. `report`
    gets the HTTP `status` (None when there was no HTTP answer) and, for a 2xx answer, nothing else is trusted here."""
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.build_opener(_NoRedirect).open(request, timeout=TIMEOUT) as response:
            report["status"] = getattr(response, "status", 200)
            body = response.read(max_bytes + 1)
    except urllib.error.HTTPError as exc:
        report["status"] = exc.code
        # GitHub answers 403 both for a rate limit and for a refusal: the headers say which. A primary limit has
        # X-RateLimit-Remaining 0; a secondary one carries Retry-After.
        headers = exc.headers if exc.headers is not None else {}
        report["rate_limited"] = (str(headers.get("X-RateLimit-Remaining", "")).strip() == "0"
                                  or headers.get("Retry-After") is not None)
        exc.close()                       # the error holds the connection open until it is closed
        return None
    except (urllib.error.URLError, http.client.HTTPException, TimeoutError, OSError, ValueError):
        report["status"] = None
        return None
    if len(body) > max_bytes:
        report["status"] = None
        report["too_large"] = True
        return None
    return body


def _github_failure(status: int | None, report: dict[str, Any]) -> str:
    if status in (301, 302, 307, 308):
        return "moved"
    if status == 429:
        return "rate-limited"
    if status == 403:
        return "rate-limited" if report.get("rate_limited") else "forbidden"
    if status == 404:
        return "not-found"
    if report.get("too_large"):
        return "bad-reply"
    return "unavailable"


def _no_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    """json.loads takes the last of two equal keys; a reply that says `"draft": true` and `"draft": false` has no meaning."""
    out: dict[str, Any] = {}
    for key, value in pairs:
        if key in out:
            raise ValueError(f"duplicate key {key!r}")
        out[key] = value
    return out


def _release_link_ok(link: str, repo: str, tag: str) -> bool:
    """Whether `link` is the release page of `tag` in `repo` itself: https://github.com/OWNER/REPO/releases/tag/TAG, with
    OWNER/REPO the configured repository (case aside), TAG the release's own tag (percent-encoded or not), no query,
    fragment, userinfo, port, empty or dot segment, and nothing that a browser would read differently from this check."""
    if not link.isascii() or "\\" in link or any(ord(char) <= 32 or ord(char) == 127 for char in link):
        return False
    parts = urllib.parse.urlsplit(link)
    if parts.scheme != "https" or parts.netloc != "github.com" or parts.query or parts.fragment or ";" in parts.path:
        return False
    segments = parts.path.split("/")
    if len(segments) < 6 or segments[0] != "" or segments[3] != "releases" or segments[4] != "tag":
        return False
    if f"{segments[1]}/{segments[2]}".lower() != repo.lower():
        return False
    rest = "/".join(segments[5:])
    try:
        # strict: the default replaces bytes that are not UTF-8 with U+FFFD, and `%FF` would then pass as the tag "\ufffd"
        return urllib.parse.unquote(rest, errors="strict") == tag
    except UnicodeDecodeError:
        return False


def _release_entry(release: dict[str, Any], repo: str) -> tuple[str, str, str, str] | None:
    """(title, link, summary, day) of one release; None for a draft; ValueError for anything that is not a release of `repo`.

    The fields used are checked, not defaulted: `draft` must be true or false; a release that is published needs a tag, the
    link of its own release page and a time with an offset. A reply that lacks them, or contradicts itself (a link that is
    another repository's page, another tag's, or leaves the repository by a dot segment), is a bad reply: it is not read
    as "no release" and not published."""
    draft = release.get("draft")
    if not isinstance(draft, bool):
        raise ValueError("draft is not true or false")
    if draft:
        return None
    tag, link, published = release.get("tag_name"), release.get("html_url"), release.get("published_at")
    if not isinstance(tag, str) or not tag.strip() or tag != tag.strip() or len(tag) > 255 or not tag.isprintable():
        raise ValueError("no usable tag_name")
    if any(piece in ("", ".", "..") for piece in tag.split("/")):
        raise ValueError("tag_name has an empty or dot segment")
    if not isinstance(link, str) or not _release_link_ok(link, repo, tag):
        raise ValueError("html_url is not this repository's release page for the tag")
    if not isinstance(published, str):
        raise ValueError("no published_at")
    moment = datetime.fromisoformat(re.sub(r"Z$", "+00:00", published.strip()))
    if moment.tzinfo is None or not 2000 <= moment.year <= 2100:
        raise ValueError("published_at has no offset or is not a plausible date")
    day = _utc_day(moment)                 # OverflowError at the edge of the range: the caller turns it into a bad reply
    name = release.get("name")
    title = clean_text(name if isinstance(name, str) and name.strip() else tag)[:MAX_TITLE_CHARS]
    if not title:
        raise ValueError("no title")
    if release.get("prerelease") is True:
        title += " (pre-release)"
    return title, link, "", day


def parse_github_releases(payload: bytes, repo: str) -> list[tuple[str, str, str, str]] | None:
    """(title, link, summary, published day) per release, newest first; None when the reply is a bad reply.

    Only the tag, the name, the link and the time of a release are kept; the notes are never read into an item. A draft
    is skipped. An empty list is an answer: the repository has no release yet. Everything else that is not a list of
    well-formed releases of `repo` (see `_release_entry`; every entry is checked, the first `MAX_RELEASES_KEPT` are kept), or
    that has a key twice anywhere, is None: it is never turned
    into "no release" and never raises."""
    try:
        data = json.loads(payload.decode("utf-8"), object_pairs_hook=_no_duplicate_keys)
    except (UnicodeDecodeError, ValueError, RecursionError):
        return None
    if not isinstance(data, list) or not all(isinstance(release, dict) for release in data):
        return None
    out: list[tuple[str, str, str, str]] = []
    for position, release in enumerate(data):       # every entry is checked; only the cap below limits what is kept
        try:
            entry = _release_entry(release, repo)
        except (ValueError, OverflowError):
            return None
        if entry is not None and position < MAX_RELEASES_KEPT:
            out.append(entry)
    return sorted(out, key=lambda entry: entry[3], reverse=True)


def github_config_problem(feed: dict[str, Any]) -> str | None:
    """Why a `github-releases` feed cannot be read as configured, or None. Decided from the configuration alone, before
    robots.txt, spacing or the API are touched: `repo` is OWNER/NAME (no dot-only name), and `url` is exactly the API address
    built from it (https, api.github.com, /repos/OWNER/NAME/releases, per_page=1)."""
    repo = feed.get("repo")
    if feed.get("kind") != GITHUB_RELEASES or not isinstance(repo, str) or not _GITHUB_REPO.fullmatch(repo):
        return "bad-config"
    if any(piece in _NOT_A_NAME for piece in repo.split("/")) or feed.get("url") != GITHUB_API.format(repo=repo):
        return "bad-config"
    return None


def read_github_releases(feed: dict[str, Any]) -> tuple[list[tuple[str, str, str, str]] | None, str]:
    """The releases of a `github-releases` feed, or (None, the fixed reason code). The address is built from `repo`; a feed
    whose `url` is anything else is `bad-config` and nothing is requested."""
    problem = github_config_problem(feed)
    if problem:
        return None, problem
    report: dict[str, Any] = {}
    payload = github_get(feed["url"], report)
    if payload is None:
        return None, _github_failure(report.get("status"), report)
    entries = parse_github_releases(payload, feed["repo"])
    return (entries, "") if entries is not None else (None, "bad-reply")


HF_MODELS = "huggingface-models"    # a feed's `kind`: new robotics models of the listed Hugging Face organisations
HF_HOME = "https://huggingface.co"
HF_API = HF_HOME + "/api/models?author={author}&sort=createdAt&direction=-1&limit=30&full=true"
HF_DATASETS = "huggingface-datasets"    # a feed's `kind`: new robotics datasets of the same organisations
HF_DATASETS_API = (HF_HOME + "/api/datasets?author={author}&filter=task_categories:robotics"
                   "&sort=createdAt&direction=-1&limit=30&full=true")
_HF_SCRATCH_NAME = re.compile(r"(?i)(?:^|[-_.])(?:test|testing|debug|dummy|tmp|temp|eval)(?=$|[-_.0-9])")
MAX_HF_BYTES = 8_000_000            # `full=true` lists every file of every model
_HF_NAME = re.compile(r"[A-Za-z0-9_.-]{1,96}")
_HF_QUANTIZED = re.compile(r"(?i)gguf|awq|gptq|onnx|mlx|int[48]|fp[48]|[2-8]bit|w\da\d|quant")


def hf_config_problem(feed: dict[str, Any]) -> str | None:
    """Why a `huggingface-models` or `huggingface-datasets` feed cannot be read as configured, or None."""
    authors = feed.get("authors")
    what = "datasets" if feed.get("kind") == HF_DATASETS else "models"
    if feed.get("url") != f"{HF_HOME}/api/{what}" or not isinstance(authors, list) or not authors:
        return "bad-config"
    if not all(isinstance(name, str) and _HF_NAME.fullmatch(name) and name.strip(".") for name in authors):
        return "bad-config"
    return None


def parse_hf_models(payload: bytes, author: str) -> list[tuple[str, str, str, str]] | None:
    """(title, link, summary, day) per family of new robotics models; None when the reply is not a model list.

    Kept: public models tagged `robotics` that have a model card; quantised copies are left out. Models whose names start
    with the same word and were created on the same day are one family and give one item. The day is the day the
    repository was created, which need not be the day it was made public. The card is not read, so nothing the authors
    claim about their model gets into the item.
    """
    try:
        data = json.loads(payload.decode("utf-8"))
    except (UnicodeDecodeError, ValueError, RecursionError):
        return None
    if not isinstance(data, list) or not all(isinstance(model, dict) for model in data):
        return None
    families: dict[tuple[str, str], list[tuple[str, list[str]]]] = {}
    for model in data:
        ident, tags, created = model.get("id"), model.get("tags"), model.get("createdAt")
        if not (isinstance(ident, str) and isinstance(tags, list) and isinstance(created, str)):
            continue
        owner, _, name = ident.partition("/")
        files = [entry.get("rfilename") for entry in model.get("siblings") or [] if isinstance(entry, dict)]
        if (owner != author or not _HF_NAME.fullmatch(name) or model.get("private") is not False
                or "robotics" not in tags or "README.md" not in files or _HF_QUANTIZED.search(name)):
            continue
        day = parse_date(created)
        if day:
            words = [str(tag) for tag in tags if re.fullmatch(r"[A-Za-z0-9 _.-]{2,40}", str(tag))]
            families.setdefault((day, re.split(r"[-_]", name)[0].lower()), []).append((name, words))
    out = []
    for (day, _), members in families.items():
        name, tags = min(members, key=lambda member: (len(member[0]), member[0]))
        more = f" (+{len(members) - 1} more)" if len(members) > 1 else ""
        title = f"{author} model on Hugging Face: {name}{more}"
        summary = f"Model repository created by {author} on {day}. Tags: {', '.join(tags[:10])}."
        out.append((title, f"{HF_HOME}/{author}/{name}", summary, day))
    return sorted(out, key=lambda entry: entry[3], reverse=True)


_CARD_TAIL = "See the full description on the dataset page"


def _intro(text: str, limit: int = 240) -> str:
    """The first sentence-like line of a README or card, as plain text; "" when there is none worth quoting.

    Card dumps are full of things that are not the author speaking: front matter, comments, code, HTML, tables,
    quotes and the host's own "see the full description" tail. A line that is not clearly prose is passed over.
    """
    if _CARD_TAIL in text:
        # The host cut the card: what stands right before its notice is a stub, not a sentence.
        text = text.split(_CARD_TAIL, 1)[0].rsplit("\n", 1)[0]
    text = re.sub(r"\A\s*---\s*\n.*?\n---\s*(?:\n|\Z)", "", text, flags=re.S)
    text = re.sub(r"<!--.*?(?:-->|\Z)", " ", text, flags=re.S)
    text = re.sub(r"^\s*(```|~~~).*?(?:^\s*\1\s*$|\Z)", "", text, flags=re.S | re.M)
    text = re.sub(r"<[A-Za-z/][^<>]*>", " ", text)
    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith(("#", "|", "---", "!", "<", "[!", "- ", "* ", ">", "{", "}", '"')) or '="' in line:
            continue
        line = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", line)
        line = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", line)
        line = " ".join(line.replace("**", "").replace("`", "").split())
        prose = len(line.split()) >= 8 or len(re.findall(r"[\u3040-\u30ff\u4e00-\u9fff]", line)) >= 12
        if len(line) >= 40 and prose:
            return line if len(line) <= limit else line[:limit].rsplit(" ", 1)[0] + " …"
    return ""


def parse_hf_datasets(payload: bytes, author: str) -> list[tuple[str, str, str, str]] | None:
    """(title, link, summary, day) per family of new robotics datasets; None when the reply is not a dataset list.

    Kept: public datasets tagged for the robotics task with a card somebody wrote. Left out: the card LeRobot generates
    by itself, datasets that declare fewer than 1,000 rows, and names that say test, debug, dummy, tmp or eval. Families
    are made as for models (same first word, same day), so a batch of per-task uploads gives one item. The card decides
    only whether there is one; nothing it claims gets into the item.
    """
    try:
        data = json.loads(payload.decode("utf-8"))
    except (UnicodeDecodeError, ValueError, RecursionError):
        return None
    if not isinstance(data, list) or not all(isinstance(dataset, dict) for dataset in data):
        return None
    families: dict[tuple[str, str], list[tuple[str, list[str]]]] = {}
    for dataset in data:
        ident, tags, created = dataset.get("id"), dataset.get("tags"), dataset.get("createdAt")
        if not (isinstance(ident, str) and isinstance(tags, list) and isinstance(created, str)):
            continue
        owner, _, name = ident.partition("/")
        card = " ".join(str(dataset.get("description") or "").split())
        if (owner != author or not _HF_NAME.fullmatch(name) or dataset.get("private") is not False
                or dataset.get("disabled") or "task_categories:robotics" not in tags
                or "size_categories:n<1K" in tags or _HF_SCRATCH_NAME.search(name)
                or not card or card.startswith("This dataset was created using")):
            continue
        day = parse_date(created)
        if day:
            words = [str(tag) for tag in tags if re.fullmatch(r"[A-Za-z0-9 _.-]{2,40}", str(tag))]
            intro = _intro(str(dataset.get("description") or ""))
            families.setdefault((day, re.split(r"[-_]", name)[0].lower()), []).append((name, words, intro))
    out = []
    for (day, _), members in families.items():
        name, tags, intro = min(members, key=lambda member: (len(member[0]), member[0]))
        more = f" (+{len(members) - 1} more)" if len(members) > 1 else ""
        title = f"{author} dataset on Hugging Face: {name}{more}"
        said = f" The authors describe it: {intro}" if intro else ""
        summary = f"Robotics dataset repository created by {author} on {day}.{said} Tags: {', '.join(tags[:10])}."
        out.append((title, f"{HF_HOME}/datasets/{author}/{name}", summary, day))
    return sorted(out, key=lambda entry: entry[3], reverse=True)


def read_hf_models(feed: dict[str, Any]) -> list[tuple[str, str, str, str]] | None:
    """The families (of models, or of datasets) of every listed organisation; None when not one of them could be read."""
    datasets = feed.get("kind") == HF_DATASETS
    what = "datasets" if datasets else "models"
    entries: list[tuple[str, str, str, str]] = []
    unread: list[str] = []
    for author in feed["authors"]:
        url = (HF_DATASETS_API if datasets else HF_API).format(author=author)
        polite(url)
        payload = github_get(url, {}, MAX_HF_BYTES)     # one attempt, no redirect followed, bounded
        try:
            parse = parse_hf_datasets if datasets else parse_hf_models
            found = None if payload is None else parse(_inflate(payload), author)
        except (ValueError, zlib.error):
            found = None
        if found is None:
            unread.append(author)
        else:
            entries += found
    if unread:
        print(f"[fetch] hugging face {what} not read for: {', '.join(unread)}")
    return None if len(unread) == len(feed["authors"]) else entries


GITHUB_ACCOUNTS = "github-accounts"   # a feed's `kind`: new repositories of the listed companies' GitHub accounts
GITHUB_REPOS = "https://api.github.com/users/{name}/repos?sort=created&direction=desc&per_page=10&type=owner"
NEW_REPO_DAYS = 45                  # older repositories are not asked for their README; the radar keeps 30 days


def github_accounts_problem(feed: dict[str, Any]) -> str | None:
    """Why a `github-accounts` feed cannot be read as configured, or None."""
    accounts = feed.get("accounts")
    if feed.get("url") != "https://api.github.com/users" or not isinstance(accounts, list) or not accounts:
        return "bad-config"
    for account in accounts:
        name = account.get("name") if isinstance(account, dict) else None
        if not isinstance(name, str) or not _HF_NAME.fullmatch(name) or not name.strip("."):
            return "bad-config"
    return None


def parse_new_repos(payload: bytes, name: str, since: str) -> list[tuple[str, str, str]] | None:
    """(repository, description, day) of the account's own repositories created on or after `since`; None when the reply
    is not a repository list. Forks, archived and private repositories and `.github` are left out."""
    try:
        data = json.loads(payload.decode("utf-8"))
    except (UnicodeDecodeError, ValueError, RecursionError):
        return None
    if not isinstance(data, list) or not all(isinstance(repo, dict) for repo in data):
        return None
    out = []
    for repo in data:
        full, created = repo.get("full_name"), repo.get("created_at")
        if not isinstance(full, str) or not isinstance(created, str):
            continue
        owner, _, short = full.partition("/")
        day = parse_date(created)
        # A repository named after its account is the profile page, not a release.
        if (owner.lower() == name.lower() and _HF_NAME.fullmatch(short) and short.lower() not in (".github", name.lower())
                and day and day >= since and repo.get("fork") is False and repo.get("archived") is False
                and repo.get("private") is False):
            out.append((short, clean_text(repo.get("description") or "")[:200], day))
    return out


def read_github_accounts(feed: dict[str, Any], config: Config, robots: RobotsCache | None = None) -> list[tuple[str, str, str, str]] | None:
    """One item per account and day: its new repositories that have a README. None when no account could be read.

    An account with `keywords` (a general research lab) keeps only repositories whose name or description names one.
    A limit answer ends the round: the host is not asked again.
    """
    since = (datetime.now(timezone.utc).date() - timedelta(days=NEW_REPO_DAYS)).isoformat()
    entries: list[tuple[str, str, str, str]] = []
    unread: list[str] = []
    for index, account in enumerate(feed["accounts"]):
        name = account["name"]
        url = GITHUB_REPOS.format(name=name)
        polite(url)
        report: dict[str, Any] = {}
        payload = github_get(url, report, MAX_HF_BYTES)
        repos = None if payload is None else parse_new_repos(payload, name, since)
        if repos is None:
            unread.append(name)
            if report.get("status") in (403, 429):
                unread.extend(other["name"] for other in feed["accounts"][index + 1:])
                break
            continue
        days: dict[str, list[tuple[str, str]]] = {}
        for short, about, day in repos:
            if account.get("keywords") and not _on_topic(short.replace("-", " "), about, account, config):
                continue
            readme = f"https://raw.githubusercontent.com/{name}/{short}/HEAD/README.md"
            if robots is not None and robots.verdict(readme) != ALLOW:
                continue
            polite(readme)
            page = http_get(readme)
            if page:
                days.setdefault(day, []).append((short, about or _intro(page.decode("utf-8", "replace"))))
        for day, found in days.items():
            short, about = min(found, key=lambda repo: (not repo[1], len(repo[0]), repo[0]))
            more = f" (+{len(found) - 1} more)" if len(found) > 1 else ""
            said = f" The authors describe it: {about}" if about else ""
            entries.append((f"{name} repository on GitHub: {short}{more}", f"https://github.com/{name}/{short}",
                            f"Repository created by {name} on {day}.{said}", day))
    if unread:
        print(f"[fetch] github accounts not read: {', '.join(unread)}")
    return None if len(unread) == len(feed["accounts"]) else sorted(entries, key=lambda e: e[3], reverse=True)


CROSSREF = "crossref"               # a feed's `kind`: the newest works of one journal, from the Crossref REST API
_CROSSREF_URL = re.compile(r"https://api\.crossref\.org/journals/\d{4}-\d{3}[\dX]/works\?sort=published&order=desc"
                           r"&rows=20&select=title,DOI,published,abstract")


def parse_crossref(payload: bytes) -> list[tuple[str, str, str, str]] | None:
    """(title, DOI link, abstract, day) per work; None when the reply is not a Crossref work list. A work without a
    title, a DOI or a full publication date is left out; most have no abstract."""
    try:
        works = json.loads(payload.decode("utf-8"))["message"]["items"]
    except (UnicodeDecodeError, ValueError, RecursionError, KeyError, TypeError):
        return None
    if not isinstance(works, list) or not all(isinstance(work, dict) for work in works):
        return None
    out = []
    for work in works:
        try:
            title, doi = clean_text(work["title"][0]), work["DOI"]
            day = date(*work["published"]["date-parts"][0][:3]).isoformat()
        except (KeyError, IndexError, TypeError, ValueError):
            continue
        if title and isinstance(doi, str) and re.fullmatch(r"10\.\d{4,9}/[^\s<>\"()\[\]]+", doi):
            abstract = work.get("abstract")
            out.append((title[:MAX_TITLE_CHARS], "https://doi.org/" + doi,
                        clean_text(abstract) if isinstance(abstract, str) else "", day))
    return out


def fetch_feeds(config: Config, robots: RobotsCache | None = None,
                skipped: list[str] | None = None,
                reasons: dict[str, str] | None = None,
                newly_denied: dict[str, str] | None = None,
                failures: dict[str, str] | None = None,
                details: dict[str, str] | None = None) -> tuple[list[Item], list[str]]:
    """Read every configured feed, collecting the ids of those that did not answer.

    `robots`, when given, is consulted first; a feed it refuses (disallowed, forbidden,
    or a host whose robots.txt is unreachable) is not requested and goes to `skipped`
    with its reason in `reasons`, never to `failed`. For an unreachable host `details` gets the reason's detail
    (one of ROBOTS_DETAILS). A refused feed that the reader before
    `robots_rules` would have allowed is also put in `newly_denied` (id -> reason).
    A feed whose `kind` is `github-releases` is read from the GitHub API (see `read_github_releases`); one that gave
    nothing is in the returned `failed` and its fixed reason (`moved`, `rate-limited`, ...) in `failures` (id -> reason).
    A feed with `keywords` keeps only entries naming one of them, before the per-feed
    cap: OpenAI's feed carries 1,300 posts, nearly none about robots, and the cap would
    otherwise fill with them. The taxonomy anchors are too loose there -- "cosmos" (an
    NVIDIA world model) let an Azure Cosmos DB post through -- so a general source names
    its own list; `require_anchor` alone uses the anchors. `max_entries` lowers the cap
    for one feed (a release feed: the newest release only). `title_prefix` names the
    project in front of a bare release title ("3.17.0" -> "MuJoCo 3.17.0").
    """
    items: list[Item] = []
    failed: list[str] = []
    cap = int(config.sources.get("filters", {}).get("max_entries_per_feed", 100))
    for feed in enabled_feeds(config.sources):
        limit = CJK_SUMMARY_CHARS if feed.get("lang") in ("zh", "ja") else MAX_SUMMARY_CHARS
        # A feed whose configuration cannot be read is refused before anything is requested: not its robots.txt, not a
        # spacing wait, not the API. (The `url` of a `github-releases` feed is the API address built from `repo`, so the
        # robots.txt that decides is still api.github.com's, once the configuration is known to be that.)
        kind = feed.get("kind")
        check = {GITHUB_RELEASES: github_config_problem, HF_MODELS: hf_config_problem, HF_DATASETS: hf_config_problem,
                 GITHUB_ACCOUNTS: github_accounts_problem,
                 CROSSREF: lambda f: None if _CROSSREF_URL.fullmatch(str(f.get("url"))) else "bad-config"}.get(kind)
        if kind is not None and (check is None or check(feed)):
            print(f"[fetch] feed {feed['id']}: " + ("unknown kind" if check is None else "bad configuration")
                  + ", not read")
            failed.append(feed["id"])
            if failures is not None:
                failures[feed["id"]] = "bad-config"
            continue
        if robots is not None:
            verdict = robots.verdict(feed["url"])
            if verdict != ALLOW:
                print(f"[fetch] robots.txt ({verdict}) refuses {feed['id']}: skipped")
                if skipped is not None:
                    skipped.append(feed["id"])
                if reasons is not None:
                    reasons[feed["id"]] = verdict
                if newly_denied is not None and robots.previously_allowed(feed["url"]):
                    newly_denied[feed["id"]] = verdict
                if details is not None and (detail := robots.detail(feed["url"])) is not None:
                    details[feed["id"]] = detail
                continue
            polite(feed["url"])
        if kind == GITHUB_RELEASES:
            # The releases of a repository, from the GitHub API: one request, no redirect followed, only the tag, name, link
            # and time kept. A failure is `failed` with a fixed reason (`moved` when the repository was renamed).
            entries, why = read_github_releases(feed)
            if entries is None:
                print(f"[fetch] github releases {feed['id']}: {why}")
                failed.append(feed["id"])
                if failures is not None:
                    failures[feed["id"]] = why
                continue
        elif kind in (HF_MODELS, HF_DATASETS, GITHUB_ACCOUNTS):
            entries = read_github_accounts(feed, config, robots) if kind == GITHUB_ACCOUNTS else read_hf_models(feed)
            if entries is None:
                failed.append(feed["id"])
                if failures is not None:
                    failures[feed["id"]] = "unavailable"
                continue
        elif kind == CROSSREF:
            entries = parse_crossref(http_get(feed["url"]) or b"")
            if entries is None:
                failed.append(feed["id"])
                if failures is not None:
                    failures[feed["id"]] = "unavailable"
                continue
        else:
            payload = http_get(feed["url"])
            if not payload:
                failed.append(feed["id"])
                continue
            try:
                root = ET.fromstring(payload)
            except ET.ParseError as exc:
                print(f"[fetch] feed parse error {feed['id']}: {exc}")
                failed.append(feed["id"])
                continue
            # Some feeds carry their whole archive -- the Hugging Face blog ships every
            # post it has ever published, about 870 of them. Only the newest can pass the
            # age filter anyway, and counting the rest made the fetch report misleading.
            entries = [entry for entry in _feed_entries(root) if entry[0] and entry[1]]
        if feed.get("keywords") or feed.get("require_anchor"):
            entries = [entry for entry in entries if _on_topic(entry[0], entry[2], feed, config)]
        entries = sorted(entries, key=lambda entry: entry[3], reverse=True)[:min(cap, int(feed.get("max_entries", cap)))]
        prefix = str(feed.get("title_prefix", "")).strip()
        for title, link, summary, published in entries:
            if prefix and not title.lower().startswith(prefix.lower()):
                title = f"{prefix} {title}"
            if len(summary) > limit:
                cut = summary[:limit]
                head = cut.rsplit(" ", 1)[0]
                summary = (head if len(head) > limit // 2 else cut) + " …"
            lane: dict[str, Any] = {}
            if kind in (HF_MODELS, HF_DATASETS, GITHUB_ACCOUNTS):
                from .distill import classify  # distill imports this module
                lane = {"lane": classify(f"{title}. {summary}", config)[0], "lane_locked": True}
            items.append(
                Item(
                    **lane,
                    id=f"{feed['id']}:{link_digest(link)}",
                    title=title,
                    url=link,
                    publisher=feed.get("publisher", feed["id"]),
                    source_id=feed["id"],
                    evidence=feed.get("evidence", "M"),
                    published=published,
                    summary=summary,
                    topical=bool(feed.get("topical", False)),
                )
            )
    return items, failed


# --- page_watch: official sources without a feed, through the local Firecrawl --------

LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})
FIRECRAWL_ENV = "RADAR_FIRECRAWL_URL"
DEFAULT_FIRECRAWL = "http://127.0.0.1:3002"
# The baseline in radar/page-watch.json; distinct from the freshness evidence schema
# (pairadar-page-watch-v1, written by cli.write_page_watch_evidence) on purpose.
PAGE_STATE_SCHEMA = "pairadar-page-watch-baseline-2"
# A Firecrawl reply with one of these is the service (or its gateway) being down.
SERVICE_DOWN_STATUS = frozenset({502, 503, 504})
# This many page failures in a row answered with a 5xx and the channel is treated as
# unavailable: a broken service is not tried against every remaining source.
MAX_CONSECUTIVE_5XX = 3
# Where firecrawl_post records the HTTP status of a failed-page reply.
HTTP_STATUS_KEY = "_http_status"
# Page-mode lines that only say when the page was last touched; a change in them is
# not news. (Numbers elsewhere -- stage codes, application dates -- are the substance
# of a standards page and still count.)
_STAMP_LINE = re.compile(
    r"^\W*(last\s+)?(updated|modified|reviewed|revised|published)\b|©|\bcopyright\b|"
    r"^\W*(page\s+)?last\s+(change|update)", re.I)
# Same tag on every request, so the radar's change history never mixes with anything
# else that uses the same Firecrawl.
CHANGE_TAG = "physical-ai-radar"
PAGE_MODES = ("listing", "page")
# Per source: "firecrawl" (the default, through the loopback service) or "static" (pairadar.static_fetch). An
# entry that names anything else is invalid and left out; it never falls back to the other fetcher.
PAGE_FETCHERS = ("firecrawl", "static")
# What fetch_page_watch builds when a run has a static source; tests replace it with a fetcher that has fakes.
STATIC_FETCHER_FACTORY = static_fetch.StaticFetcher
# The extractor identity a static source's baseline carries. A baseline made by another extractor is re-seeded
# on the first successful read (see _watch_one), never silently compared across extractors.
STATIC_EXTRACTOR = "static-1"
# Firecrawl's own robots check is a per-team flag, not a request option, so the radar
# checks robots.txt itself; these are the agents the request goes out as.
ROBOTS_AGENTS = ("physical-ai-radar", "FirecrawlAgent")
MAX_RESPONSE_BYTES = 4_000_000
MAX_MARKDOWN_CHARS = 200_000
MAX_ROBOTS_CHARS = 500_000
MAX_TITLE_CHARS = 300
MAX_URL_CHARS = 500
MAX_STATE_LINKS = 300
MAX_STATE_LINES = 2000
# Link text that names no post; such a link is only used if the same URL also
# appears with a real title.
_GENERIC_LINK = re.compile(
    r"^(read|learn|see|view|find out|discover|explore|watch)( (more|all|the post|article|story|now))?\W*$"
    r"|^(more|details|continue reading|here|link|next|previous|older posts?|newer posts?|all news|news|blog)\W*$",
    re.I)
_MD_IMAGE = re.compile(r"!\[[^\]\n]*\]\([^)\n]*\)")
_MD_LINK = re.compile(r"\[([^\]\n]{0,400})\]\(\s*<?([^)\s>]+)>?(?:\s+\"[^\"\n]*\")?\s*\)")
_MD_MARKS = re.compile(r"^[\s>#*\-+|`~=_]+|[*_`~|]+")
_MONTHS = {name: index for index, names in enumerate(
    (("jan", "january"), ("feb", "february"), ("mar", "march"), ("apr", "april"),
     ("may",), ("jun", "june"), ("jul", "july"), ("aug", "august"),
     ("sep", "sept", "september"), ("oct", "october"), ("nov", "november"),
     ("dec", "december")), start=1) for name in names}
_MONTH = r"(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\.?"
_DATE_PATTERNS = (
    (re.compile(r"\b(\d{4})[-/.年](\d{1,2})[-/.月](\d{1,2})"), "ymd"),
    (re.compile(_MONTH + r"\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})\b", re.I), "mdy"),
    (re.compile(r"\b(\d{1,2})(?:st|nd|rd|th)?\s+" + _MONTH + r",?\s+(\d{4})\b", re.I), "dmy"),
    (re.compile(_MONTH + r"\s+(\d{1,2})\s*['’](\d{2})\b", re.I), "md'y"),
)


class FirecrawlUnavailable(Exception):
    """The local Firecrawl did not answer as a service: refused, timed out, 5xx."""


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """A loopback service that redirects is not followed anywhere, least of all off-host."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: D401
        return None


_FIRECRAWL_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())


def loopback_endpoint(raw: str | None) -> str | None:
    """The Firecrawl base URL when it names a loopback host, else None.

    Only http(s), no credentials, no path beyond "/", no query; the host must be
    exactly 127.0.0.1, localhost or ::1. Anything else -- a LAN address, a cloud API,
    a name that merely resolves to loopback today -- is refused.
    """
    try:
        parsed = urllib.parse.urlsplit((raw or "").strip())
        port = parsed.port
    except ValueError:
        return None
    host = (parsed.hostname or "").lower()
    if (parsed.scheme not in ("http", "https") or host not in LOOPBACK_HOSTS
            or parsed.username is not None or parsed.password is not None
            or parsed.path not in ("", "/") or parsed.query or parsed.fragment):
        return None
    netloc = f"[{host}]" if ":" in host else host
    return f"{parsed.scheme}://{netloc}" + (f":{port}" if port else "")


def page_watch_settings(config: Config) -> dict[str, Any]:
    raw = config.sources.get("page_watch_settings", {}) or {}

    def bounded(key: str, default: float, low: float, high: float) -> float:
        try:
            value = float(raw.get(key, default))
        except (TypeError, ValueError):
            value = default
        return min(max(value, low), high)

    return {
        "enabled": bool(raw.get("enabled", False)),
        "endpoint": os.environ.get(FIRECRAWL_ENV) or raw.get("endpoint") or DEFAULT_FIRECRAWL,
        "timeout": bounded("timeout_seconds", 60, 5, 120),
        "budget": bounded("budget_seconds", 600, 10, 1800),
        "max_entries": int(bounded("max_entries", 12, 1, 50)),
        "max_items": int(bounded("max_items_per_source", 3, 1, 10)),
        # Static sources are only OBSERVED unless the settings say "live": any other value, or none, is observe.
        "static_mode": "live" if raw.get("static_mode") == "live" else "observe",
    }


def _public_https(url: str) -> bool:
    try:
        parsed = urllib.parse.urlsplit(url)
    except ValueError:
        return False
    host = (parsed.hostname or "").lower()
    if parsed.scheme != "https" or not host or "." not in host or host in LOOPBACK_HOSTS:
        return False
    if parsed.username is not None or parsed.password is not None:
        return False
    # IP literals are never a publisher's news page; they are how SSRF starts.
    return not re.fullmatch(r"[\d.]+|\[?[0-9a-f:]+\]?", host)


def page_watch_problems(sources: dict[str, Any]) -> list[str]:
    """Schema problems in `page_watch`, one line each; empty when the list is sound."""
    problems: list[str] = []
    entries = sources.get("page_watch", [])
    if not isinstance(entries, list):
        return ["page_watch must be a list"]
    standards = {watch.get("id"): watch for watch in sources.get("standards_watch", [])}
    taken = {"arxiv", "baseline", *(feed.get("id") for feed in sources.get("feeds", []))}
    for index, entry in enumerate(entries):
        where = f"page_watch[{index}]"
        if not isinstance(entry, dict):
            problems.append(f"{where}: not an object")
            continue
        entry_id = entry.get("id")
        if not isinstance(entry_id, str) or not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", entry_id):
            problems.append(f"{where}: id must be lowercase letters, digits and dashes")
        elif entry_id in taken:
            problems.append(f"{where}: id {entry_id} is already used")
        else:
            taken.add(entry_id)
            where = f"page_watch {entry_id}"
        if entry.get("evidence") != "O":
            problems.append(f"{where}: page_watch is for first-party official sources, evidence must be O")
        weight = entry.get("weight")
        if isinstance(weight, bool) or not isinstance(weight, (int, float)) or not 0 < weight <= 2:
            problems.append(f"{where}: weight must be a number in (0, 2]")
        mode = entry.get("mode", "listing")
        if mode not in PAGE_MODES:
            problems.append(f"{where}: mode must be one of {', '.join(PAGE_MODES)}")
        if entry.get("fetcher", "firecrawl") not in PAGE_FETCHERS:
            problems.append(f"{where}: fetcher must be one of {', '.join(PAGE_FETCHERS)}")
        if entry.get("enabled", True) is not True:
            reason = entry.get("disabled_reason")
            if not isinstance(reason, str) or not reason.strip():
                problems.append(f"{where}: a page_watch entry that is switched off needs a disabled_reason")
        if "url" in entry and "standards_watch" in entry:
            problems.append(f"{where}: give url or standards_watch, not both")
        if "standards_watch" in entry:
            if entry["standards_watch"] not in standards:
                problems.append(f"{where}: no standards_watch entry {entry['standards_watch']}")
            elif standards[entry["standards_watch"]].get("covered") is False:
                problems.append(f"{where}: standards_watch entry {entry['standards_watch']} is marked not covered "
                                "and must not be read")
        elif not _public_https(str(entry.get("url", ""))):
            problems.append(f"{where}: url must be a public https URL")
        if mode == "listing" and not str(entry.get("link_prefix", "")).startswith("/"):
            problems.append(f"{where}: a listing needs a link_prefix path starting with /")
        if "dated_links_only" in entry and not isinstance(entry["dated_links_only"], bool):
            problems.append(f"{where}: dated_links_only must be true or false")
        hosts = entry.get("hosts", [])
        if not isinstance(hosts, list) or not all(isinstance(host, str) and "." in host for host in hosts):
            problems.append(f"{where}: hosts must be a list of domain names")
        if entry.get("fetcher") == "static":
            # A static source says what a real page of it looks like; without that a wrong page could pass as the page.
            if mode == "listing" and not _int_in(entry.get("min_links"), 1, 1000):
                problems.append(f"{where}: a static listing needs min_links, a whole number from 1 to 1000")
            if mode == "page":
                marker = entry.get("expect_text")
                if not isinstance(marker, str) or not 3 <= len(marker.strip()) <= 200:
                    problems.append(f"{where}: a static page needs expect_text, a string of 3 to 200 characters")
                if not _int_in(entry.get("min_text_chars"), 100, 100_000):
                    problems.append(f"{where}: a static page needs min_text_chars, a whole number from 100 to 100000")
            if "allow_link_drop" in entry and not isinstance(entry["allow_link_drop"], bool):
                problems.append(f"{where}: allow_link_drop must be true or false")
    return problems


def _int_in(value: Any, low: int, high: int) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and low <= value <= high


def _resolve_page_watch(sources: dict[str, Any]) -> list[dict[str, Any]]:
    """Entries with url and title filled in; an invalid entry is left out, not fatal."""
    standards = {watch.get("id"): watch for watch in sources.get("standards_watch", [])}
    bad = {line.split(":", 1)[0] for line in page_watch_problems(sources)}
    resolved = []
    for index, entry in enumerate(sources.get("page_watch", [])):
        if not isinstance(entry, dict):
            continue
        if f"page_watch {entry.get('id')}" in bad or f"page_watch[{index}]" in bad:
            print(f"[fetch] page_watch: ignoring invalid entry {entry.get('id', index)}")
            continue
        if entry.get("enabled", True) is not True:
            # Switched off, as a feed is (`enabled_feeds`): anything but `true` (or absent) switches it off, so a mistyped switch
            # cannot read a page that was meant to stay unread. Not read, not asked about in robots.txt, not planned, not failed:
            # the entry stays in data/sources.json with its `disabled_reason`, and a person switches it back on.
            continue
        entry = dict(entry)
        watch = standards.get(entry.get("standards_watch"))
        if watch:
            entry["url"] = watch["url"]
            entry.setdefault("title", watch.get("title", ""))
        resolved.append(entry)
    return resolved


def firecrawl_post(endpoint: str, path: str, body: dict[str, Any], timeout: float) -> dict[str, Any]:
    """POST JSON to the loopback Firecrawl and return its JSON reply.

    Raises FirecrawlUnavailable when the service itself is not there or not well:
    refused, timed out, 502/503/504, a 5xx that is not JSON or carries no Firecrawl
    error `code` (or `UNKNOWN_ERROR`), 401, 429, a redirect or a reply that is not
    JSON. A 4xx about the target page (408 included: Firecrawl's own scrape timeout)
    and a 5xx with a Firecrawl error code such as SCRAPE_SITE_ERROR are returned as a
    failed reply carrying the HTTP status under `HTTP_STATUS_KEY`; the caller records
    that page as failed and goes on.
    """
    base = loopback_endpoint(endpoint)
    if base is None:
        raise FirecrawlUnavailable("endpoint is not a loopback address")
    request = urllib.request.Request(
        base + path, data=json.dumps(body).encode("utf-8"), method="POST",
        headers={"Content-Type": "application/json", "User-Agent": USER_AGENT})
    try:
        with _FIRECRAWL_OPENER.open(request, timeout=timeout) as response:
            payload = response.read(MAX_RESPONSE_BYTES + 1)
    except urllib.error.HTTPError as exc:
        if exc.code in SERVICE_DOWN_STATUS or exc.code in (401, 429) or 300 <= exc.code < 400:
            raise FirecrawlUnavailable(f"HTTP {exc.code}") from None
        try:
            payload = exc.read(MAX_RESPONSE_BYTES + 1)
        except (OSError, http.client.HTTPException):
            payload = b""
        try:
            reply = json.loads(payload or b"{}")
        except ValueError:
            reply = None
        if exc.code >= 500:
            # Firecrawl answers a target site's own failure (connection reset, TLS, every
            # engine failed) with 500 and a JSON error code. That is the page failing, not
            # the service; only a bare 5xx, a non-JSON one or UNKNOWN_ERROR is the service.
            code = reply.get("code") if isinstance(reply, dict) else None
            if not isinstance(code, str) or not code or code == "UNKNOWN_ERROR":
                raise FirecrawlUnavailable(f"HTTP {exc.code}") from None
        reply = reply if isinstance(reply, dict) else {}
        reply["success"] = False
        reply.setdefault("error", f"HTTP {exc.code}")
        reply[HTTP_STATUS_KEY] = exc.code
        return reply
    except (urllib.error.URLError, http.client.HTTPException, TimeoutError, OSError,
            ValueError) as exc:
        raise FirecrawlUnavailable(type(exc).__name__) from None
    if len(payload) > MAX_RESPONSE_BYTES:
        return {"success": False, "error": "reply larger than the page_watch limit"}
    try:
        reply = json.loads(payload)
    except ValueError:
        raise FirecrawlUnavailable("reply is not JSON") from None
    if not isinstance(reply, dict):
        raise FirecrawlUnavailable("reply is not a JSON object")
    return reply


def _short(text: Any, limit: int = 160) -> str:
    """A log-safe fragment of untrusted text."""
    return clean_text(str(text or ""))[:limit]


class _Strikes:
    """Consecutive Firecrawl replies that were a 5xx page failure.

    One site failing inside Firecrawl is that site's problem; MAX_CONSECUTIVE_5XX in a
    row is the service's, and the channel stops as unavailable.
    """

    def __init__(self, limit: int = MAX_CONSECUTIVE_5XX) -> None:
        self.limit = limit
        self.count = 0

    def note(self, reply: dict[str, Any], resets: bool = True) -> None:
        """Count a 5xx failed reply; any other reply ends the run of them, unless it is a
        robots.txt reply (`resets=False`): a small text file that loads says little
        about whether the service can still render pages."""
        status = reply.get(HTTP_STATUS_KEY)
        if isinstance(status, int) and status >= 500:
            self.count += 1
            if self.count >= self.limit:
                raise FirecrawlUnavailable(f"{self.count} consecutive HTTP 5xx page failures")
        elif resets:
            self.count = 0


def _robots_status(data: Any) -> int | None:
    """The HTTP status Firecrawl reports for robots.txt, or None when it cannot be taken at face value.

    Only a JSON integer from 100 to 599 counts. A float (404.5, 404.0), a string, a bool, a missing or out-of-range
    value is not a status the radar can act on, and truncating it (`int(404.5)` is 404) would turn nonsense into a
    known "no rules" answer."""
    metadata = data.get("metadata") if isinstance(data, dict) else None
    status = metadata.get("statusCode") if isinstance(metadata, dict) else None
    if isinstance(status, int) and not isinstance(status, bool) and 100 <= status <= 599:
        return status
    return None


def _firecrawl_robots_bytes(origin: str, data: Any, body: str) -> bytes | None:
    """The bytes of `body` when Firecrawl's reply says it is the robots.txt of `origin` itself; None when it does not say so.

    The reply's `metadata` must name both the URL it was scraped from (`sourceURL`) and the final address (`url`) as that
    origin's `/robots.txt`, and its `contentType`, when present, must be `text/plain`: a reply that names no final address
    is "final source unknown" and is not confirmed. Whatever the type says, a body that is an HTML page is not a robots.txt.
    Text that cannot be written as UTF-8 (an unpaired surrogate in the JSON string) is not a robots.txt either."""
    metadata = data.get("metadata") if isinstance(data, dict) else None
    if not isinstance(metadata, dict) or "sourceURL" not in metadata or "url" not in metadata or _looks_like_html(body):
        return None
    kind = _media_type(metadata.get("contentType"))
    for key in ("sourceURL", "url"):
        if not _is_robots_reply(origin, metadata[key], kind):
            return None
    try:
        return body.encode("utf-8")
    except UnicodeEncodeError:
        return None


class _PageRobots(dict):
    """The per-run robots.txt answers of the Firecrawl pages (origin -> one rule set per agent), with the optional
    RobotsStore the files read are kept in, and what the reader before `robots_rules` made of each 2xx file."""

    def __init__(self, store: Any = None) -> None:
        super().__init__()
        self.store = store
        self.legacy: dict[str, urllib.robotparser.RobotFileParser] = {}
        self.unsupported: set[str] = set()        # page URLs `robots_rules` could not judge (refused, one by one)


def _page_previously_allowed(cache: Any, url: str) -> bool:
    """True when the reader before `robots_rules` would have let this page through (for every agent the request goes out
    as). Only a file that was read can differ between the two readers; any other answer is False."""
    parts = urllib.parse.urlsplit(url)
    parser = getattr(cache, "legacy", {}).get(f"{parts.scheme}://{parts.netloc}")
    return parser is not None and all(parser.can_fetch(agent, url) for agent in ROBOTS_AGENTS)


def _robots_allows(settings: dict[str, Any], url: str, cache: dict[str, Any],
                   strikes: _Strikes | None = None) -> bool:
    """Whether robots.txt lets the radar read `url`, fetched through the same Firecrawl.

    The project's policy, kept equal to `RobotsCache` (the feeds), and stricter than RFC 9309: section 2.3.1.3 lets a
    crawler read when robots.txt answers 4xx, and only 2.3.1.4 (unreachable, 5xx) asks for a complete disallow. Here a
    401, 403 or 429 forbids the page, and so does everything that cannot be told: a 5xx, no answer, no status or one that
    is not a whole number from 100 to 599, a 2xx without a body. Only another 4xx (404, 410...) means there are no rules,
    and so does a 2xx whose body is an empty string.
    """
    parsed = urllib.parse.urlsplit(url)
    origin = f"{parsed.scheme}://{parsed.netloc}"
    if origin not in cache:
        reply = firecrawl_post(settings["endpoint"], "/v2/scrape", {
            "url": origin + "/robots.txt", "formats": ["rawHtml"], "onlyMainContent": False,
            "timeout": int(settings["timeout"] * 1000), "proxy": "basic",
        }, settings["timeout"] + 10)
        if strikes is not None:
            strikes.note(reply, resets=False)
        data = reply.get("data") if reply.get("success") else None
        if not isinstance(data, dict):
            data = None
        status = _robots_status(data)
        body = data.get("rawHtml") if data is not None else None
        refuse_all = robots_rules.Rules([(False, "/")])
        if status is not None and 200 <= status < 300 and isinstance(body, str):
            parser = urllib.robotparser.RobotFileParser()
            head = body[:MAX_ROBOTS_CHARS]
            parser.parse([] if head.lstrip()[:1] == "<" else head.splitlines())
            if isinstance(getattr(cache, "legacy", None), dict):
                cache.legacy[origin] = parser
            raw = _firecrawl_robots_bytes(origin, data, body)
            if raw is None:
                # Not the robots.txt itself (a login page, a challenge, a page a redirect led to), or text that cannot be
                # written as UTF-8 (an unpaired surrogate): it says nothing about what is allowed, so nothing on the host
                # is read, and the body is not kept as a robots.txt
                rules = [refuse_all]
            else:
                store = getattr(cache, "store", None)
                if store is not None:
                    store.record_text(origin, raw)
                # (An HTML page never gets here: `_firecrawl_robots_bytes` refuses it. The legacy reader above still reads one
                # as "no rules", which is what `robots_newly_denied` compares against.)
                text = body
                try:
                    if len(text) > MAX_ROBOTS_CHARS:
                        raise robots_rules.RobotsUnsupported("file too large")
                    rules = [robots_rules.parse(text, agent) for agent in ROBOTS_AGENTS]
                except robots_rules.RobotsUnsupported:
                    rules = [refuse_all]                 # a file that cannot be judged completely is not cut or guessed
        elif status is not None and 400 <= status < 500 and status not in ROBOTS_REFUSED_4XX:
            rules = [robots_rules.Rules()]
        else:
            rules = [refuse_all]
        cache[origin] = rules
    try:
        return all(rule.allowed(url) for rule in cache[origin])
    except robots_rules.RobotsUnsupported:
        # A URL the matcher cannot judge (a `%` that is not an escape): this page is refused, the others are read
        unsupported = getattr(cache, "unsupported", None)
        if isinstance(unsupported, set):
            unsupported.add(url)
        return False


def _host_allowed(host: str, allowed: set[str]) -> bool:
    host = host.lower()
    return any(host == name or host.endswith("." + name) for name in allowed)


def _plain(fragment: str) -> str:
    """Markdown to one line of plain text: images dropped, links reduced to their text."""
    text = _MD_IMAGE.sub(" ", fragment)
    text = _MD_LINK.sub(lambda match: match.group(1), text)
    text = "\n".join(_MD_MARKS.sub(" ", line) for line in text.splitlines())
    return clean_text(text)


def _cut(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    head = text[:limit].rsplit(" ", 1)[0]
    return (head if len(head) > limit // 2 else text[:limit]) + " …"


def listing_date(text: str, reference: date) -> str:
    """The first date written in `text` (ISO, "Oct 14, 2026", "14 October 2026",
    "MAR 18 '25", 2026年10月14日), as YYYY-MM-DD; "" when none can be read.

    A date after the run day is no publication date; it is read as none.
    """
    for pattern, order in _DATE_PATTERNS:
        for match in pattern.finditer(text):
            groups = match.groups()
            try:
                if order == "ymd":
                    year, month, day = map(int, groups)
                elif order == "mdy":
                    month, day, year = _MONTHS[groups[0].lower().rstrip(".")], int(groups[1]), int(groups[2])
                elif order == "dmy":
                    day, month, year = int(groups[0]), _MONTHS[groups[1].lower().rstrip(".")], int(groups[2])
                else:
                    month, day, year = _MONTHS[groups[0].lower().rstrip(".")], int(groups[1]), 2000 + int(groups[2])
                found = date(year, month, day)
            except (KeyError, ValueError):
                continue
            if found <= reference:
                return found.isoformat()
    return ""


def listing_links(markdown: str, page_url: str, hosts: Iterable[str], prefix: str,
                  reference: date, dated_only: bool = False) -> list[dict[str, str]]:
    """First-party post links on a listing page, in page order, one per URL.

    A link counts when it stays on the publisher's hosts, its path starts with
    `prefix` and it is not the listing itself. Its title is the link text, its date
    the first date written in the link text or the two lines after it, its summary
    those lines as plain text. With `dated_only` (an entry's `dated_links_only`) a link with no date is not a post:
    that drops category tabs that live under the same prefix as the posts.
    """
    page = urllib.parse.urlsplit(page_url)
    allowed = {page.hostname.lower().removeprefix("www."), *(host.lower() for host in hosts)}
    lines = _MD_IMAGE.sub(" ", markdown).splitlines()
    found: dict[str, dict[str, str]] = {}
    for number, line in enumerate(lines):
        for match in _MD_LINK.finditer(line):
            target = urllib.parse.urljoin(page_url, match.group(2).strip())
            try:
                parsed = urllib.parse.urlsplit(target)
            except ValueError:
                continue
            path = parsed.path.rstrip("/") or "/"
            if (parsed.scheme != "https" or not _host_allowed(parsed.hostname or "", allowed)
                    or not parsed.path.startswith(prefix)
                    or path == (page.path.rstrip("/") or "/") or len(target) > MAX_URL_CHARS):
                continue
            url = urllib.parse.urlunsplit(("https", parsed.netloc.lower(), parsed.path, parsed.query, ""))
            title = _cut(_plain(match.group(1)), MAX_TITLE_CHARS)
            # The two lines that follow belong to this post only up to the next link to a different page under
            # the same prefix: past it they are that post's card, and quoting them would attribute its words here.
            following: list[str] = []
            for next_line in lines[number + 1:number + 3]:
                if any(urllib.parse.urlsplit(other).path.startswith(prefix)
                       and urllib.parse.urljoin(page_url, other).rstrip("/") != target.rstrip("/")
                       for other in (found_link.group(2).strip() for found_link in _MD_LINK.finditer(next_line))):
                    break
                following.append(next_line)
            after = _plain(" ".join([line[match.end():], *following]))
            context = f"{_plain(match.group(1))} {after}"
            entry = found.get(url)
            usable = len(title) >= 4 and not _GENERIC_LINK.match(title)
            if entry is None:
                found[url] = {"url": url, "title": title if usable else "",
                              "date": listing_date(context, reference),
                              "summary": _cut(after, MAX_SUMMARY_CHARS)}
            else:
                if usable and not entry["title"]:
                    entry["title"] = title
                entry["date"] = entry["date"] or listing_date(context, reference)
    return [entry for entry in found.values() if entry["title"] and (entry["date"] or not dated_only)]


def _page_lines(markdown: str) -> list[str]:
    """A page's lines as plain text, without the ones that only stamp an update time."""
    lines = []
    for raw in markdown.splitlines():
        text = _plain(raw)
        if len(text) >= 3 and not _STAMP_LINE.search(text):
            lines.append(text)
    return lines


def _line_digest(text: str) -> str:
    return hashlib.sha256(text.lower().encode("utf-8")).hexdigest()[:16]


def _within(day: str, reference: date, max_age: int) -> bool:
    try:
        age = (reference - date.fromisoformat(day)).days
    except (TypeError, ValueError):
        return False
    return 0 <= age <= max_age


def _known_links(previous: dict[str, Any]) -> list[dict[str, Any]]:
    """The baseline's links as {url, first_seen, seeded?, offered?}, page order first."""
    known = []
    for raw in previous.get("links", []) or []:
        if isinstance(raw, dict) and isinstance(raw.get("url"), str):
            known.append({key: raw[key] for key in ("url", "first_seen", "seeded", "offered") if key in raw})
        elif isinstance(raw, str):  # an older baseline listed bare URLs: treat as seen at seeding
            known.append({"url": raw, "first_seen": str(previous.get("since") or ""), "seeded": True})
    return known


@dataclass
class PageWatchResult:
    items: list[Item] = field(default_factory=list)
    # Every entry the run got to, in order; each is then in exactly one of
    # checked (the page was read), failed (it was not) or robots_skipped.
    attempted: list[str] = field(default_factory=list)
    checked: list[str] = field(default_factory=list)
    failed: list[str] = field(default_factory=list)
    robots_skipped: list[str] = field(default_factory=list)
    # The robots_skipped entries (Firecrawl pages) that the reader before `robots_rules` would have let through.
    robots_newly_denied: list[str] = field(default_factory=list)
    unavailable: bool = False
    enabled: bool = False
    state: dict[str, Any] = field(default_factory=dict)
    # Per source, only when a run has a static source: every planned entry with its fetcher, its outcome
    # (checked, failed, blocked, robots, not-attempted) and a fixed reason code. Never a URL or server text.
    planned: list[str] = field(default_factory=list)
    sources: dict[str, dict[str, str]] = field(default_factory=dict)
    static_checked: list[str] = field(default_factory=list)
    # One record per static source of the run (what was seen, never content); written by the CLI outside the repository.
    observations: list[dict[str, Any]] = field(default_factory=list)
    # True once the Firecrawl channel returned a reply to this run (a robots.txt reply or a page reply, whatever it said
    # about the page). It is the affirmative evidence the freshness status needs; a run in which Firecrawl was never asked
    # (no Firecrawl source, or the budget ended first) or did not answer leaves it False.
    firecrawl_answered: bool = False

    def note(self, source: str, fetcher: str, outcome: str, reason: str = "", detail: str = "") -> None:
        self.sources[source] = {"fetcher": fetcher, "outcome": outcome, "reason": reason}
        if detail:
            self.sources[source]["detail"] = detail

    def summary(self) -> dict[str, Any]:
        """The explicit page_watch block of FetchReport.to_dict(), which goes into the published radar/latest.json: the
        ids per outcome and nothing per source (no reason, no detail, no static source's result). The freshness evidence
        adds `detail()` to it."""
        return {"enabled": self.enabled, "attempted": list(self.attempted), "checked": list(self.checked),
                "failed": list(self.failed), "robots_skipped": list(self.robots_skipped),
                "unavailable": self.unavailable, "items": len(self.items)}

    def detail(self) -> dict[str, Any]:
        """What the private freshness evidence adds. Always `firecrawl_answered`; in a run that has a static source also
        every planned source with its fetcher, outcome and fixed reason code, and the static sources that were read live.
        Never published."""
        out: dict[str, Any] = {"firecrawl_answered": self.firecrawl_answered}
        if self.planned:
            out.update(planned=list(self.planned), sources={k: dict(v) for k, v in self.sources.items()},
                       static_checked=list(self.static_checked))
        return out


def _watch_one(entry: dict[str, Any], reply: dict[str, Any], previous: dict[str, Any],
               settings: dict[str, Any], reference: date,
               max_age: int = 30, extractor: str | None = None) -> tuple[list[Item], dict[str, Any] | None, bool]:
    """Items, new state (None = keep the old one) and whether the page was read.

    `extractor` names the extractor a static read used (None: Firecrawl). A baseline made by a different one is not
    compared with the new text: the first successful read re-seeds it. Re-seeding keeps every link already known,
    treats links first seen now as old unless they state their own date, and records where the old baseline came from
    (`migrated_from`: extractor, old digest, day). A failed read never reaches here with content, so it never changes
    a baseline. What a re-seed cannot do: report a real change that happened between the last old read and the first
    new one.
    """
    data = reply.get("data") if reply.get("success") else None
    if not isinstance(data, dict):
        print(f"[fetch] page_watch skip {entry['id']}: {_short(reply.get('error'))}")
        return [], None, False
    meta = data.get("metadata") if isinstance(data.get("metadata"), dict) else {}
    try:
        status = int(meta.get("statusCode") or 200)
    except (TypeError, ValueError):
        status = 0
    tracking = data.get("changeTracking") if isinstance(data.get("changeTracking"), dict) else {}
    remote = tracking.get("changeStatus")
    if remote == "removed" or not 200 <= status < 300:
        print(f"[fetch] page_watch skip {entry['id']}: page answered {status or 'nothing'}")
        return [], None, False
    markdown = str(data.get("markdown") or "")[:MAX_MARKDOWN_CHARS]
    if remote == "same" and not markdown.strip():
        # Firecrawl kept the previous version and sent nothing to read: no item.
        return [], None, True
    today = reference.isoformat()
    had_baseline = "digest" in previous
    # A baseline made by another extractor is re-seeded, not compared: a Firecrawl baseline read statically, or a static
    # one read again through Firecrawl after a rollback. A baseline with no extractor key is a Firecrawl baseline.
    was = str(previous.get("extractor", "firecrawl"))
    reseed = had_baseline and was != (extractor or "firecrawl")
    seeded = had_baseline and not reseed
    since = str(previous.get("since") or today) if had_baseline else today
    tags: dict[str, Any] = {"extractor": extractor} if extractor else {}
    if reseed:
        tags["migrated_from"] = {"extractor": was, "digest": str(previous.get("digest")), "on": today}
    elif isinstance(previous.get("migrated_from"), dict):
        tags["migrated_from"] = previous["migrated_from"]
    items: list[Item] = []

    def item(item_id: str, title: str, url: str, published: str, summary: str) -> Item:
        return Item(id=item_id, title=title, url=url, publisher=entry.get("publisher", entry["id"]),
                    source_id=entry["id"], evidence=entry.get("evidence", "O"), published=published,
                    summary=summary, topical=bool(entry.get("topical", False)))

    if entry.get("mode", "listing") == "listing":
        # Firecrawl's change history needs its hosted store (Bigtable and GCS at the pinned
        # 85a40f9d); self-hosted it reports every page as new, so the radar keeps its own
        # baseline: every link with the day it was first seen. Links still inside the age
        # window are offered every run, like feed entries (the repeat guard downstream
        # keeps a published one from coming back); max_items_per_source limits what is
        # offered per run, never what is recorded, and the least recently offered go first.
        digest = hashlib.sha256(_WS.sub(" ", markdown).strip().encode("utf-8")).hexdigest()
        links = listing_links(markdown, entry["url"], entry.get("hosts", []),
                              entry.get("link_prefix", "/"), reference, entry.get("dated_links_only") is True)
        known = {link["url"]: link for link in _known_links(previous)}
        current: list[dict[str, Any]] = []
        for link in links:
            record = dict(known.get(link["url"]) or {"url": link["url"], "first_seen": today})
            if link["url"] not in known and not seeded:
                # First sight of a listing: most links on it are old posts. Only one that
                # states its own date can be news, and the age window decides that.
                record["seeded"] = True
            current.append(record)
        eligible = []
        for index, (link, record) in enumerate(zip(links, current)):
            # With `details: article` the listing gives addresses only: a date or title printed there is not used, and
            # what was on the page at the first look is never offered.
            by_date = not entry.get("details") and bool(link["date"]) and _within(link["date"], reference, max_age)
            by_sight = not record.get("seeded") and _within(str(record.get("first_seen")), reference, max_age)
            if by_date or by_sight:
                eligible.append((str(record.get("offered") or ""), index))
        for _, index in sorted(eligible)[:settings["max_items"]]:
            link, record = links[index], current[index]
            record["offered"] = today
            items.append(item(f"{entry['id']}:{link_digest(link['url'])}", link["title"], link["url"],
                              # an undated link was published, as far as the radar knows,
                              # the day it first appeared
                              (not entry.get("details") and link["date"]) or str(record.get("first_seen") or today),
                              link["summary"]))
        on_page = {record["url"] for record in current}
        merged = current + [record for url, record in known.items() if url not in on_page]
        state = {"digest": digest, "since": since,
                 "changed": today if previous.get("digest") != digest else str(previous.get("changed") or today),
                 "links": merged[:MAX_STATE_LINKS], **tags}
        return items, (None if state == previous else state), True
    lines = _page_lines(markdown)
    digests = list(dict.fromkeys(_line_digest(line) for line in lines))
    digest = hashlib.sha256("\n".join(digests).encode("utf-8")).hexdigest()
    if previous.get("digest") == digest and not reseed:
        return [], None, True
    known_lines = set(previous.get("lines", []))
    added = [line for line in lines if _line_digest(line) not in known_lines]
    state = {"digest": digest, "since": since, "changed": today, "lines": digests[:MAX_STATE_LINES], **tags}
    published_meta = parse_date(meta.get("publishedTime") or meta.get("modifiedTime")
                                or meta.get("dcDate") or "")
    if published_meta and date.fromisoformat(published_meta) > reference:
        published_meta = ""
    if (seeded and added) or (not seeded and published_meta):
        title = entry.get("title") or _plain(str(meta.get("title") or meta.get("ogTitle") or ""))
        excerpt = " · ".join(added if seeded else lines)
        # A change the radar saw today is dated today: the page's own publishedTime is
        # when the page was first put up, often years ago, and would age the change out.
        items.append(item(f"{entry['id']}:{digest[:12]}", _cut(title or entry["id"], MAX_TITLE_CHARS),
                          entry["url"], today if seeded else published_meta,
                          _cut(excerpt, MAX_SUMMARY_CHARS)))
    return items, state, True


class _StaticRobots(dict):
    """The per-run robots.txt answers of the static sources, with the optional record kept between runs (robots_store)."""

    def __init__(self, store: Any = None) -> None:
        super().__init__()
        self.store = store


def _remembered_robots(cache: Any, origin: str) -> tuple[str, Any] | None:
    """What an earlier run left for this origin, as the same pair `_static_robots` caches; None when there is nothing
    fresh and usable (then the host is asked). A cached robots.txt that cannot be parsed again is not used."""
    store = getattr(cache, "store", None)
    remembered = store.lookup(origin) if store is not None else None
    if remembered is None:
        return None
    if remembered[0] == "backoff":
        return "unreadable", f"{remembered[1]}:backoff"          # asked recently and told to wait: do not ask again yet
    body = remembered[1]
    if body is None:
        return "rules", robots_rules.Rules()
    try:
        return "rules", robots_rules.parse(body, ROBOTS_TOKEN)
    except (UnicodeDecodeError, robots_rules.RobotsUnsupported):
        return None


def _static_robots(fetcher: static_fetch.StaticFetcher, url: str, cache: dict[str, Any],
                   budget: static_fetch.Budget) -> tuple[str, str]:
    """("allowed" | "disallowed" | "unreadable", reason) for a static source, read through the same fetcher.

    Only a 200 text/plain robots.txt of valid UTF-8 is read as rules, by `robots_rules` (RFC 9309: groups merged, longest
    match wins, `*` and `$`), over the WHOLE file; one that cannot be judged completely is unreadable, never cut short. A
    404 or 410 means there is none and allows everything. Anything else -- 401, 403, 429, 5xx, a challenge, a redirect, an
    HTML page, a truncated or oversized file, a refused address, a timeout -- is "unreadable", and an unreadable
    robots.txt allows nothing this run. A result that is a fact about the origin is cached per run; one that is only
    this source running out of budget is not.

    Between runs (`cache.store`, only in a production round): a robots.txt read in the last 24 hours is not asked for
    again, and a host that answered 429 (to its robots.txt or to a page) is not asked again until its `Retry-After`
    (six hours when it gave none; this run stops asking it in every round, the wait is kept by a production round). An
    answer that could not be read is never replaced by an older one.
    """
    origin = static_fetch.parse_url(url).origin
    cached = cache.get(origin)
    store = getattr(cache, "store", None)
    if cached is None:
        cached = _remembered_robots(cache, origin)
    if cached is None:
        try:
            page = fetcher.get(origin + "/robots.txt", budget, kinds=static_fetch.TEXT_TYPES,
                               max_bytes=static_fetch.MAX_ROBOTS_BYTES, accept="text/plain")
        except static_fetch.StaticFetchError as exc:
            if exc.reason in ("http-404", "http-410"):
                cached = ("rules", robots_rules.Rules())
                if store is not None:
                    store.record_rules(origin, None)
            elif exc.reason in ("budget", "request-limit", "timeout"):
                return "unreadable", exc.reason
            else:
                cached = ("unreadable", f"{exc.reason}:{exc.detail}" if exc.reason == "address-blocked" and exc.detail
                          else exc.reason)
                if store is not None and exc.reason == "http-429":
                    store.record_backoff(origin, "http-429", exc.retry_after)
        else:
            if store is not None:
                store.record_text(origin, page.body)             # what the host said, kept for an offline replay
            try:
                text = page.body.decode("utf-8")
                cached = ("rules", robots_rules.parse(text, ROBOTS_TOKEN))
                if store is not None:
                    store.record_rules(origin, text)
            except (UnicodeDecodeError, robots_rules.RobotsUnsupported):
                cached = ("unreadable", "robots-unsupported")
        cache[origin] = cached
    if cached[0] == "unreadable":
        return "unreadable", cached[1]
    try:
        return ("allowed", "") if cached[1].allowed(url) else ("disallowed", "robots-disallowed")
    except robots_rules.RobotsUnsupported:
        return "unreadable", "robots-unsupported"        # a URL the matcher cannot judge is not allowed


LINK_DROP_BASE = 6          # a listing needs at least this many links on record before a sudden drop is judged


def _page_429(robots: dict[str, Any], url: str, exc: static_fetch.StaticFetchError) -> None:
    """A page (not its robots.txt) answered 429, so the host asked to be left alone. Whatever else this run does with the
    origin it stops asking: the per-run answer becomes the same "unreadable, told to wait" a remembered 429 gives, in every
    round (also one that may not write). A production round also keeps the wait it asked for."""
    origin = static_fetch.parse_url(url).origin
    robots[origin] = ("unreadable", "http-429:backoff")
    store = getattr(robots, "store", None)
    if store is not None:
        store.record_backoff(origin, "http-429", exc.retry_after)


def _article_details(entry: dict[str, Any], items: list[Item], fetcher: static_fetch.StaticFetcher,
                     robots: dict[str, Any], reference: date, max_age: int, limit: float) -> list[Item]:
    """The offered items with title, date and excerpt read from each article's own page.

    An item whose page cannot be read or states no title is left out: the listing's text is not used in its place. A
    page stating no date keeps the day the link was first seen, and the excerpt says so; a stated date outside the age
    window drops the item.
    """
    out: list[Item] = []
    for item in items:
        budget = fetcher.budget(static_fetch.SOURCE_SECONDS, limit=limit)
        try:
            if _static_robots(fetcher, item.url, robots, budget)[0] != "allowed":
                continue
            page = fetcher.get(item.url, budget)
        except static_fetch.StaticFetchError as exc:
            if exc.reason == "http-429":
                _page_429(robots, item.url, exc)
                break
            continue
        title, day, about = static_extract.article_details(static_fetch.decode(page), item.publisher)
        title, about = clean_text(title)[:MAX_TITLE_CHARS], clean_text(about)[:MAX_SUMMARY_CHARS]
        if not title or (day and not _within(day, reference, max_age)):
            continue
        if not day:
            about = f"First seen {item.published}; the page states no date. {about}".strip()
        out.append(replace(item, title=title, published=day or item.published, summary=about))
    return out


def _static_read(entry: dict[str, Any], fetcher: static_fetch.StaticFetcher, robots: dict[str, Any],
                 previous: dict[str, Any], settings: dict[str, Any], reference: date, max_age: int,
                 limit: float) -> dict[str, Any]:
    """Everything one static source does, with no effect on the run: robots.txt, the page, the content checks and the
    comparison with the baseline. Returns what happened; the caller records it.

    `outcome` is checked, blocked, unavailable or robots, with one fixed `reason` code (never a URL, a status text or a
    server message). A page that is not a complete accepted 200 with readable content is never `checked`.
    """
    out: dict[str, Any] = {"outcome": "unavailable", "reason": "", "detail": "", "robots": "", "status": None,
                           "bytes": None, "links": None, "text_chars": None, "digest": "", "items": [], "state": None}
    budget = fetcher.budget(static_fetch.SOURCE_SECONDS, limit=limit)
    try:
        verdict, why = _static_robots(fetcher, entry["url"], robots, budget)
        out["robots"] = verdict
        if verdict == "disallowed":
            out.update(outcome="robots", reason=why)
            return out
        if verdict == "unreadable":
            # `why` is the fixed code of the fetch that failed (http-403, dns-failed, ...); a source that only ran out of
            # its own allowance reports that instead
            if why in ("budget", "request-limit", "timeout"):
                out["reason"] = why
            else:
                out.update(reason="robots-unreadable", detail=why)
            return out
        page = fetcher.get(entry["url"], budget)
    except static_fetch.StaticFetchError as exc:
        if exc.reason == "http-429":                  # only the page itself can get here: a robots.txt 429 is judged above
            _page_429(robots, entry["url"], exc)
        out.update(outcome="blocked" if exc.blocked else "unavailable", reason=exc.reason, detail=exc.detail,
                   status=exc.status)
        return out
    out.update(status=200, bytes=len(page.body))
    mode = entry.get("mode", "listing")
    raw_html = static_fetch.decode(page)
    try:
        markdown, title = static_extract.html_to_markdown(raw_html, mode, budget.deadline, budget.clock)
    except static_extract.ExtractTimeout:
        out["reason"] = "budget"
        return out
    except static_extract.ExtractTruncated:
        # more than we can take whole (text over the cap, or a listing with more links than we list): never cut and
        # judged, and never a baseline
        out.update(outcome="blocked", reason="content-cap")
        return out
    out.update(text_chars=len(static_extract.visible_text(markdown)),
               digest=hashlib.sha256(markdown.encode("utf-8")).hexdigest()[:16])
    problem = static_extract.page_problem(raw_html, markdown, title, mode, min_text=entry.get("min_text_chars"),
                                          expect_text=entry.get("expect_text"))
    links: list[dict[str, str]] = []
    if mode == "listing":
        links = listing_links(markdown, entry["url"], entry.get("hosts", []), entry.get("link_prefix", "/"), reference,
                              entry.get("dated_links_only") is True)
        out["links"] = len(links)
        if not problem and len(links) < int(entry.get("min_links", 1)):
            problem = "no-links"
        before = previous.get("link_count") if previous.get("extractor") == STATIC_EXTRACTOR else None
        if (not problem and isinstance(before, int) and before >= LINK_DROP_BASE and len(links) * 2 < before
                and entry.get("allow_link_drop") is not True):
            # A listing that lost more than half of its links is more likely a damaged or partial page than a purge.
            # The way out is a reviewed `allow_link_drop: true` on the entry, or a fresh baseline for the source.
            problem = "link-drop"
    if problem:
        out["reason"] = problem
        return out
    # The baseline keeps at most MAX_STATE_LINKS links (or MAX_STATE_LINES line digests). A page with more cannot be
    # recorded whole, and what is not recorded would be offered as new the next day: it is held instead.
    if mode == "listing" and len(links) > MAX_STATE_LINKS:
        out.update(outcome="blocked", reason="too-many-links")
        return out
    if mode != "listing" and len(dict.fromkeys(_line_digest(line) for line in _page_lines(markdown))) > MAX_STATE_LINES:
        out.update(outcome="blocked", reason="too-many-lines")
        return out
    reply = {"success": True, "data": {"markdown": markdown, "metadata": {"statusCode": 200, "title": title}}}
    items, new_state, _answered = _watch_one(entry, reply, previous, settings, reference, max_age,
                                             extractor=STATIC_EXTRACTOR)       # a 200 with content is always "read"
    if mode == "listing" and (new_state or previous).get("link_count") != len(links):
        new_state = {**(new_state or previous), "link_count": len(links)}
    if entry.get("details") == "article":
        items = _article_details(entry, items, fetcher, robots, reference, max_age, limit)
    out.update(outcome="checked", items=items, state=new_state)
    return out


def _watch_static(entry: dict[str, Any], fetcher: static_fetch.StaticFetcher, robots: dict[str, Any],
                  previous: dict[str, Any], settings: dict[str, Any], reference: date, max_age: int,
                  limit: float, result: PageWatchResult) -> None:
    """Run one static source and record it. An unexpected error in it is that source's `internal-error`, not the run's.

    In "observe" mode (the default) the source is fetched and judged under every rule, but the run takes nothing from
    it: no baseline change, no item, no entry in attempted, checked or failed (so no freshness claim). What happened is
    kept in `result.observations`, which the CLI writes outside the repository, and in `result.sources`.
    """
    source = entry["id"]
    live = settings.get("static_mode") == "live"
    try:
        out = _static_read(entry, fetcher, robots, previous, settings, reference, max_age, limit)
    except Exception:  # noqa: BLE001 -- containment: only this source is lost; KeyboardInterrupt and SystemExit pass
        out = {"outcome": "unavailable", "reason": "internal-error", "detail": "", "robots": "", "status": None,
               "bytes": None, "links": None, "text_chars": None, "digest": "", "items": [], "state": None}
    outcome, reason, detail = out["outcome"], out["reason"], out["detail"]
    result.observations.append({"id": source, "mode": "live" if live else "observe", "outcome": outcome,
                                "reason": reason, "detail": detail, "robots": out["robots"],
                                "http_status": out["status"], "bytes": out["bytes"], "links": out["links"],
                                "text_chars": out["text_chars"], "digest": out["digest"]})
    if not live:
        result.note(source, "static", "observed" if outcome == "checked" else outcome, reason, detail)
        print(f"[fetch] page_watch observe {source}: " + ("read" if outcome == "checked" else reason)
              + (f" ({detail})" if detail and outcome != "checked" else ""))
        return
    result.attempted.append(source)
    if outcome == "checked":
        result.checked.append(source)
        result.static_checked.append(source)
        result.note(source, "static", "checked")
        if out["state"] is not None:
            result.state["sources"][source] = out["state"]
        result.items.extend(out["items"])
        return
    (result.robots_skipped if outcome == "robots" else result.failed).append(source)
    result.note(source, "static", outcome, reason, detail)
    print(f"[fetch] page_watch skip {source}: {reason}" + (f" ({detail})" if detail else ""))


def fetch_page_watch(config: Config, reference: date | None = None,
                     state: dict[str, Any] | None = None, robots_store: Any = None) -> PageWatchResult:
    """Watch official pages that have no feed, through the loopback Firecrawl only.

    For each entry: robots.txt is checked, then `POST {endpoint}/v2/scrape` asks for
    markdown and changeTracking. A page Firecrawl reports `removed` gives no item;
    otherwise the radar compares it with its own baseline in `state`:

    - listing: every first-party post link is recorded with the day it was first seen.
      Each run offers, as one item each, the links still inside `filters.max_age_days`
      -- by the date the link states or, for a link that appeared after the first
      look, the day it was first seen -- at most `max_items_per_source` per run, least
      recently offered first, so an overflow is offered on the next run. The repeat
      guard (`recent_urls`) keeps a published one from being picked again;
    - page: a page with lines it did not have last time becomes one item pointing at
      the page, the new lines as its excerpt, dated the run day. Lines that only stamp
      an update time ("Last updated …", "©") are ignored.

    Each attempted entry ends up in exactly one of `checked`, `failed` (the page or
    Firecrawl's scrape of it failed: non-2xx, success:false, 408, a 5xx with a
    Firecrawl error code) or `robots_skipped`. The channel stops as `unavailable`, the
    baseline kept, when Firecrawl itself does not answer (refused, client timeout,
    502/503/504, a 5xx without an error code or UNKNOWN_ERROR, not JSON) or after
    MAX_CONSECUTIVE_5XX page failures in a row answered with a 5xx.
    """
    reference = reference or datetime.now(timezone.utc).date()
    previous_state = state if isinstance(state, dict) else {}
    known = previous_state.get("sources") if previous_state.get("schema") == PAGE_STATE_SCHEMA else None
    known = known if isinstance(known, dict) else {}
    result = PageWatchResult(state={"schema": PAGE_STATE_SCHEMA, "sources": dict(known)})
    settings = page_watch_settings(config)
    entries = _resolve_page_watch(config.sources)
    if not settings["enabled"] or not entries:
        return result
    result.enabled = True
    try:
        max_age = int(config.sources.get("filters", {}).get("max_age_days", 30))
    except (TypeError, ValueError):
        max_age = 30
    static_run = any(entry.get("fetcher") == "static" for entry in entries)
    hosted_runner = os.environ.get("GITHUB_ACTIONS", "").strip().lower() == "true"
    firecrawl_down = False
    if len(entries) > settings["max_entries"]:
        print(f"[fetch] page_watch: watching the first {settings['max_entries']} of {len(entries)} entries")
        entries = entries[:settings["max_entries"]]
    # The Firecrawl service's address is only judged when an entry this run plans goes through it: a run of static
    # sources only never uses it, so a bad endpoint says nothing about that channel and must not report it unavailable.
    firecrawl_planned = any(entry.get("fetcher") != "static" for entry in entries)
    if firecrawl_planned and loopback_endpoint(settings["endpoint"]) is None:
        # An endpoint that is not loopback stops every Firecrawl source. Static sources do not use it and go on.
        print("[fetch] page_watch: refusing a Firecrawl endpoint that is not on a loopback "
              "address (127.0.0.1, localhost, ::1); channel skipped")
        result.unavailable = True
        firecrawl_down = True
        if not static_run:
            return result
    if static_run:
        result.planned = [entry["id"] for entry in entries]
    deadline = time.monotonic() + settings["budget"]
    robots = _PageRobots(robots_store)
    static_robots = _StaticRobots(robots_store)
    fetcher: static_fetch.StaticFetcher | None = None
    strikes = _Strikes()
    try:
        blocked: frozenset[str] | None = host_policy.blocked_hosts(config.sources)
    except host_policy.HostPolicyUnreadable:
        blocked = None                       # an unknown policy is not an empty one: no entry is requested
    for index, entry in enumerate(entries):
        if time.monotonic() >= deadline:
            print(f"[fetch] page_watch: time budget of {settings['budget']:.0f}s spent; "
                  f"{entry['id']} and later entries wait for the next run")
            for rest in entries[index:]:
                result.note(rest["id"], rest.get("fetcher", "firecrawl"), "not-attempted", "budget")
            break
        why = (host_policy.refusal(entry.get("url"), blocked=blocked) if blocked is not None
               else host_policy.UNREADABLE)
        if why:
            # Normally unreachable (an entry that is on keeps its host out of the policy), and a second guard for the
            # case that matters: nothing is sent to a host the policy refuses, whichever fetcher the entry names.
            print(f"[fetch] page_watch skip {entry['id']}: {why}, not requested")
            result.note(entry["id"], entry.get("fetcher", "firecrawl"), "not-attempted", why)
            continue
        if entry.get("fetcher") == "static":
            if hosted_runner:
                # The hosted fallback workflow (.github/workflows/daily.yml) runs this code on GitHub's machines, outside the
                # host's egress guard and where nothing it writes outside the repository survives: static sources are host-only.
                result.note(entry["id"], "static", "not-attempted", "hosted-runner")
                continue
            if fetcher is None:
                fetcher = STATIC_FETCHER_FACTORY()
            _watch_static(entry, fetcher, static_robots, known.get(entry["id"], {}), settings, reference,
                          max_age, deadline, result)
            continue
        if firecrawl_down:
            result.note(entry["id"], "firecrawl", "not-attempted", "firecrawl-unavailable")
            continue
        try:
            allowed = _robots_allows(settings, entry["url"], robots, strikes)
            result.firecrawl_answered = True      # _robots_allows returns only after Firecrawl replied (or raises FirecrawlUnavailable)
            if not allowed:
                print(f"[fetch] page_watch skip {entry['id']}: robots.txt disallows {entry['url']}")
                result.attempted.append(entry["id"])
                result.robots_skipped.append(entry["id"])
                if _page_previously_allowed(robots, entry["url"]):
                    result.robots_newly_denied.append(entry["id"])
                result.note(entry["id"], "firecrawl", "robots",
                            UNSUPPORTED_URL if entry["url"] in robots.unsupported else "robots-disallowed")
                continue
            reply = firecrawl_post(settings["endpoint"], "/v2/scrape", {
                "url": entry["url"],
                "formats": ["markdown", {"type": "changeTracking", "modes": ["git-diff"],
                                         "tag": CHANGE_TAG}],
                # A listing's links can sit outside what Firecrawl calls main content;
                # only links under link_prefix are used, so the rest is harmless.
                "onlyMainContent": entry.get("mode", "listing") == "page",
                "timeout": int(settings["timeout"] * 1000),
                "maxAge": 0,
                # No stealth proxy: a site that blocks a plain request is not worked around.
                "proxy": "basic",
                "blockAds": True,
                "removeBase64Images": True,
            }, settings["timeout"] + 10)
            strikes.note(reply)
        except FirecrawlUnavailable as exc:
            print(f"[fetch] page_watch: local Firecrawl unavailable ({exc}); channel skipped")
            result.unavailable = True
            firecrawl_down = True        # later Firecrawl sources are not tried; static sources of the run still go on
            result.note(entry["id"], "firecrawl", "not-attempted", "firecrawl-unavailable")
            continue
        result.attempted.append(entry["id"])
        items, new_state, answered = _watch_one(entry, reply, known.get(entry["id"], {}),
                                                settings, reference, max_age)
        (result.checked if answered else result.failed).append(entry["id"])
        result.note(entry["id"], "firecrawl", "checked" if answered else "unavailable", "" if answered else "page-failed")
        if new_state is not None:
            result.state["sources"][entry["id"]] = new_state
        result.items.extend(items)
    if result.attempted:
        print(f"[fetch] page_watch: {len(result.items)} items from {len(result.checked)}/"
              f"{len(result.attempted)} pages ({len(result.failed)} failed, "
              f"{len(result.robots_skipped)} disallowed by robots.txt)")
    return result


def baseline_items(config: Config) -> list[Item]:
    """Curated landmark entries; they ship with the repo and need no network."""
    items: list[Item] = []
    for raw in config.baseline.get("items", []):
        items.append(
            Item(
                id=f"baseline:{raw['id']}",
                title=raw["title"],
                url=raw["url"],
                publisher=raw.get("publisher", ""),
                source_id="baseline",
                evidence=raw.get("evidence", "M"),
                published=str(raw.get("date", "")),
                summary=raw.get("why", {}).get("en", ""),
                lane=raw.get("lane", "foundation"),
                # A curated lane is an editorial decision; the classifier must not
                # overrule it, and several entries carry no lane keyword at all.
                lane_locked="lane" in raw,
                numbers=list(raw.get("numbers", [])),
            )
        )
    return items


@dataclass
class FetchReport:
    """What the network round actually returned, so degradation stays visible."""

    items: list[Item] = field(default_factory=list)
    attempted: list[str] = field(default_factory=list)
    failed: list[str] = field(default_factory=list)
    # Answered, but only through a stand-in endpoint: served today, broken all the same.
    fallback: list[str] = field(default_factory=list)
    # Channels whose local service did not answer (page_watch without Firecrawl): not
    # a source failing, and nothing a source repair could fix.
    unavailable: list[str] = field(default_factory=list)
    # page_watch entries that were attempted but not read (page failed or robots.txt
    # disallowed). Kept apart from `failed`: `failed` feeds pairadar.health's
    # struggling list and the source-repair job, which can only repair a declared feed.
    page_failed: list[str] = field(default_factory=list)
    # Feeds robots.txt refused (not requested, not failing), and why: disallowed,
    # forbidden (401/403) or unreachable (5xx, 429, no answer).
    robots_skipped: list[str] = field(default_factory=list)
    robots_reasons: dict[str, str] = field(default_factory=dict)
    # Why a host is `unreachable`, for the feeds in `robots_skipped` whose host is: feed id -> one of ROBOTS_DETAILS
    # (`no-answer`, `http-429`, `http-5xx`, `not-robots-txt`, `unjudgeable`, `other`). It adds to `robots_reasons`, never replaces it.
    robots_detail: dict[str, str] = field(default_factory=dict)
    # The refusals above that the reader before `robots_rules` (RFC 9309 wildcards, longest match) would have allowed:
    # feed or page id -> reason ("refused" for a Firecrawl page). The first runs after the rule change show what it cost.
    robots_newly_denied: dict[str, str] = field(default_factory=dict)
    # Why a feed in `failed` gave nothing, when the reader says (GitHub releases: `moved`, `rate-limited`, `not-found`,
    # `unavailable`, `bad-reply`, `bad-config`): feed id -> fixed code. `moved` means the configuration needs the new name.
    failed_reasons: dict[str, str] = field(default_factory=dict)
    # pairadar.heat.Signals from the public attention APIs (None offline).
    signals: Any = None
    # The page_watch baseline after this run, for the caller to keep.
    page_state: dict[str, Any] = field(default_factory=dict)
    # PageWatchResult.summary(): explicit ids per outcome, for the freshness evidence.
    page_watch: dict[str, Any] = field(default_factory=lambda: PageWatchResult().summary())
    # What each static source showed this run (see PageWatchResult.observations). Not part of to_dict(): that goes
    # into the published radar/latest.json; the CLI writes this to the state directory instead.
    page_watch_observations: list[dict[str, Any]] = field(default_factory=list)
    # PageWatchResult.detail(): per-source outcomes for the private freshness evidence; likewise never in to_dict().
    page_watch_detail: dict[str, Any] = field(default_factory=dict)

    @property
    def answered(self) -> list[str]:
        return [source for source in self.attempted
                if source not in self.failed and source not in self.page_failed]

    def to_dict(self) -> dict[str, Any]:
        counts: dict[str, int] = {}
        for item in self.items:
            counts[item.source_id] = counts.get(item.source_id, 0) + 1
        return {
            "items": len(self.items),
            "attempted": len(self.attempted),
            "answered": len(self.answered),
            "failed": sorted(self.failed),
            "fallback": sorted(self.fallback),
            "unavailable": sorted(self.unavailable),
            "robots_skipped": sorted(self.robots_skipped),
            "robots_reasons": dict(sorted(self.robots_reasons.items())),
            "robots_detail": dict(sorted(self.robots_detail.items())),
            "robots_newly_denied": dict(sorted(self.robots_newly_denied.items())),
            "failed_reasons": dict(sorted(self.failed_reasons.items())),
            "signals": self.signals.summary() if self.signals is not None else None,
            "per_source": counts,
            "page_watch": dict(self.page_watch),
        }


def fetch_all(config: Config, offline: bool = False, reference: date | None = None,
              page_state: dict[str, Any] | None = None, robots_store: Any = None) -> FetchReport:
    """Collect live items. In offline mode nothing is fetched (used by CI and tests).

    `page_state` is the page_watch baseline from the last run; the updated one comes
    back as `report.page_state`. `robots_store` (a `robots_store.RobotsStore`, only passed by the CLI) keeps the static
    sources' robots.txt answers between runs; without it every run asks for them.
    """
    if offline:
        print("[fetch] offline mode: skipping network sources")
        return FetchReport()
    report = FetchReport()
    robots = RobotsCache(store=robots_store)
    if config.sources.get("arxiv", {}).get("enabled", False):
        report.attempted.append("arxiv")
        arxiv_items, answered = fetch_arxiv(config, reference, report)
        report.items.extend(arxiv_items)
        if not answered:
            report.failed.append("arxiv")
    feed_items, failed = fetch_feeds(config, robots=robots, skipped=report.robots_skipped,
                                     reasons=report.robots_reasons, newly_denied=report.robots_newly_denied,
                                     failures=report.failed_reasons, details=report.robots_detail)
    report.attempted.extend(feed["id"] for feed in enabled_feeds(config.sources)
                            if feed["id"] not in report.robots_skipped)
    report.items.extend(feed_items)
    report.failed.extend(failed)
    watched = fetch_page_watch(config, reference, page_state, robots_store)
    report.items.extend(watched.items)
    report.attempted.extend(watched.attempted)
    report.page_failed.extend([*watched.failed, *watched.robots_skipped])
    report.robots_newly_denied.update({source: "refused" for source in watched.robots_newly_denied})
    report.page_state = watched.state
    report.page_watch = watched.summary()
    report.page_watch_observations = watched.observations
    report.page_watch_detail = watched.detail()
    if watched.unavailable:
        report.unavailable.append("page_watch")
    from . import heat  # heat builds on distill, which imports this module
    report.signals = heat.fetch_signals(config, reference or datetime.now(timezone.utc).date(), robots)
    print(f"[fetch] collected {len(report.items)} raw items from "
          f"{len(report.answered)}/{len(report.attempted)} sources")
    if report.failed:
        print(f"[fetch] no answer from: {', '.join(sorted(report.failed))}")
    if report.page_failed:
        print(f"[fetch] page_watch pages not read: {', '.join(sorted(report.page_failed))}")
    if report.fallback:
        print(f"[fetch] served by a fallback: {', '.join(sorted(report.fallback))}")
    if report.unavailable:
        print(f"[fetch] channel unavailable: {', '.join(sorted(report.unavailable))}")
    if report.robots_skipped:
        print("[fetch] robots.txt refuses: " + ", ".join(
            f"{source} ({report.robots_reasons.get(source, '?')}"
            + (f": {report.robots_detail[source]}" if source in report.robots_detail else "") + ")"
            for source in sorted(report.robots_skipped)))
    if report.signals.failed:
        print(f"[fetch] attention signals not read: {', '.join(sorted(report.signals.failed))}")
    return report


def source_weight(config: Config, source_id: str) -> float:
    if source_id == "arxiv":
        return float(config.sources.get("arxiv", {}).get("weight", 1.0))
    for feed in [*config.sources.get("feeds", []), *config.sources.get("page_watch", [])]:
        if feed.get("id") == source_id:
            return float(feed.get("weight", 1.0))
    return 1.0


def metadata(config: Config) -> dict[str, Any]:
    feeds: list[dict[str, Any]] = enabled_feeds(config.sources)
    return {
        "feed_count": len(feeds),
        "arxiv_queries": len(config.sources.get("arxiv", {}).get("queries", [])),
    }
