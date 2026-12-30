"""Settings of the Huli dictionary tools, kept in one place.

Every list the tools depend on (columns, places, themes, the alphabet) lives
here, so that a change in the reference needs a change in one module only.
"""

from dataclasses import dataclass
from typing import Final

DICTIONARY_FILE: Final = "dictionary.tsv"
"""File name of the dictionary, relative to the repository root."""

RULES_FILE: Final = "consolidated_rules.md"
"""The grammar reference with the word tables and section 14."""

PRONUNCIATION_FILE: Final = "pronunciation.md"
"""The pronunciation reference with the stress table."""

TRANSLATE_FILE: Final = "to_translate.md"
"""Phrases waiting for a translation, in Huli and Ukrainian."""

TEXT_FILES: Final = (RULES_FILE, PRONUNCIATION_FILE, TRANSLATE_FILE)
"""Files with handwritten Huli text, searched for the words `remove` and `rename` change.
decisions.md is left out: it is history."""

LANGUAGE_NAME: Final = "huli"
"""The word that is also the name of the language. The texts use it in both senses, which only a
human can tell apart, so `rename` lists its lines there instead of changing them."""

COLUMNS: Final = ("huli", "place", "n", "pos", "uk", "stress", "theme", "from", "nosuf", "note")
"""Canonical column order of the dictionary file."""

POSITION_STEP: Final = 10
"""Step of the `n` numbers in a place: 10, 20, 30… leaves room to insert rows."""

AUTO_POSITION: Final = "-"
"""`n` of a row without a manual position: it follows the numbered rows of its place,
by the Huli alphabet (normalize.alphabet_key)."""

UNKNOWN_STRESS: Final = "?"
"""`stress` of a word whose stress is not known yet; `check` lists such words as to-do items.
An empty `stress` of a word of several syllables is an error."""

PARTS_OF_SPEECH: Final = (
    "дієслово",
    "стан",
    "прислівник",
    "іменник",
    "займенник",
    "число",
    "частка",
    "сполучник",
    "прийменник",
    "фраза",
    "суфікс",
)
"""Values of the `pos` column (part of speech); `стан` covers states and adjectives."""

VERB: Final = "дієслово"
STATE: Final = "стан"

SUFFIX_FORMS: Final = {VERB: ("-kano", "-nan", "-tai", "-pin"), STATE: ("-sta", "-pin")}
"""Part of speech -> suffixes whose forms every such word has, or lists in `nosuf`.

A word does not expect the suffix it is itself made with, the last suffix of
its `from` formula: a state on -tai expects -sta and -pin, a state on -sta
only -pin.
"""

PLACES: Final = (
    "1",
    "2",
    "3",
    "3a",
    "3b",
    "3c",
    "4",
    "5",
    "5.text",
    "6",
    "7",
    "7a",
    "7b",
    "7c",
    "8",
    "8.text",
    "8a",
    "8b",
    "9",
    "9.text",
    "9a",
    "10",
    "10a",
    "10a.text",
    "10b",
    "11",
    "11.days",
    "11.text",
    "11a",
    "11b",
    "11c",
    "11d",
    "11e",
    "11f",
    "11g",
    "12",
    "13",
    "13a",
    "13b",
    "14",
)
"""Places in the reference, in document order.

A place is a section of consolidated_rules.md. A section with several word
tables gets one extra place per additional table: `11.days` is the table of
the nearest days in section 11. Words described in the text of a section that
has a word table get the place `<section>.text`, so that they stay out of
the table: `5.text` (kadi, jo, hai, addo), `8.text` and `9.text` (fixed
phrases), `10a.text` (ordinal numbers), `11.text` (za aro, pre aro).
"""

PLACE_PART_MARK: Final = "."
"""Separates a section from the part of it in a place: `11.days`, `5.text`."""


def section_of(place: str) -> str:
    """The section of consolidated_rules.md a place belongs to: `11.days` -> `11`, `14` -> `14`."""
    return place.partition(PLACE_PART_MARK)[0]


THEMES: Final = (
    "Привітання та ввічливість",
    "Відповіді",
    "Займенники",
    "Зворотність і взаємність",
    "Вказівні слова",
    "Сторони",
    "Дієслова",
    "Стани й прикметники",
    "Іменники",
    "Кількість і множина",
    "Ступені порівняння",
    "Числа",
    "Час",
    "Прийменники",
    "Частки",
)
"""Themes of section 14 «Словник за темами», in document order."""

THEMES_PLACE: Final = "14"
"""Place of section 14: its rows appear only in theme lists, so they need a theme."""

# --- Defaults of a new row (python huli.py add) ---

_NOUN_ROW: Final = {"pos": "іменник", "theme": "Іменники"}
_STATE_ROW: Final = {"pos": STATE, "theme": "Стани й прикметники"}
_NUMBER_ROW: Final = {"pos": "число", "theme": "Числа"}
_PARTICLE_ROW: Final = {"pos": "частка", "theme": "Частки"}

