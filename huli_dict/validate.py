"""Checks of dictionary rows that normalization cannot fix (pure).

Each check returns issues instead of raising, so that one run reports
every problem at once.
"""

from collections import defaultdict
from collections.abc import Callable, Iterable, Iterator, Sequence

from . import config
from .derivation import (
    Formula,
    FormulaError,
    cycles,
    formulas,
    is_ending,
    is_self,
    parse_formula,
    suffix_formulas,
)
from .markdown import BOLD, form_key, inline_tokens
from .model import Entry, Issue
from .normalize import SHARED_COLUMNS
from .phonetics import rule_stress, stressed_index, syllable_count

Check = Callable[[Sequence[Entry], str], Iterable[Issue]]


def validate(entries: Sequence[Entry], path: str) -> list[Issue]:
    """Run all checks; issues come sorted by line."""
    issues = [issue for check in CHECKS for issue in check(entries, path)]
    return sorted(issues, key=lambda i: i.line)


def check_required(entries: Sequence[Entry], path: str) -> Iterable[Issue]:
    """`huli` and `uk` must not be empty."""
    for e in entries:
        for column in ("huli", "uk"):
            if not e.value(column):
                yield Issue(
                    path, e.line, f"empty {column!r}", "every row needs a form and a meaning"
                )


def check_known_values(entries: Sequence[Entry], path: str) -> Iterable[Issue]:
    """`place`, `theme` and `pos` must be known to the configuration."""
    for e in entries:
        if e.pos and e.pos not in config.PARTS_OF_SPEECH:
            yield Issue(
                path,
                e.line,
                f"unknown part of speech {e.pos!r}",
                "one of: " + ", ".join(config.PARTS_OF_SPEECH) + "; or leave 'pos' empty",
            )
        if e.place not in config.PLACES:
            yield Issue(
                path,
                e.line,
                f"unknown place {e.place!r}",
                "use a section number of consolidated_rules.md, see PLACES in config.py",
            )
        if e.theme and e.theme not in config.THEMES:
            yield Issue(
                path,
                e.line,
                f"unknown theme {e.theme!r}",
                "use a heading of section 14 exactly, see THEMES in config.py",
            )
        if e.place == config.THEMES_PLACE and not e.theme:
            yield Issue(
                path,
                e.line,
                f"{e.huli!r} in place {e.place!r} has no theme",
                "a row of section 14 appears only in a theme list there; set 'theme'",
            )


def check_letters(entries: Sequence[Entry], path: str) -> Iterable[Issue]:
    """`huli` holds words of Huli letters separated by single spaces; a suffix starts with '-'."""
    for e in entries:
        if not e.huli:
            continue
        body = e.huli.removeprefix(config.SUFFIX_MARK)
        foreign = sorted({ch for ch in body.casefold() if ch not in config.ALPHABET | {" "}})
        if foreign:
            letters = " ".join(repr(ch) for ch in foreign)
            yield Issue(
                path,
                e.line,
                f"{e.huli!r}: characters outside the Huli alphabet: {letters}",
                "the alphabet is in pronunciation.md, section 1",
            )
        elif not body or any(not word for word in body.split(" ")):
            yield Issue(
                path, e.line, f"{e.huli!r}: malformed form", "write words separated by one space"
            )


def check_onsets(entries: Sequence[Entry], path: str) -> Iterable[Issue]:
    """Every consonant cluster that starts a word is a known onset.

    Syllable boundaries, and so the IPA, rely on ONSET_CLUSTERS; a new
    cluster must be added there before it is used. Suffixes are skipped: they
    never start a word.
    """
    seen: set[str] = set()
    for e in entries:
        if e.form in seen or e.huli.startswith(config.SUFFIX_MARK) or not _is_words(e.huli):
            continue
        seen.add(e.form)
        for word in e.form.split(" "):
            cluster = _initial_cluster(word)
            if len(cluster) > 1 and cluster not in config.ONSET_CLUSTERS:
                yield Issue(
                    path,
                    e.line,
                    f"{e.huli!r} starts with the cluster {cluster!r}, "
                    "which is not in ONSET_CLUSTERS",
                    "add it to ONSET_CLUSTERS in config.py if it is a valid syllable onset",
                )


