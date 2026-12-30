"""HTML to the markdown shape page_watch reads, and the checks that decide whether a 200 is the page.

Standard library only. `html_to_markdown` produces what `fetch.listing_links` and `fetch._page_lines` already
consume: links as `[text](href)`, one block per line, headings with `# `. It never executes anything and drops
script, style, noscript, template, svg, iframe, object and canvas content.

`page_problem` is deliberately conservative and heuristic: a 200 that looks like a challenge, an interstitial or an
empty JavaScript shell is not the target page. It cannot recognise every disguised page; that residual risk is stated
in docs/METHODOLOGY.md, and a page it cannot vouch for stays unread with its baseline untouched.
"""
from __future__ import annotations

import html.parser
from datetime import datetime
import re
import time
from typing import Callable

MAX_MARKDOWN_CHARS = 200_000
MAX_HREF_CHARS = 500
# a listing with more links than this is refused whole (ExtractTruncated), not cut: its list of links is what it is for
MAX_ANCHORS = 3_000
FEED_CHUNK = 65_536
# visible text a page-mode source must have before it counts as the page
MIN_PAGE_TEXT_CHARS = 300
MIN_PAGE_LINES = 5

_SKIP = frozenset({"script", "style", "noscript", "template", "svg", "iframe", "object", "canvas", "head"})
_BLOCK = frozenset({
    "p", "div", "li", "ul", "ol", "tr", "table", "br", "hr", "section", "article", "header", "footer", "nav", "main",
    "blockquote", "pre", "dt", "dd", "dl", "figure", "figcaption", "aside", "form", "h1", "h2", "h3", "h4", "h5", "h6",
    "td", "th", "details", "summary", "address"})
_CHROME = frozenset({"nav", "header", "footer", "aside", "form"})
_MAIN = frozenset({"main", "article"})
_HEADING = re.compile(r"^h[1-6]$")
_WS = re.compile(r"\s+")
_BAD_HREF = re.compile(r"^\s*(#|javascript:|mailto:|tel:|data:|vbscript:)", re.I)

# a page whose <title> says this is a gate, not the page
_GATE_TITLE = re.compile(
    r"^\W*(just a moment|attention required|access denied|forbidden|403\b|429\b|robot or human|are you a (robot|human)|"
    r"verify you are (a )?human|security check|checking (your|the) browser|please wait|pardon our interruption|"
    r"request (blocked|denied|rejected)|one more step|human verification|sign in|log in|login|"
    r"before you continue|cookie (consent|settings)|consent)\b", re.I)
# markers that name a bot-management product; only decisive on a page with little visible text
_GATE_MARKERS = ("cf-chl-", "cdn-cgi/challenge-platform", "challenge-form", "awswaf", "aws-waf", "_incapsula_",
                 "px-captcha", "captcha-delivery.com", "perimeterx", "datadome", "akamai bot manager")


def _href(raw: str | None) -> str:
    if not raw or _BAD_HREF.match(raw):
        return ""
    href = raw.strip()
    if not href or len(href) > MAX_HREF_CHARS or any(ord(ch) < 0x21 and ch != " " for ch in href):
        return ""
    return href.replace(" ", "%20").replace("(", "%28").replace(")", "%29").replace("<", "%3C").replace(">", "%3E")


