"""Every figure on a site card carries the source words around it. All items are synthetic."""
from __future__ import annotations

import html
import re
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from pairadar import site  # noqa: E402
from pairadar.config import LANGS, Item, load_config  # noqa: E402
from pairadar.distill import number_context, strip_boilerplate  # noqa: E402

SUMMARY = ("Our policy reaches 90.5% success on the new suite. "
           "Success rose from 25.0% to 50.4% on held-out tasks. "
           "Planning runs 3x faster than before. "
           "Latency stays near 12 ms on device.")


def make(numbers: list[str], summary: str = SUMMARY) -> Item:
    entry = Item(id="arxiv:synthetic", title="Synthetic robot study", url="https://arxiv.org/abs/0000.00000",
                 publisher="arXiv", source_id="arxiv", evidence="R", published="2026-09-25", summary=summary)
    entry.lane, entry.score, entry.numbers = "simeval", 3.0, numbers
    return entry


def source_text(entry: Item) -> str:
    return f"{entry.title}. {strip_boilerplate(entry.summary)}"


def quoted(value: str, entry: Item) -> str:
    words = number_context(value, source_text(entry))
    return (f'<span class="chip">{html.escape(value)} '
            f'<span class="chip-context">“{html.escape(words)}”</span></span>')


def bare(value: str) -> str:
    return f'<span class="chip">{value}</span>'


class CardFigureQuoteTest(unittest.TestCase):
    def setUp(self) -> None:
        self.config = load_config()

    def card(self, entry: Item, lang: str = "en") -> str:
        ctx = {"date": "2026-09-25", "curated": {}, "notes": {}}
        return site.card(self.config, lang, ctx, entry, 1)

    def chips(self, page: str) -> str:
        found = re.search(r'<p class="chips">(.*?)</p>', page, re.S)
        self.assertIsNotNone(found)
        return found.group(1)

    def test_each_secondary_figure_quotes_its_source_words_in_order(self) -> None:
        entry = make(["90.5%", "50.4%", "3x", "12 ms"])
        self.assertEqual(self.chips(self.card(entry)),
                         "".join(quoted(value, entry) for value in ("50.4%", "3x", "12 ms")))

    def test_a_before_value_says_it_is_where_the_result_started(self) -> None:
        entry = make(["50.4%", "25.0%"])
        chips = self.chips(self.card(entry))
        self.assertEqual(chips, quoted("25.0%", entry))
        self.assertIn("from 25.0%", chips.split('class="chip-context"')[1])

    def test_at_most_three_secondary_figures_are_shown(self) -> None:
        entry = make(["90.5%", "25.0%", "50.4%", "3x", "12 ms"])
        chips = self.chips(self.card(entry))
        self.assertEqual(chips.count('class="chip"'), 3)
        self.assertNotIn("12 ms", chips)

    def test_a_figure_without_surrounding_words_stays_bare(self) -> None:
        chips = self.chips(self.card(make(["90.5%", "777x"])))
        self.assertEqual(chips, bare("777x"))
        with mock.patch.object(site, "number_context", side_effect=lambda value, text: value):
            chips = self.chips(self.card(make(["90.5%", "3x"])))
        self.assertEqual(chips, bare("3x"))

    def test_source_text_near_a_figure_is_escaped(self) -> None:
        entry = make(["90%", "40%"], 'We hit 90% overall. The <i> "raw" 40% <i> score held.')
        page = self.card(entry)
        chips = self.chips(page)
        self.assertIn("&lt;i&gt;", chips)
        self.assertIn("&quot;raw&quot;", chips)
        self.assertNotIn("<i>", page)

    def test_the_lead_figure_is_unchanged(self) -> None:
        entry = make(["90.5%", "3x"])
        words = html.escape(number_context("90.5%", source_text(entry)))
        self.assertIn(f'<p class="figure"><strong>90.5%</strong><span class="context">“{words}”</span></p>',
                      self.card(entry))

    def test_a_card_without_figures_has_neither_paragraph(self) -> None:
        page = self.card(make([]))
        self.assertNotIn('class="figure"', page)
        self.assertNotIn('class="chips"', page)

    def test_every_language_quotes_the_same_source_words(self) -> None:
        entry = make(["90.5%", "25.0%", "3x"])
        expected = quoted("25.0%", entry) + quoted("3x", entry)
        for lang in LANGS:
            with self.subTest(lang=lang):
                self.assertEqual(self.chips(self.card(entry, lang)), expected)

    def test_long_quotes_wrap_and_read_as_secondary_text(self) -> None:
        css = (ROOT / "assets" / "site.css").read_text(encoding="utf-8")
        chip = re.search(r"^\.chip \{([^}]*)\}", css, re.M).group(1)
        quote = re.search(r"^\.chip-context \{([^}]*)\}", css, re.M).group(1)
        self.assertIn("max-width: 100%", chip)
        self.assertIn("overflow-wrap: anywhere", chip)
        self.assertNotIn("nowrap", chip + quote)
        self.assertIn("color: var(--muted)", quote)


if __name__ == "__main__":
    unittest.main()
