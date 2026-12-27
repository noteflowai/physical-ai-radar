import json
import tempfile
import unittest
from pathlib import Path

from scripts.feature_outcomes import outcome_exit, stuck_nights


class StuckNightsTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def night(self, day, status):
        folder = self.root / day
        folder.mkdir()
        (folder / "results.json").write_text(json.dumps([{"repo": "o/r", "status": status}]))

    def test_counts_only_the_unbroken_run_of_unfinished_nights(self):
        self.night("2026-12-01", "retry-needed")
        self.night("2026-12-02", "no-change")
        self.night("2026-12-03", "retry-needed")
        (self.root / "2026-12-04").mkdir()  # a night without results
        (self.root / "tasks").mkdir()
        self.assertEqual(stuck_nights(self.root, "2026-12-05", "o/r"), 2)
        self.assertEqual(stuck_nights(self.root, "2026-12-05", "o/other"), 1)

    def test_unreadable_history_counts_as_stuck(self):
        (self.root / "2026-12-01").mkdir()
        (self.root / "2026-12-01/results.json").write_text("{")
        self.assertEqual(stuck_nights(self.root, "2026-12-02", "o/r"), 3)

    def test_the_third_unfinished_night_is_a_failure(self):
        waiting = {"status": "retry-needed", "stuck_nights": 2}
        self.assertEqual(outcome_exit([waiting, {"status": "published"}, {"status": "deferred"}]), 21)
        self.assertEqual(outcome_exit([waiting, {"status": "retry-needed", "stuck_nights": 3}]), 1)
        self.assertEqual(outcome_exit([{"status": "retry-needed"}]), 1)


if __name__ == "__main__":
    unittest.main()
