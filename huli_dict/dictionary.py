"""The dictionary pipeline: parse, normalize, validate (pure)."""

from collections.abc import Iterable
from dataclasses import dataclass

from . import tsv
from .model import Entry, Issue
from .normalize import normalize
from .validate import validate


@dataclass(frozen=True)
class Processed:
    """Outcome of processing the dictionary text.

    `canonical` is the normalized text, or None when the text has structural
    problems and cannot be rewritten without losing data. `entries` keep the
    line numbers of the input text.
    """

    canonical: str | None
    entries: tuple[Entry, ...]
    errors: tuple[Issue, ...]


def process(text: str, path: str) -> Processed:
    """Parse, normalize and validate dictionary text; `path` is used in messages.

    Rows that could be read are validated even when other rows are broken,
    so that one run reports every error.
    """
    return _process_table(tsv.parse(text, path), path)


def process_rows(rows: Iterable[Entry], path: str) -> Processed:
    """Normalize and validate rows that need not be in a file yet, as `process` does with text.

    Raises tsv.FieldError if the file format cannot hold a value.
    """
    return _process_table(tsv.Table(tuple(rows), ()), path)


def _process_table(table: tsv.Table[Entry], path: str) -> Processed:
    entries = normalize(table.entries)
    errors = sorted([*table.issues, *validate(entries, path)], key=lambda i: i.line)
    canonical = None if table.issues else tsv.render(entries)
    return Processed(canonical, entries, tuple(errors))
