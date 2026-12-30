"""Data of the dictionary page: data.json and sections.json (pure).

`build_data` turns the dictionary rows and the texts of consolidated_rules.md
and pronunciation.md into the object written to data.json; `build_sections`
gives the HTML of the sections of both files for sections.json. The layout is
described in docs/page.md («data.json»).
"""

import json
import re
from collections.abc import Collection, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, replace
from typing import TypedDict

from . import config
from .blocks import generated_lines
from .derivation import FormulaError, is_formula, parse_formula
from .markdown import (
    BOLD,
    TEXT,
    Section,
    Token,
    form_key,
    inline_tokens,
    is_table_row,
    is_table_separator,
    lines_of,
    plain,
    plain_token,
    sections_html,
    split_sections,
    table_cells,
)
from .model import Entry
from .normalize import document_order, theme_order
from .phonetics import ipa, phrase_ipa, reading, syllable_count

Run = dict[str, str]
"""A piece of a meaning or a note: `{"t": text}`, or `{"w": word}` for a Huli word with a
card, as it is shown; the key of the card is the word in lowercase."""

EXAMPLE = "example"
PHRASE = "phrase"
DIALOG = "dialog"


class Meaning(TypedDict):
    """One dictionary row of a form: the meaning and where the reference describes it.

    `n` is the position of the row in its place, None for an automatic one
    (config.AUTO_POSITION): the order of the words carries it; `pos` the part of speech;
    `note` the comment as runs; `nosuf` the suffixes that do not apply.
    """

    uk: list[Run]
    short: str
    place: str
    section: str
    theme: str | None
    n: int | None
    pos: str | None
    note: list[Run] | None
    nosuf: list[str]


Word = TypedDict(
    "Word",
    {
        "form": str,
        "spelling": str,
        "stress": str | None,
        "reading": str | None,
        "ipa": str | None,
        "from": list[str] | None,
        "meanings": list[Meaning],
    },
)
"""All meanings of one form with its pronunciation.

`form` is the lowercase key of the card, `spelling` the form as the dictionary
writes it (`Hou Aro`).

`from` lists the formula parts; it is None for a word not derived by a rule,
whose `from` in the dictionary is the form itself, so that the page never
links a word to itself.
"""


class Suffix(TypedDict):
    """A suffix, the section that describes it and its group (config.SUFFIX_GROUPS).

    The section is that of the suffix's dictionary row; None without a row.
    """

    form: str
    section: str | None
    group: str


class Ending(TypedDict):
    """An ending (config.ENDINGS) and the section that describes it; it has no card."""

    form: str
    section: str


class Theme(TypedDict):
    """A theme of section 14 with its forms."""

    name: str
    words: list[str]


class SectionInfo(TypedDict):
    """A `##` section: id, plain title, the anchor of its heading on GitHub.

    `file` is a key of config.SECTION_FILES (`rules`, `pronunciation`).
    """

    id: str
    title: str
    anchor: str
    file: str


class Sentence(TypedDict):
    """An example of the reference: Huli, translation, where it is, EXAMPLE/PHRASE/DIALOG."""

    huli: str
    uk: str
    section: str
    line: int
    kind: str


class Data(TypedDict):
    """The data.json object."""

    schema: int
    revision: str
    source: str
    words: list[Word]
    suffixes: list[Suffix]
    endings: list[Ending]
    themes: list[Theme]
    unthemed: list[str]
    sections: list[SectionInfo]
    sentences: list[Sentence]
    mentions: dict[str, list[str]]


def build_data(
    entries: Sequence[Entry],
    rules: str,
    *,
    pronunciation: str = "",
    revision: str,
    source: str,
) -> Data:
    """The data.json object from the dictionary rows and the texts of the two references.

    `entries` must be valid (dictionary.process without errors). Example
    sentences come from consolidated_rules.md only; sections and mentions
    from both files. Raises ValueError if two sections share an id.
    """
    doc = Reference.parse(rules)
    sounds = Reference.parse(pronunciation, config.PRONUNCIATION_KIND)
    docs = (doc, sounds)
    forms = linkable_forms(entries)
    return {
        "schema": config.DATA_SCHEMA,
        "revision": revision,
        "source": source,
        "words": words(entries, forms),
        "suffixes": suffixes(entries),
        "endings": endings(),
        "themes": themes(entries),
        "unthemed": unthemed(entries),
        "sections": section_infos(docs),
        "sentences": sentences(doc, forms),
        "mentions": mentions(docs, forms),
    }


