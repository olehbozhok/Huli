"""Reading and writing the dictionary text (pure: works on strings, not files).

The format is plain TSV without quoting: the first line names the columns,
every other non-empty line is a row, fields are separated by one tab.
A field cannot contain a tab or a line break.
"""

from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Generic, TypeVar

from . import config
from .model import Entry, Issue

SEPARATOR = "\t"
_FORBIDDEN = ("\t", "\r", "\n")
"""Characters a field cannot contain."""


T = TypeVar("T")


@dataclass(frozen=True)
class Table(Generic[T]):
    """Result of parsing: the rows that could be read and the structural problems.

    If `issues` is not empty, the text cannot be rewritten safely.
    """

    entries: tuple[T, ...]
    issues: tuple[Issue, ...]


@dataclass(frozen=True)
class Cells:
    """The cells of an input row that have a value, by column, and the number of the row."""

    number: int
    values: Mapping[str, str]


class FieldError(ValueError):
    """A value the format cannot hold; `line` is the `line` of its row."""

    def __init__(self, message: str, line: int) -> None:
        super().__init__(message)
        self.line = line


def parse(text: str, path: str) -> Table[Entry]:
    """Parse dictionary text; `path` is only used in issue messages.

    Accepts LF and CRLF line ends and a UTF-8 byte order mark. Blank lines are
    skipped. Columns may come in any order; known columns missing from the
    header are read as empty.
    """
    lines = _lines(text)
    if not lines or not lines[0].strip():
        hint = "the first line must name the columns: " + SEPARATOR.join(config.COLUMNS)
        return Table((), (Issue(path, 1, "missing header line", hint),))

    header = _names(lines[0])
    issues = _check_header(header, path)
    if issues:
        return Table((), tuple(issues))

    hint = "every row needs a tab between each pair of columns, also when a value is empty"
    return _parse_rows(lines[1:], header, path, Entry.from_values, first=2, hint=hint)


def parse_new_rows(text: str, path: str) -> Table[Entry]:
    """Parse rows written apart from the file, to be added to it.

    Unlike in `parse`, the header line is optional (without it the columns
    are config.COLUMNS) and a row may leave out its last columns when they
    are empty: editors and terminals strip tabs at the end of a line. Rows
    are numbered 1, 2…; blank lines and the header do not count.
    """
    lines = [line for line in _lines(text) if line.strip()]
    header = list(config.COLUMNS)
    if lines and set(_REQUIRED) <= set(_names(lines[0])):
        header = _names(lines.pop(0))
        if issues := _check_header(header, path):
            return Table((), tuple(replace(i, line=0) for i in issues))
    return _parse_input(lines, header, path, Entry.from_values)


TO_PLACE = "to-place"
"""Column of parse_changes with the new place of a row, as `place` tells which row it is."""

CLEAR = '""'
"""A cell of parse_changes that empties the column."""


def parse_changes(text: str, path: str) -> Table[Cells]:
    """Parse a table of changes to rows of the file: a header, then a line for each row.

    `huli` and `place` tell the row, the other columns what to write there.
    An empty cell, or one left out at the end of a line, is not among the
    values: it cannot be told from a tab lost on the way. CLEAR stays as it
    is. Rows are numbered as in parse_new_rows.
    """
    lines = [line for line in _lines(text) if line.strip()]
    header = _names(lines[0]) if lines else []
    known = (*config.COLUMNS, TO_PLACE)
    if lines and "huli" not in header:
        hint = "'huli', 'place' if a form has several rows, and the columns to change"
        return Table((), (Issue(path, 0, "the first line does not name the columns", hint),))
    if issues := _check_header(header, path, known):
        return Table((), tuple(replace(i, line=0) for i in issues))
    if lines and not set(header) - {"huli", "place"}:
        hint = f"known columns: {', '.join(known)}"
        return Table((), (Issue(path, 0, "the header names no column to change", hint),))

    def cells(values: dict[str, str], number: int) -> Cells:
        return Cells(number, {c: v.strip() for c, v in values.items() if v.strip()})

    return _parse_input(lines[1:], header, path, cells)


_REQUIRED = ("huli", "uk")
"""Columns every row fills; a line that names both is a header, as no word means «uk»."""


def _lines(text: str) -> list[str]:
    return [line.removesuffix("\r") for line in text.removeprefix("\ufeff").split("\n")]


def _names(header_line: str) -> list[str]:
    return [name.strip() for name in header_line.split(SEPARATOR)]


def _parse_input(
    lines: Iterable[str],
    header: Sequence[str],
    path: str,
    build: Callable[[dict[str, str], int], T],
) -> Table[T]:
    """The rows of an input, where the last cells of a line may be left out."""
    padded = [line + SEPARATOR * (len(header) - 1 - line.count(SEPARATOR)) for line in lines]
    hint = "the columns, with one tab between them: " + ", ".join(header)
    return _parse_rows(padded, header, path, build, first=1, hint=hint)


def _parse_rows(
    lines: Iterable[str],
    header: Sequence[str],
    path: str,
    build: Callable[[dict[str, str], int], T],
    *,
    first: int,
    hint: str,
) -> Table[T]:
    """The rows of the lines after the header, numbered from `first`; blank lines are skipped.

    `build` makes a row of its values by column and its number.
    """
    entries: list[T] = []
    issues: list[Issue] = []
    for number, line in enumerate(lines, start=first):
        if not line.strip():
            continue
        values = line.split(SEPARATOR)
        if len(values) != len(header):
            message = f"{len(values)} columns instead of {len(header)}"
            issues.append(Issue(path, number, message, hint))
            continue
        entries.append(build(dict(zip(header, values, strict=True)), number))
    return Table(tuple(entries), tuple(issues))


def _check_header(
    header: list[str], path: str, columns: Sequence[str] = config.COLUMNS
) -> list[Issue]:
    issues = []
    for name in sorted(set(header)):
        if name not in columns:
            known = ", ".join(columns)
            issues.append(Issue(path, 1, f"unknown column {name!r}", f"known columns: {known}"))
        elif header.count(name) > 1:
            issues.append(Issue(path, 1, f"column {name!r} appears more than once"))
    return issues


def render(entries: Iterable[Entry]) -> str:
    """Render rows in the canonical layout: all columns in config order, LF, final newline.

    Raises FieldError if a field contains a tab or a line break, which the
    format cannot hold.
    """
    rows = [SEPARATOR.join(config.COLUMNS)]
    for entry in entries:
        values = [entry.value(c) for c in config.COLUMNS]
        for column, value in zip(config.COLUMNS, values, strict=True):
            if any(ch in value for ch in _FORBIDDEN):
                message = f"{entry.huli!r}: column {column!r} contains a tab or line break"
                raise FieldError(message, entry.line)
        rows.append(SEPARATOR.join(values))
    return "\n".join(rows) + "\n"