class _Extractor(html.parser.HTMLParser):
    def __init__(self, cards: bool = False) -> None:
        super().__init__(convert_charrefs=True)
        self.lines: list[tuple[str, bool, bool]] = []     # text, inside main/article, inside chrome
        self.title = ""
        self._buf: list[str] = []
        self._skip = 0
        self._main = 0
        self._chrome = 0
        self._href = ""
        self._anchor: list[str] = []
        self._cards = cards                               # listing: a heading inside a link is the link's title
        self._card: list[list[int]] = []
        self._in_title = False
        self._heading = False
        self._anchors = 0
        self.over_anchors = False

    # --- line handling -------------------------------------------------------------------------------
    def _flush(self) -> None:
        text = _WS.sub(" ", "".join(self._buf)).strip()
        self._buf = []
        if text:
            line = ("# " + text) if self._heading else text
            self.lines.append((line, self._main > 0, self._chrome > 0))
        self._heading = False

    def _add(self, text: str) -> None:
        (self._anchor if self._href else self._buf).append(text)

    # --- parser callbacks ----------------------------------------------------------------------------
    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "title":
            self._in_title = True
            return
        if tag in _SKIP:
            if tag != "head":
                self._skip += 1
            return
        if self._skip:
            return
        if tag in _BLOCK:
            self._flush()
            if self._href:
                self._anchor.append(" ")
                if _HEADING.match(tag) and self._cards:
                    self._card.append([len(self._anchor)])
            if _HEADING.match(tag):
                self._heading = True
        if tag in _MAIN:
            self._main += 1
        if tag in _CHROME:
            self._chrome += 1
        if tag == "a" and not self._href:
            href = _href(dict(attrs).get("href"))
            if href and self._anchors >= MAX_ANCHORS:
                self.over_anchors = True             # this link is kept as plain text only; the caller decides what that means
            elif href:
                self._anchors += 1
                self._href = href
                self._anchor = []
        elif tag == "br":
            self._flush()

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in ("br", "hr"):
            if not self._skip:
                self._flush()

    def handle_endtag(self, tag: str) -> None:
        if tag == "title":
            self._in_title = False
            return
        if tag in _SKIP:
            if tag != "head" and self._skip:
                self._skip -= 1
            return
        if self._skip:
            return
        if tag == "a" and self._href:
            title, rest = self._anchor, []
            if len(self._card) == 1 and len(self._card[0]) == 2:      # one whole heading: a card
                start, end = self._card[0]
                if len("".join(self._anchor[start:end]).strip()) >= 4:
                    title, rest = self._anchor[start:end], self._anchor[:start] + self._anchor[end:]
            text = _WS.sub(" ", "".join(title)).strip()
            if text:
                after = _WS.sub(" ", "".join(rest)).strip()
                self._buf.append(f"[{text}]({self._href}) {after}".rstrip())
            self._href, self._anchor, self._card = "", [], []
        if tag in _BLOCK:
            if self._href:
                if _HEADING.match(tag) and self._card and len(self._card[-1]) == 1:
                    self._card[-1].append(len(self._anchor))
                self._anchor.append(" ")
            self._flush()
        if tag in _MAIN and self._main:
            self._main -= 1
        if tag in _CHROME and self._chrome:
            self._chrome -= 1

    def handle_data(self, data: str) -> None:
        if self._in_title:
            if len(self.title) < 300:
                self.title += data
            return
        if not self._skip and data:
            # square brackets are markdown here: a page must not be able to write a link into the text it gives us
            self._add(data.replace("[", " ").replace("]", " "))

    def close(self) -> None:
        super().close()
        self._flush()


class ExtractTimeout(Exception):
    """The page took longer to parse than the source's deadline allows."""


class ExtractTruncated(Exception):
    """The page has more than we can take whole: more text than MAX_MARKDOWN_CHARS, or (listing) more links than MAX_ANCHORS."""


def html_to_markdown(text: str, mode: str = "listing", deadline: float | None = None,
                     clock: Callable[[], float] = time.monotonic) -> tuple[str, str]:
    """(markdown, title). `listing` keeps every line; `page` keeps main/article text when the page has any, else
    everything outside nav, header, footer, aside and form.

    The text is fed to the parser in chunks; when `deadline` (a time on `clock`) has passed between two chunks this
    raises ExtractTimeout, so adversarial markup cannot hold a source past its budget. Nothing is cut silently: the
    selected text over MAX_MARKDOWN_CHARS, or (listing) more than MAX_ANCHORS links, raises ExtractTruncated. The input
    is at most the fetcher's 2 MB, so the parser's own output is bounded without a cap inside it.
    """
    parser = _Extractor(cards=mode == "listing")
    try:
        for start in range(0, len(text), FEED_CHUNK):
            if deadline is not None and clock() >= deadline:
                raise ExtractTimeout()
            parser.feed(text[start:start + FEED_CHUNK])
        if deadline is not None and clock() >= deadline:
            raise ExtractTimeout()
        parser.close()
    except ExtractTimeout:
        raise
    except Exception:  # noqa: BLE001 -- malformed markup is an unreadable page, not a crash
        return "", ""
    lines = parser.lines
    if mode == "page":
        in_main = [line for line in lines if line[1]]
        lines = in_main or [line for line in lines if not line[2]]
    markdown = "\n".join(line for line, _, _ in lines)
    # Nothing is cut silently: content the caller cannot take whole is reported, never passed on as the page.
    if len(markdown) > MAX_MARKDOWN_CHARS:
        raise ExtractTruncated("text")
    if mode == "listing" and parser.over_anchors:
        raise ExtractTruncated("links")      # a page-mode source keeps the text of the links it cannot list
    return markdown, _WS.sub(" ", parser.title).strip()[:300]


def visible_text(markdown: str) -> str:
    return re.sub(r"\]\([^)]*\)", "", markdown).replace("[", "")


