"""Distillation layer: classify, extract quantitative claims, score and select.

The ranking is deliberately explainable — every component is a small additive term so a
reader can reconstruct why an item was picked. No opaque model sits in this path.
"""
from __future__ import annotations

import re
from datetime import date, datetime
from functools import lru_cache
from typing import Any, Iterable
from urllib.parse import parse_qsl, urlencode

from .config import Config, Item
from .fetch import source_weight

# A figure starts where no word, digit, point or comma precedes it, so "v2.5" and
# "1,000" are not read from the middle, and it keeps its thousands separators:
# "\b\d+" alone published "1,000 Hz" as "000 Hz".
_FIGURE = r"(?<![\w.,])(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?"
NUMBER_PATTERNS = (
    _FIGURE + r"\s?%",
    # "×" is not a word character, so a closing \b after it never matched.
    _FIGURE + r"\s?(?:x|×)(?![A-Za-z0-9])",
    _FIGURE + r"\s?(?:ms|Hz|hz|fps|FPS)\b",
    _FIGURE + r"\s?[BMK]?\s?(?:parameters|params)\b",
    _FIGURE + r"\s?(?:hours|episodes|demonstrations|trajectories|tasks)\b",
    _FIGURE + r"\s?(?:GB|TB|W|kg|DoF|dof)\b",
)
_NUMBER_RE = re.compile("|".join(NUMBER_PATTERNS))
# Chinese and Japanese end a sentence with a full-width mark and no space after it.
_SENTENCE_RE = re.compile(r"(?<=[.!?])\s+|(?<=[。！？])")

# Feed furniture that says nothing about the item. WordPress appends "The post
# <title> appeared first on <site>." to every description, and IEEE Spectrum opens
# each Video Friday with the same paragraph, so both used to be quoted on the page
# as if they were the source's abstract. Drupal feeds (TRI) open each description
# with the title again, the author's handle and a timestamp; Chinese outlets credit
# the writer and editor inline (作者：… 编辑：…).
BOILERPLATE = (
    re.compile(r"\s*\bThe post\b.*?\bappeared first on\b[^.]*\.?\s*$", re.S),
    re.compile(r"^\s*Video Friday is your weekly selection\b.*?Enjoy today[’']s videos!\s*", re.S),
    re.compile(r"^.{0,400}?\S+…\s+(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun), \d{2}/\d{2}/\d{4} - \d{2}:\d{2}\s*", re.S),
    re.compile(r"\s*作者\s*[：:丨|]\s*\S+\s+编辑\s*[：:丨|]\s*\S+(?: \S(?=\s))?\s*"),
    # Nature journal feeds open every description with the journal, the date and the DOI.
    re.compile(r"^\s*Nature [A-Za-z ]{2,40}, Published online: [^;]{1,40}; doi:\S+\s*"),
)

EVIDENCE_BONUS = {"O": 0.6, "R": 0.35, "M": 0.1}
SIGNAL_BONUS = {
    "closed_loop": 0.5,
    "real_robot": 0.4,
    "numbers": 0.3,
    "open_release": 0.25,
    "latency": 0.2,
    "industry_event": 0.5,
}
# Signals that mean something only for a news or announcement item: a paper that says "valuation" or
# "acquisition of" is not reporting an industry event, so a preprint never earns the bonus.
NOT_FOR_PAPERS = {"industry_event"}


def strip_boilerplate(text: str) -> str:
    for pattern in BOILERPLATE:
        text = pattern.sub("", text)
    return text.strip()


def extract_numbers(text: str, limit: int = 4) -> list[str]:
    """Pull quantitative claims out of free text, de-duplicated and order-stable."""
    found: list[str] = []
    for match in _NUMBER_RE.finditer(text):
        token = re.sub(r"\s+", " ", match.group(0)).strip()
        if token not in found:
            found.append(token)
        if len(found) >= limit:
            break
    return found


_CLAUSE_END = re.compile(r"[,;:]")


