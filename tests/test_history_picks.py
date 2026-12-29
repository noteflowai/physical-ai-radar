import tempfile
import unittest
from pathlib import Path

from pairadar import cli


class RunRecordKeepsPicks(unittest.TestCase):
    def test_one_pick_row_per_url_with_source_evidence_and_lane(self):
        with tempfile.TemporaryDirectory() as out:
            ctx = cli.run(offline=True, day="2026-12-30", out=Path(out), write_readme=False)
        run = ctx["history"][-1]
        self.assertEqual(len(run["picks"]), len(run["urls"]))
        self.assertEqual(run["picks"], [{"source": i.source_id, "evidence": i.evidence, "lane": i.lane}
                                        for i in ctx["picked"]])


if __name__ == "__main__":
    unittest.main()
