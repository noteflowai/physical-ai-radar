"""The night lane refuses WordPress wording it cannot translate."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from scripts import feature_l10n  # noqa: E402


def php(*texts):
    return "<?php\n" + "".join(f"__( '{t}', 'ai-chat-for-amazon-bedrock' );\n" for t in texts)


class Strings(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        (self.root/"includes").mkdir()
        (self.root/"includes/other.php").write_text(php("Shared"))

    def check(self, old, new):
        feature_l10n.require_unchanged_strings(self.root, {"includes/a.php": old}, {"includes/a.php": new})

    def test_new_reworded_or_dropped_strings_are_refused(self):
        for new in (php("Keep", "Brand new"), php("Kept, reworded"), php()):
            with self.assertRaisesRegex(ValueError, "translatable string"):
                self.check(php("Keep"), new)

    def test_logic_changes_and_reuse_of_an_existing_string_pass(self):
        self.check(php("Keep"), php("Keep") + "$x = 1;\n")
        self.check(php("Keep"), php("Keep", "Shared"))
        self.check(None, php("Shared"))

    def test_escaped_quotes_and_other_domains(self):
        self.assertEqual(feature_l10n.strings("<?php __( 'It\\'s', 'ai-chat-for-amazon-bedrock' );"), {"It's"})
        self.assertEqual(feature_l10n.strings("<?php __( 'Core', 'default' );"), set())


if __name__ == "__main__":
    unittest.main()