AFFIX_DEFAULTS: Final[dict[str, dict[str, str]]] = {
    "-kano": {"place": "11", **_NOUN_ROW, "n": AUTO_POSITION},
    "-nan": {"place": "11", **_NOUN_ROW, "n": AUTO_POSITION},
    "-pin": {"place": "11", **_NOUN_ROW, "n": AUTO_POSITION},
    "-tai": {"place": "11c", **_STATE_ROW, "n": AUTO_POSITION},
    "-sta": {"place": "11e", **_STATE_ROW, "n": AUTO_POSITION},
    "-a": {"place": "10a.text", **_NUMBER_ROW},
}
"""The last suffix or ending of a formula -> values of the columns of a new row.

Every suffix of SUFFIX_GROUPS and every ending of ENDINGS has an entry with
its `place`. A column left out stays empty; an empty `n` puts the row last.
"""

PLACE_DEFAULTS: Final[dict[str, dict[str, str]]] = {
    "2": {"pos": "займенник"},
    "3a": {"theme": "Вказівні слова"},
    "3b": {"theme": "Сторони"},
    "5": _PARTICLE_ROW,
    "5.text": {"pos": "прислівник"},
    "6": _PARTICLE_ROW,
    "7a": _PARTICLE_ROW,
    "7c": _PARTICLE_ROW,
    "8": {"pos": VERB, "theme": "Дієслова", "n": AUTO_POSITION},
    "8a": _PARTICLE_ROW,
    "8b": _PARTICLE_ROW,
    "9": _STATE_ROW,
    "9a": {"pos": "частка", "theme": "Ступені порівняння"},
    "10": {"theme": "Кількість і множина"},
    "10a": _NUMBER_ROW,
    "10a.text": _NUMBER_ROW,
    "11": _NOUN_ROW,
    "11.days": {"pos": "прислівник", "theme": "Час"},
    "11c": {**_STATE_ROW, "n": AUTO_POSITION},
    "11e": {**_STATE_ROW, "n": AUTO_POSITION},
    "11f": {**_NOUN_ROW, "n": AUTO_POSITION},
    "13": {"pos": "займенник", "theme": "Зворотність і взаємність"},
    "13a": {"pos": "сполучник", "theme": "Частки"},
    "13b": {"pos": "прийменник", "theme": "Прийменники"},
    "14": {"pos": "фраза"},
}
"""Place -> values of the columns of a new row given without a formula.

Only what is usual in the place; a column whose value differs from word to
word (the theme in place 2) is left out and stays empty.
"""

# --- The alphabet and the suffixes ---

ALPHABET: Final = frozenset("abdefghijklmnopqrstuvxz")
"""Letters of the Huli alphabet (pronunciation.md, section 1), lowercase."""

VOWELS: Final = frozenset("aeiou")
"""Vowel letters; each vowel is a syllable of its own."""

SUFFIX_MARK: Final = "-"
"""A form starting with this character is a suffix, e.g. `-kano`."""

FORMULA_JOIN: Final = " + "
"""Separator of the parts of a `from` formula, e.g. `stul + -kano`."""

SUFFIX_GROUPS: Final = {
    "Річ": ("-kano", "-nan", "-pin"),
    "Стан": ("-tai", "-sta"),
}
"""The suffixes of Huli by what they make, as section 11d «Суфікси: групи і правило» lists them.

The one source of the suffixes: KNOWN_SUFFIXES comes from here, every
suffix is in exactly one group and has a dictionary row (`huli` starting
with '-'), and the page shows them group by group in this order.
"""

KNOWN_SUFFIXES: Final = tuple(s for group in SUFFIX_GROUPS.values() for s in group)
"""Suffixes a `from` formula and `nosuf` may use, in SUFFIX_GROUPS order."""

ENDINGS: Final = {"-a": "10a"}
"""Endings -> the section of consolidated_rules.md that describes them.

An ending is the last part of a `from` formula, like a suffix, but it is not
a suffix: it has no group, no dictionary row and no card, and `nosuf` cannot
name it. The ordinal numbers end in -a (section 10a): `du + -a` -> dua.
"""

APOSTROPHES: Final = {"\u2019": "'", "\u02bc": "'"}
"""Apostrophe variants and their canonical form used in the reference."""

# --- Phonetics (pronunciation.md) ---

IPA_LETTERS: Final = {
    "a": "a",
    "b": "b",
    "d": "d",
    "e": "ɛ",
    "f": "f",
    "g": "ɡ",
    "h": "x",
    "i": "i",
    "j": "j",
    "k": "k",
    "l": "l",
    "m": "m",
    "n": "n",
    "o": "ɔ",
    "p": "p",
    "r": "r",
    "s": "s",
    "t": "t",
    "u": "u",
    "v": "ʋ",
    "z": "z",
}
"""IPA of each letter (pronunciation.md, section 2). `q` and `x` have no sound yet.

The letter combinations of sections 3-4 need no entries: `th` is [tx], `ts` is
[ts], and a doubled letter is two sounds, all letter by letter.
"""