def _initial_cluster(word: str) -> str:
    """The consonants before the first vowel of a lowercase word."""
    for index, ch in enumerate(word):
        if ch in config.VOWELS:
            return word[:index]
    return word


def _is_words(form: str) -> bool:
    """True for Huli letters in words separated by single spaces."""
    words = form.casefold().split(" ")
    return all(word and all(ch in config.ALPHABET for ch in word) for word in words)


def check_stress_format(entries: Sequence[Entry], path: str) -> Iterable[Issue]:
    """`stress` is the form with exactly one stressed vowel written uppercase."""
    for e in entries:
        if not e.stress:
            continue
        if e.is_multiword:
            yield Issue(
                path,
                e.line,
                f"{e.huli!r}: a form of several words takes no stress",
                "leave 'stress' empty; each word has its own stress",
            )
            continue
        if syllable_count(e.huli) < 2:
            yield Issue(
                path,
                e.line,
                f"{e.huli!r}: a word of one syllable takes no stress",
                "leave 'stress' empty",
            )
            continue
        if not _spells_form(e):
            yield Issue(
                path,
                e.line,
                f"stress {e.stress!r} does not spell {e.huli!r}",
                "write the form itself with the stressed vowel in uppercase",
            )
            continue
        if not _marks_one_vowel(e.stress):
            yield Issue(
                path,
                e.line,
                f"stress {e.stress!r} must mark exactly one vowel in uppercase",
                "e.g. 'nAro': only the stressed vowel is uppercase",
            )


def check_stress_rules(entries: Sequence[Entry], path: str) -> Iterable[Issue]:
    """Stress follows the rules of pronunciation.md; words of several syllables have one.

    Only well-formed stresses are compared; `check_stress_format` reports the rest.
    """
    forms = {e.form for e in entries}
    for e in entries:
        if not _is_word(e.huli) or syllable_count(e.huli) < 2:
            continue
        if not e.stress:
            if e.form not in config.KNOWN_STRESS_GAPS:
                yield Issue(
                    path,
                    e.line,
                    f"{e.huli!r} has no stress",
                    "write it in 'stress' with the stressed vowel in uppercase, e.g. 'nAro'",
                )
            continue
        if not (_spells_form(e) and _marks_one_vowel(e.stress)):
            continue
        expected = rule_stress(e.huli, forms, e.from_)
        if expected and stressed_index(e.stress) != stressed_index(expected):
            yield Issue(
                path,
                e.line,
                f"stress {e.stress!r} contradicts the rule of pronunciation.md: {expected!r}",
                "a doubled vowel is stressed on its second vowel; "
                "-tai, -sta and -pin are stressed; clear 'stress' to get the rule's one",
            )


def _is_word(form: str) -> bool:
    """True for a single word of Huli letters: not a phrase, not a suffix."""
    return bool(form) and all(ch in config.ALPHABET for ch in form.casefold())


def _spells_form(e: Entry) -> bool:
    return e.stress.casefold() == e.huli.casefold()


def _marks_one_vowel(stress: str) -> bool:
    upper = [ch for ch in stress if ch.isupper()]
    return len(upper) == 1 and upper[0].casefold() in config.VOWELS


def check_position(entries: Sequence[Entry], path: str) -> Iterable[Issue]:
    """`n` is a positive integer or config.AUTO_POSITION; normalize fills an empty one."""
    for e in entries:
        if e.invalid_n:
            yield Issue(
                path,
                e.line,
                f"'n' of {e.huli!r} is {e.n!r}, not a positive integer or {config.AUTO_POSITION!r}",
                "write the position of the row in its place (10, 20, …), "
                f"{config.AUTO_POSITION!r} to order it by the alphabet, "
                "or leave it empty and run: python huli.py normalize",
            )


def check_nosuf(entries: Sequence[Entry], path: str) -> Iterable[Issue]:
    """`nosuf` lists known suffixes, each with its leading '-'; an ending is no suffix."""
    for e in entries:
        for suffix in e.nosuf_list:
            if is_ending(suffix):
                yield Issue(
                    path,
                    e.line,
                    f"'nosuf' of {e.huli!r}: {suffix!r} is an ending, not a suffix",
                    "'nosuf' lists suffixes only: " + _suffix_names(),
                )
            elif suffix not in config.KNOWN_SUFFIXES:
                yield Issue(
                    path,
                    e.line,
                    f"'nosuf' of {e.huli!r}: unknown suffix {suffix!r}",
                    "known suffixes: " + _suffix_names(),
                )


