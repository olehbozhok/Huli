"""The report «що ще поправити»: work that is not an error (pure).

Each item says where (file and line), what is wrong and what to write.
The report never stops a commit; the author works through it over time.
"""

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from . import config
from .blocks import generated_lines
from .derivation import Derivations, FormulaError, is_formula, parse_formula
from .model import Entry
from .phonetics import phrase_ipa, reading
from .pronunciation import Example, example_stresses, examples, is_cyrillic

STRESS_GAP = "stress-gap"
STALE_GAP = "stale-gap"
CYRILLIC_READING = "cyrillic-reading"
IPA_MISMATCH = "ipa-mismatch"
NO_POS = "no-pos"
SUFFIX_FORM = "suffix-form"
SUFFIX_ROW = "suffix-row"

KINDS: dict[str, tuple[str, str]] = {
    STRESS_GAP: ("words of several syllables without stress", "write the stress in 'stress'"),
    STALE_GAP: ("stale entries of KNOWN_STRESS_GAPS", "remove them from config.py"),
    CYRILLIC_READING: ("Cyrillic readings in pronunciation.md", "rewrite them in Latin"),
    IPA_MISMATCH: ("handwritten IPA that differs from the computed one", "fix the IPA"),
    NO_POS: ("rows without a part of speech", "fill in 'pos'"),
    SUFFIX_ROW: (
        "suffixes of SUFFIX_GROUPS without a dictionary row",
        "add a row with the suffix, the place of its section and 'pos' 'суфікс'",
    ),
    SUFFIX_FORM: (
        "suffix forms missing from the dictionary",
        "add a row for each form, or list the suffix in 'nosuf' of the base row",
    ),
}
"""Kind -> (title of the group, what to do), in report order.

The kinds are short and stable: `check --kind` takes them as they are.
"""

CONFIG_FILE = "huli_dict/config.py"

_QUOTE = re.compile(r"«([^»]+)»")
_CYRILLIC_UPPER_VOWEL = re.compile(r"[АЕЄИІЇОУЮЯ]")


@dataclass(frozen=True)
class Todo:
    """One thing to fix: where it is, what is wrong and the suggested text (may be empty).

    `form` is the lowercase dictionary form the item is about (for a missing
    suffix form, its base), empty when the item is not about a word; `suffix`
    is the suffix a missing suffix form is expected with.
    """

    kind: str
    path: str
    line: int
    message: str
    suggestion: str = ""
    form: str = ""
    suffix: str = ""


@dataclass(frozen=True)
class TodoFilter:
    """Which to-do items to report; every condition that is set must hold (AND).

    `kinds`: only items of these kinds (keys of KINDS). `forms`: only items
    about these forms or the forms derived from them through `from`; items
    not about a word are left out. `suffixes`: only missing forms with these
    suffixes. `max_depth`: only missing forms whose base is at most this many
    derivation steps from a form not made by a rule (Derivations.depth).
    `suffixes` and `max_depth` speak of missing suffix forms, so they leave
    out every other kind. Empty sets and None set no condition.
    """

    kinds: frozenset[str] = frozenset()
    forms: frozenset[str] = frozenset()
    suffixes: frozenset[str] = frozenset()
    max_depth: int | None = None

    @property
    def active(self) -> bool:
        """True when any condition is set."""
        return bool(self.kinds or self.forms or self.suffixes or self.max_depth is not None)

    def unknown_forms(self, entries: Iterable[Entry]) -> list[str]:
        """The forms of the filter that are not in the dictionary, sorted."""
        known = {e.form for e in entries}
        return sorted(self.forms - known)

    def apply(self, todos: Iterable[Todo], derivations: Derivations) -> list[Todo]:
        """The items that meet every condition, in their order."""
        family = {f for form in self.forms for f in (form, *derivations.family(form))}
        return [t for t in todos if self._matches(t, family, derivations)]

    def _matches(self, todo: Todo, family: set[str], derivations: Derivations) -> bool:
        if self.kinds and todo.kind not in self.kinds:
            return False
        if self.forms and todo.form not in family:
            return False
        if self.suffixes or self.max_depth is not None:
            if todo.kind != SUFFIX_FORM:
                return False
            if self.suffixes and todo.suffix not in self.suffixes:
                return False
            if self.max_depth is not None and derivations.depth(todo.form) > self.max_depth:
                return False
        return True


