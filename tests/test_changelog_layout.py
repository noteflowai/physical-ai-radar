import re
import unittest
from pathlib import Path


class Layout(unittest.TestCase):
    def test_pending_notes_come_first_so_a_release_can_be_prepared(self):
        text = (Path(__file__).resolve().parents[1]/"CHANGELOG.md").read_text(encoding="utf-8")
        headings = re.findall(r"(?m)^## (.+)$", text)
        if "Unreleased" in headings:
            self.assertEqual(headings.index("Unreleased"), 0)


if __name__ == "__main__":
    unittest.main()
