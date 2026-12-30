"""Other sources of a story are linked, and the weekly page opens with three highlights."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pairadar import feeds, heat, render  # noqa: E402
from pairadar.config import Item, load_config  # noqa: E402


def item(source, url, title="Acme Falcon humanoid enters Toyota factory", evidence="M"):
    return Item(id=url, title=title, url=url, publisher=source.title(), source_id=source, evidence=evidence,
                published="2026-12-29", score=1.0)


class AlsoTests(unittest.TestCase):
    def test_each_item_links_the_other_sources_once(self):
        items = [item("alpha", "https://a.example/1"), item("beta", "https://b.example/2"),
                 item("beta", "https://b.example/3")]
        heat.apply(items, load_config())
        first = next(i for i in items if i.source_id == "alpha")
        self.assertEqual([o["publisher"] for o in first.also], ["Beta"])
        self.assertEqual(Item.from_dict(first.to_dict()).also, first.also)

    def test_a_lone_item_keeps_the_old_snapshot_shape(self):
        lone = item("alpha", "https://a.example/1")
        heat.apply([lone], load_config())
        self.assertNotIn("also", lone.to_dict())

    def test_daily_and_weekly_pages_show_the_links_and_three_highlights(self):
        config = load_config()
        picks = [item(s, f"https://{s}.example/x", title=f"Story {s}") for s in ("a", "b", "c", "d")]
        picks[3].also = [{"publisher": "Other", "url": "https://o.example/y"}]
        block = "\n".join(render.item_block(picks[3], config, "en", {}, 1))
        self.assertIn("**Also in**: [Other](https://o.example/y)", block)
        store = [feeds.record(p, "2026-12-29", "2026-12-29T00:00:00Z") for p in picks]
        page = feeds.render_weekly(config, "en", "2026-12-30", store)
        highlights = page.split("## This week")[1].split("\n## ")[0]
        self.assertEqual(highlights.count("**["), 3)
        self.assertLess(highlights.index("Story d"), highlights.index("Story c") if "Story c" in highlights else 10**6)
        self.assertNotIn("## This week", feeds.render_weekly(config, "en", "2027-02-01", store))


class FigureTests(unittest.TestCase):
    def test_a_weekly_figure_carries_its_words_and_an_old_entry_shows_none(self):
        config = load_config()
        pick = item("a", "https://a.example/x", title="Story a", evidence="R")
        pick.summary, pick.numbers = "It reaches 82.7%, compared with 72.4% for the best baseline.", ["82.7%", "72.4%"]
        entry = feeds.record(pick, "2026-12-29", "2026-12-29T00:00:00Z")
        page = feeds.render_weekly(config, "en", "2026-12-30", [entry])
        self.assertIn("compared with 72.4%", page)
        old = {k: v for k, v in entry.items() if k != "contexts"}
        self.assertNotIn("`72.4%`", feeds.render_weekly(config, "en", "2026-12-30", [old]))


if __name__ == "__main__":
    unittest.main()
