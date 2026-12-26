"""Data types shared by the dictionary tools."""

from dataclasses import dataclass, field, fields
from typing import Self

from . import config


@dataclass(frozen=True)
class Entry:
    """One meaning of one form in one place of the reference: a dictionary row.

    `line` is the line number in the file the row was read from, 0 if there
    is none, or -1, -2… for the first, second… of the rows being added to
    the file. It is not part of the row's value.
    The attributes come in the order they were added to the format; the
    column order of the file is config.COLUMNS.
    """

    huli: str
    place: str
    uk: str
    stress: str = ""
    theme: str = ""
    from_: str = field(default="", metadata={"column": "from"})
    n: str = ""
    pos: str = ""
    nosuf: str = ""
    note: str = ""
    line: int = field(default=0, compare=False)

    @property
    def form(self) -> str:
        """Case-insensitive identity of the form: rows with equal `form` are one form."""
        return self.huli.casefold()

    @property
    def where(self) -> str:
        """The row in a message about another one: its line, or its number among the new rows."""
        return f"line {self.line}" if self.line >= 0 else f"new row {-self.line}"

    @property
    def position(self) -> int | None:
        """`n` as a number, or None when it is empty, automatic or not a positive integer."""
        return int(self.n) if self.n.isascii() and self.n.isdigit() and int(self.n) > 0 else None

    @property
    def auto_position(self) -> bool:
        """True when `n` is config.AUTO_POSITION: the row is ordered by the alphabet."""
        return self.n == config.AUTO_POSITION

    @property
    def invalid_n(self) -> bool:
        """True when `n` is neither empty, a positive integer nor config.AUTO_POSITION."""
        return bool(self.n) and self.position is None and not self.auto_position

    @property
    def stress_unknown(self) -> bool:
        """True when `stress` is config.UNKNOWN_STRESS: the stress is still to be found out."""
        return self.stress == config.UNKNOWN_STRESS

    @property
    def known_stress(self) -> str:
        """`stress` where it marks a vowel; empty when it is empty or unknown."""
        return "" if self.stress_unknown else self.stress

    @property
    def nosuf_list(self) -> tuple[str, ...]:
        """The suffixes of `nosuf`, lowercase, in their order."""
        return tuple(s.casefold() for s in self.nosuf.split())

    @property
    def is_suffix(self) -> bool:
        """True for a suffix row such as `-kano`."""
        return self.huli.startswith(config.SUFFIX_MARK)

    @property
    def is_multiword(self) -> bool:
        """True for fixed phrases written as several words, e.g. `kee loko`."""
        return " " in self.huli

    def value(self, column: str) -> str:
        """Return the value of the given dictionary column."""
        return str(getattr(self, _ATTRIBUTES[column]))

    def with_values(self, values: dict[str, str]) -> Self:
        """Return a copy with the given columns replaced."""
        unknown = set(values) - set(_ATTRIBUTES)
        if unknown:
            raise KeyError(f"unknown columns: {sorted(unknown)}")
        current = {column: self.value(column) for column in _ATTRIBUTES}
        return self.from_values(current | values, self.line)

    @classmethod
    def from_values(cls, values: dict[str, str], line: int = 0) -> Self:
        """Build a row from column values; missing columns are empty."""
        kwargs = {attr: values.get(column, "") for column, attr in _ATTRIBUTES.items()}
        return cls(**kwargs, line=line)


_BY_COLUMN: dict[str, str] = {
    f.metadata.get("column", f.name): f.name for f in fields(Entry) if f.name != "line"
}
assert set(_BY_COLUMN) == set(config.COLUMNS), "Entry fields and config.COLUMNS differ"
_ATTRIBUTES: dict[str, str] = {column: _BY_COLUMN[column] for column in config.COLUMNS}
"""Dictionary column name -> Entry attribute name, in config.COLUMNS order."""


@dataclass(frozen=True)
class Issue:
    """A problem found in a file: where it is, what is wrong and what to do."""

    path: str
    line: int
    message: str
    hint: str = ""

    def __str__(self) -> str:
        where = f"{self.path}:{self.line}" if self.line else self.path
        text = f"{where}: {self.message}"
        return f"{text}\n    hint: {self.hint}" if self.hint else text