def build_sections(
    entries: Sequence[Entry], rules: str, source: str, pronunciation: str = ""
) -> dict[str, str]:
    """The sections.json object: section id -> HTML of both references.

    Relative links lead to `source`. Raises ValueError if two sections share an id.
    """
    forms = linkable_forms(entries)
    result = sections_html(rules, forms, source)
    sounds = sections_html(pronunciation, forms, source, pronunciation_id)
    _check_unique([*result, *sounds])
    return result | sounds


def pronunciation_id(section: Section) -> str:
    """Id of a section of pronunciation.md: `p5` for `## 5. …`, `p-<slug>` without a number."""
    prefix = config.PRONUNCIATION_ID_PREFIX
    if _NUMBERED.fullmatch(section.id):
        return prefix + section.id
    slug = re.sub(r"[^\w]+", "-", section.title.casefold()).strip("-")
    return f"{prefix}-{slug}"


_NUMBERED = re.compile(r"\d[0-9A-Za-z]*")


def section_infos(docs: Iterable["Reference"]) -> list[SectionInfo]:
    """The sections of the references in order, each with the file it is in."""
    found: list[SectionInfo] = [
        {"id": s.id, "title": s.title, "anchor": s.anchor, "file": doc.kind}
        for doc in docs
        for s in doc.sections
    ]
    _check_unique([s["id"] for s in found])
    return found


def _check_unique(ids: Sequence[str]) -> None:
    seen: set[str] = set()
    for section in ids:
        if section in seen:
            raise ValueError(f"two sections have the id {section!r}")
        seen.add(section)


def to_json(value: object) -> str:
    """Deterministic JSON text: sorted keys, UTF-8 letters, compact, final newline."""
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n"


def revision_and_source(env: Mapping[str, str]) -> tuple[str, str]:
    """Revision shown on the page and the URL prefix of the reference files.

    The source is the branch config.SOURCE_BRANCH of the repository:
    GITHUB_REPOSITORY in GitHub Actions, config.REPOSITORY_URL locally. The
    revision is the built commit (GITHUB_SHA) or `local`. Raises ValueError for
    a source that is not https://: the page links to it.
    """
    sha = env.get("GITHUB_SHA", "").strip()
    repository = env.get("GITHUB_REPOSITORY", "").strip()
    server = env.get("GITHUB_SERVER_URL", "").strip().rstrip("/") or "https://github.com"
    base = f"{server}/{repository}" if repository else config.REPOSITORY_URL
    if not base.startswith("https://"):
        raise ValueError(f"the source {base} is not an https:// address")
    return sha[:7] or "local", f"{base}/blob/{config.SOURCE_BRANCH}/"


def linkable_forms(entries: Iterable[Entry]) -> dict[str, str]:
    """Forms that have a card on the page, dictionary forms and known suffixes, with their spelling.

    The spelling is that of the form's first row in document order (`hou aro`: `Hou Aro`).
    """
    forms = {suffix: suffix for suffix in config.KNOWN_SUFFIXES}
    return forms | {e.form: e.huli for e in reversed(document_order(entries))}


# --- Words ---


def words(entries: Sequence[Entry], forms: Mapping[str, str]) -> list[Word]:
    """One record per form, in document order of its first row; meanings in document order.

    `forms` are the forms with a card (`linkable_forms`).
    Document order: place in PLACES order, then `n` (normalize.document_order).
    """
    groups: dict[str, list[Entry]] = {}
    for e in document_order(entries):
        groups.setdefault(e.form, []).append(e)
    stresses = {form: rows[0].known_stress for form, rows in groups.items() if rows[0].known_stress}
    result: list[Word] = []
    for form, rows in groups.items():
        first = rows[0]
        stress, read, transcription = _pronunciation(first, stresses)
        result.append(
            {
                "form": form,
                "spelling": forms[form],
                "stress": stress,
                "reading": read,
                "ipa": transcription,
                "from": _parts(first.from_),
                "meanings": [meaning(e, forms) for e in rows],
            }
        )
    return result


