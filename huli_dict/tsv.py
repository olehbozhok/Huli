"""Reading and writing the dictionary text (pure: works on strings, not files).

The format is plain TSV without quoting: the first line names the columns,
every other non-empty line is a row, fields are separated by one tab.
A field cannot contain a tab or a line break.
"""

from collections.abc import Iterable
from dataclasses import dataclass

from . import config
from .model import Entry, Issue

SEPARATOR = "\t"
_FORBIDDEN = ("\t", "\r", "\n")
"""Characters a field cannot contain."""


@dataclass(frozen=True)
class Table:
    """Result of parsing: the rows that could be read and the structural problems.

    If `issues` is not empty, the text cannot be rewritten safely.
    """

    entries: tuple[Entry, ...]
    issues: tuple[Issue, ...]


def parse(text: str, path: str) -> Table:
    """Parse dictionary text; `path` is only used in issue messages.

    Accepts LF and CRLF line ends and a UTF-8 byte order mark. Blank lines are
    skipped. Columns may come in any order; known columns missing from the
    header are read as empty.
    """
    lines = [line.removesuffix("\r") for line in text.removeprefix("\ufeff").split("\n")]
    if not lines or not lines[0].strip():
        hint = "the first line must name the columns: " + SEPARATOR.join(config.COLUMNS)
        return Table((), (Issue(path, 1, "missing header line", hint),))

    header = [name.strip() for name in lines[0].split(SEPARATOR)]
    issues = _check_header(header, path)
    if issues:
        return Table((), tuple(issues))

    entries: list[Entry] = []
    for number, line in enumerate(lines[1:], start=2):
        if not line.strip():
            continue
        values = line.split(SEPARATOR)
        if len(values) != len(header):
            issues.append(
                Issue(
                    path,
                    number,
                    f"{len(values)} columns instead of {len(header)}",
                    "every row needs a tab between each pair of columns, "
                    "also when a value is empty",
                )
            )
            continue
        entries.append(Entry.from_values(dict(zip(header, values, strict=True)), number))
    return Table(tuple(entries), tuple(issues))


def _check_header(header: list[str], path: str) -> list[Issue]:
    issues = []
    for name in sorted(set(header)):
        if name not in config.COLUMNS:
            known = ", ".join(config.COLUMNS)
            issues.append(Issue(path, 1, f"unknown column {name!r}", f"known columns: {known}"))
        elif header.count(name) > 1:
            issues.append(Issue(path, 1, f"column {name!r} appears more than once"))
    return issues


def render(entries: Iterable[Entry]) -> str:
    """Render rows in the canonical layout: all columns in config order, LF, final newline.

    Raises ValueError if a field contains a tab or a line break, which the
    format cannot hold.
    """
    rows = [SEPARATOR.join(config.COLUMNS)]
    for entry in entries:
        values = [entry.value(c) for c in config.COLUMNS]
        for column, value in zip(config.COLUMNS, values, strict=True):
            if any(ch in value for ch in _FORBIDDEN):
                raise ValueError(f"{entry.huli!r}: column {column!r} contains a tab or line break")
        rows.append(SEPARATOR.join(values))
    return "\n".join(rows) + "\n"