STRESS_MARK: Final = "\u02c8"
"""IPA mark put before the syllable with the primary stress (ˈ)."""

SECONDARY_STRESS_MARK: Final = "\u02cc"
"""IPA mark put before a syllable with a secondary stress (ˌ)."""

ONSET_CLUSTERS: Final = frozenset(
    {"bl", "br", "fr", "gr", "kr", "kv", "mn", "pr", "sr", "st", "thr", "tr", "ts", "zd"}
)
"""Consonant clusters that may begin a syllable, spelled in letters.

These are exactly the clusters that begin a word of the dictionary. Between
two vowels the longest of them that ends the consonant run starts the next
syllable; otherwise only the last consonant does: vema-sta, but stul-kano.
"""

STRESSED_SUFFIXES: Final = ("-tai", "-sta", "-pin", "-nan")
"""Suffixes that take the stress (pronunciation.md, section 5)."""


# --- Generated blocks ---


@dataclass(frozen=True)
class TableLayout:
    """How a word table of the reference is written around its dictionary rows."""

    header: tuple[str, str]
    """The header line and the separator line."""
    trailing_rows: tuple[str, ...] = ()
    """Fixed rows after the dictionary rows, which are not words."""


_WORDS: Final = TableLayout(("| Huli | Значення |", "|------|----------|"))

TABLES: Final = {
    "2": _WORDS,
    "3a": _WORDS,
    "3b": _WORDS,
    "5": TableLayout(
        ("| Частка | Значення |", "|--------|----------|"),
        ("| *(без частки)* | дія саме зараз (present continuous) |",),
    ),
    "7": TableLayout(("| Частка | Функція |", "|--------|---------|")),
    "8": _WORDS,
    "9": _WORDS,
    "9a": _WORDS,
    "10": _WORDS,
    "10a": _WORDS,
    "11": _WORDS,
    "11.days": _WORDS,
    "13": _WORDS,
    "13b": _WORDS,
}
"""Places whose rows form a generated table in consolidated_rules.md, and its layout."""

LIST_THEMES: Final = frozenset({"Привітання та ввічливість", "Відповіді"})
"""Themes of section 14 written as a list with meanings; the others are comma lists."""

STRESS_TABLE_HEADER: Final = ("| Huli | Як читається | МФА |", "|------|--------------|-----|")
"""Header of the stress table in pronunciation.md («В інших словах наголос вільний…»)."""

ORDINAL_ENDING: Final = "-a"
"""Ending of ordinal numbers (a key of ENDINGS); they have their own handwritten table in
pronunciation.md, so the generated stress table leaves them out."""

TABLE_BLOCK: Final = "table"
THEMES_BLOCK: Final = "themes"
STRESS_BLOCK: Final = "stress"

GENERATED_BLOCKS: Final = {
    RULES_FILE: (*(f"{TABLE_BLOCK} {place}" for place in TABLES), THEMES_BLOCK),
    PRONUNCIATION_FILE: (STRESS_BLOCK,),
}
"""File -> keys of the generated blocks it must contain, each exactly once."""


# --- The dictionary page (python huli.py build) ---

REPOSITORY_URL: Final = "https://github.com/olehbozhok/Huli"
"""Public repository; the page links to the reference there."""

SOURCE_BRANCH: Final = "main"
"""Branch the page links to: the published page is built from it."""

SITE_DIR: Final = "site"
"""Source files of the page, copied into the build directory."""

SITE_DEV_FILES: Final = frozenset({"jsconfig.json", "types.js"})
"""Files of SITE_DIR used only during development; the build does not copy them.
types.js holds only JSDoc typedefs, read by the type checker; no script imports it."""

BUILD_DIR: Final = "_site"
"""Default build directory, relative to the repository root; not in git."""

BUILD_MARKER: Final = ".huli-build"
"""File the build writes into its directory; only a directory with it (or an empty one)
is emptied by the next build."""

DATA_FILE: Final = "data.json"
"""Data of the page: words, suffixes, themes, sections, sentences, mentions."""

SECTIONS_FILE: Final = "sections.json"
"""HTML of every section of the reference, loaded when a section is first opened."""

DATA_SCHEMA: Final = 3
"""Version of the data.json layout; the page refuses data of another version.
3: sections carry `anchor` instead of `line`, words carry `spelling`."""

RULES_KIND: Final = "rules"
PRONUNCIATION_KIND: Final = "pronunciation"
SECTION_FILES: Final = {RULES_KIND: RULES_FILE, PRONUNCIATION_KIND: PRONUNCIATION_FILE}
"""Section `file` value in data.json -> the reference file its sections come from."""

PRONUNCIATION_ID_PREFIX: Final = "p"
"""Section ids of pronunciation.md: `p5` for `## 5. …`, `p-<slug>` for a heading
without a number; rules ids start with a digit or a letter other than this prefix."""

SHORT_MEANING_LENGTH: Final = 40
"""Longest short meaning (the glosser's one), the final «…» included."""

HULI_LANG: Final = "art-x-huli"
"""Language tag of Huli text in HTML."""