def _pronunciation(
    entry: Entry, stresses: Mapping[str, str]
) -> tuple[str | None, str | None, str | None]:
    """Stress, Latin reading and IPA of a form.

    A word of one syllable needs no stress mark: its stress is the word. A
    word of several syllables without a known stress gets None for stress and
    reading, and IPA without a stress mark. A fixed phrase has no stress and
    reading of its own; its IPA joins the IPA of its words, stressed where the
    dictionary knows the stress. IPA is None for a letter without a sound.
    """
    form = entry.form
    try:
        if entry.is_multiword:
            return None, None, phrase_ipa([stresses.get(w, w) for w in form.split()])
        if stress := entry.known_stress:
            return stress, reading(stress), ipa(stress)
        if syllable_count(form) < 2:
            return form, form, ipa(form)
        return None, None, ipa(form)
    except ValueError:
        return None, None, None


def _parts(derivation: str) -> list[str] | None:
    """Formula parts, lowercase; None for the form itself (not derived) or a malformed value."""
    if not is_formula(derivation):
        return None
    try:
        return [p.casefold() for p in parse_formula(derivation).parts]
    except FormulaError:
        return None


def meaning(entry: Entry, forms: Mapping[str, str]) -> Meaning:
    """One meaning of a form: the text as runs, the short meaning, where it is described."""
    return {
        "uk": runs(entry.uk, forms),
        "short": short_meaning(entry.uk),
        "place": entry.place,
        "section": config.section_of(entry.place),
        "theme": entry.theme or None,
        "n": entry.position,
        "pos": entry.pos or None,
        "note": runs(entry.note, forms) if entry.note else None,
        "nosuf": list(entry.nosuf_list),
    }


def runs(text: str, forms: Mapping[str, str]) -> list[Run]:
    """Text as text and word runs: `**x**` is a word run if x has a card, else text.

    A name keeps its dictionary spelling (`**hou aro**` -> `Hou Aro`); another
    word stays as it is written here (`**Mi**` at the start of a sentence).
    """
    result: list[Run] = []
    for token in inline_tokens(text):
        key = form_key(token.text)
        if token.kind == BOLD and key in forms:
            result.append({"w": forms[key] if forms[key] != key else token.text})
        elif result and "t" in result[-1]:
            result[-1] = {"t": result[-1]["t"] + plain_token(token)}
        else:
            result.append({"t": plain_token(token)})
    return result


_PART_END = ";"
_VARIANT_END = " / "
_EXPLANATION_ENDS = (": ", " — ")
_NOTE_START = " ("
_ELLIPSIS = "…"
_WORD_END = re.compile(r"\w{3}\W* $")
_PAIRS = {"«": "»", "(": ")"}


def short_meaning(text: str) -> str:
    """The meaning for lists and the glosser: its equal variants, without markup.

    Variants are separated by `;` or ` / `. The first is always there, the next
    ones while all fit in config.SHORT_MEANING_LENGTH. A note in parentheses and
    what follows `: ` or ` — ` are left out; a later part with such an
    explanation («іменник — любов») ends the variants. A mark inside «quotes» or
    parentheses does not count, nor one at the very start. A meaning that is one
    «quoted» phrase loses its quotes. A first variant that is too long is cut
    after a whole word of three letters or more (not a preposition), outside
    quotes and parentheses, and ends with «…».
    """
    short = ""
    for separator, variant in _variants(plain(text).strip()):
        longer = short + separator + variant
        if short and len(longer) > config.SHORT_MEANING_LENGTH:
            break
        short = longer
    if re.fullmatch(r"«[^«»]+»", short):
        short = short[1:-1]
    room = config.SHORT_MEANING_LENGTH - len(_ELLIPSIS)
    if len(short) <= config.SHORT_MEANING_LENGTH:
        return short
    ends = [i for i in _outside_pairs(short) if i <= room and _WORD_END.search(short[: i + 1])]
    kept = short[: ends[-1]] if ends else re.sub(r"[«»()]", "", short)[:room]
    return kept.rstrip(",:;/—–- ") + _ELLIPSIS


def _variants(text: str) -> Iterator[tuple[str, str]]:
    """The equal variants of a meaning, each with the separator before it."""
    for number, part in enumerate(_split(text, _PART_END)):
        head = _before(part, _EXPLANATION_ENDS)
        if number and head != part:
            return
        for k, variant in enumerate(_split(head, _VARIANT_END)):
            separator = _VARIANT_END if k else "; " if number else ""
            yield separator, _before(variant, (_NOTE_START,))


