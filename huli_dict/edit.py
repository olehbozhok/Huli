"""Changes of dictionary rows, asked for by the editing commands (pure).

The functions take the sound, normalized rows of the dictionary and build
the changed ones. They decide only what the change itself needs; the result
goes through normalize and validate like any other dictionary, so rules of
the format are not repeated here.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from . import config
from .derivation import (
    Derivations,
    Formula,
    FormulaError,
    canonical_formula,
    formulas,
    is_formula,
    likely_formulas,
    parse_formula,
    shorter_step,
)
from .model import Entry, Issue
from .normalize import SHARED_COLUMNS, clean_field
from .phonetics import rule_stress, stressed_index


class EditError(Exception):
    """A change that cannot be made: what is wrong and what to do."""

    def __init__(self, message: str, hint: str = "") -> None:
        super().__init__(message)
        self.message = message
        self.hint = hint


class LooksDerivedError(EditError):
    """A new word that looks made by a rule, while nobody said whether it is."""

    def __init__(self, form: str, formulas: Sequence[Formula]) -> None:
        super().__init__(f"{form!r} looks like {' or '.join(str(f) for f in formulas)}")
        self.formulas = tuple(formulas)


class PlaceRequiredError(EditError):
    """A new word that gives no place: it has no formula, and none was told."""


def new_row(
    entries: Sequence[Entry], word: str, given: Mapping[str, str], *, underived: bool = False
) -> Entry:
    """The row of a word to add; `word` is a form or a formula, `given` the columns told.

    A formula gives the form and `from`, and its last part the defaults of
    the other columns (config.AFFIX_DEFAULTS). A form gets the defaults of
    its place (config.PLACE_DEFAULTS); its `from` is the form itself, or stays
    empty when the form already has rows, for normalize to share theirs.
    Given columns, empty ones too, win over the defaults. Raises
    LooksDerivedError for a form that looks derived, unless it has rows
    already or `underived` is set, and PlaceRequiredError for any other form
    without a given place.
    """
    word = clean_field(word)
    given = {column: clean_field(value) for column, value in given.items()}
    if is_formula(word):
        formula = _formula(word)
        own = {"huli": formula.spelled(), "from": str(formula)}
        defaults = _affix_defaults(formula.affixes[-1])
    else:
        own = {"huli": word, "from": _from_of_form(entries, word, underived)}
        if "place" not in given:
            raise PlaceRequiredError("the place is required for a word without a formula")
        defaults = config.PLACE_DEFAULTS.get(given["place"], {})
    return Entry.from_values({**defaults, **given, **own})


def place_after(entries: Sequence[Entry], row: Entry, form: str) -> Entry:
    """`row` with the `n` that puts it right after the last row of `form` in its place.

    Where no number is free before the next row, `row` shares the number of
    `form`: added after the other rows, it makes normalize renumber the place
    and follows `form` there.
    """
    form = clean_field(form)
    rows = [e for e in entries if e.form == form.casefold()]
    in_place = [e for e in rows if e.place == row.place]
    if not in_place:
        places = ", ".join(dict.fromkeys(e.place for e in rows))
        raise EditError(
            f"--after: {form!r} has no row in place {row.place!r}",
            f"it is in: {places}" if rows else "it is not in the dictionary",
        )
    positions = [e.position for e in in_place if e.position is not None]
    if not positions:
        raise EditError(
            f"--after: {form!r} has no position in place {row.place!r}: "
            f"its 'n' is {config.AUTO_POSITION!r}, it is ordered by the alphabet",
            "leave --after out, or name a word of this place that has a number in 'n'",
        )
    previous = max(positions)
    following = [
        e.position
        for e in entries
        if e.place == row.place and e.position is not None and e.position > previous
    ]
    # Halfway to the next row; with no number between them this is `previous` itself.
    n = str((previous + min(following)) // 2) if following else ""
    return row.with_values({"n": n})


def rows_of_word(entries: Sequence[Entry], form: str) -> list[Entry]:
    """The rows of a word or a phrase; an EditError if it has none, or is a suffix."""
    if form.startswith(config.SUFFIX_MARK):
        raise EditError(
            "a suffix is not a word",
            "the suffixes are in SUFFIX_GROUPS in config.py: change it there and in its row",
        )
    return rows_of_form(entries, form)


def rows_of_form(entries: Sequence[Entry], form: str) -> list[Entry]:
    """The rows of a form, which may be a suffix; an EditError if it has none."""
    rows = [e for e in entries if e.form == form.casefold()]
    if not rows:
        raise EditError("it is not in the dictionary")
    return rows


def _in_place(rows: Sequence[Entry], place: str) -> list[Entry]:
    """Those of the rows of a form that are in a place; an EditError if there are none."""
    chosen = [e for e in rows if e.place == clean_field(place)]
    if not chosen:
        raise EditError(f"it has no row in place {place!r}", _lines("its rows:", _listed(rows)))
    return chosen


def _listed(rows: Sequence[Entry]) -> list[str]:
    return [f"place {e.place}: {e.uk}" for e in rows]


@dataclass(frozen=True)
class Removal:
    """Rows taken out of the dictionary, the rows left, and the forms left without any row."""

    removed: tuple[Entry, ...]
    left: tuple[Entry, ...]
    gone: frozenset[str]


def remove_rows(
    entries: Sequence[Entry],
    form: str,
    *,
    place: str | None = None,
    every_row: bool = False,
    with_derived: bool = False,
) -> Removal:
    """Take out the rows of a form: its only row, those of `place`, or with `every_row` all.

    If the form has no row left, the words derived from it cannot stay:
    `with_derived` takes out all their rows too, otherwise it is an EditError,
    as is a form with several rows and no word on which of them.
    """
    form = clean_field(form)
    rows = rows_of_word(entries, form)
    chosen = rows if place is None else _in_place(rows, place)
    if place is None and not every_row and len(rows) > 1:
        raise EditError(
            f"it has {len(rows)} rows",
            _lines("choose with --place, or --all for all:", _listed(rows)),
        )
    gone: set[str] = set()
    if len(chosen) == len(rows):
        family = Derivations.from_entries(entries).family(form)
        if family and not with_derived:
            derived = [
                f"{e.huli} = {e.from_}: {e.uk}" for f in family for e in entries if e.form == f
            ]
            raise EditError(
                "words are derived from it",
                _lines("to remove them too, repeat your command with --with-derived:", derived),
            )
        gone = {form.casefold(), *family}
    removed = tuple(e for e in entries if e in chosen or e.form in gone)
    return Removal(removed, tuple(e for e in entries if e not in removed), frozenset(gone))


@dataclass(frozen=True)
class Change:
    """New values of columns of one row; `label` names the change in messages.

    `place` tells which row of the form it is, while `values` may have a new
    place. `after` puts the row right after this word of its place.
    """

    label: str
    form: str
    values: Mapping[str, str]
    place: str | None = None
    after: str | None = None


@dataclass(frozen=True)
class Changed:
    """The rows with the changes made, or `issues` that say why they cannot be.

    `lines` has the `line` of the rows of each change, also of those that had
    the values already; a change without values has none.
    """

    entries: tuple[Entry, ...]
    lines: Mapping[str, frozenset[int]]
    issues: tuple[Issue, ...]

    @property
    def labels(self) -> dict[int, str]:
        """The label of the first change of each changed row, by `line`."""
        found: dict[int, str] = {}
        for label, lines in self.lines.items():
            for line in lines:
                found.setdefault(line, label)
        return found


def change_rows(entries: Sequence[Entry], changes: Sequence[Change]) -> Changed:
    """Write new values into rows of the file, each told apart by its `line`.

    A shared column (SHARED_COLUMNS) is written into all rows of the form;
    any other needs one row: the only one of the form, or the one of `place`.
    A row moved to another place without a new `n` goes where `add` would put
    it. Every change is tried, so that all problems are found at once.
    """
    rows = {e.line: e for e in entries}
    told: dict[tuple[int, str], tuple[str, str]] = {}
    touched: dict[str, frozenset[int]] = {}
    issues = []
    for change in changes:
        try:
            cells = _cells_of(entries, change)
            lines = {line for line, _, _ in cells}
            for line, column, value in cells:
                if told.setdefault((line, column), (value, change.label))[0] != value:
                    other, label = told[line, column]
                    raise EditError(
                        f"{column!r} is {value!r} here, but {other!r} in {label}",
                        "tell one value of a column once",
                    )
                rows[line] = _with_value(rows[line], column, value)
            if change.after is not None:
                line = _one_row(entries, change).line
                lines.add(line)
                others = [e for e in rows.values() if e.line != line]
                rows[line] = place_after(others, rows[line], change.after)
                told[line, "n"] = (rows[line].n, change.label)
            touched[change.label] = frozenset(lines)
        except EditError as error:
            issues.append(Issue(change.label, 0, error.message, error.hint))
    # A row that takes the number of another one follows it, as normalize keeps their order.
    placed = [line for line, column in told if column in ("n", "place")]
    order = [*(line for line in rows if line not in placed), *dict.fromkeys(placed)]
    return Changed(tuple(rows[line] for line in order), touched, tuple(issues))


def _cells_of(entries: Sequence[Entry], change: Change) -> list[tuple[int, str, str]]:
    """(line, column, value) of everything a change writes; `n` comes after `place`."""
    rows = rows_of_form(entries, clean_field(change.form))
    if change.place is not None:
        _in_place(rows, change.place)
    cells = []
    for column in sorted(change.values, key=lambda c: c == "n"):
        targets = rows if column in SHARED_COLUMNS else [_one_row(entries, change)]
        value = clean_field(change.values[column])
        cells += [(row.line, column, value) for row in targets]
    return cells


def _one_row(entries: Sequence[Entry], change: Change) -> Entry:
    rows = rows_of_form(entries, clean_field(change.form))
    if change.place is not None:
        rows = _in_place(rows, change.place)
        if len(rows) > 1:
            raise EditError(
                f"it has {len(rows)} rows in place {change.place!r}",
                _lines("remove them and add them back with the new values:", _listed(rows)),
            )
    if len(rows) > 1:
        raise EditError(
            f"it has {len(rows)} rows",
            _lines("choose the one to change with 'place':", _listed(rows)),
        )
    return rows[0]


def _with_value(row: Entry, column: str, value: str) -> Entry:
    if column == "place" and value != row.place:
        n = config.PLACE_DEFAULTS.get(value, {}).get("n", "")
        return row.with_values({"place": value, "n": n})
    return row.with_values({column: value})


def shorten_formulas(entries: Sequence[Entry], added: Sequence[Entry]) -> list[Entry]:
    """The rows with formulas made one step from a word that is being added.

    `komo + -tai + -sta` becomes `komotai + -sta` when `komotai` comes. The
    order in which the words are added then does not matter: neither row
    would be sound without the other change.
    """
    forms = {e.form for e in added}
    links = formulas(entries)
    result = []
    for entry in entries:
        step = shorter_step(links[entry.form], forms) if entry.form in links else None
        result.append(entry.with_values({"from": str(step)}) if step else entry)
    return result


def stresses_to_check(before: Sequence[Entry], after: Sequence[Entry]) -> list[Entry]:
    """Words derived from those with a changed stress that no rule gives one and that may need it.

    Their stress is unknown, or stands on another vowel of the base than the
    base has now. A word whose own stress changed too is not among them.
    """
    old = {e.form: e.stress for e in before}
    new = {e.form: e for e in after}
    changed = [f for f, e in new.items() if f in old and old[f] != e.stress]
    derivations = Derivations.from_entries(after)
    found: dict[str, Entry] = {}
    for base in changed:
        for form in derivations.family(base):
            row = new[form]
            if form in changed or rule_stress(row.huli, new.keys(), row.from_):
                continue
            index = stressed_index(row.known_stress)
            if index is None or (
                index < len(base) and index != stressed_index(new[base].known_stress)
            ):
                found[form] = row
    return list(found.values())


def _lines(title: str, items: Sequence[str]) -> str:
    """A hint of several lines, indented as a hint is printed."""
    return "\n      ".join([title, *items])


def _formula(word: str) -> Formula:
    try:
        return parse_formula(canonical_formula(word))
    except FormulaError as error:
        raise EditError(str(error), "write a formula like 'stul + -kano'") from error


def _affix_defaults(affix: str) -> dict[str, str]:
    if affix not in config.AFFIX_DEFAULTS:
        raise EditError(
            f"unknown suffix {affix!r}",
            f"known suffixes: {', '.join(config.KNOWN_SUFFIXES)}; "
            f"endings: {', '.join(config.ENDINGS)}",
        )
    return config.AFFIX_DEFAULTS[affix]


def _from_of_form(entries: Sequence[Entry], word: str, underived: bool) -> str:
    if underived:
        return word
    forms = {e.form for e in entries}
    if word.casefold() in forms:
        return ""
    if formulas := likely_formulas(word, forms):
        raise LooksDerivedError(word, formulas)
    return word