def number_context(token: str, text: str, before: int = 4, after: int = 3) -> str:
    """The few words around a figure, quoted from the source, or "" if it is not there.

    A bare `48.1% · 68.9%` does not say what was measured. Naming the metric by
    guessing from nearby words mislabels as often as not -- in "raises success rate
    and tracking accuracy by at least 24% and 47%" the nearest metric to 24% is the
    wrong one -- so the page quotes the clause instead and lets the reader see it.
    """
    alone = re.compile(r"(?<![\w.\-])" + re.escape(token) + r"(?!\w)")
    sentences = _SENTENCE_RE.split(text)
    spans = [(sentence, found.span()) for sentence in sentences if (found := alone.search(sentence))]
    if not spans:
        # only inside a range such as 12.1-17.6%: quote the whole range
        for sentence in sentences:
            if token in sentence:
                end = sentence.find(token) + len(token)
                spans = [(sentence, (sentence.rfind(" ", 0, end) + 1, end))]
                break
    if not spans:
        return ""
    sentence, (start, end) = spans[0]
    head = _CLAUSE_END.split(sentence[:start])[-1].split()[-before:]
    tail = _CLAUSE_END.split(sentence[end:])[0].split()[:after]
    return " ".join(head + [sentence[start:end]] + tail).rstrip(" .!?")


@lru_cache(maxsize=None)
def _keyword_re(keyword: str) -> re.Pattern[str]:
    """A keyword matches as a whole term, optionally pluralised.

    Plain substring matching filed a GeForce NOW launch under RL because "ppo" sits
    inside "support", read "author" as Jetson "thor" and "Android" as the DROID
    dataset. A term now has to start and end on a word boundary; a trailing "s" or
    "es" is allowed so "humanoids" and "benchmarks" still count.
    """
    return re.compile(r"(?<![a-z0-9])" + re.escape(keyword.lower()) + r"(?:e?s)?(?![a-z0-9])")


def has_term(lowered: str, keyword: str) -> bool:
    return _keyword_re(keyword).search(lowered) is not None


def count_terms(text: str, keywords: Iterable[str]) -> int:
    """How many of the keywords occur in the text, each counted once."""
    lowered = text.lower()
    return sum(1 for keyword in keywords if has_term(lowered, keyword))


def detect_signals(text: str, taxonomy: dict[str, Any]) -> list[str]:
    """Flag each signal whose keywords or pattern occur; a signal may declare both."""
    lowered = text.lower()
    signals: list[str] = []
    for signal in taxonomy.get("signals", []):
        keywords = signal.get("keywords", [])
        pattern = signal.get("pattern")
        if any(has_term(lowered, keyword) for keyword in keywords) or (
            pattern and re.search(pattern, text)
        ):
            signals.append(signal["id"])
    return signals


def lane_hits(text: str, lane: dict[str, Any]) -> int:
    """Count how many of a lane's keywords appear in the text."""
    return count_terms(text, lane["keywords"])


def anchor_hits(text: str, taxonomy: dict[str, Any]) -> int:
    """How many Physical AI anchor terms the text contains.

    Lane keywords describe *which* part of the field an item is about, and many of
    them -- benchmark, memory, fine-tuning, safety -- are just as common in posts about
    chatbots. The anchors answer the earlier question: is this about robots, embodied
    agents or the physical world at all?
    """
    return count_terms(text, taxonomy.get("anchors", []))


def classify(text: str, config: Config) -> tuple[str, int]:
    """Return (lane_id, hit_count) for the best matching lane.

    On a tie any lane with hits beats `foundation`: nearly every robot-learning paper
    names the VLA or world model it builds on, so one that also names what it does
    with it -- "Dexterous Manipulation through VLA Post-Training" -- belongs to that
    lane. Other ties go to the earlier lane.

    A text that matches no keyword at all still returns a lane, so callers that
    need topical evidence have to look at the hit count -- `select` does.
    """
    best_lane = "foundation"
    best_key = (-1.0, False)
    best_hits = 0
    for lane in config.lanes:
        hits = lane_hits(text, lane)
        key = (hits * float(lane.get("weight", 1.0)), hits > 0 and lane["id"] != "foundation")
        if key > best_key:
            best_lane, best_key, best_hits = lane["id"], key, hits
    return best_lane, best_hits