def dictionary_todos(entries: Sequence[Entry], path: str) -> list[Todo]:
    """To-do items found in the dictionary rows."""
    return [
        *stress_gaps(entries, path),
        *missing_pos(entries, path),
        *suffix_rows(entries, path),
        *suffix_forms(entries, path),
    ]


def stress_gaps(entries: Sequence[Entry], path: str) -> list[Todo]:
    """Known stress gaps still without stress, and gap entries that are stale."""
    first = _first_rows(entries)
    todos = [
        Todo(STRESS_GAP, path, e.line, e.huli, form=form)
        for form, e in first.items()
        if form in config.KNOWN_STRESS_GAPS and not e.stress
    ]
    for form in sorted(config.KNOWN_STRESS_GAPS):
        if form not in first:
            todos.append(Todo(STALE_GAP, CONFIG_FILE, 0, f"{form!r} is not in the dictionary"))
        elif first[form].stress:
            todos.append(Todo(STALE_GAP, CONFIG_FILE, 0, f"{form!r} has a stress now"))
    return todos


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


def suffix_forms(entries: Sequence[Entry], path: str) -> list[Todo]:
    """Suffix forms a verb or a state should have, that are neither rows nor in `nosuf`.

    A verb has forms with -kano, -tai and -pin, a state with -sta and -pin,
    except the suffix the word itself is made with (`expected_suffixes`).
    One item per missing form, on the first row of the base with that part
    of speech.
    """
    forms = {e.form for e in entries}
    nosuf: dict[str, set[str]] = {}
    for e in entries:
        nosuf.setdefault(e.form, set()).update(e.nosuf_list)
    todos = []
    seen: set[tuple[str, str]] = set()
    for e in entries:
        if (e.form, e.pos) in seen or not _is_word(e.form):
            continue
        seen.add((e.form, e.pos))
        for suffix in expected_suffixes(e):
            derived = e.form + suffix.removeprefix(config.SUFFIX_MARK)
            if derived not in forms and suffix not in nosuf[e.form]:
                todos.append(
                    Todo(SUFFIX_FORM, path, e.line, e.huli, derived, form=e.form, suffix=suffix)
                )
    return todos


def expected_suffixes(entry: Entry) -> tuple[str, ...]:
    """Suffixes whose forms a row's word should have, by its part of speech.

    The suffix the word is made with, the last part of its `from` formula, is
    left out: a state on -tai (dubatai = duba + -tai) expects -sta and -pin,
    a state on -sta (dubataista = dubatai + -sta) only -pin.
    """
    made_with = _last_affix(entry.from_)
    return tuple(s for s in config.SUFFIX_FORMS.get(entry.pos, ()) if s != made_with)


def _last_affix(derivation: str) -> str | None:
    """The last suffix or ending of a `from` formula; None for anything else."""
    if not is_formula(derivation):
        return None
    try:
        return parse_formula(derivation).affixes[-1]
    except FormulaError:
        return None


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

    Stress gaps and rows without `pos` are packed several per line; the
    missing suffix forms of one base share a line.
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
        if kind == SUFFIX_FORM:
            lines += _grouped(items)
            continue
        for t in items:
            where = f"{t.path}:{t.line}" if t.line else t.path
            arrow = f" -> {t.suggestion}" if t.suggestion else ""
            lines.append(f"    {where}: {t.message}{arrow}")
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


def _is_word(form: str) -> bool:
    return bool(form) and all(ch in config.ALPHABET for ch in form)


def _is_letter_table_row(line: str) -> bool:
    """Rows of the tables of letters and letter combinations (sections 2-4) explain sounds."""
    return bool(re.match(r"^\| [a-z]{1,2} \|", line))


def _grouped(items: Sequence[Todo]) -> list[str]:
    """One line per base: `path:line: base -> form, form`."""
    groups: dict[tuple[str, int, str], list[str]] = {}
    for t in items:
        groups.setdefault((t.path, t.line, t.message), []).append(t.suggestion)
    return [
        f"    {path}:{line}: {base} -> {', '.join(found)}"
        for (path, line, base), found in groups.items()
    ]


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
