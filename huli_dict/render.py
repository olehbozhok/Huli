"""Rendering the generated blocks of the reference from dictionary rows (pure)."""

from collections.abc import Callable, Container, Iterable, Sequence

from . import config
from .derivation import FormulaError, is_formula, parse_formula
from .model import Entry
from .normalize import document_order, theme_order
from .phonetics import ipa, reading, rule_stress, stressed_index


class RenderError(ValueError):
    """A block that cannot be rendered: unknown key or data without a rendering."""


def render_block(key: str, entries: Sequence[Entry]) -> list[str]:
    """Lines of the block `key` ("table 8", "themes", "stress"); raises RenderError."""
    kind, _, name = key.partition(" ")
    if kind == config.TABLE_BLOCK and name in config.TABLES:
        return render_table(name, entries)
    if key == config.THEMES_BLOCK:
        return render_themes(entries)
    if key == config.STRESS_BLOCK:
        return render_stress_table(entries)
    raise RenderError(f"unknown block {key!r}")


def renderer(entries: Sequence[Entry]) -> Callable[[str], list[str]]:
    """A function rendering any block key from the given rows."""
    return lambda key: render_block(key, entries)


def render_table(place: str, entries: Iterable[Entry]) -> list[str]:
    """The word table of a place: header, a row per dictionary row in `n` order, fixed rows.

    Suffix rows stay out: the text of the section describes them.
    """
    layout = config.TABLES[place]
    rows = [
        f"| **{e.huli}** | {e.uk} |"
        for e in document_order(entries)
        if e.place == place and not e.is_suffix
    ]
    return [*layout.header, *rows, *layout.trailing_rows]


def render_themes(entries: Sequence[Entry]) -> list[str]:
    """Section 14: a heading per theme with words, in THEMES order, words by the Huli alphabet.

    See normalize.theme_order: case-insensitive, a fixed phrase compared whole.
    """
    ordered = theme_order(entries)
    lines: list[str] = []
    for theme in config.THEMES:
        rows = [e for e in ordered if e.theme == theme]
        if not rows:
            continue
        if lines:
            lines.append("")
        lines.append(f"### {theme}")
        if theme in config.LIST_THEMES:
            lines += _unique(f"- **{e.huli}** — {e.uk}" for e in rows)
        else:
            lines.append(", ".join(_unique(e.huli for e in rows)))
    return lines


def in_stress_table(entry: Entry, forms: Container[str]) -> bool:
    """Whether a row's word belongs in the stress table of pronunciation.md.

    The table lists words whose stress is known and given by no rule: not
    those stressed by a rule of pronunciation.md (a doubled vowel; the
    suffixes -tai, -sta, -pin, -nan) and not the ordinal numbers, which have a
    handwritten table of their own. `forms` are the lowercase forms of the
    dictionary, which the suffix rule needs when `from` is empty.
    """
    if not entry.known_stress or _is_ordinal(entry):
        return False
    rule = rule_stress(entry.huli, forms, entry.from_)
    return rule is None or stressed_index(rule) != stressed_index(entry.stress)


def render_stress_table(entries: Sequence[Entry]) -> list[str]:
    """The stress table: one row per word, alphabetical, with Latin reading and IPA."""
    forms = {e.form for e in entries}
    words: dict[str, Entry] = {}
    for e in document_order(entries):
        if e.form not in words and in_stress_table(e, forms):
            words[e.form] = e
    rows = []
    for form in sorted(words):
        e = words[form]
        try:
            transcription = ipa(e.stress)
        except ValueError as error:
            raise RenderError(str(error)) from error
        rows.append(f"| **{e.huli}** | {reading(e.stress)} | [{transcription}] |")
    return [*config.STRESS_TABLE_HEADER, *rows]


def _is_ordinal(entry: Entry) -> bool:
    if not is_formula(entry.from_):
        return False
    try:
        formula = parse_formula(entry.from_)
    except FormulaError:
        return False
    return formula.affixes[-1:] == (config.ORDINAL_ENDING,)


def _unique(items: Iterable[str]) -> list[str]:
    return list(dict.fromkeys(items))
