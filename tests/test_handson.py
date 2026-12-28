import json
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

from pairadar import handson


class Robots:
    def verdict(self, url):
        return handson.ALLOW


def issues(url, report):
    repo = url.split("repo%3A")[1].split("+")[0].replace("%2F", "/")
    return json.dumps({"items": [{"title": f"q{n} [x](http://evil) | `a` {{% raw %}} {{{{ x }}}} \\", "comments": n, "user": {"login": "someone"},
                                  "html_url": f"https://github.com/{repo}/issues/{n}"} for n in range(5)]
                                + [{"title": "elsewhere", "comments": 99, "html_url": "https://evil.example/1"}]}).encode()


QUESTIONS = json.dumps({"items": [{"title": f"s{n} &amp; &lt;b&gt;", "view_count": n, "owner": {"display_name": "someone"},
                                   "link": f"https://robotics.stackexchange.com/questions/{n}/s"}
                                  for n in range(3)]}).encode()


class HandsOn(unittest.TestCase):
    def run_main(self, github, stack, releases=([], "")):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(handson, "github_get", github), \
                mock.patch.object(handson, "http_get", return_value=stack), \
                mock.patch.object(handson, "read_github_releases", return_value=releases), \
                mock.patch.object(handson, "polite"), mock.patch.object(handson, "RobotsCache", Robots):
            code = handson.main(["--date", "2026-01-05", "--out", tmp])
            path = Path(tmp)/"radar"/"hands-on.md"
            return code, path.read_text() if path.exists() else None

    def test_ten_rows_without_askers_or_markup(self):
        release = ([("v1", "https://github.com/o/r/releases/tag/v1", "", "2026-01-04")], "")
        code, text = self.run_main(issues, QUESTIONS, release)
        self.assertEqual(code, 0)
        rows = [line for line in text.splitlines() if line.startswith("| ") and "title" not in line]
        self.assertEqual(len(rows), 10)
        self.assertNotIn("someone", text)
        self.assertNotIn("](http://evil)", text)
        self.assertNotIn("evil.example", text)
        self.assertIn("s2 &", text)
        self.assertNotIn("<b>", text)
        self.assertNotIn("{%", text)
        self.assertNotIn("{{", text)
        self.assertNotIn("\\]", text)

    def test_missed_source_is_named_and_nothing_read_keeps_old_list(self):
        code, text = self.run_main(issues, None)
        self.assertIn("Not read this time: Stack Exchange.", text)
        self.assertEqual(self.run_main(lambda url, report: None, None, (None, "unavailable")), (1, None))


if __name__ == "__main__":
    unittest.main()