def recency_bonus(published: str, reference: date) -> float:
    try:
        age = (reference - datetime.fromisoformat(published).date()).days
    except ValueError:
        return 0.0
    if age <= 0:
        return 1.0
    if age == 1:
        return 0.8
    if age <= 3:
        return 0.5
    if age <= 7:
        return 0.25
    return 0.0


def one_liner(summary: str, max_chars: int = 240) -> str:
    """First one or two sentences of the source abstract, hard-capped."""
    summary = strip_boilerplate(summary)
    if not summary:
        return ""
    sentences = _SENTENCE_RE.split(summary)
    text = sentences[0]
    if len(text) < 110 and len(sentences) > 1:
        text = f"{text}{'' if text.endswith(('。', '！', '？')) else ' '}{sentences[1]}"
    text = text.strip()
    if len(text) > max_chars:
        cut = text[: max_chars - 1]
        # Break at a word, unless the text has none nearby (Chinese, Japanese).
        head = cut.rsplit(" ", 1)[0]
        text = (head if len(head) > max_chars // 2 else cut) + "…"
    return text


def prefilter(items: Iterable[Item], config: Config, reference: date) -> list[Item]:
    """Drop stale entries and sponsored/promotional posts before ranking.

    Feeds occasionally re-publish old posts and trade press mixes in vendor-sponsored
    articles; neither belongs on a radar that claims to show what changed today. An
    entry whose date could not be read goes too: its age is unknown, so no window
    on the page could honestly include it.
    """
    rules = config.sources.get("filters", {})
    max_age = int(rules.get("max_age_days", 30))
    phrases = [phrase.lower() for phrase in rules.get("exclude_phrases", [])]
    kept: list[Item] = []
    for item in items:
        blob = f"{item.title} {item.summary}".lower()
        if any(phrase in blob for phrase in phrases):
            continue
        try:
            age = (reference - date.fromisoformat(item.published)).days
        except ValueError:
            continue
        if age > max_age or age < -1:
            continue
        kept.append(item)
    return kept


# Press-release wording: a vendor's own announcement retold, not reporting. Matched on
# the title and the first part of the excerpt, where wire copy states it.
DEFAULT_PRESS_PATTERNS = (
    r"\bannounc(?:e|es|ed|ing)\b", r"\bpress release\b", r"\b(?:pr newswire|business wire|globe newswire)\b",
    r"\((?:nasdaq|nyse|tse|hkex|otcqx)\s*:\s*[a-z.]+\)", r"宣布", r"発表した",
)


@lru_cache(maxsize=None)
def _press_res(patterns: tuple[str, ...]) -> tuple[re.Pattern[str], ...]:
    return tuple(re.compile(pattern, re.I) for pattern in patterns)


def press_release(item: Item, config: Config) -> bool:
    """True for an announcement in press-release form (`filters.press_release`).

    A paper is never one. An official source announcing its own product is still a
    first-party statement: it is labelled and ranked lower, its evidence unchanged.
    """
    if item.evidence == "R":
        return False
    rules = config.sources.get("filters", {}).get("press_release", {})
    patterns = tuple(rules.get("patterns", DEFAULT_PRESS_PATTERNS))
    head = f"{item.title}. {item.summary[:300]}"
    return any(pattern.search(head) for pattern in _press_res(patterns))


def press_penalty(config: Config) -> float:
    return float(config.sources.get("filters", {}).get("press_release", {}).get("penalty", 0.4))


def enrich(items: Iterable[Item], config: Config, reference: date) -> list[Item]:
    """Classify, score and annotate items in place; returns a ranked copy."""
    enriched: list[Item] = []
    for item in items:
        item.summary = strip_boilerplate(item.summary)
        blob = f"{item.title}. {item.summary}"
        if item.lane_locked:
            # Keep the curated lane, but score it on its own keywords.
            lane, hits = item.lane, lane_hits(blob, config.lane(item.lane))
        else:
            lane, hits = classify(blob, config)
            if not hits and official_robotics(item):
                lane = "systems"
        item.lane = lane
        item.lane_hits = hits
        item.anchor_hits = anchor_hits(blob, config.taxonomy)
        item.signals = detect_signals(blob, config.taxonomy)
        item.numbers = item.numbers or extract_numbers(blob)
        lane_weight = float(config.lane(lane).get("weight", 1.0))
        item.score = (
            min(hits, 6) * 0.35 * lane_weight
            + EVIDENCE_BONUS.get(item.evidence, 0.1)
            + sum(SIGNAL_BONUS.get(signal, 0.0) for signal in item.signals
                  if not (signal in NOT_FOR_PAPERS and item.evidence == "R"))
            + recency_bonus(item.published, reference)
            + (source_weight(config, item.source_id) - 1.0)
        )
        if not item.lane_locked and press_release(item, config):
            item.signals.append("press_release")
            item.score -= press_penalty(config)
        enriched.append(item)
    enriched.sort(key=lambda entry: (-entry.score, entry.published, entry.title))
    return enriched


# Campaign and click tags that feeds and newsletters append; never part of what a page is.
_TRACKING = re.compile(r"^(utm(_\w+)?|fbclid|gclid|dclid|msclkid|mc_cid|mc_eid|_hsenc|_hsmi|mkt_tok"
                       r"|ref|ref_src|cmpid|ocid|oc|spm|share|rss|feed)$")
_ARXIV_URL = re.compile(
    r"^https://(?:export\.|www\.)?arxiv\.org/(?:abs|pdf|html)/"
    r"(?P<id>\d{4}\.\d{4,5}|[a-z\-]+(?:\.[a-z]{2})?/\d{7})(?:v\d+)?(?:\.pdf)?$"
)


def url_key(url: str) -> str:
    """Normalise a link so the same article compares equal across runs and feeds.

    The arXiv API names a paper `http://arxiv.org/abs/2609.01234v1` while the
    category feeds say `https://arxiv.org/abs/2609.01234`; left alone, the repeat
    guard saw two different papers and published the same one twice in a week. So
    the scheme is folded to https and an arXiv link is reduced to its abstract page
    without the version. The function is idempotent, because stored keys are fed
    back through it.

    Only tracking parameters are dropped from the query. Dropping all of it made every
    article of a site that names pages by `?id=` the same article.
    """
    base, _, query = url.strip().split("#")[0].partition("?")
    key = base.rstrip("/").lower()
    if key.startswith("http://"):
        key = "https://" + key[len("http://"):]
    match = _ARXIV_URL.match(key)
    if match:
        return f"https://arxiv.org/abs/{match.group('id')}"
    kept = sorted((name, value) for name, value in parse_qsl(query.lower(), keep_blank_values=True)
                  if not _TRACKING.match(name))
    return key + "?" + urlencode(kept) if kept else key


def deduplicate(items: Iterable[Item]) -> list[Item]:
    """Drop repeated URLs and near-identical titles, keeping the highest scored."""
    seen_urls: set[str] = set()
    seen_titles: set[str] = set()
    unique: list[Item] = []
    for item in items:
        key = url_key(item.url)
        title_key = re.sub(r"[^a-z0-9]+", "", item.title.lower())[:80]
        if key in seen_urls or (title_key and title_key in seen_titles):
            continue
        seen_urls.add(key)
        if title_key:
            seen_titles.add(title_key)
        unique.append(item)
    return unique


# Words that say nothing about which story a title tells: function words, the verbs
# press titles are built from, and the names nearly every post in the pool carries.
_STORY_STOP = frozenset("""
a an the and or of for to in on at by with from into via is are be as its it this that
your you we our how why what when new now says brings introduces launches takes meet
up vs using use can will more most first ai nvidia robot robotic robotics google
deepmind hugging face aws amazon
""".split())


def story_terms(title: str) -> frozenset[str]:
    """The distinctive words of a title, singularised."""
    terms = set()
    for word in re.findall(r"\w[\w.\-]*\w|\w", title.lower()):
        if len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
            word = word[:-1]
        if word not in _STORY_STOP and len(word) > 1:
            terms.add(word)
    return frozenset(terms)


def same_story(first: frozenset[str], second: frozenset[str]) -> bool:
    """Two titles tell one story when they share three distinctive words, and those
    make up at least half of the shorter title."""
    shared = len(first & second)
    return shared >= 3 and shared * 2 >= min(len(first), len(second))


def official_robotics(item: Item) -> bool:
    """A first-party post from a source that publishes only robotics."""
    return item.evidence == "O" and item.topical and item.source_id != "arxiv"


def qualifies(item: Item, min_score: float) -> bool:
    """The gates every pick must pass, whatever the caps say.

    A first-party post of a robotics-only source (evidence `O`, topical) needs no lane keyword: it is filed under
    systems (see `enrich`), so that a new official source is not silent for want of a word. Every other
    item needs at least one. Evidence and recency alone can clear
    `min_score`, and without this gate an off-topic hit from the broad arXiv queries
    would be published under whichever lane the classifier fell back to -- labelled
    as if it belonged there.

    It also needs to be about Physical AI at all: either its source is topical by
    construction (a robotics feed, a cs.RO listing) or its text names at least one
    anchor term. General vendor blogs post about cloud gaming, chatbots and data
    centres far more often than about robots, and their vocabulary overlaps the lanes.
    Curated entries are exempt from both, since a person chose their lane.
    """
    if item.lane_locked:
        return item.score >= min_score
    if item.lane_hits < 1 and not official_robotics(item):
        return False
    if not item.topical and item.anchor_hits < 1:
        return False
    return item.score >= min_score


def is_event(item: Item) -> bool:
    """A post (not a paper) that reports an industry event: funding, M&A, listing, production, policy."""
    return "industry_event" in item.signals and item.evidence != "R"


# Titles written by the radar from one template ("<owner> repository on GitHub: <name>"): the template's words are
# shared by every item of an owner, so the title says nothing about two of them being one story. Their links do.
TEMPLATED_TITLES = frozenset({"hf-models", "hf-datasets", "github-accounts"})


def select(
    items: list[Item],
    limit: int = 8,
    per_lane: int = 2,
    min_score: float = 0.9,
    seen: Iterable[str] = (),
    per_source: int | None = None,
    per_evidence: int | None = None,
    told: Iterable[str] = (),
    max_arxiv: int | None = None,
    reserve: Iterable[str] = (),
    report: dict[str, Any] | None = None,
    event_min_score: float | None = None,
    source_max: dict[str, int] | None = None,
    model_since: str | None = None,
    max_media: int | None = None,
) -> list[Item]:
    """Pick the daily shortlist, capping each lane so one topic cannot dominate.

    `per_source` and `per_evidence` keep one feed or one evidence class from taking
    the page. On a day when the arXiv category feeds are the only research source,
    every paper carries same-day recency and the shortlist used to come back all
    `[R]`; the official and media items that did qualify were simply outranked.
    These two caps are soft: they reserve room, they do not leave it empty. Once the
    capped pass is done, any free slots are filled from what the caps held back, in
    rank order, still under the lane cap and every gate above. The best item the caps
    hold back in a lane keeps one slot of that lane for the rest of the capped pass, so
    a lower-ranked item cannot take it meanwhile; the fill pass does not keep it.

    `seen` holds normalised URLs already published on earlier days. The arXiv
    window looks back three days and feeds keep entries for thirty, so without it
    a strong item reappears on consecutive days and a daily radar stops showing
    what changed.

    `told` holds the titles of posts published on earlier days. A link is not a
    story: NVIDIA announced Isaac ROS 5.0 on its blog, The Robot Report retold it the
    next day and both took a slot, with different URLs. A post is skipped when its
    title tells the same story as an earlier day's post or a higher-ranked post today.
    Papers are exempt on both sides: two papers with similar titles are separate work.

    `max_arxiv` is a hard cap on arXiv picks (the highlights quota: at most half). It
    holds in the fill pass too: a day with nothing else that qualifies has a shorter
    list, not an arXiv-only one. `reserve` names slots taken first, before the rank
    passes, by the best eligible item of that kind: "official" (evidence `O`) and
    "hot" (a non-arXiv item marked `trending`) and "event" (a post reporting an industry event; it may be listed
    more than once, and `event_min_score` lowers the score bar for such posts); any other name is ignored and reported
    as `unknown:<name>`. A reservation obeys every gate and
    cap above; when no item can fill it, it stays empty and `report` says so.

    `source_max` is a hard cap per feed id (`max_picks` in data/sources.json). Like `max_arxiv` it holds in the
    reservations and in the fill pass.

    `report` also gets `pool`: how many items qualified and had not been published before (`eligible`), the lane
    cap in force (`per_lane`) and the same count by lane (`by_lane`). A lane's picks are at most `per_lane` a day,
    so the picks alone say little about how much there was; the pool does.
    """
    published = {url_key(url) for url in seen}
    earlier = [story_terms(title) for title in told]

    def clears_score(item: Item) -> bool:
        # A news post about an industry event scores 0.7 to 1.4 against 2.0 to 2.7 for a paper, so the one
        # `min_score` shut out the posts the `event` reservation is for. `event_min_score` lowers the bar for
        # them only; every other gate in `qualifies` (lane keyword, topic anchor) still applies.
        return qualifies(item, min_score) or (event_min_score is not None and is_event(item)
                                              and qualifies(item, event_min_score))

    def variant_of_published(item: Item) -> bool:
        # `Org/Model-LoRA` the day after `Org/Model` was listed is the same release again.
        return item.source_id in ("hf-models", "hf-datasets") and any(url_key(item.url).startswith(old + "-") for old in published)

    eligible = [item for item in items
                if url_key(item.url) not in published and not variant_of_published(item) and clears_score(item)]
    picked: list[int] = []
    lane_counts: dict[str, int] = {}
    source_counts: dict[str, int] = {}
    evidence_counts: dict[str, int] = {}

    def take(index: int, item: Item) -> None:
        picked.append(index)
        lane_counts[item.lane] = lane_counts.get(item.lane, 0) + 1
        source_counts[item.source_id] = source_counts.get(item.source_id, 0) + 1
        evidence_counts[item.evidence] = evidence_counts.get(item.evidence, 0) + 1

    stories = [story_terms(item.title) for item in eligible]

    def retold(index: int) -> bool:
        if eligible[index].evidence == "R" or eligible[index].source_id in TEMPLATED_TITLES:
            return False
        told_before = earlier + [stories[other] for other in picked if eligible[other].evidence != "R"]
        return any(same_story(stories[index], other) for other in told_before)

    def arxiv_full(item: Item) -> bool:
        return (max_arxiv is not None and item.source_id == "arxiv"
                and source_counts.get("arxiv", 0) >= max_arxiv)

    def source_full(item: Item) -> bool:
        cap = (source_max or {}).get(item.source_id)
        return cap is not None and source_counts.get(item.source_id, 0) >= cap

    def media_full(item: Item) -> bool:
        # A hard cap on media picks, over all sources together, like `max_arxiv` for papers.
        return max_media is not None and item.evidence == "M" and evidence_counts.get("M", 0) >= max_media

    kinds = {
        # The reserved official slot takes something new; an older post can still enter on its rank.
        "official": lambda item: item.evidence == "O" and (model_since is None or item.published >= model_since),
        "hot": lambda item: "trending" in item.signals and item.source_id != "arxiv",
        # A new model or repository of a listed company. It has no numbers or heat, so it would rank under every paper and post.
        "model": lambda item: (item.source_id in ("hf-models", "github-accounts")
                               and (model_since is None or item.published >= model_since)),
        # An industry event (funding, M&A, listing, production milestone, policy) in a post. Papers are excluded.
        "event": is_event,
    }
    reserved: dict[str, str | None] = {}
    for kind in reserve:
        if kind not in kinds:
            # A misspelt `filters.highlights.reserve` entry must not stop the nightly run.
            reserved[f"unknown:{kind}"] = None
            continue
        # A kind may be listed more than once to reserve several slots: the repeats are reported as `event#2`.
        name = kind if kind not in reserved else f"{kind}#{sum(1 for key in reserved if key.split('#')[0] == kind) + 1}"
        reserved[name] = None
        if len(picked) >= limit:
            continue
        for index, item in enumerate(eligible):
            if index in picked or not kinds[kind](item):
                continue
            if lane_counts.get(item.lane, 0) >= per_lane or retold(index) or arxiv_full(item) or source_full(item) or media_full(item):
                continue
            take(index, item)
            reserved[name] = item.id
            if kind == "model" and max_arxiv is not None:
                max_arxiv = max(0, max_arxiv - 1)     # the model's slot is one of the papers', not of the posts'
            break
        else:
            # Only the first slot of a kind may be satisfied by an item picked earlier; a repeat stays empty.
            already = next((eligible[i].id for i in picked if kinds[kind](eligible[i])), None) if name == kind else None
            reserved[name] = already

    for capped in (True, False):
        # Lane room held for the best item the soft caps pushed to the fill pass, one per lane and in the
        # capped pass only. Without it a lower-ranked item took the lane while a better one waited: on
        # 2026-10-22 AW-0 (2.90, foundation) was held back by per_source, two NVIDIA posts (2.60, 1.80) filled
        # foundation, and AW-0 was then dropped for a full lane. One slot per lane, not one per held item: on
        # the recorded 2026-09-25 day two held papers would otherwise take both safety slots and hand the page
        # back to arXiv, which is what per_source is there to prevent. The fill pass ignores this: a held item
        # that still cannot be taken there (max_arxiv, say) leaves its slot to the next item.
        deferred: set[str] = set()
        for index, item in enumerate(eligible):
            if len(picked) >= limit:
                break
            held = 1 if capped and item.lane in deferred else 0
            if index in picked or lane_counts.get(item.lane, 0) + held >= per_lane:
                continue
            if retold(index) or arxiv_full(item) or source_full(item) or media_full(item):
                continue
            if capped and ((per_source is not None and source_counts.get(item.source_id, 0) >= per_source)
                           or (per_evidence is not None
                               and evidence_counts.get(item.evidence, 0) >= per_evidence)):
                deferred.add(item.lane)
                continue
            take(index, item)
    if report is not None:
        by_lane: dict[str, int] = {}
        for item in eligible:
            by_lane[item.lane] = by_lane.get(item.lane, 0) + 1
        report.update(arxiv=source_counts.get("arxiv", 0), max_arxiv=max_arxiv,
                      reserved={kind: reserved[kind] for kind in reserved},
                      unmet=sorted(kind for kind, value in reserved.items() if value is None),
                      # The pool the shortlist was cut from: qualifying items not published before, by lane.
                      pool={"eligible": len(eligible), "per_lane": per_lane, "by_lane": dict(sorted(by_lane.items()))})
    return [eligible[index] for index in sorted(picked)]


def lane_distribution(items: Iterable[Item], config: Config) -> list[tuple[str, int]]:
    counts = {lane["id"]: 0 for lane in config.lanes}
    for item in items:
        counts[item.lane] = counts.get(item.lane, 0) + 1
    return [(lane_id, count) for lane_id, count in counts.items()]


def evidence_mix(items: Iterable[Item]) -> dict[str, int]:
    mix = {"O": 0, "R": 0, "M": 0}
    for item in items:
        mix[item.evidence] = mix.get(item.evidence, 0) + 1
    return mix


def note_gist(notes: dict[str, Any] | None, url: str, lang: str) -> str:
    """The drafted one-line "what happened" for this item; only the Chinese pages carry one,
    because their titles and quotes stay in the source's language."""
    if lang != "zh":
        return ""
    drafted = {url_key(key): value for key, value in (notes or {}).get("notes", {}).items()}
    return " ".join(str((drafted.get(url_key(url)) or {}).get("zh_gist") or "").split())
