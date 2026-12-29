import json
import unittest

from pairadar.fetch import parse_crossref

WORKS = [{"title": ["Ten years of\n  <i>Science Robotics</i>"], "DOI": "10.1126/scirobotics.abc1234",
          "published": {"date-parts": [[2026, 12, 23]]}, "abstract": "<jats:p>Robots.</jats:p>"},
         {"title": ["No day"], "DOI": "10.1126/x.1", "published": {"date-parts": [[2026, 12]]}},
         {"title": [], "DOI": "10.1126/x.2", "published": {"date-parts": [[2026, 12, 1]]}},
         {"title": ["Bad link"], "DOI": "10.1126/x y", "published": {"date-parts": [[2026, 12, 1]]}}]


class Crossref(unittest.TestCase):
    def test_clean_title_doi_link_and_full_date_only(self):
        got = parse_crossref(json.dumps({"message": {"items": WORKS}}).encode())
        self.assertEqual(got, [("Ten years of Science Robotics", "https://doi.org/10.1126/scirobotics.abc1234",
                                "Robots.", "2026-12-23")])
        self.assertIsNone(parse_crossref(b"<html>"))
        self.assertIsNone(parse_crossref(b""))


if __name__ == "__main__":
    unittest.main()
