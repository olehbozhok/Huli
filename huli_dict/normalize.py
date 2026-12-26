"""Bringing dictionary rows to their canonical form (pure).

Normalization only makes changes that cannot alter the meaning of the data.
Anything it cannot decide (for example, two different stresses of one form)
is left as is and reported by `validate`.
"""

import re
import unicodedata
from collections.abc import Iterable, Sequence

from . import config
from .derivation import canonical_formula
from .model import Entry
from .phonetics import rule_stress

SHARED_COLUMNS = ("stress", "from")
"""Columns that must be equal in all rows of one form."""

_WEAK_VALUES = {"stress": ("", config.UNKNOWN_STRESS), "from": ("",)}
"""Shared column -> its values that tell nothing, each giving way to the later ones and
all of them to any other value."""

_SPACES = re.compile(" {2,}")


def normalize(entries: Iterable[Entry]) -> tuple[Entry, ...]:
    """Return the rows in canonical form.

    Cleans every field (the spacing of `from` formulas, quotes around a whole
    meaning, the spelling of `n` and `nosuf`), copies the shared columns to
    the rows of the same form that leave them empty or have an unknown
    stress, fills the stress that a rule of pronunciation.md gives, numbers
    the rows of each place (`n`; an automatic `-` stays) and sorts the rows by
    form, place and `n`.
    """
    cleaned = [_clean_entry(e) for e in entries]
    filled = _fill_rule_stress(_fill_shared(cleaned))
    return tuple(sorted(_number(filled), key=file_order_key))


def file_order_key(entry: Entry) -> tuple[str, int, str, int, int, str]:
    """Order of rows in the file: form ignoring case, place in PLACES order, `n`.

    Within one form and place, numbered rows come before automatic ones (`-`).
    """
    return (alphabet_key(entry), *place_order_key(entry))


def alphabet_key(entry: Entry) -> str:
    """Key of the Huli alphabet: the form ignoring case, a fixed phrase compared whole.

    The Huli alphabet is in Latin order (pronunciation.md §1), so forms are
    compared as lowercase strings: `ka ven` comes before `kale`.
    """
    return entry.form


def place_order_key(entry: Entry) -> tuple[int, str, int, int, str]:
    """Order of rows in the reference: place in PLACES order, then the order within the place.

    Within a place, rows with a number come first, by `n`; then the automatic
    rows (config.AUTO_POSITION) by the Huli alphabet (alphabet_key); then rows
    with an empty or invalid `n`, which normalize numbers or validate reports.
    Rows equal by this key keep their relative order (sorting is stable).
    """
    order = _PLACE_INDEX.get(entry.place, len(_PLACE_INDEX))
    position = entry.position
    if position is not None:
        within: tuple[int, int, str] = (_NUMBERED, position, "")
    elif entry.auto_position:
        within = (_AUTOMATIC, 0, alphabet_key(entry))
    else:
        within = (_UNNUMBERED, 0, entry.n)
    return (order, entry.place, *within)


def document_order(entries: Iterable[Entry]) -> list[Entry]:
    """Rows in the order of the reference (place_order_key).

    Word tables and the page list rows in this order: every consumer of the
    order of a place goes through this function.
    """
    return sorted(entries, key=place_order_key)


def theme_order(entries: Iterable[Entry]) -> list[Entry]:
    """Rows in the order of the theme lists of section 14: by the Huli alphabet (alphabet_key).

    Rows of one form follow the reference order, as in the file (file_order_key).
    """
    return sorted(entries, key=file_order_key)


_PLACE_INDEX = {place: index for index, place in enumerate(config.PLACES)}
_NUMBERED, _AUTOMATIC, _UNNUMBERED = range(3)
"""Groups of rows within a place, in their order."""


def unquote_meaning(value: str) -> str:
    """A meaning that is only quoted phrases loses the quotes: `«що», «щоб»` -> `що; щоб`.

    Quotes inside a longer meaning stay: `стала назва свята «Новий рік»`.
    """
    if not _QUOTED_ONLY.fullmatch(value):
        return value
    return "; ".join(_QUOTED.findall(value))


