import unittest

from pairadar.config import Item, load_config
from pairadar.distill import enrich, qualifies


def item(evidence, topical, source="blog"):
    return Item(id=f"{source}:{evidence}{topical}", title="Big Dreams. Strong Roots", url="https://example.org/a",
                publisher=source, source_id=source, evidence=evidence, published="2026-12-30", topical=topical)


class OfficialFallback(unittest.TestCase):
    def test_only_an_official_robotics_post_passes_without_a_lane_word(self):
        config = load_config()
        got = enrich([item("O", True), item("O", False), item("M", True), item("R", True, "arxiv")], config,
                     __import__("datetime").date(2026, 12, 30))
        by_id = {i.id: i for i in got}
        self.assertEqual((by_id["blog:OTrue"].lane, by_id["blog:OTrue"].lane_hits), ("systems", 0))
        self.assertEqual({k for k, i in by_id.items() if qualifies(i, 0.0)}, {"blog:OTrue"})


if __name__ == "__main__":
    unittest.main()
