"""Renaming a word: in the dictionary with all it stands in, and in the handwritten texts (pure).

The words that get a new spelling are the word itself and everything derived
from it (its tree). Phrases, formulas, meanings, notes and the texts change
because these words stand in them, by one and the same replacement. What a
replacement cannot decide is left as it is and reported for a human to look at.
"""

import re
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from urllib.parse import unquote

from . import config
from .derivation import Derivations, Formula, formulas, is_formula, likely_formulas
from .edit import EditError, rows_of_word
from .markdown import heading_anchors, lines_of
from .model import Entry
from .normalize import clean_field
from .occurrences import Occurrence, occurrences_in, visible_lines
from .phonetics import mark_stress, rule_stress, stressed_index, syllable_count
from .pronunciation import has_cyrillic_reading, is_cyrillic


@dataclass(frozen=True)
class Renamed:
    """A word of the tree: its spelling and its `stress` value before and after."""

    old: str
    new: str
    old_stress: str
    new_stress: str


Tree = Mapping[str, Renamed]
"""Old form -> what becomes of it: the renamed word first, then the words derived from it."""


@dataclass(frozen=True)
class Replaced:
    """A text with the renamed words in it.

    `marked` shows each change as `{old -> new}`; `doubts` tell why a human
    should look at the text.
    """

    text: str
    marked: str
    doubts: tuple[str, ...]


@dataclass(frozen=True)
class Renaming:
    """The dictionary after a renaming; the rows keep their order and line numbers."""

    tree: Tree
    entries: tuple[Entry, ...]
    likenesses: tuple[str, ...]
    """Words that now look derived although they are not: `kemotai` beside a new `kemo`."""


@dataclass(frozen=True)
class RenamedText:
    """A text file after a renaming; the lines are by 1-based number."""

    text: str
    changed: Mapping[int, str]
    """The changed lines as Replaced.marked shows them."""
    doubts: Mapping[int, tuple[str, ...]]
    """The lines to look at, changed or not, and why."""


# --- The dictionary ---


def rename_rows(entries: Sequence[Entry], old: str, new: str, stress: str | None) -> Renaming:
    """Give a word a new spelling in all rows; raises EditError if it cannot be done.

    `stress` is the new `stress` value of the word, None if it was not told.
    """
    old, new = clean_field(old), clean_field(new)
    rows = rows_of_word(entries, old)
    if new.startswith(config.SUFFIX_MARK):
        raise EditError("a word cannot become a suffix")
    if is_formula(rows[0].from_):
        base = Derivations.from_entries(entries).roots(old)
        raise EditError(
            f"it is derived: {rows[0].huli} = {rows[0].from_}",
            f"rename {' or '.join(base)}, and its derived words follow; "
            "if only this word changes, remove it and add the new one",
        )
    if all(e.huli == new for e in rows):
        raise EditError("it is spelled so already")

    tree = _tree(entries, rows, new, stress)
    changed = tuple(_rename_row(e, tree) for e in entries)
    _check_collisions(entries, changed)
    return Renaming(tree, changed, _likenesses(entries, changed))


def replace(text: str, tree: Tree, found: Iterable[Occurrence] | None = None) -> Replaced:
    """Replace the words of the tree in one line; `found` tells where they are, if known."""
    if found is None:
        found = occurrences_in(text, tree)
    result = marked = ""
    doubts: list[str] = []
    position = 0
    for o in found:
        token = text[o.start : o.end]
        word = tree[o.form]
        spelled = _respell(token, word)
        if spelled is None:
            doubts.append(f"{token!r} is left")
            continue
        if token == word.old_stress and token != word.old:
            doubts.append(f"the capital of {token!r} may be its stress")
        elif token == word.old and _is_name(word.old) and not _is_name(word.new):
            doubts.append("a name became a common word: a sentence may start with it")
        between = text[position : o.start]
        result += between + spelled
        marked += between + (f"{{{token} -> {spelled}}}" if token != spelled else token)
        position = o.end
    rest = text[position:]
    return Replaced(result + rest, marked + rest, tuple(dict.fromkeys(doubts)))


