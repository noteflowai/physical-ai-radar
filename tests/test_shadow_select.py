import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pairadar.config import Item
from pairadar.distill import select
from scripts import shadow_select


def item(name, source, evidence, score, published="2026-12-30"):
    return Item(id=name, title=f"{name} words", url=f"https://example.org/{name}", publisher=source, source_id=source,
                evidence=evidence, published=published, lane=name, lane_locked=True, score=score)


class Caps(unittest.TestCase):
    def test_at_most_two_media_and_no_old_post_in_the_official_slot(self):
        media = [item(f"m{n}", f"s{n}", "M", 3.0) for n in range(4)]
        old = item("old", "blog", "O", 1.0, "2026-12-01")
        report: dict = {}
        picked = select(media + [old], limit=2 + 1, max_media=2, reserve=["official"], report=report,
                        model_since="2026-12-23")
        self.assertEqual([i.id for i in picked], ["m0", "m1", "old"])          # old enters on rank, not reserved
        self.assertIsNone(report["reserved"]["official"])


class Shadow(unittest.TestCase):
    POOL = {"day": "2026-12-30", "picked": ["a"],
            "candidates": [item(n, "blog", "O", s).to_dict() | {"summary": ""} for n, s in (("a", 2.0), ("b", 1.0))]}

    def test_both_lists_are_recorded_once_and_bad_numbers_are_dropped(self):
        reply = {"picks": [{"n": 1, "why": "new"}, {"n": 9}, {"n": "0"}, "x"]}
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(shadow_select, "model_json",
                                                                     return_value=reply) as ask:
            record = shadow_select.run(self.POOL, Path(tmp))
            data = json.loads(record.read_text())
            self.assertEqual(([i["id"] for i in data["rules"]], [i["id"] for i in data["shadow"]]), (["a"], ["b"]))
            self.assertIsNone(shadow_select.run(self.POOL, Path(tmp)))
            self.assertIsNone(shadow_select.run(self.POOL | {"day": "2027-01-06"}, Path(tmp)))
        ask.assert_called_once()


class NotInTheNightBatch(unittest.TestCase):
    def test_the_batch_marks_its_stages_and_the_publisher_then_skips_the_shadow_call(self):
        root = Path(__file__).resolve().parents[1]
        for name in ("nightly_batch.py", "nightly_plan.py"):
            self.assertIn('"RADAR_IN_BATCH": "1"', (root/"scripts"/name).read_text())
        script = (root/"scripts"/"publish_daily.sh").read_text()
        guard = script.index('if [ -z "${RADAR_IN_BATCH:-}" ]; then')
        self.assertLess(guard, script.index("scripts/shadow_select.py --pool"))


if __name__ == "__main__":
    unittest.main()