def page_problem(raw_html: str, markdown: str, title: str, mode: str, *, min_text: int | None = None,
                 expect_text: str | None = None) -> str:
    """"" when the extracted page may be read, else a fixed reason: `challenge`, `empty-page`, `marker-missing`.

    `min_text` and `expect_text` are the source's own sanity settings: the least visible text a page-mode source
    must have (default MIN_PAGE_TEXT_CHARS) and a string that must appear in it (case-insensitive). They show that the
    page is not an obvious wrong page; they do not show that it is the right one or complete.
    """
    head = raw_html[:200_000].lower()
    text = visible_text(markdown)
    if _GATE_TITLE.match(title or "") and len(text) < 2_000:
        return "challenge"
    if any(marker in head for marker in _GATE_MARKERS) and len(text) < 1_500:
        return "challenge"
    if mode == "page":
        lines = [line for line in markdown.splitlines() if len(line.strip()) >= 3]
        if len(text) < (MIN_PAGE_TEXT_CHARS if min_text is None else min_text) or len(lines) < MIN_PAGE_LINES:
            return "empty-page"
    elif not markdown.strip():
        return "empty-page"
    if expect_text and expect_text.lower() not in text.lower():
        return "marker-missing"
    return ""


class _ArticleHead(html.parser.HTMLParser):
    """The few things an article page says about itself: its meta tags, title, JSON-LD and the first <time> after <h1>."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.meta: dict[str, str] = {}
        self.title = self.ld = self.time = ""
        self._in = ""
        self._seen_h1 = False

    def handle_starttag(self, tag, attrs):
        values = {key: value or "" for key, value in attrs}
        if tag == "meta":
            name = (values.get("property") or values.get("name") or values.get("itemprop") or "").lower()
            if name and values.get("content"):
                self.meta.setdefault(name, values["content"])
        elif tag == "title":
            self._in = "title"
        elif tag == "script" and values.get("type", "").lower() == "application/ld+json":
            self._in = "ld"
        elif tag == "h1":
            self._seen_h1 = True
        elif tag == "time" and self._seen_h1 and not self.time:
            self.time = values.get("datetime", "")

    def handle_endtag(self, tag):
        if tag in ("title", "script"):
            self._in = ""

    def handle_data(self, data):
        if self._in == "title" and len(self.title) < 1000:
            self.title += data
        elif self._in == "ld" and len(self.ld) < 100_000:
            self.ld += data


def _without_site(title: str, site: str) -> str:
    """`title` without its trailing "| Site" part.

    Only the end is ever cut, so a headline that names the company stays whole: the last part when it is the site's
    name, else the part before it when that begins with the name and has at most three words (a name before a tagline).
    """
    def bare(text: str) -> str:
        return re.sub(r"[\W_]+", "", text).lower()

    words = [w for w in site.split() if w.lower() not in ("blog", "news", "press")]
    name = bare(" ".join(words))
    gaps = list(re.finditer(r"\s+[|\u2013\u2014-]\s+", title))
    if not name or not gaps:
        return title
    if bare(title[gaps[-1].end():]) in (name, bare(words[0])):      # "| Agility" for "Agility Robotics Press"
        return title[:gaps[-1].start()]
    if len(gaps) > 1:
        part = title[gaps[-2].end():gaps[-1].start()]
        if bare(part).startswith(name) and len(part.split()) <= 3:
            return title[:gaps[-2].start()]
    return title


def article_details(raw_html: str, site: str) -> tuple[str, str, str]:
    """(title, day, description) as the article page states them; an empty string for what it does not state.

    The title is `og:title`, else `<title>`, without a trailing "| Site" part that names `site`. The day is taken only
    from `article:published_time`, `datePublished` (meta or JSON-LD) or the first `<time datetime>` after the heading.
    """
    head = _ArticleHead()
    try:
        head.feed(raw_html)
        head.close()
    except Exception:  # noqa: BLE001 -- a page the parser cannot take states nothing
        return "", "", ""
    title = " ".join((head.meta.get("og:title") or head.title).split())
    title = _without_site(title, site)
    stated = re.search(r'"datePublished"\s*:\s*"([^"]+)"', head.ld)
    day = ""
    for value in (head.meta.get("article:published_time"), head.meta.get("datepublished"),
                  stated.group(1) if stated else "", head.time):
        match = re.match(r"\s*(\d{4}-\d{2}-\d{2})", value or "")
        if match:
            day = match.group(1)
            break
    about = " ".join((head.meta.get("og:description") or head.meta.get("description") or "").split())
    # Agility's press pages put the publication date, and nothing else, in the description.
    if re.fullmatch(r"[A-Z][a-z]{2,8} \d{1,2}, \d{4}", about):
        for form in ("%b %d, %Y", "%B %d, %Y"):
            try:
                day, about = day or datetime.strptime(about, form).date().isoformat(), ""
                break
            except ValueError:
                pass
    return title, day, about
