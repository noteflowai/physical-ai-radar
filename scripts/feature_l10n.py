"""WordPress translatable strings the night lane cannot ship.

The plugin's Quality gate requires languages/*.pot to match the code, with a zh_CN and a ja translation for every
string. This lane cannot edit languages/ (compiled .mo and .l10n.php files), so a new or reworded string always
failed CI after review. This check says so before any review or commit.
"""
from __future__ import annotations

from pathlib import Path
import re

DOMAIN = "ai-chat-for-amazon-bedrock"
RULE = ("WordPress: do not add, reword or remove a translatable string (__(), _e(), esc_html__() and the like). "
        "languages/ cannot be edited in this lane and CI requires the template plus zh_CN and ja. Reuse an existing "
        "string; work that needs new wording is maintainer follow-up.")
_QUOTED = r"'((?:[^'\\]|\\.)*)'|\"((?:[^\"\\]|\\.)*)\""
_CALL = re.compile(r"(?<![\w>])(?:__|_e|_x|_ex|_n|_nx|_n_noop|esc_html__|esc_html_e|esc_html_x|esc_attr__|esc_attr_e|esc_attr_x)"
                   r"\(\s*(?:" + _QUOTED + ")")


def strings(text: str) -> set[str]:
    """First-argument literals of translation calls in a file that uses this text domain."""
    if DOMAIN not in text:
        return set()
    return {re.sub(r"\\(['\"\\])", r"\1", single or double) for single, double in _CALL.findall(text)}


def require_unchanged_strings(root: Path, before: dict[str, str | None], after: dict[str, str]) -> None:
    """Raise when the edited PHP files add a string the plugin lacks, or drop the last use of one."""
    edited = [path for path in after if path.endswith(".php") and not path.startswith("tests/")]
    if not edited:
        return
    others: set[str] = set()
    for file in root.rglob("*.php"):
        relative = file.relative_to(root).as_posix()
        if relative in edited or relative.startswith(("tests/", "vendor/", "languages/", ".")):
            continue
        others |= strings(file.read_text(encoding="utf-8", errors="replace"))
    was = set().union(*(strings(before.get(path) or "") for path in edited))
    now = set().union(*(strings(after[path]) for path in edited))
    added, gone = sorted(now - was - others), sorted(was - now - others)
    if added or gone:
        raise ValueError(RULE + " Added: " + repr(added[:3]) + " Removed: " + repr(gone[:3]))
