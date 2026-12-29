import io
import unittest
import urllib.error
from unittest import mock

from pairadar import fetch
from pairadar.config import Item
from pairadar.distill import select


def release(source, name, url):
    return Item(id=url, title=f"{name} repository on GitHub: {name}_tool", url=url, publisher=source, source_id=source,
                evidence="O", published="2026-12-30", lane=url[-3:], lane_locked=True, score=2.0)


class Releases(unittest.TestCase):
    def test_another_repository_of_the_same_account_is_not_an_old_story(self):
        items = [release("github-accounts", "unitreerobotics", "https://github.com/u/pen-spin")]
        told = ["unitreerobotics repository on GitHub: unitreerobotics_teleop"]
        self.assertEqual(len(select(items, told=told)), 1)

    def test_a_suffixed_copy_of_a_listed_model_is_left_out(self):
        items = [release("hf-models", "Dexmal", "https://huggingface.co/Dexmal/DM1-Flash-Lab"),
                 release("hf-models", "Dexmal", "https://huggingface.co/Dexmal/DM2")]
        picked = select(items, seen=["https://huggingface.co/Dexmal/DM1-Flash"])
        self.assertEqual([i.url[-3:] for i in picked], ["DM2"])


class Limit(unittest.TestCase):
    def status(self, headers):
        error = urllib.error.HTTPError("https://api.github.com/robots.txt", 403, "no", headers, io.BytesIO())
        report: dict = {}
        with mock.patch.object(fetch, "_urlopen", side_effect=error):
            fetch.http_get("https://api.github.com/robots.txt", report=report)
        return report["status"]

    def test_a_used_up_limit_is_a_wait_and_a_refusal_stays_a_refusal(self):
        self.assertEqual(self.status({"X-RateLimit-Remaining": "0"}), 429)
        self.assertEqual(self.status({}), 403)


if __name__ == "__main__":
    unittest.main()
