import unittest

from scripts.agent_pipeline import without_card_tags

REPO, URL = "noteflowai/robot-reel", "https://glayguo-robot-reel.static.hf.space/"
IMAGE = "https://huggingface.co/spaces/glayguo/robot-reel/resolve/main/thumbnail.png"


def tags(image=IMAGE, title="Robot Reel"):
    return (f'<meta property="og:title" content="{title}"><meta property="og:description" content="d">'
            f'<meta property="og:image" content="{image}"><meta name="twitter:card" content="summary_large_image">'
            f'<meta name="twitter:image" content="{image}">')


class CardTags(unittest.TestCase):
    def check(self, head):
        return without_card_tags(REPO, URL, f"<head><style></style>{head}</head>".encode())

    def test_only_the_platforms_own_block_is_taken_out(self):
        self.assertEqual(self.check(tags()), b"<head><style></style></head>")
        for changed in (tags(image="https://evil.example/x.png"), tags(title='a"><script>x</script>'),
                        tags() + "<script>x</script>", "<script>x</script>"):
            with self.subTest(changed[:60]):
                self.assertEqual(self.check(changed), f"<head><style></style>{changed}</head>".encode())


if __name__ == "__main__":
    unittest.main()
