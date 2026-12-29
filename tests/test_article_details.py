import unittest
from datetime import date
from unittest import mock

from pairadar import fetch, static_extract, static_fetch
from pairadar.config import Item

PAGE = """<html><head><title>x</title>
<meta property="og:title" content="Loops of Steel | Acme Robotics | We build">
<meta property="og:description" content="About steel.">%s</head><body><h1>Loops</h1></body></html>"""
DATED = PAGE % '<meta property="article:published_time" content="2026-12-20T08:00:00Z">'
OLD = PAGE % '<script type="application/ld+json">{"datePublished": "2025-01-02"}</script>'


def offered(n):
    return Item(id=f"acme:{n}", title="junk Read more", url=f"https://acme.example/blog/{n}", publisher="Acme Blog",
                source_id="acme", evidence="O", published="2026-12-29", summary="junk")


class ArticleDetails(unittest.TestCase):
    def test_title_date_and_excerpt_come_from_the_article(self):
        self.assertEqual(static_extract.article_details(DATED, "Acme Blog"),
                         ("Loops of Steel", "2026-12-20", "About steel."))
        self.assertEqual(static_extract.article_details(PAGE % "", "Acme Blog")[1], "")
        self.assertEqual(static_extract.article_details("<title>Acme ships an arm | Acme</title>", "Acme Blog")[0],
                         "Acme ships an arm")
        self.assertEqual(static_extract.article_details(
            '<meta property="og:title" content="A"><meta name="description" content="Dec 16, 2026">', "Acme")[1:],
            ("2026-12-16", ""))

    def test_only_the_site_name_at_the_end_is_cut(self):
        for title, site, want in (
                ("Marble - a world model you can walk in | World Labs", "World Labs Blog",
                 "Marble - a world model you can walk in"),
                ("Warehouse robots - how Amazon plans paths - Amazon Science", "Amazon Science",
                 "Warehouse robots - how Amazon plans paths"),
                ("Memo learns laundry - a Sunday chore | Sunday", "Sunday Blog", "Memo learns laundry - a Sunday chore"),
                ("ACT-2 Preview | Sunday Robotics | The helpful robotics company", "Sunday Blog", "ACT-2 Preview"),
                ("Agility ships | Agility", "Agility Robotics Press", "Agility ships")):
            with self.subTest(title):
                self.assertEqual(static_extract._without_site(title, site), want)

    def test_undated_is_marked_old_and_unreadable_are_left_out(self):
        pages = {"1": DATED, "2": PAGE % "", "3": OLD}

        class Fetcher:
            def budget(self, seconds, limit=None):
                return None

            def get(self, url, budget):
                if url[-1] not in pages:
                    raise static_fetch.StaticFetchError("http-404")
                return pages[url[-1]]

        with mock.patch.object(fetch, "_static_robots", return_value=("allowed", "")), \
                mock.patch.object(static_fetch, "decode", lambda page: page):
            got = fetch._article_details({"id": "acme"}, [offered(n) for n in "1234"], Fetcher(), {},
                                         date(2026, 12, 30), 30, 0.0)
        self.assertEqual([(i.title, i.published) for i in got],
                         [("Loops of Steel", "2026-12-20"), ("Loops of Steel", "2026-12-29")])
        self.assertEqual(got[1].summary, "First seen 2026-12-29; the page states no date. About steel.")


if __name__ == "__main__":
    unittest.main()
