import json
import unittest
from datetime import date
from pathlib import Path

SOURCES = json.loads((Path(__file__).resolve().parents[1]/"data"/"sources.json").read_text(encoding="utf-8"))
# Read before the day was recorded. A new entry is not added here: it states its `since`.
BEFORE = frozenset(['1x', 'aws-physical-ai', 'bair', 'deepmind', 'figure', 'github-isaaclab', 'github-lerobot', 'github-mujoco', 'google-research', 'huggingface-blog', 'huxiu', 'ieee-spectrum-robotics', 'import-ai', 'leiphone', 'mit-news-robotics', 'monoist', 'nature-machine-intelligence', 'nvidia-blog', 'nvidia-developer-robotics', 'openai', 'physical-intelligence', 'qbitai', 'robohub', 'techcrunch-robotics', 'the-robot-report', 'tri', 'unitree'])


class Since(unittest.TestCase):
    def test_every_new_source_states_the_day_it_was_first_read(self):
        for entry in SOURCES["feeds"] + SOURCES["page_watch"]:
            if entry["id"] not in BEFORE:
                with self.subTest(entry["id"]):
                    date.fromisoformat(entry["since"])


if __name__ == "__main__":
    unittest.main()