def _suffix_names() -> str:
    return ", ".join(config.KNOWN_SUFFIXES)


def check_suffix_groups(entries: Sequence[Entry], path: str) -> Iterable[Issue]:
    """Every suffix row is a suffix of exactly one group of SUFFIX_GROUPS.

    The groups are the one list of the suffixes; a row describes one of
    them. A suffix of the groups that has no row yet is a to-do item
    (todo.suffix_rows), not an error.
    """
    seen: set[str] = set()
    for e in entries:
        if not e.is_suffix or e.form in seen or not _is_words(e.form[1:]):
            continue  # check_letters reports a malformed suffix
        seen.add(e.form)
        groups = [name for name, group in config.SUFFIX_GROUPS.items() if e.form in group]
        if len(groups) == 1:
            continue
        if is_ending(e.form):
            message = f"{e.huli!r} is an ending, not a suffix: it has no row"
            hint = "delete the row; ENDINGS in config.py lists the endings"
        elif groups:
            message = f"suffix {e.huli!r} is in several groups: " + ", ".join(groups)
            hint = "keep it in one group of SUFFIX_GROUPS in config.py"
        else:
            message = f"suffix {e.huli!r} is in no group"
            hint = (
                "add it to a group of SUFFIX_GROUPS in config.py (section 11d), or delete the row"
            )
        yield Issue(path, e.line, message, hint)


def check_note(entries: Sequence[Entry], path: str) -> Iterable[Issue]:
    """Every `**word**` of a note is a form of the dictionary or a known suffix."""
    forms = {e.form for e in entries} | set(config.KNOWN_SUFFIXES)
    for e in entries:
        for token in inline_tokens(e.note):
            if token.kind == BOLD and form_key(token.text) not in forms:
                yield Issue(
                    path,
                    e.line,
                    f"note of {e.huli!r}: **{token.text}** is not a form in the dictionary",
                    "bold marks a Huli word with a card; add the word or remove the bold",
                )


def check_empty_from(entries: Sequence[Entry], path: str) -> Iterable[Issue]:
    """Every form has a `from`: a formula, or the form itself if it is not derived.

    A form that is a dictionary form plus known suffixes (dubatai = duba +
    -tai) is told with its formulas, so that the author writes one of them
    or, if the likeness is accidental, the form itself. Endings are not
    offered: the rule of 11d is about suffixes, and almost any word ends in
    some vowel; an ordinal number gets its formula (`du + -a`) on purpose.
    """
    forms = {e.form for e in entries}
    decided = {e.form for e in entries if e.from_}
    seen: set[str] = set()
    for e in entries:
        if not e.huli or e.form in seen or e.form in decided:
            continue
        seen.add(e.form)
        found = suffix_formulas(e.form, forms, config.KNOWN_SUFFIXES) if _is_word(e.huli) else []
        if found:
            yield Issue(
                path,
                e.line,
                f"{e.huli!r} is {' or '.join(repr(str(f)) for f in found)}, but 'from' is empty",
                f"write the formula in 'from', or the form itself ({e.huli!r}) "
                "if the likeness is accidental and the word is not derived",
            )
        else:
            yield Issue(
                path,
                e.line,
                f"'from' of {e.huli!r} is empty",
                f"write the form itself ({e.huli!r}) if the word is not derived by a rule, "
                "or its formula, e.g. 'stul + -kano'",
            )


def check_from(entries: Sequence[Entry], path: str) -> Iterable[Issue]:
    """`from` is the form itself or a formula of an existing word, known suffixes and an ending.

    A formula spells the form and makes one step; an ending comes only last;
    links have no cycles. The form itself ends a chain of links and is no cycle.
    """
    forms = {e.form for e in entries}
    first_line: dict[str, int] = {}
    for e in entries:
        if not e.from_ or e.form in first_line:
            continue
        first_line[e.form] = e.line
        for problem in _formula_problems(e, forms):
            yield Issue(path, e.line, f"'from' of {e.huli!r}: {problem[0]}", problem[1])

    for group in cycles(formulas(entries)):
        yield Issue(
            path,
            first_line.get(group[0], 0),
            "'from' links form a cycle: " + " <- ".join([*group, group[0]]),
            "a word cannot derive from itself, even in several steps; "
            "a word that is not derived has the form itself in 'from'",
        )


