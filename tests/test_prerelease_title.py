import json
import unittest

from pairadar.fetch import parse_github_releases


class PreReleaseIsSaid(unittest.TestCase):
    def test_only_a_pre_release_is_marked(self):
        def title(flag):
            reply = [{"draft": False, "prerelease": flag, "tag_name": "v1", "name": "v1",
                      "html_url": "https://github.com/o/r/releases/tag/v1", "published_at": "2026-12-01T00:00:00Z"}]
            return parse_github_releases(json.dumps(reply).encode(), "o/r")[0][0]

        self.assertEqual((title(True), title(False)), ("v1 (pre-release)", "v1"))


if __name__ == "__main__":
    unittest.main()
