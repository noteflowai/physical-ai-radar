import gzip
import io
import unittest
from unittest import mock

from pairadar import fetch
from pairadar.distill import select
from pairadar.config import Item


def item(name, source, lane, score):
    return Item(id=f"{source}:{name}", title=f"{name} unrelated words", url=f"https://example.org/{name}",
                publisher=source, source_id=source, evidence="M", published="2026-12-28", summary="",
                topical=True, lane=lane, lane_hits=1, score=score)


class SourceMax(unittest.TestCase):
    def test_holds_in_reservation_and_fill_pass(self):
        items = [item("a", "leiphone", "x", 3.0), item("b", "leiphone", "y", 2.9), item("c", "other", "z", 1.0)]
        items[0].signals = ["industry_event"]
        items[1].signals = ["industry_event"]
        picked = select(items, limit=8, per_source=3, reserve=["event", "event"], source_max={"leiphone": 1})
        self.assertEqual([entry.id for entry in picked], ["leiphone:a", "other:c"])


class GzipReply(unittest.TestCase):
    def reply(self, body):
        response = io.BytesIO(body)
        response.headers = {}
        response.geturl = lambda: "https://example.org/feed"
        with mock.patch.object(fetch, "_urlopen", return_value=response), mock.patch.object(fetch.time, "sleep"):
            return fetch.http_get("https://example.org/feed")

    def test_unasked_gzip_is_decompressed(self):
        self.assertEqual(self.reply(gzip.compress(b"<rss/>")), b"<rss/>")

    def test_second_member_is_no_answer_not_a_shorter_document(self):
        two = gzip.compress(b"User-agent: *\nAllow: /a\n") + gzip.compress(b"Disallow: /private\n")
        self.assertIsNone(self.reply(two))

    def test_cut_stream_is_no_answer(self):
        self.assertIsNone(self.reply(gzip.compress(b"<rss/>" * 100)[:20]))


if __name__ == "__main__":
    unittest.main()