def _tree(entries: Sequence[Entry], rows: Sequence[Entry], new: str, stress: str | None) -> Tree:
    form = rows[0].form
    spelling: dict[str, str] = {}
    stresses: dict[str, str] = {}
    for e in entries:
        # Of `Huli` and `huli` the common word is the one spelled as usual.
        if e.form not in spelling or not _is_name(e.huli):
            spelling[e.form] = e.huli
        stresses[e.form] = e.stress
    links = formulas(entries)
    kept = new.casefold() == form and stress is None
    first = stresses[form] if kept else _new_stress(rows[0], new, stress)
    tree = {form: Renamed(spelling[form], new, stresses[form], first)}
    for derived in Derivations(links).family(form):
        formula = links[derived]
        base = tree[formula.base]
        now = Formula((base.new, *formula.affixes))
        spelled = now.spelled()
        old_stress = stresses[derived]
        told = old_stress if kept else _derived_stress(old_stress, formula, now, base)
        if _is_name(spelling[derived]):
            spelled = _capitalized(spelled)
        tree[derived] = Renamed(spelling[derived], spelled, old_stress, told)
    return tree


def _new_stress(row: Entry, new: str, told: str | None) -> str:
    """The `stress` of the renamed word itself, which is not derived."""
    if told is not None:
        return rule_stress(new, (), new) or told if told == config.UNKNOWN_STRESS else told
    if " " in new or syllable_count(new) < 2:
        return ""
    if rule := rule_stress(new, (), new):
        return rule
    if row.stress_unknown:
        return config.UNKNOWN_STRESS
    raise EditError(
        f"the stress of {new!r} has to be told",
        "add --stress with the stressed vowel in uppercase, e.g. --stress nAro, "
        f'or --stress "{config.UNKNOWN_STRESS}" if it is not known yet',
    )


def _derived_stress(old_stress: str, formula: Formula, now: Formula, base: Renamed) -> str:
    """The `stress` of a derived word: by a rule, else on the same part of the word as before."""
    spelled = now.spelled()
    if rule := rule_stress(spelled, (), str(now)):
        return rule
    index = stressed_index(old_stress)
    if index is None:
        return old_stress
    in_suffix = index - len(formula.base)
    if in_suffix >= 0:
        return mark_stress(spelled, len(now.base) + in_suffix)
    if base.new_stress == config.UNKNOWN_STRESS:
        return config.UNKNOWN_STRESS
    in_base = stressed_index(base.new_stress)
    if in_base is None:  # one syllable: its vowel
        in_base = next((i for i, ch in enumerate(now.base) if ch in config.VOWELS), None)
    return config.UNKNOWN_STRESS if in_base is None else mark_stress(spelled, in_base)


def _rename_row(entry: Entry, tree: Tree) -> Entry:
    values = {c: replace(entry.value(c), tree).text for c in ("huli", "from", "uk", "note")}
    if entry.form in tree:
        values["stress"] = tree[entry.form].new_stress
    return entry.with_values(values)


def _check_collisions(before: Sequence[Entry], after: Sequence[Entry]) -> None:
    known = {e.form: e for e in before}
    taken = {
        f"{old.huli} -> {new.huli} (place {known[new.form].place}: {known[new.form].uk})"
        for old, new in zip(before, after, strict=True)
        if new.form != old.form and new.form in known
    }
    if taken:
        raise EditError(
            "the new spelling is in the dictionary already",
            "\n      ".join(["choose another, or remove these words first:", *sorted(taken)]),
        )


def _likenesses(before: Sequence[Entry], after: Sequence[Entry]) -> tuple[str, ...]:
    """Underived words that look derived after the renaming and did not before it."""
    found = []
    old_forms, new_forms = {e.form for e in before}, {e.form for e in after}
    for old, new in zip(before, after, strict=True):
        if is_formula(new.from_):
            continue
        same = old.form == new.form
        accepted = {str(f) for f in likely_formulas(old.form, old_forms)} if same else set()
        found += [
            f"{new.huli} looks like {f}"
            for f in likely_formulas(new.form, new_forms)
            if str(f) not in accepted
        ]
    return tuple(dict.fromkeys(found))


