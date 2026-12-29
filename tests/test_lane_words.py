import unittest

from pairadar.config import load_config
from pairadar.distill import classify


class RobotPostsHaveALane(unittest.TestCase):
    def test_official_titles_that_once_matched_no_lane(self):
        config = load_config()
        for lane, text in (
                ("systems", "Enable Reasoning-Based Robotic Navigation with NVIDIA Alpamayo"),
                ("systems", "No GPS? No problem. A new navigation system helps robots"),
                ("training", "A new form of memory helps robots learn complex skills"),
                ("safety", "When Robot Capabilities Change but Permissions Don't")):
            with self.subTest(text=text):
                found, hits = classify(text, config)
                self.assertEqual((found, hits > 0), (lane, True))


if __name__ == "__main__":
    unittest.main()
