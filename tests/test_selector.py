"""The model's order is used when it answers well, and the keyword order when it does not."""
from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pairadar import selector  # noqa: E402
from pairadar.distill import select  # noqa: E402
from pairadar.fetch import Item  # noqa: E402


def items():
    return [Item(id=f"i{n}", title=f"Title number {n} zq{n}", url=f"https://x.example/{n}", publisher="P",
                 source_id=f"s{n}", evidence="O", published="2026-12-30", score=2.0 - n / 10, lane="systems")
            for n in range(4)]


class Selector(unittest.TestCase):
    def answer(self, body: str) -> str:
        script = Path(self.tmp.name) / "answer.py"
        script.write_text(body)
        return f"{sys.executable} {script}"

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def test_model_choices_come_first_with_their_lane_and_skip_keyword_gates(self):
        reply = {"ranked": [{"id": "i3", "lane": "data"}, {"id": "i2", "lane": "nonsense"}]}
        ranked, by = selector.rank(items(), "2026-12-31", 2, ["data", "systems"], set(), 0.9,
                                   self.answer(f"print({json.dumps(json.dumps(reply))})"))
        self.assertEqual((by, [i.id for i in ranked[:2]], ranked[0].lane, ranked[1].lane), 
                         ("model", ["i3", "i2"], "data", "systems"))
        self.assertEqual([i.id for i in select(ranked, limit=2)], ["i3", "i2"])

    def test_failure_or_junk_keeps_the_keyword_order(self):
        for body in ("raise SystemExit(1)", "print('no json')", "print(dict(ranked=[]))"):
            ranked, by = selector.rank(items(), "2026-12-31", 2, ["systems"], set(), 0.9, self.answer(body))
            self.assertEqual((by, ranked[0].id), ("rules", "i0"))
        self.assertEqual(selector.rank(items(), "d", 2, [], set(), 0.9, "")[1], "rules")

    def test_a_failure_says_why(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            selector.rank(items(), "2026-12-31", 2, ["systems"], set(), 0.9,
                          self.answer("import sys; sys.exit('no credits left')"))
        self.assertIn("CalledProcessError: no credits left", out.getvalue())


if __name__ == "__main__":
    unittest.main()
