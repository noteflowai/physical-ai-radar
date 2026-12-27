import json
import tempfile
import unittest
from pathlib import Path

from scripts import nightly_plan
from scripts.feature_outcomes import IN_PROGRESS_EXIT, outcome_exit, stuck_nights
from scripts.nightly_batch import run_batch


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

    def test_an_in_progress_night_is_run_again_and_then_completes(self):
        day = "2026-12-05"
        codes = {"repos": IN_PROGRESS_EXIT}
        calls = []

        def executor(argv, root, env, log, seconds):
            calls.append(log.stem)
            if log.stem == "fresh":
                latest = self.root / day / "fresh-radar/radar/latest.json"
                latest.parent.mkdir(parents=True, exist_ok=True)
                latest.write_text(json.dumps({"date": day}))
            if log.stem == "notes":
                (self.root / "data/notes").mkdir(parents=True, exist_ok=True)
                (self.root / f"data/notes/{day}.json").write_text("{}")
            return codes.get(log.stem, 0)

        first = run_batch(self.root, self.root, day, executor)
        self.assertEqual(first["status"], "in-progress")
        calls.clear()
        codes.clear()
        self.assertEqual(run_batch(self.root, self.root, day, executor)["status"], "complete")
        self.assertIn("repos", calls)
        self.assertNotIn("fresh", calls)
        self.assertTrue(nightly_plan.in_progress("repos", IN_PROGRESS_EXIT))
        self.assertFalse(nightly_plan.in_progress("publish", IN_PROGRESS_EXIT))

    def test_the_third_unfinished_night_is_a_failure(self):
        waiting = {"status": "retry-needed", "stuck_nights": 2}
        self.assertEqual(outcome_exit([waiting, {"status": "published"}, {"status": "deferred"}]), 21)
        self.assertEqual(outcome_exit([waiting, {"status": "retry-needed", "stuck_nights": 3}]), 1)
        self.assertEqual(outcome_exit([{"status": "retry-needed"}]), 1)


if __name__ == "__main__":
    unittest.main()
