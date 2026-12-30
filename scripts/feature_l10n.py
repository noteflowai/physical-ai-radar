"""Ship WordPress wording changes from the night lane together with their translations.

The plugin's Quality gate requires languages/*.pot to match the code, with a zh_CN and a ja translation for every
string, in .po, .mo and .l10n.php files. The author only writes docs/translations.json; this module checks it and
updates the language files. No candidate code runs here: the files are read as data and `msgfmt` compiles the .po.
"""
from __future__ import annotations

import json
from pathlib import Path
import re
import subprocess

DOMAIN = "ai-chat-for-amazon-bedrock"
TRANSLATIONS = "docs/translations.json"
LOCALES = ("zh_CN", "ja")
RULE = ("WordPress: when you add or reword a translatable string (__(), _e(), esc_html__() and the like), also edit "
        + TRANSLATIONS + " as {\"<exact English string>\": {\"zh_CN\": \"...\", \"ja\": \"...\"}}, keeping "
        "every %s placeholder and HTML tag. The controller updates languages/ from it; do not edit languages/. "
        "Strings with a context or plural (_x, _n) and block.json wording cannot be added here.")
# Generated files the reviewer does not read; .po and .pot changes stay in the reviewed diff.
DIFF_PATHS = ["--", ".", ":(exclude)languages/*.mo", ":(exclude)languages/*.l10n.php"]
_QUOTED = r"'((?:[^'\\]|\\.)*)'|\"((?:[^\"\\]|\\.)*)\""
_CALL = re.compile(r"(?<![\w>])(__|_e|_x|_ex|_n|_nx|_n_noop|esc_html__|esc_html_e|esc_html_x|esc_attr__|esc_attr_e|esc_attr_x)"
                   r"\(\s*(?:" + _QUOTED + ")")
_PLACEHOLDER = r"%(?:\d+\$)?[-+ 0#']*\d*(?:\.\d+)?[bcdeEfFgGosuxX]"
_SIMPLE = {"__", "_e", "esc_html__", "esc_html_e", "esc_attr__", "esc_attr_e"}


def calls(text: str) -> dict[str, str]:
    """{first-argument literal: function} for the translation calls of a file that uses this text domain."""
    if DOMAIN not in text:
        return {}
    return {re.sub(r"\\(['\"\\])", r"\1", single or double): name for name, single, double in _CALL.findall(text)}


def changes(root: Path, before: dict[str, str | None], after: dict[str, str]) -> tuple[dict[str, str], list[str]]:
    """(strings the edit adds with their function, strings whose last use it removes)."""
    edited = [p for p in after if p.endswith((".php", ".js")) and not p.startswith("tests/")]
    if not edited:
        return {}, []
    others: set[str] = set()
    for pattern in ("*.php", "*.js"):
        for file in root.rglob(pattern):
            relative = file.relative_to(root).as_posix()
            if relative in edited or relative.startswith(("tests/", "vendor/", "languages/", "node_modules/", ".")):
                continue
            others |= set(calls(file.read_text(encoding="utf-8", errors="replace")))
    was: dict[str, str] = {}
    now: dict[str, str] = {}
    for path in edited:
        was.update(calls(before.get(path) or ""))
        now.update(calls(after[path]))
    return ({text: now[text] for text in sorted(set(now) - set(was) - others)},
            sorted(set(was) - set(now) - others))


def _po(text: str) -> str:
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n") + '"'


def _php(text: str) -> str:
    return "'" + text.replace("\\", "\\\\").replace("'", "\\'") + "'"


