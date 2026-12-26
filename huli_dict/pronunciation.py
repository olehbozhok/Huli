"""Readings written in pronunciation.md with Cyrillic letters (pure).

pronunciation.md shows how words sound in two notations: a Cyrillic reading
with the stressed vowel in uppercase («нАро») and IPA ([ˈnarɔ]). This module
finds those examples and turns a Cyrillic reading into a Latin stress.
"""

import re
from dataclasses import dataclass

from . import config
from .markdown import is_table_row, table_cells
from .phonetics import mark_stress, secondary_stress_indexes

CYRILLIC_VOWELS = frozenset("аеєиіїоуюя")

_CYRILLIC_LETTERS = str.maketrans("abdefghijklmnoprstuvz", "абдефґхійклмнопрстувз")
"""The Cyrillic letter of each Huli letter, as section 2 of pronunciation.md reads them."""

_QUOTE = re.compile(r"«([^»]+)»")

_TABLE_ROW = re.compile(
    r"^\| \*\*(?P<text>[^*]+)\*\* \| (?P<reading>[^|]+?) \| \[(?P<ipa>[^\]]+)\] \|"
)
_INLINE = re.compile(r"\*\*(?P<text>[^*]+)\*\* — «(?P<reading>[^»]+)»(?: \[(?P<ipa>[^\]]+)\])?")


@dataclass(frozen=True)
class Example:
    """A Huli word or sentence with its Cyrillic reading and, if given, its IPA."""

    line: int
    text: str
    reading: str
    ipa: str | None


def examples(text: str) -> list[Example]:
    """Every reading in the text.

    Two shapes are found: table rows `| **w** | reading | [ipa] |` and inline
    `**w** — «reading» [ipa]`, where the IPA is optional.
    """
    found = []
    for number, line in enumerate(text.replace("\r\n", "\n").split("\n"), start=1):
        row = _TABLE_ROW.match(line)
        matches = [row] if row else list(_INLINE.finditer(line))
        for match in matches:
            found.append(Example(number, match["text"], match["reading"], match["ipa"]))
    return found


def words_of(text: str) -> list[str]:
    """The words of a Huli example, without punctuation."""
    return re.sub(r"[^\w ]", "", text).split()


def has_cyrillic_reading(line: str, word: str) -> bool:
    """Whether a line spells a Huli word in Cyrillic letters: in quotes, or as a table cell.

    The stress capital does not matter, and `ts` may be written «ц».
    """
    spelled = word.casefold().translate(_CYRILLIC_LETTERS)
    readings = _QUOTE.findall(line) + (table_cells(line) if is_table_row(line) else [])
    return any(
        f" {spelled} " in f" {' '.join(words_of(r.casefold().replace('ц', 'тс')))} "
        for r in readings
    )


def is_cyrillic(reading: str) -> bool:
    """True if a reading is written with Cyrillic letters."""
    return any("\u0400" <= ch <= "\u04ff" for ch in reading)


def stress_from_reading(word: str, reading: str) -> str:
    """Latin stressed word (primary stress only) from the reading of one word.

    The reading is Cyrillic («нАро») or Latin (`nAro`); its n-th vowel
    matches the n-th vowel of the word. A reading may also mark a secondary
    stress («аАупІн», `aAupIn`): the primary stress is then the vowel whose
    computed secondary stresses are exactly the other uppercase vowels.
    Without an uppercase vowel the word is returned in lowercase. Raises
    ValueError when the reading does not fit the word.
    """
    vowels = CYRILLIC_VOWELS if is_cyrillic(reading) else config.VOWELS
    marked = [ch for ch in reading if ch.casefold() in vowels]
    latin = [i for i, ch in enumerate(word.casefold()) if ch in config.VOWELS]
    if len(marked) != len(latin):
        raise ValueError(f"reading {reading!r} has another number of vowels than {word!r}")
    upper = {latin[n] for n, ch in enumerate(marked) if ch.isupper()}
    if not upper:
        return word.casefold()
    primaries = [p for p in upper if set(secondary_stress_indexes(word, p)) == upper - {p}]
    if len(primaries) != 1:
        raise ValueError(f"reading {reading!r} of {word!r}: cannot tell the primary stress")
    return mark_stress(word, primaries[0])


def example_stresses(example: Example) -> list[str]:
    """Stressed words of an example, word by word; raises ValueError if the reading does not fit."""
    words = words_of(example.text)
    readings = example.reading.split()
    if len(words) != len(readings):
        raise ValueError(f"{len(words)} words but {len(readings)} words in the reading")
    return [stress_from_reading(w, r) for w, r in zip(words, readings, strict=True)]