def _split(text: str, separator: str) -> list[str]:
    """The text split at the separators outside «quotes» and parentheses."""
    parts: list[str] = []
    start = 0
    for index in _outside_pairs(text):
        if index > 0 and text.startswith(separator, index):
            parts.append(text[start:index].strip())
            start = index + len(separator)
    return [*parts, text[start:].strip()]


def _before(text: str, ends: tuple[str, ...]) -> str:
    """The text up to the first of the ends outside «quotes» and parentheses."""
    cut = next((i for i in _outside_pairs(text) if i > 0 and text.startswith(ends, i)), None)
    return text[:cut].strip()


def _outside_pairs(text: str) -> Iterator[int]:
    """Indexes of the text that are not inside «quotes» or parentheses."""
    closing: list[str] = []
    for index, ch in enumerate(text):
        if not closing:
            yield index
        if ch in _PAIRS:
            closing.append(_PAIRS[ch])
        elif closing and ch == closing[-1]:
            closing.pop()


# --- Suffixes, themes ---


def suffixes(entries: Iterable[Entry]) -> list[Suffix]:
    """The suffixes group by group, in config.SUFFIX_GROUPS order, each with its section.

    The section is the section of the suffix's dictionary row (`check`
    requires the row); None if there is none.
    """
    places = {e.form: e.place for e in entries if e.is_suffix}
    return [
        {
            "form": form,
            "section": config.section_of(places[form]) if form in places else None,
            "group": group,
        }
        for group, forms in config.SUFFIX_GROUPS.items()
        for form in forms
    ]


def endings() -> list[Ending]:
    """The endings (config.ENDINGS) with their sections."""
    return [{"form": form, "section": section} for form, section in config.ENDINGS.items()]


def themes(entries: Sequence[Entry]) -> list[Theme]:
    """Themes of section 14 in config order, forms by the Huli alphabet, as generated."""
    ordered = theme_order(entries)
    result: list[Theme] = []
    for theme in config.THEMES:
        forms = list(dict.fromkeys(e.form for e in ordered if e.theme == theme))
        if forms:
            result.append({"name": theme, "words": forms})
    return result


def unthemed(entries: Sequence[Entry]) -> list[str]:
    """Forms none of whose rows has a theme (fixed phrases such as `mi urra`), in document order.

    Suffix rows are left out: `suffixes` lists them.
    """
    themed = {e.form for e in entries if e.theme or e.is_suffix}
    return list(dict.fromkeys(e.form for e in document_order(entries) if e.form not in themed))


# --- The reference: sentences and mentions ---


@dataclass(frozen=True)
class Reference:
    """The lines of a reference file with their sections and generated blocks.

    `kind` is a key of config.SECTION_FILES; the sections of pronunciation.md
    get their page ids (`pronunciation_id`).
    """

    lines: list[str]
    sections: list[Section]
    section_ids: list[str | None]
    """Section id of each line (0-based), None before the first section."""
    generated: frozenset[int]
    """1-based numbers of the lines of generated blocks."""
    kind: str = config.RULES_KIND

    @classmethod
    def parse(cls, text: str, kind: str = config.RULES_KIND) -> "Reference":
        lines = lines_of(text)
        sections = split_sections(lines)
        if kind == config.PRONUNCIATION_KIND:
            sections = [replace(s, id=pronunciation_id(s)) for s in sections]
        ids: list[str | None] = [None] * len(lines)
        for s in sections:
            ids[s.start : s.end] = [s.id] * (s.end - s.start)
        generated = frozenset(generated_lines(lines, config.SECTION_FILES[kind]))
        return cls(lines, sections, ids, generated, kind)


_LIST_ITEM = re.compile(r"^[ \t]*(?:[-+*]|\d{1,9}[.)])[ \t]+(?P<text>.+)$")
_DIALOG_LINE = re.compile(r"^\*\*[^*\n]+:\*\*[ \t]+(?P<text>.+)$")
_DIALOG_TRANSLATION = re.compile(r"^—[ \t]+(?P<text>.+)$")
_SEGMENT_ENDS = ("; ", ", ", " → ", ": ")
"""Text before a bold part that ends one example and starts the next one in a list item."""
_VARIANT_JOINS = (" / ", " = ")
_ANSWER_JOIN = " — "
_CYRILLIC = re.compile(r"[\u0400-\u04ff]")
_LATIN = re.compile(r"[A-Za-z]")


_EDGES = re.compile(r"^[^\w-]+|[^\w-]+$")
_SENTENCE_END = (".", "!", "?")