def _formula_problems(e: Entry, forms: set[str]) -> Iterator[tuple[str, str]]:
    """(message, hint) for each problem of a row's non-empty `from`."""
    if is_self(e.from_, e.huli):
        return
    itself = f"write the form itself ({e.huli!r})"
    if e.is_multiword or e.is_suffix:
        kind = "a form of several words" if e.is_multiword else "a suffix row"
        yield f"{kind} is not derived by a rule, but 'from' is {e.from_!r}", itself
        return
    if e.from_ == "-":
        yield "'-' is no longer used", itself + " if the word is not derived by a rule"
        return
    try:
        formula = parse_formula(e.from_)
    except FormulaError as error:
        yield (
            str(error),
            f"e.g. 'stul + -kano'; {itself} if the word is not derived by a rule "
            "and tell other origins in 'note'",
        )
        return
    if formula.base not in forms:
        yield f"{formula.base!r} is not a form in the dictionary", "add the word or fix the formula"
    last = len(formula.affixes) - 1
    for number, affix in enumerate(formula.affixes):
        if is_ending(affix):
            if number != last:
                yield (
                    f"the ending {affix!r} is not the last part",
                    "an ending ends the word; no suffix follows it",
                )
        elif affix not in config.KNOWN_SUFFIXES:
            yield (
                f"unknown suffix {affix!r}",
                f"known suffixes: {_suffix_names()}; endings: {', '.join(config.ENDINGS)}",
            )
    if step := _shorter_step(formula, forms):
        yield (
            f"{step[0]!r} is in the dictionary; write one step: {step[1]!r}",
            "a formula is one derivation step from the nearest existing word",
        )
    if formula.spelled() != e.form:
        yield (
            f"{str(formula)!r} spells {formula.spelled()!r}, not {e.form!r}",
            "the word and the suffixes joined must give the form",
        )


def _shorter_step(formula: Formula, forms: set[str]) -> tuple[str, str] | None:
    """(intermediate form, one-step formula) if a multi-suffix formula skips an existing form."""
    affixes = formula.affixes
    for count in range(len(affixes) - 1, 0, -1):
        middle = Formula((formula.base, *affixes[:count])).spelled()
        if middle in forms:
            return middle, str(Formula((middle, *affixes[count:])))
    return None


def check_duplicates(entries: Sequence[Entry], path: str) -> Iterable[Issue]:
    """No two rows share `huli` (case-insensitive), `place` and `uk`."""
    first: dict[tuple[str, str, str], int] = {}
    for e in entries:
        key = (e.form, e.place, e.uk)
        if key in first:
            yield Issue(
                path,
                e.line,
                f"duplicate of line {first[key]}: {e.huli!r} in place {e.place!r}",
                "delete one of the rows",
            )
        else:
            first[key] = e.line


def check_shared_columns(entries: Sequence[Entry], path: str) -> Iterable[Issue]:
    """Rows of one form agree on `stress` and `from`.

    `from` is compared ignoring case: rows `Huli` and `huli` each have
    the form itself.
    """
    for column in SHARED_COLUMNS:
        by_form: dict[str, list[Entry]] = defaultdict(list)
        for e in entries:
            if e.value(column):
                by_form[e.form].append(e)
        for rows in by_form.values():
            fold = column == "from"
            if len({e.value(column).casefold() if fold else e.value(column) for e in rows}) > 1:
                found = ", ".join(f"{e.value(column)!r} (line {e.line})" for e in rows)
                yield Issue(
                    path,
                    rows[0].line,
                    f"{rows[0].huli!r} has different {column!r} values: {found}",
                    f"all rows of one form need the same {column!r}; keep one value",
                )


CHECKS: tuple[Check, ...] = (
    check_required,
    check_known_values,
    check_letters,
    check_onsets,
    check_stress_format,
    check_stress_rules,
    check_duplicates,
    check_position,
    check_nosuf,
    check_suffix_groups,
    check_note,
    check_from,
    check_empty_from,
    check_shared_columns,
)
