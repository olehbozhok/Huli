"""Suffix forms every verb and state must have (pure).

A word comes into the dictionary together with its suffix forms: each form
is a row, or its suffix is listed in `nosuf` of the base. A missing form is
an error of the `check` command only, not of `validate`: a word whose forms
are still being written can be normalized, generated and seen on the page,
but not committed.
"""

from collections.abc import Sequence
from dataclasses import dataclass

from . import config
from .derivation import Formula, FormulaError, is_formula, parse_formula
from .model import Entry, Issue


@dataclass(frozen=True)
class MissingForms:
    """The suffix forms one base word lacks.

    `word` is the base as its row writes it, `line` the first row that
    expects suffix forms, `suffixes` the suffixes of the missing forms.
    """

    line: int
    word: str
    suffixes: tuple[str, ...]

    @property
    def base(self) -> str:
        """The lowercase dictionary form of the base."""
        return self.word.casefold()

    @property
    def forms(self) -> tuple[str, ...]:
        """The missing forms, in the order of `suffixes`."""
        return tuple(_with_suffix(self.base, suffix) for suffix in self.suffixes)

    @property
    def formulas(self) -> tuple[Formula, ...]:
        """The formulas of the missing forms, in the order of `suffixes`."""
        return tuple(Formula((self.word, suffix)) for suffix in self.suffixes)

    def issue(self, path: str) -> Issue:
        """The error that names the missing forms."""
        return Issue(
            path,
            self.line,
            f"{self.word!r} lacks suffix forms: {', '.join(self.forms)}",
            "add a row for each form, or list its suffix in 'nosuf' of this row "
            "and tell the reason in 'note'",
        )


@dataclass(frozen=True)
class SkippedForm:
    """A suffix form the dictionary leaves out through `nosuf`.

    `base` is the lowercase form of the word whose row (`line`) lists
    `suffix`, `note` the note of that row, which tells the reason.
    """

    line: int
    base: str
    suffix: str
    form: str
    note: str


def missing_forms(entries: Sequence[Entry]) -> list[MissingForms]:
    """Bases with suffix forms that are neither rows nor in `nosuf`, by line.

    `nosuf` counts from any row of the base.
    """
    known = {e.form for e in entries}
    nosuf: dict[str, set[str]] = {}
    first: dict[str, Entry] = {}
    expected: dict[str, list[str]] = {}
    for e in entries:
        nosuf.setdefault(e.form, set()).update(e.nosuf_list)
        if suffixes := expected_suffixes(e):
            first.setdefault(e.form, e)
            expected.setdefault(e.form, []).extend(suffixes)
    found = []
    for form, base in first.items():
        missing = tuple(
            suffix
            for suffix in dict.fromkeys(expected[form])
            if suffix not in nosuf[form] and _with_suffix(form, suffix) not in known
        )
        if missing:
            found.append(MissingForms(base.line, base.huli, missing))
    return sorted(found, key=lambda m: m.line)


def skipped_forms(entries: Sequence[Entry]) -> list[SkippedForm]:
    """Suffix forms that are not rows because `nosuf` leaves them out, by line.

    Not errors: the list shows which words a suffix could still give. A form
    that several rows of the base leave out is given once, at the first of them.
    """
    known = {e.form for e in entries}
    found: dict[str, SkippedForm] = {}
    for e in sorted(entries, key=lambda e: e.line):
        for suffix in e.nosuf_list:
            form = _with_suffix(e.form, suffix)
            if form not in known:
                found.setdefault(form, SkippedForm(e.line, e.form, suffix, form, e.note))
    return list(found.values())


def expected_suffixes(entry: Entry) -> tuple[str, ...]:
    """Suffixes whose forms a row's word should have, by its part of speech.

    A verb has forms with -kano, -nan, -tai and -pin, a state with -sta and -pin
    (config.SUFFIX_FORMS); a phrase of several words has none. The suffix
    the word is made with, the last part of its `from` formula, is left out:
    a state on -tai (dubatai = duba + -tai) expects -sta and -pin, a state on
    -sta (dubataista = dubatai + -sta) only -pin.
    """
    if not entry.form or any(ch not in config.ALPHABET for ch in entry.form):
        return ()
    made_with = _last_affix(entry.from_)
    return tuple(s for s in config.SUFFIX_FORMS.get(entry.pos, ()) if s != made_with)


def _with_suffix(form: str, suffix: str) -> str:
    return form + suffix.removeprefix(config.SUFFIX_MARK)


def _last_affix(derivation: str) -> str | None:
    """The last suffix or ending of a `from` formula; None for anything else."""
    if not is_formula(derivation):
        return None
    try:
        return parse_formula(derivation).affixes[-1]
    except FormulaError:
        return None