def sentences(doc: Reference, forms: Collection[str]) -> list[Sentence]:
    """Example sentences of the reference, in document order.

    - `example`: list items `- **Huli** — переклад`. An item may hold several
      examples (`**a** — x; **b** — y`, `**stul** → **stulkano** — стілець`,
      `дієслово: **a** — x`); each starts with a bold part.
    - `phrase`: rows of two-column tables `| **Huli** | переклад |`.
    - `dialog`: a line `**A:** Huli\\` followed by a line `— переклад`.

    Variants (`**a** / **b**`, `**a** = **b**`) become separate sentences
    with the same translation; a question and its answer (`**a** — **b** — x`)
    stay one. Generated blocks hold dictionary rows, not sentences, and are
    skipped. So is a definition: a dictionary form alone (one of `forms`), not
    ended as a sentence (`**lin** — людина`); a phrase table keeps such rows.
    """
    found: list[Sentence] = []
    for index, section in enumerate(doc.section_ids):
        if section is None or index + 1 in doc.generated:
            continue
        for huli, uk, kind in _line_sentences(doc.lines, index):
            if kind != PHRASE and _is_definition(huli, forms):
                continue
            found.append(
                {"huli": huli, "uk": uk, "section": section, "line": index + 1, "kind": kind}
            )
    return found


def _is_definition(huli: str, forms: Collection[str]) -> bool:
    """Whether the Huli part of an example is only a dictionary form: `lin`, `ka ven`, `-tai`."""
    return not huli.endswith(_SENTENCE_END) and form_key(_EDGES.sub("", huli)) in forms


def _line_sentences(lines: Sequence[str], index: int) -> list[tuple[str, str, str]]:
    """(Huli, translation, kind) of the sentences that start on a line."""
    line = lines[index]
    found: list[tuple[str, str, str]] = []
    if item := _LIST_ITEM.match(line):
        for segment in _segments(inline_tokens(item["text"])):
            found += [(huli, uk, EXAMPLE) for huli, uk in _examples(segment)]
    elif is_table_row(line) and not is_table_separator(line) and _in_table_body(lines, index):
        cells = table_cells(line)
        if len(cells) == 2:
            variants, rest = _heads(inline_tokens(cells[0]))
            if not "".join(plain_token(t) for t in rest).strip():
                uk = plain(cells[1]).strip()
                found += [(huli, uk, PHRASE) for huli, uk in _pairs(variants, uk)]
    elif (said := _DIALOG_LINE.match(line)) and index + 1 < len(lines):
        answer = _DIALOG_TRANSLATION.match(lines[index + 1])
        huli = plain(said["text"]).strip()
        uk = plain(answer["text"]).strip() if answer else ""
        found += [(h, u, DIALOG) for h, u in _pairs([huli], uk)]
    return found


def _in_table_body(lines: Sequence[str], index: int) -> bool:
    """Whether a table row comes after the header separator of its table."""
    while index > 0 and is_table_row(lines[index - 1]):
        index -= 1
        if is_table_separator(lines[index]):
            return True
    return False


def _segments(tokens: Sequence[Token]) -> list[list[Token]]:
    """Split a list item where text ending with `; `, `, `, ` → ` or `: ` precedes bold.

    Inside parentheses nothing is split: `(відповідь: **Mi naro vema**)`
    belongs to the translation.
    """
    segments: list[list[Token]] = [[]]
    depth = 0
    for number, token in enumerate(tokens):
        following = tokens[number + 1] if number + 1 < len(tokens) else None
        if token.kind == TEXT:
            depth = max(0, depth + token.text.count("(") - token.text.count(")"))
        end = next((e for e in _SEGMENT_ENDS if token.text.endswith(e)), None)
        splits = token.kind == TEXT and following is not None and following.kind == BOLD
        if splits and end and depth == 0:
            if token.text != end:
                segments[-1].append(Token(TEXT, token.text[: -len(end)]))
            segments.append([])
        else:
            segments[-1].append(token)
    return segments


def _examples(tokens: Sequence[Token]) -> list[tuple[str, str]]:
    """(Huli, translation) pairs of a segment `**h** [/ **h2**] — translation`, else none."""
    variants, rest = _heads(tokens)
    if not rest or rest[0].kind != TEXT or not rest[0].text.startswith(_ANSWER_JOIN):
        return []
    uk = _translation([Token(TEXT, rest[0].text[len(_ANSWER_JOIN) :]), *rest[1:]])
    return _pairs(variants, _first_sentences(uk, max(map(_sentence_count, variants), default=0)))


