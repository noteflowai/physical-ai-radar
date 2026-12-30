"""Wording changes in the night lane carry their translations."""
from __future__ import annotations

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from scripts import feature_l10n as l10n  # noqa: E402

D = l10n.DOMAIN


def php(*texts, name="__"):
    return "<?php\n" + "".join(f"{name}( '{t}', '{D}' );\n" for t in texts)


class Translations(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        for folder in ("includes", "languages"):
            (self.root/folder).mkdir()
        (self.root/"includes/other.php").write_text(php("Shared"))
        head = 'msgid ""\nmsgstr "Content-Type: text/plain; charset=UTF-8\\n"\n'
        (self.root/f"languages/{D}.pot").write_text(head + '\nmsgid "Keep me"\nmsgstr ""\n')
        for locale in l10n.LOCALES:
            (self.root/f"languages/{D}-{locale}.po").write_text(head + '\nmsgid "Keep me"\nmsgstr "K"\n')
            (self.root/f"languages/{D}-{locale}.l10n.php").write_text(
                "<?php\nreturn ['language'=>'x','messages'=>['Keep me'=>'K']];\n")

    def run_edit(self, new, table=None):
        after = {"includes/a.php": new}
        if table is not None:
            after[l10n.TRANSLATIONS] = json.dumps(table)
        return l10n.apply_translations(self.root, {"includes/a.php": php("Keep me")}, after)

    def read(self, name):
        return (self.root/"languages"/name).read_text()

    @unittest.skipUnless(shutil.which("msgfmt"), "needs gettext's msgfmt")
    def test_a_reworded_string_replaces_the_old_entry_in_every_file(self):
        text = 'Check the "%s" source.'
        written = self.run_edit(php(text.replace('"', '"')), {text: {"zh_CN": '检查 "%s"。', "ja": '"%s" を確認。'}})
        self.assertEqual(len(written), 7)
        self.assertNotIn("Keep me", self.read(f"{D}.pot"))
        self.assertIn('msgid "Check the \\"%s\\" source."', self.read(f"{D}.pot"))
        self.assertNotIn("Keep me", self.read(f"{D}-ja.l10n.php"))
        self.assertIn("を確認", self.read(f"{D}-ja.l10n.php"))
        self.assertEqual((self.root/f"languages/{D}-ja.mo").read_bytes()[:4], b"\xde\x12\x04\x95")

    def test_missing_wrong_or_unsupported_translations_are_refused_and_nothing_is_written(self):
        before = self.read(f"{D}.pot")
        with self.assertRaisesRegex(ValueError, "Missing translations"):
            self.run_edit(php("Keep me", "Brand new"))
        with self.assertRaisesRegex(ValueError, "placeholders"):
            self.run_edit(php("Keep me", "Got %s"), {"Got %s": {"zh_CN": "收到", "ja": "%s 受信"}})
        with self.assertRaisesRegex(ValueError, "Unsupported"):
            self.run_edit(php("Keep me") + php("Ctx", name="_x"))
        self.assertEqual(self.read(f"{D}.pot"), before)

    @unittest.skipUnless(shutil.which("msgfmt"), "needs gettext's msgfmt")
    def test_wording_that_looks_like_the_list_end_is_kept(self):
        text = "Odd ,]]; value %.2f"
        with self.assertRaisesRegex(ValueError, "placeholders"):
            self.run_edit(php("Keep me", text), {text: {"zh_CN": "值 ,]];", "ja": "値 %.2f"}})
        self.run_edit(php("Keep me", text), {text: {"zh_CN": "值 ,]]; %.2f", "ja": "値 ,]]; %.2f"}})
        self.assertIn("'Odd ,]]; value %.2f'=>'值 ,]]; %.2f'", self.read(f"{D}-zh_CN.l10n.php"))

    def test_logic_changes_and_reuse_need_nothing(self):
        self.assertEqual(self.run_edit(php("Keep me", "Shared") + "$x = 1;\n"), [])


if __name__ == "__main__":
    unittest.main()
