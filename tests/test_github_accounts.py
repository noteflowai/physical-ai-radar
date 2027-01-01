import json
import unittest
from datetime import datetime, timezone
from unittest import mock

from pairadar import fetch
from pairadar.config import load_config

TODAY = datetime.now(timezone.utc).date().isoformat()


def repo(name, day=TODAY, fork=False, archived=False, owner="Org", about="A robot."):
    return {"full_name": f"{owner}/{name}", "created_at": f"{day}T01:00:00Z", "fork": fork, "archived": archived,
            "private": False, "description": about}


REPLY = json.dumps([repo("arm"), repo("arm-sim"), repo("copy", fork=True), repo("old", day="2020-01-01"),
                    repo(".github"), repo("gone", archived=True), repo("x", owner="Else"),
                    repo("bare")]).encode()


class GitHubAccounts(unittest.TestCase):
    def read(self, accounts, replies):
        config = load_config()
        config.sources["feeds"] = [{"id": "github-accounts", "kind": "github-accounts", "evidence": "O",
                                    "topical": True, "url": "https://api.github.com/users",
                                    "accounts": [{"name": n} for n in accounts]}]
        asked = []

        def get(url, report, size):
            asked.append(url)
            report["status"] = 200 if replies else 403
            return replies

        with mock.patch.object(fetch, "github_get", get), mock.patch.object(fetch, "polite"), \
                mock.patch.object(fetch, "http_get", lambda url, **kw: None if "/bare/" in url else b"# readme"):
            return fetch.fetch_feeds(config), asked

    def test_own_new_repositories_with_a_readme_as_one_item_a_day(self):
        (items, failed), _ = self.read(["Org"], REPLY)
        self.assertEqual(([i.title for i in items], failed), (["Org repository on GitHub: arm (+1 more)"], []))
        self.assertTrue(items[0].lane_locked and items[0].url == "https://github.com/Org/arm")

    def test_a_readme_robots_refuses_is_not_requested(self):
        class Refuses:
            def verdict(self, url):
                return fetch.DISALLOW

        with mock.patch.object(fetch, "github_get", lambda url, report, size: REPLY), mock.patch.object(fetch, "polite"), \
                mock.patch.object(fetch, "http_get", side_effect=AssertionError("requested")):
            got = fetch.read_github_accounts({"accounts": [{"name": "Org"}]}, load_config(), Refuses())
        self.assertEqual(got, [])

    def test_a_limit_answer_ends_the_round(self):
        (items, failed), asked = self.read(["Org", "Two", "Three"], None)
        self.assertEqual((items, failed, len(asked)), ([], ["github-accounts"], 1))

class ProfileRepository(unittest.TestCase):
    def test_a_repository_named_after_its_account_is_not_an_item(self):
        payload = json.dumps([{"full_name": f"Org/{name}", "created_at": "2026-12-30T00:00:00Z", "fork": False,
                               "archived": False, "private": False} for name in ("org", "robot")]).encode()
        self.assertEqual([row[0] for row in fetch.parse_new_repos(payload, "Org", "2026-12-29")], ["robot"])


if __name__ == "__main__":
    unittest.main()