def _check(msgid: str, entry: object) -> dict[str, str]:
    if not isinstance(entry, dict) or set(entry) != set(LOCALES):
        raise ValueError(f"{TRANSLATIONS} needs zh_CN and ja for: {msgid!r}")
    for locale in LOCALES:
        value = entry[locale]
        if not isinstance(value, str) or not value.strip() or "\0" in value or len(value) > 2000:
            raise ValueError(f"{locale} translation is empty or too long for: {msgid!r}")
        for pattern in (_PLACEHOLDER, r"<[^>]+>"):
            if sorted(re.findall(pattern, value)) != sorted(re.findall(pattern, msgid)):
                raise ValueError(f"{locale} translation changes placeholders or markup of: {msgid!r}")
        if value == msgid and re.search(r"\b[a-z]{4,}\b", msgid):
            raise ValueError(f"{locale} translation is the English text: {msgid!r}")
    return entry


def _drop_block(text: str, msgid: str) -> str:
    """Remove the one plain .po/.pot entry of `msgid`; an entry with a context or plural is kept."""
    line = "msgid " + _po(msgid)
    blocks = text.rstrip("\n").split("\n\n")
    kept = [b for b in blocks if not (line in b.split("\n") and "msgctxt " not in b and "msgid_plural " not in b)]
    if len(kept) == len(blocks):
        raise ValueError(f"Cannot remove the translation entry of: {msgid!r}")
    return "\n\n".join(kept) + "\n"


def apply_translations(root: Path, before: dict[str, str | None], after: dict[str, str]) -> list[str]:
    """Check the edit's wording changes and write the language files; returns the files written."""
    added, gone = changes(root, before, after)
    if not added and not gone:
        return []
    unsupported = sorted(text for text, name in added.items() if name not in _SIMPLE)
    if unsupported:
        raise ValueError(RULE + " Unsupported: " + repr(unsupported[:3]))
    source = after.get(TRANSLATIONS)
    if source is None:
        file = root / TRANSLATIONS
        source = file.read_text(encoding="utf-8") if file.is_file() else "{}"
    table = json.loads(source)
    if not isinstance(table, dict):
        raise ValueError(TRANSLATIONS + " must be one JSON object")
    missing = [text for text in added if text not in table]
    if missing:
        raise ValueError(RULE + " Missing translations for: " + repr(missing[:5]))
    new = {text: _check(text, table[text]) for text in added}
    languages = root / "languages"
    pot = languages / f"{DOMAIN}.pot"
    written: dict[Path, str] = {}
    text = pot.read_text(encoding="utf-8")
    for msgid in gone:
        text = _drop_block(text, msgid)
    present = set(text.split("\n"))
    new = {k: v for k, v in new.items() if "msgid " + _po(k) not in present}
    written[pot] = text + "".join(f'\nmsgid {_po(k)}\nmsgstr ""\n' for k in new)
    for locale in LOCALES:
        po = languages / f"{DOMAIN}-{locale}.po"
        php = languages / f"{DOMAIN}-{locale}.l10n.php"
        text, code = po.read_text(encoding="utf-8"), php.read_text(encoding="utf-8")
        for msgid in gone:
            old = re.search(r"(?<=[\[,])" + re.escape(_php(msgid)) + r"=>'(?:[^'\\]|\\.)*',?", code)
            if not old:
                raise ValueError(f"Cannot remove the compiled translation of: {msgid!r}")
            code = code[:old.start()] + code[old.end():]
            text = _drop_block(text, msgid)
        text += "".join(f"\nmsgid {_po(k)}\nmsgstr {_po(v[locale])}\n" for k, v in new.items())
        end = code.rindex("]];")
        entries = ",".join(f"{_php(k)}=>{_php(v[locale])}" for k, v in new.items())
        head = code[:end].rstrip(",")
        if entries:
            head += ("" if head.endswith("[") else ",") + entries
        written[po], written[php] = text, head + code[end:]
    for file, content in written.items():
        file.write_text(content, encoding="utf-8")
    files = [file.relative_to(root).as_posix() for file in written]
    for locale in LOCALES:
        mo = f"languages/{DOMAIN}-{locale}.mo"
        subprocess.run(["msgfmt", "-o", mo, f"languages/{DOMAIN}-{locale}.po"], cwd=root, check=True,
                       capture_output=True, timeout=60)
        files.append(mo)
    return sorted(files)
