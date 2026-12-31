import json
import unittest
from datetime import date
from unittest import mock

from pairadar import render, fetch
from pairadar.config import Item, load_config
from pairadar.distill import select


def model(name, day="2026-12-20", tags=("robotics", "vla"), files=("README.md",), private=False, owner="Org"):
    return {"id": f"{owner}/{name}", "createdAt": f"{day}T10:00:00.000Z", "private": private,
            "tags": list(tags) + ["base_model:x/y"], "siblings": [{"rfilename": f} for f in files]}


REPLY = json.dumps([model("Arm-1-Policy"), model("Arm-1"), model("Arm-1-AWQ"), model("Solo", day="2026-12-19"),
                    model("Chat", tags=("text",)), model("NoCard", files=()), model("Hidden", private=True),
                    model("Other", owner="Else")]).encode()


def dataset(name, tags=("task_categories:robotics", "size_categories:1K<n<10K"), card="Real robot episodes.", **more):
    return {"id": f"Org/{name}", "createdAt": "2026-12-20T10:00:00.000Z", "private": False, "disabled": False,
            "tags": list(tags), "description": card, **more}


class HuggingFaceDatasets(unittest.TestCase):
    def test_noise_is_left_out_and_a_batch_is_one_item(self):
        reply = json.dumps([
            dataset("G1_Wipe_Sink"), dataset("G1_Wipe_Mirror"), dataset("Kitchen"), dataset("eval_pick"),
            dataset("pick-test2"), dataset("Blank", card=""), dataset("Auto", card="\n This dataset was created using LeRobot."),
            dataset("Tiny", tags=("task_categories:robotics", "size_categories:n<1K")), dataset("Text", tags=()),
            dataset("Hidden", private=True), dataset("Off", disabled=True)]).encode()
        got = fetch.parse_hf_datasets(reply, "Org")
        self.assertEqual(sorted((t, l) for t, l, _, _ in got), [
            ("Org dataset on Hugging Face: G1_Wipe_Sink (+1 more)", "https://huggingface.co/datasets/Org/G1_Wipe_Sink"),
            ("Org dataset on Hugging Face: Kitchen", "https://huggingface.co/datasets/Org/Kitchen")])

    def test_the_configured_feed_is_accepted_read_and_capped_at_one_pick(self):
        config = load_config()
        feed = next(f for f in config.sources["feeds"] if f["id"] == "hf-datasets")
        self.assertIsNone(fetch.hf_config_problem(feed))
        self.assertEqual(feed["max_picks"], 1)
        config.sources["feeds"] = [{**feed, "authors": ["Org"]}]
        asked: list[str] = []

        def get(url, report, size):
            asked.append(url)
            return json.dumps([dataset("Kitchen")]).encode()

        with mock.patch.object(fetch, "github_get", get), mock.patch.object(fetch, "polite"):
            items, failed = fetch.fetch_feeds(config)
        self.assertEqual(([i.source_id for i in items], failed), (["hf-datasets"], []))
        self.assertIn("/api/datasets?author=Org&filter=task_categories:robotics", asked[0])


class DatedLinksOnly(unittest.TestCase):
    def test_category_tabs_are_not_posts(self):
        markdown = ("[All Posts](/blog) [Research](/blog/research) [Company](/blog/company)\n"
                    "[GEN-9 release](/blog/gen-9) Text. 1 min read December 8, 2026\n")
        args = (markdown, "https://generalistai.com/blog", [], "/blog/", date(2026, 12, 30))
        self.assertEqual(len(fetch.listing_links(*args)), 3)
        self.assertEqual([link["url"] for link in fetch.listing_links(*args, dated_only=True)],
                         ["https://generalistai.com/blog/gen-9"])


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


class IntroTests(unittest.TestCase):
    def test_the_first_prose_line_is_taken_without_markup(self):
        card = "\t\n\t\tTRON 2 Bean Pouring\n# Title\n![badge](x.png)\n| a | b |\n" \
               "Teleoperated [demonstrations](https://x.example) of a real robot: **1,393 episodes** at 30 fps.\nMore."
        self.assertEqual(fetch._intro(card),
                         "Teleoperated demonstrations of a real robot: 1,393 episodes at 30 fps.")
        self.assertEqual(fetch._intro("# Only a title\n```\nsome code that is long enough to be taken as prose\n```"), "")
        self.assertTrue(fetch._intro("word " * 100).endswith(" …"))


class IntroJunkTests(unittest.TestCase):
    def test_card_dumps_markup_and_cut_stubs_are_not_quoted(self):
        cut = ('"features": {"action": {"dtype": "float32", "shape": [6], "names": ["a", "b"]}}}\n6… '
               "See the full description on the dataset page: https://huggingface.co/datasets/lerobot/so101_sim_blue_cube.")
        for junk in (cut, '<img\n  src="https://x.example/a.png" width="80%">', "<!--\nThis comment is long enough to pass.\n-->",
                     "---\npretty_name: A very long pretty name for the card here\n---\n",
                     "~~~\nsome code that is long enough to be taken as prose\n~~~",
                     "> A quoted line that is certainly long enough to be taken"):
            self.assertEqual(fetch._intro(junk), "", junk)
        self.assertEqual(fetch._intro("本项目提供六轴机械臂的仿真模型、接口和原生窗口，默认示例使用标准夹爪，运行示例只需要本机图形环境和少量依赖。"),
                         "本项目提供六轴机械臂的仿真模型、接口和原生窗口，默认示例使用标准夹爪，运行示例只需要本机图形环境和少量依赖。")


class TryItTests(unittest.TestCase):
    def test_only_a_lerobot_dataset_gets_the_replay_command(self):
        def item(source, url, summary):
            return fetch.Item(id=url, title="t", url=url, publisher="p", source_id=source, evidence="O",
                              published="2026-12-31", summary=summary)
        url = "https://huggingface.co/datasets/limxdynamics/tron2-beans"
        self.assertEqual(render.try_command(item("hf-datasets", url, "x Tags: LeRobot, robotics.")),
                         "pip install 'robot-reel[lerobot]' && "
                         "robot-reel lerobot limxdynamics/tron2-beans --episode 0 --output replay")
        self.assertEqual(render.try_command(item("hf-datasets", url, "Mentions LeRobot. Tags: robotics.")), "")
        self.assertEqual(render.try_command(item("hf-datasets", url + "`;rm", "x Tags: LeRobot.")), "")
        self.assertEqual(render.try_command(item("hf-models", url, "x Tags: LeRobot.")), "")


if __name__ == "__main__":
    unittest.main()
