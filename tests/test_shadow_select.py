import json
import os
import subprocess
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


class OnlyTheMorningRun(unittest.TestCase):
    def guard_runs(self, *args):
        """Run the script's own argument loop and shadow guard, with the shadow call replaced by an echo."""
        script = (Path(__file__).resolve().parents[1]/"scripts"/"publish_daily.sh").read_text()
        loop = script[script.index("DRY_RUN=0\n"):script.index("\n# One job at a time")]
        guard = script[script.index('if [ "$DATE_GIVEN" = "0" ]; then'):]
        guard = guard[:guard.index("\nfi\n") + 4].replace("timeout 20m python3 scripts/shadow_select.py", "echo shadow")
        out = subprocess.run(["bash", "-c", "set -euo pipefail\nPOOL=x\n" + loop + "\n" + guard, "x", *args],
                             capture_output=True, text=True, check=True, env={"PATH": os.environ["PATH"]})
        return "shadow" in out.stdout

    def test_a_run_given_a_date_skips_the_shadow_call(self):
        self.assertTrue(self.guard_runs())
        self.assertFalse(self.guard_runs("--date", "2026-12-30"))


if __name__ == "__main__":
    unittest.main()
