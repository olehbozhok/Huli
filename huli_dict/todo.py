"""The report «що ще поправити»: work that is not an error (pure).

Each item says where (file and line), what is wrong and what to write.
The report never stops a commit; the author works through it over time.
What must be fixed at once is an error: see validate and suffix_forms.
"""

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from . import config
from .blocks import generated_lines
from .model import Entry
from .phonetics import phrase_ipa, reading
from .pronunciation import Example, example_stresses, examples, is_cyrillic
from .suffix_forms import SkippedForm

STRESS_GAP = "stress-gap"
CYRILLIC_READING = "cyrillic-reading"
IPA_MISMATCH = "ipa-mismatch"
NO_POS = "no-pos"
SUFFIX_ROW = "suffix-row"

KINDS: dict[str, tuple[str, str]] = {
    STRESS_GAP: (
        "words whose stress is not known yet",
        f"write it in 'stress' instead of {config.UNKNOWN_STRESS!r}",
    ),
    CYRILLIC_READING: ("Cyrillic readings in pronunciation.md", "rewrite them in Latin"),
    IPA_MISMATCH: ("handwritten IPA that differs from the computed one", "fix the IPA"),
    NO_POS: ("rows without a part of speech", "fill in 'pos'"),
    SUFFIX_ROW: (
        "suffixes of SUFFIX_GROUPS without a dictionary row",
        "add a row with the suffix, the place of its section and 'pos' 'суфікс'",
    ),
}
"""Kind -> (title of the group, what to do), in report order.

The kinds are short and stable: `check --kind` takes them as they are.
"""

_QUOTE = re.compile(r"«([^»]+)»")
_CYRILLIC_UPPER_VOWEL = re.compile(r"[АЕЄИІЇОУЮЯ]")


@dataclass(frozen=True)
class Todo:
    """One thing to fix: where it is, what is wrong and the suggested text (may be empty).

    `form` is the lowercase dictionary form the item is about, empty when
    the item is not about a word.
    """

    kind: str
    path: str
    line: int
    message: str
    suggestion: str = ""
    form: str = ""


def dictionary_todos(entries: Sequence[Entry], path: str) -> list[Todo]:
    """To-do items found in the dictionary rows."""
    return [
        *stress_gaps(entries, path),
        *missing_pos(entries, path),
        *suffix_rows(entries, path),
    ]


def stress_gaps(entries: Iterable[Entry], path: str) -> list[Todo]:
    """Words whose stress is not known yet (config.UNKNOWN_STRESS), one item per form."""
    return [
        Todo(STRESS_GAP, path, e.line, e.huli, form=form)
        for form, e in _first_rows(entries).items()
        if e.stress_unknown
    ]


def missing_pos(entries: Sequence[Entry], path: str) -> list[Todo]:
    """Rows with an empty `pos`."""
    return [Todo(NO_POS, path, e.line, e.huli, form=e.form) for e in entries if not e.pos]


def suffix_rows(entries: Iterable[Entry], path: str) -> list[Todo]:
    """Suffixes of config.SUFFIX_GROUPS that have no dictionary row yet, in group order."""
    rows = {e.form for e in entries if e.is_suffix}
    return [
        Todo(SUFFIX_ROW, path, 0, f"{suffix} ({group})")
        for group, suffixes in config.SUFFIX_GROUPS.items()
        for suffix in suffixes
        if suffix not in rows
    ]


def pronunciation_todos(text: str, path: str) -> list[Todo]:
    """Cyrillic readings and IPA mismatches outside the generated blocks of pronunciation.md."""
    lines = text.replace("\r\n", "\n").split("\n")
    generated = generated_lines(lines, path)
    todos: list[Todo] = []
    by_line: dict[int, list[Example]] = {}
    for example in examples(text):
        if example.line not in generated:
            by_line.setdefault(example.line, []).append(example)
            todos += _example_todos(example, path)
    for number, line in enumerate(lines, start=1):
        if number in generated or _is_letter_table_row(line):
            continue
        covered = {e.reading for e in by_line.get(number, [])}
        for quoted in _QUOTE.findall(line):
            if quoted not in covered and _CYRILLIC_UPPER_VOWEL.search(quoted):
                todos.append(Todo(CYRILLIC_READING, path, number, f"«{quoted}»"))
    return sorted(todos, key=lambda t: (list(KINDS).index(t.kind), t.line))


def format_report(todos: Sequence[Todo]) -> list[str]:
    """Report lines grouped by kind: a header with count and advice, then one line per item.

    Stress gaps and rows without `pos` are packed several per line.
    """
    lines: list[str] = []
    for kind, (title, advice) in KINDS.items():
        items = [t for t in todos if t.kind == kind]
        if not items:
            continue
        lines.append(f"{title}: {len(items)} ({advice})")
        if kind in (STRESS_GAP, NO_POS):
            lines.append(f"    {items[0].path} (line numbers in brackets):")
            lines += _packed(f"{t.message} ({t.line})" for t in items)
            continue
        for t in items:
            where = f"{t.path}:{t.line}" if t.line else t.path
            arrow = f" -> {t.suggestion}" if t.suggestion else ""
            lines.append(f"    {where}: {t.message}{arrow}")
    return lines


def format_skipped(skipped: Sequence[SkippedForm], path: str, *, reasons: bool) -> list[str]:
    """Report lines of the suffix forms not added, by suffix; with `reasons`, one per line."""
    lines: list[str] = []
    for suffix in config.KNOWN_SUFFIXES:
        items = [s for s in skipped if s.suffix == suffix]
        if not items:
            continue
        lines.append(f"  {suffix}: {len(items)}")
        if reasons:
            lines += [
                f"    {path}:{s.line}: {s.form}: {s.note or 'no reason given'}" for s in items
            ]
        else:
            lines += _packed(f"{s.form} ({s.line})" for s in items)
    return lines


def _example_todos(example: Example, path: str) -> list[Todo]:
    if not is_cyrillic(example.reading):
        return _ipa_todo(example, path, None)
    try:
        stresses = example_stresses(example)
    except ValueError as error:
        return [Todo(CYRILLIC_READING, path, example.line, f"«{example.reading}»: {error}")]
    latin = " ".join(reading(s) for s in stresses)
    todos = [Todo(CYRILLIC_READING, path, example.line, f"«{example.reading}»", latin)]
    return todos + _ipa_todo(example, path, stresses)


def _ipa_todo(example: Example, path: str, stresses: list[str] | None) -> list[Todo]:
    if example.ipa is None:
        return []
    try:
        computed = phrase_ipa(stresses if stresses is not None else example_stresses(example))
    except ValueError as error:
        return [Todo(IPA_MISMATCH, path, example.line, f"{example.text}: {error}")]
    if computed == example.ipa:
        return []
    return [
        Todo(IPA_MISMATCH, path, example.line, f"{example.text} [{example.ipa}]", f"[{computed}]")
    ]


def _first_rows(entries: Iterable[Entry]) -> dict[str, Entry]:
    first: dict[str, Entry] = {}
    for e in entries:
        first.setdefault(e.form, e)
    return first


def _is_letter_table_row(line: str) -> bool:
    """Rows of the tables of letters and letter combinations (sections 2-4) explain sounds."""
    return bool(re.match(r"^\| [a-z]{1,2} \|", line))


def _packed(items: Iterable[str], width: int = 96) -> list[str]:
    lines: list[str] = []
    current = ""
    for item in items:
        candidate = f"{current}, {item}" if current else item
        if current and len(candidate) + 4 > width:
            lines.append(f"    {current},")
            current = item
        else:
            current = candidate
    if current:
        lines.append(f"    {current}")
    return lines