_QUOTED = re.compile(r"«([^«»]+)»")
_QUOTED_ONLY = re.compile(r"«[^«»]+»(?:, «[^«»]+»)*")


def clean_field(value: str) -> str:
    """Canonical text of one field: NFC, plain apostrophes, single inner spaces, no edge spaces."""
    value = unicodedata.normalize("NFC", value)
    for variant, canonical in config.APOSTROPHES.items():
        value = value.replace(variant, canonical)
    return _SPACES.sub(" ", value.strip())


def _clean_entry(entry: Entry) -> Entry:
    values = {c: clean_field(entry.value(c)) for c in config.COLUMNS}
    values["from"] = canonical_formula(values["from"])
    values["uk"] = unquote_meaning(values["uk"])
    n = values["n"]
    if n.isascii() and n.isdigit() and int(n) > 0:
        values["n"] = str(int(n))
    values["nosuf"] = " ".join(dict.fromkeys(values["nosuf"].casefold().split()))
    return entry.with_values(values)


def _fill_shared(entries: Sequence[Entry]) -> list[Entry]:
    """Give the rows of a form the one value of each shared column that the form has.

    It replaces only weaker values (_WEAK_VALUES): a known stress fills the
    rows with an empty or unknown one, an unknown one the empty rows.
    """
    found: dict[tuple[str, str], set[str]] = {}
    for entry in entries:
        for column in SHARED_COLUMNS:
            found.setdefault((entry.form, column), set()).add(entry.value(column))
    shared = {key: _strongest(values, _WEAK_VALUES[key[1]]) for key, values in found.items()}

    result = []
    for entry in entries:
        updates = {}
        for column in SHARED_COLUMNS:
            value = shared[entry.form, column]
            if value is not None and entry.value(column) in _WEAK_VALUES[column]:
                updates[column] = value
        result.append(entry.with_values(updates) if updates else entry)
    return result


def _strongest(values: set[str], weak: Sequence[str]) -> str | None:
    """The value that replaces the weak ones; None when several others contradict each other."""
    telling = values.difference(weak)
    if telling:
        return next(iter(telling)) if len(telling) == 1 else None
    return max(values, key=weak.index)


def _fill_rule_stress(entries: Sequence[Entry]) -> list[Entry]:
    """Fill an empty or unknown stress where a rule gives it: maa -> maA, vemasta -> vemastA."""
    forms = {e.form for e in entries}
    result = []
    for entry in entries:
        stress = None if entry.known_stress else rule_stress(entry.huli, forms, entry.from_)
        result.append(entry.with_values({"stress": stress}) if stress else entry)
    return result


def _number(entries: Sequence[Entry]) -> list[Entry]:
    """Give every row of a place a distinct `n`, keeping the numbers that allow it.

    Rows without `n` go to the end of their place, in the order they come.
    When two rows share a number (no free number was left between two
    neighbours) the whole place is renumbered with config.POSITION_STEP.
    Automatic rows (config.AUTO_POSITION) are never numbered and take no part
    in it. A place with an invalid `n` is left as it is, for validate to report.
    """
    places: dict[str, list[int]] = {}
    for index, entry in enumerate(entries):
        if not entry.auto_position:
            places.setdefault(entry.place, []).append(index)
    result = list(entries)
    for indexes in places.values():
        if any(entries[i].invalid_n for i in indexes):
            continue
        ordered = sorted(indexes, key=lambda i: place_order_key(entries[i]))
        for i, number in zip(
            ordered, _positions([entries[i].position for i in ordered]), strict=True
        ):
            if entries[i].n != str(number):
                result[i] = entries[i].with_values({"n": str(number)})
    return result


def _positions(current: Sequence[int | None]) -> list[int]:
    """Numbers for the rows of a place in their order; None marks a row without `n`.

    Rows with numbers keep them unless two share one; then all are renumbered.
    """
    step = config.POSITION_STEP
    known = [n for n in current if n is not None]
    if len(set(known)) != len(known):
        return [step * (k + 1) for k in range(len(current))]
    last = known[-1] if known else 0
    result = []
    for number in current:
        if number is None:
            last = (last // step + 1) * step
            number = last
        result.append(number)
    return result
