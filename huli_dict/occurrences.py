"""Where Huli words occur in the handwritten text of the Markdown files (pure).

The text mixes Huli and Ukrainian, and Huli is not always in bold: dialogs and
the phrases of to_translate.md are plain. As Ukrainian has no Latin letters,
a word is looked for everywhere except where Latin letters are something else:

- generated blocks, which come from the dictionary;
- comments, code spans, addresses, names of files;
- square brackets that are not a link: IPA (`[mi stul]`), and the missing
  words of to_translate.md.

A word matches whole and ignoring case, so `Tai` at the start of a sentence is
`tai`, but the suffix `-tai` is not. A form of several words matches the same
words in a row, with only spaces and bold or emphasis marks between them.
"""

import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass

from .blocks import generated_lines
from .markdown import form_key, lines_of

_HIDDEN = re.compile(
    r"<!--.*?-->"
    r"|`[^`\r\n]*`"
    r"|(?<=\])\([^()\s]+\)"  # the address of a link, after its label
    r"|https?://[^\s)>]+"
    r"|[\w./-]+\.(?:md|tsv|py|html|json)\b"
    r"|\[[^\]\n]*\](?!\()",
    re.DOTALL,
)
_FILLER = "|"
"""Replaces hidden characters one by one, so that positions stay; it separates words."""

_WORD = re.compile(r"(?<![\w-])[^\W\d_]+(?!\w)")
_GAP = re.compile(r"[ \t*]+")


@dataclass(frozen=True)
class Occurrence:
    """A form in a text: its 1-based line, and where it is in that line (0-based, end exclusive)."""

    form: str
    line: int
    start: int
    end: int


def visible_lines(text: str, path: str) -> dict[int, str]:
    """The handwritten lines by 1-based number, what holds no Huli text hidden in place."""
    masked = _HIDDEN.sub(lambda m: re.sub(r"[^\r\n]", _FILLER, m[0]), text)
    generated = generated_lines(lines_of(text), path)
    return {n: s for n, s in enumerate(lines_of(masked), start=1) if n not in generated}


def occurrences(text: str, path: str, forms: Iterable[str]) -> list[Occurrence]:
    """Every occurrence of the forms in the handwritten lines of a Markdown text, in order.

    Occurrences of different forms may overlap: `kee` inside `kee loko`.
    """
    return [
        Occurrence(o.form, number, o.start, o.end)
        for number, line in visible_lines(text, path).items()
        for o in occurrences_in(line, forms)
    ]


def occurrences_in(value: str, forms: Iterable[str]) -> list[Occurrence]:
    """The occurrences in one line, all of it Huli and Ukrainian text, or in a dictionary value."""
    return list(_in_line(value, _by_first_word(forms)))


_ByFirstWord = dict[str, list[tuple[str, ...]]]


def _by_first_word(forms: Iterable[str]) -> _ByFirstWord:
    result: _ByFirstWord = {}
    for form in sorted(set(forms)):
        words = tuple(form_key(form).split())
        result.setdefault(words[0], []).append(words)
    return result


def _in_line(line: str, by_first: _ByFirstWord) -> Iterator[Occurrence]:
    """The forms in a line, by position."""
    found = list(_WORD.finditer(line))
    keys = [form_key(m[0]) for m in found]
    for index, key in enumerate(keys):
        for words in by_first.get(key, ()):
            end = index + len(words)
            if tuple(keys[index:end]) == words and all(
                _GAP.fullmatch(line, a.end(), b.start())
                for a, b in zip(found[index : end - 1], found[index + 1 : end], strict=True)
            ):
                yield Occurrence(" ".join(words), 1, found[index].start(), found[end - 1].end())