def _respell(token: str, word: Renamed) -> str | None:
    """The new spelling with the capital of the token; None if the token is spelled otherwise.

    `kOmo` shows a stress, and `kee** **loko` has marks inside: neither has
    a sure counterpart.
    """
    old, new = word.old, word.new
    if token == old:
        return new
    if token == _capitalized(old):
        return _capitalized(new)
    if token == old.lower():
        return new.lower()
    if token == _capitalized(old.lower()):
        return _capitalized(new.lower())
    return None


def _capitalized(text: str) -> str:
    return text[:1].upper() + text[1:]


def _is_name(spelling: str) -> bool:
    return spelling[:1].isupper()


# --- The texts ---

_IPA = re.compile(r"\[([^\]\n]*)\](?!\()")
_LINK = re.compile(r"\]\((?P<file>[^()\s#]*)#(?P<anchor>[^()\s]+)\)")
_SPLIT_MARKS = re.compile(r"[*()]")


def rename_texts(texts: Mapping[str, str], tree: Tree) -> dict[str, RenamedText]:
    """Rename the words of the tree in the handwritten lines of the files, by file name.

    Everything else stays byte for byte, line ends included.
    """
    result: dict[str, RenamedText] = {}
    broken: set[tuple[str, str]] = set()
    for name, text in texts.items():
        result[name] = _rename_text(name, text, tree)
        after = set(heading_anchors(lines_of(result[name].text)).values())
        broken |= {(name, a) for a in heading_anchors(lines_of(text)).values() if a not in after}
    if not broken:
        return result
    return {name: _with_broken_links(name, r, broken) for name, r in result.items()}


def _rename_text(name: str, text: str, tree: Tree) -> RenamedText:
    lines = text.split("\n")
    changed: dict[int, str] = {}
    doubts: dict[int, tuple[str, ...]] = {}
    new_forms = {w.new.casefold() for w in tree.values()} - set(tree)
    for number, visible in visible_lines(text, name).items():
        line = lines[number - 1]
        found = occurrences_in(visible, tree)
        sure = [o for o in found if o.form != config.LANGUAGE_NAME]
        replaced = replace(line, tree, sure)
        reasons = list(replaced.doubts)
        if len(sure) < len(found):
            reasons.append("the word or the name of the language, left")
        if replaced.text != line:
            lines[number - 1] = replaced.text
            changed[number] = replaced.marked.rstrip("\r")
            if any(m[1].strip() and not is_cyrillic(m[1]) for m in _IPA.finditer(line)):
                reasons.append("IPA in brackets")
        if (found or name == config.PRONUNCIATION_FILE) and any(
            has_cyrillic_reading(line, form) for form in tree
        ):
            reasons.append("a Cyrillic reading")
        reasons += [f"{form!r} written in parts" for form in _in_parts(visible, found, tree)]
        reasons += [
            f"{line[o.start : o.end]!r} was here before" for o in occurrences_in(visible, new_forms)
        ]
        if reasons:
            doubts[number] = tuple(dict.fromkeys(reasons))
    return RenamedText("\n".join(lines), changed, doubts)


def _in_parts(line: str, found: Sequence[Occurrence], tree: Tree) -> list[str]:
    """Words that appear only once marks inside them are taken away: `**ko**(mo)`."""
    words = [form for form in tree if " " not in form]
    joined = Counter(o.form for o in occurrences_in(_SPLIT_MARKS.sub("", line), words))
    return sorted(joined - Counter(o.form for o in found))


def _with_broken_links(
    name: str, renamed: RenamedText, broken: set[tuple[str, str]]
) -> RenamedText:
    doubts = dict(renamed.doubts)
    for number, line in enumerate(lines_of(renamed.text), start=1):
        for link in _LINK.finditer(line):
            if (link["file"] or name, unquote(link["anchor"])) in broken:
                reason = f"the link to #{unquote(link['anchor'])} is broken: the heading changed"
                doubts[number] = (*doubts.get(number, ()), reason)
    return RenamedText(renamed.text, renamed.changed, dict(sorted(doubts.items())))
