import json
import unittest
from unittest import mock

from pairadar import fetch
from pairadar.config import Item, load_config
from pairadar.distill import select


def model(name, day="2026-12-20", tags=("robotics", "vla"), files=("README.md",), private=False, owner="Org"):
    return {"id": f"{owner}/{name}", "createdAt": f"{day}T10:00:00.000Z", "private": private,
            "tags": list(tags) + ["base_model:x/y"], "siblings": [{"rfilename": f} for f in files]}


REPLY = json.dumps([model("Arm-1-Policy"), model("Arm-1"), model("Arm-1-AWQ"), model("Solo", day="2026-12-19"),
                    model("Chat", tags=("text",)), model("NoCard", files=()), model("Hidden", private=True),
                    model("Other", owner="Else")]).encode()


class HuggingFaceModels(unittest.TestCase):
    def test_families_of_public_robotics_models_with_a_card(self):
        got = fetch.parse_hf_models(REPLY, "Org")
        self.assertEqual([(t, l, d) for t, l, _, d in got], [
            ("Org model on Hugging Face: Arm-1 (+1 more)", "https://huggingface.co/Org/Arm-1", "2026-12-20"),
            ("Org model on Hugging Face: Solo", "https://huggingface.co/Org/Solo", "2026-12-19")])
        self.assertNotIn("base_model", got[0][2])
        self.assertIsNone(fetch.parse_hf_models(b'{"error": "x"}', "Org"))

    def test_an_item_has_a_lane_and_one_unread_organisation_keeps_the_rest(self):
        config = load_config()
        feed = {"id": "hf-models", "kind": "huggingface-models", "url": "https://huggingface.co/api/models",
                "authors": ["Org", "Gone"], "evidence": "O", "topical": True}
        config.sources["feeds"] = [feed]
        with mock.patch.object(fetch, "github_get", lambda url, report, size: REPLY if "Org" in url else None), \
                mock.patch.object(fetch, "polite"):
            items, failed = fetch.fetch_feeds(config)
        self.assertEqual((len(items), failed), (2, []))
        self.assertTrue(all(i.lane_locked and i.source_id == "hf-models" for i in items))
        with mock.patch.object(fetch, "github_get", lambda url, report, size: None), mock.patch.object(fetch, "polite"):
            self.assertEqual(fetch.fetch_feeds(config), ([], ["hf-models"]))

    def test_one_slot_is_reserved_for_the_best_new_model(self):
        def item(name, source, score):
            return Item(id=name, title=f"{name} words", url=f"https://example.org/{name}", publisher=source,
                        source_id=source, evidence="O", published="2026-12-30", lane=name, lane_locked=True,
                        score=score)

        pool = [item(f"p{n}", "blog", 3.0) for n in range(9)] + [item("m", "hf-models", 1.0)]
        report: dict = {}
        picked = select(pool, limit=8, reserve=load_config().sources["filters"]["highlights"]["reserve"], report=report)
        self.assertIn("m", [i.id for i in picked])
        self.assertEqual((len(picked), report["reserved"]["model"]), (8, "m"))

    def test_the_model_slot_comes_out_of_the_papers_not_the_posts(self):
        def item(name, source, evidence, score):
            return Item(id=name, title=f"{name} words", url=f"https://example.org/{name}", publisher=source,
                        source_id=source, evidence=evidence, published="2026-12-30", lane=name, lane_locked=True,
                        score=score)

        pool = ([item(f"a{n}", "arxiv", "R", 3.0) for n in range(8)] + [item(f"o{n}", "blog", "O", 2.0) for n in range(4)]
                + [item("m", "hf-models", "O", 1.0)])
        picked = [i.source_id for i in select(pool, limit=8, max_arxiv=4, reserve=["model"])]
        self.assertEqual([picked.count(s) for s in ("arxiv", "blog", "hf-models")], [3, 4, 1])

    def test_an_old_model_does_not_take_the_reserved_slot(self):
        old = Item(id="m", title="m words", url="https://example.org/m", publisher="x", source_id="hf-models",
                   evidence="O", published="2026-12-01", lane="m", lane_locked=True, score=1.0)
        report: dict = {}
        select([old], limit=8, reserve=["model"], report=report, model_since="2026-12-23")
        self.assertIsNone(report["reserved"]["model"])

    def test_a_configuration_that_names_no_organisation_is_refused(self):
        self.assertEqual(fetch.hf_config_problem({"url": "https://huggingface.co/api/models", "authors": []}),
                         "bad-config")


if __name__ == "__main__":
    unittest.main()
