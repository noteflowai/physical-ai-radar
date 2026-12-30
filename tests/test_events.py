"""The weekly industry section: what counts as an event, and that nothing is listed twice."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pairadar import events, feeds  # noqa: E402
from pairadar.config import Item, load_config  # noqa: E402


def item(title, url, evidence="M", score=1.0, summary=""):
    return Item(id=url, title=title, url=url, source_id="therobotreport", evidence=evidence, publisher="Press",
                published="2026-12-29", summary=summary, score=score, lane="hardware", lane_hits=1,
                anchor_hits=1, topical=True)


class KindTests(unittest.TestCase):
    def test_the_title_names_the_kind(self):
        self.assertEqual(events.kind_of("Acme raises $40M for humanoids"), "funding")
        self.assertEqual(events.kind_of("具身公司完成 A 轮融资"), "funding")
        self.assertEqual(events.kind_of("1X Delivery Update"), "deployment")
        self.assertEqual(events.kind_of("新关税影响机器人进口"), "policy")
        self.assertIsNone(events.kind_of("A new VLA policy for manipulation"))


class UpsertTests(unittest.TestCase):
    def test_papers_low_scores_and_summary_only_mentions_are_left_out(self):
        found = events.upsert([], [item("Acme raises $40M", "https://a.example/1", evidence="R"),
                                   item("Acme raises $40M", "https://a.example/2", score=0.1),
                                   item("A robot essay", "https://a.example/3", summary="the firm listed, 上市")],
                              "2026-12-29", 0.6)
        self.assertEqual(found, [])

    def test_a_rerun_replaces_the_day_and_a_retold_story_is_not_listed_again(self):
        first = events.upsert([], [item("Acme Robotics raises $40M Series B", "https://a.example/1")], "2026-12-29", 0.6)
        again = events.upsert(first, [item("Acme Robotics raises $40M Series B", "https://a.example/1")],
                              "2026-12-29", 0.6)
        retold = events.upsert(again, [item("Acme Robotics Series B: $40M raised", "https://b.example/9"),
                                       item("Acme Robotics raises $40M Series B", "https://a.example/1")],
                               "2026-12-30", 0.6)
        self.assertEqual([e["url"] for e in retold], ["https://a.example/1"])

    def test_old_events_are_dropped_and_the_file_round_trips(self):
        first = events.upsert([], [item("Acme raises $40M", "https://a.example/1")], "2026-11-01", 0.6)
        self.assertEqual(events.upsert(first, [], "2026-12-30", 0.6), [])
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"radar"/events.FILE
            events.save(path, first)
            self.assertEqual(events.load(path), first)
            self.assertEqual(events.load(Path(tmp)/"none.json"), [])


class GateTests(unittest.TestCase):
    def test_a_funding_headline_needs_no_lane_word_but_must_be_on_topic_and_recent(self):
        money = item("Acme raises $840 million", "https://a.example/1")
        money.lane_hits, money.topical = 0, False
        off = item("Bank raises $5 billion", "https://a.example/2")
        off.lane_hits, off.anchor_hits, off.topical = 0, 0, False
        old = item("Old Co raises $1M", "https://a.example/3")
        old.published = "2026-12-01"
        found = events.upsert([], [money, off, old], "2026-12-29", 0.6)
        self.assertEqual([e["url"] for e in found], ["https://a.example/1"])


class WeeklyTests(unittest.TestCase):
    def test_the_weekly_page_lists_the_weeks_events_in_every_language(self):
        config = load_config()
        found = events.upsert([], [item("Acme raises $40M", "https://a.example/1")], "2026-12-29", 0.6)
        for lang, title in (("zh", "## 产业动态"), ("en", "## Industry"), ("ja", "## 産業動向")):
            page = feeds.render_weekly(config, lang, "2026-12-30", [], found)
            self.assertIn(title, page)
            self.assertIn("https://a.example/1", page)
            self.assertNotIn(title, feeds.render_weekly(config, lang, "2027-01-06", [], found))


if __name__ == "__main__":
    unittest.main()