_NEXT_SENTENCE = re.compile(r"(?<=[.!?]) +(?=[^\W\d_a-zа-яіїєґ])")
"""Space between two sentences: an end mark before it, a capital letter after it."""


def _sentence_count(text: str) -> int:
    return len(_NEXT_SENTENCE.findall(text)) + 1


def _first_sentences(text: str, count: int) -> str:
    """The first `count` sentences: a translation has no more of them than its Huli text.

    What follows is prose of the reference. Sentences inside parentheses or
    «quotes» are part of the one around them.
    """
    outside = set(_outside_pairs(text))
    breaks = [m.start() for m in _NEXT_SENTENCE.finditer(text) if m.start() in outside]
    return text[: breaks[count - 1]] if len(breaks) >= count else text


def _heads(tokens: Sequence[Token]) -> tuple[list[str], list[Token]]:
    """The Huli variants a segment starts with, and the tokens after them.

    Bold parts joined by ` / ` or ` = ` are variants; a bold part after
    ` — ` is the answer to the one before and joins it.
    """
    variants: list[str] = []
    index = 0
    join = ""
    while index < len(tokens) and tokens[index].kind == BOLD:
        text = plain(tokens[index].text).strip()
        if join == _ANSWER_JOIN:
            variants[-1] += _ANSWER_JOIN + text
        else:
            variants.append(text)
        join = tokens[index + 1].text if index + 1 < len(tokens) else ""
        after = tokens[index + 2] if index + 2 < len(tokens) else None
        if join in (*_VARIANT_JOINS, _ANSWER_JOIN) and after is not None and after.kind == BOLD:
            index += 2
        else:
            index += 1
            break
    return variants, list(tokens[index:])


def _pairs(variants: Sequence[str], uk: str) -> list[tuple[str, str]]:
    """A sentence per variant, if every variant is Huli and there is a translation."""
    if not variants or not uk or not all(_is_huli(h) for h in variants):
        return []
    return [(h, uk) for h in variants]


def _translation(tokens: Sequence[Token]) -> str:
    """Translation text of an example; it ends at `; ` or where prose about other words begins.

    Prose begins after a sentence (`. `) that is followed by bold text.
    """
    parts: list[str] = []
    for number, token in enumerate(tokens):
        following = tokens[number + 1] if number + 1 < len(tokens) else None
        if token.kind == TEXT and "; " in token.text:
            parts.append(token.text.split("; ")[0])
            break
        if token.kind == TEXT and following is not None and following.kind == BOLD:
            stop = token.text.rfind(". ")
            if stop >= 0:
                parts.append(token.text[: stop + 1])
                break
        parts.append(plain_token(token))
    text = "".join(parts)
    if text.count("(") > text.count(")"):  # cut inside a parenthesis: drop it
        text = text[: _unclosed_parenthesis(text)]
    return text.strip().rstrip(";,:").strip()


def _unclosed_parenthesis(text: str) -> int:
    """Index of the first `(` that is not closed in the text."""
    opened: list[int] = []
    for index, ch in enumerate(text):
        if ch == "(":
            opened.append(index)
        elif ch == ")" and opened:
            opened.pop()
    return opened[0] if opened else len(text)


def _is_huli(text: str) -> bool:
    """Text of a Huli example: Latin letters, no Cyrillic, no derivation formula."""
    return bool(_LATIN.search(text)) and not _CYRILLIC.search(text) and " + " not in text


def mentions(docs: Iterable[Reference], forms: Collection[str]) -> dict[str, list[str]]:
    """Form -> sections where it is written in bold on its own, in document order.

    The generated stress table of pronunciation.md lists every word and is
    skipped; the generated tables of the rules are the sections of their words.
    """
    found: dict[str, list[str]] = {}
    for doc in docs:
        skipped = doc.generated if doc.kind == config.PRONUNCIATION_KIND else frozenset()
        for index, line in enumerate(doc.lines):
            section = doc.section_ids[index]
            if section is None or index + 1 in skipped:
                continue
            for token in inline_tokens(line):
                key = form_key(token.text)
                if token.kind == BOLD and key in forms:
                    sections = found.setdefault(key, [])
                    if section not in sections:
                        sections.append(section)
    return dict(sorted(found.items()))
