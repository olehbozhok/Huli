"""Syllables, stress and IPA of Huli words (pure).

A word is spelled in Huli letters. A stressed word (the `stress` column) is
the same word with its stressed vowel in uppercase, e.g. `nAro`.
"""

from collections.abc import Container

from . import config
from .derivation import FormulaError, is_formula, parse_formula


def syllable_count(word: str) -> int:
    """Number of syllables: every vowel is a syllable of its own (dau = da-u)."""
    return sum(ch in config.VOWELS for ch in word.casefold())


def stressed_index(stress: str) -> int | None:
    """Index of the stressed vowel in a stressed word, or None if no vowel is uppercase."""
    for index, ch in enumerate(stress):
        if ch.isupper() and ch.casefold() in config.VOWELS:
            return index
    return None


def mark_stress(word: str, index: int) -> str:
    """Spell `word` in lowercase with the vowel at `index` in uppercase."""
    word = word.casefold()
    if word[index] not in config.VOWELS:
        raise ValueError(f"{word!r}: letter {index} is not a vowel")
    return word[:index] + word[index].upper() + word[index + 1 :]


def rule_stress(word: str, forms: Container[str], derivation: str = "") -> str | None:
    """The stress given by a rule of pronunciation.md, or None if no single rule applies.

    Rules: the suffixes -tai, -sta, -pin and -nan are stressed (bomelasta ->
    bomelastA), even if the word has a doubled vowel (aaupin -> aaupIn);
    otherwise a doubled vowel is stressed on its second vowel (maa -> maA).
    Two doubled vowels give no rule.

    `derivation` is the word's `from` value and decides whether the word is
    suffixed: a formula ending in a stressed suffix says yes, any other
    formula or the word itself (not derived) says no. An empty `derivation`
    (a row whose `from` is not written yet, an error of the dictionary) is
    guessed: the word counts as suffixed if the rest of it is a form in
    `forms` (lowercase), so that normalize fills the stress the formula
    will give.
    """
    word = word.casefold()
    if " " in word or word.startswith(config.SUFFIX_MARK) or syllable_count(word) < 2:
        return None
    suffix_start = _stressed_suffix_start(word, forms, derivation)
    if suffix_start is not None:
        vowel = next(i for i in range(suffix_start, len(word)) if word[i] in config.VOWELS)
        return mark_stress(word, vowel)
    return doubled_vowel_stress(word)


def doubled_vowel_stress(word: str) -> str | None:
    """Stress by the doubled-vowel rule (maa -> maA); None unless exactly one vowel is doubled."""
    word = word.casefold()
    doubled = [
        i for i in range(1, len(word)) if word[i] in config.VOWELS and word[i - 1] == word[i]
    ]
    return mark_stress(word, doubled[0]) if len(doubled) == 1 else None


def _stressed_suffix_start(word: str, forms: Container[str], derivation: str) -> int | None:
    """Index where a stressed suffix of the lowercase `word` starts, or None."""
    if is_formula(derivation):
        try:
            formula = parse_formula(derivation)
        except FormulaError:
            return None
        last = formula.affixes[-1]
        if last not in config.STRESSED_SUFFIXES or formula.spelled() != word:
            return None
        return len(word) - len(last.removeprefix(config.SUFFIX_MARK))
    if derivation:
        return None
    for suffix in config.STRESSED_SUFFIXES:
        stem = word.removesuffix(suffix.removeprefix(config.SUFFIX_MARK))
        if stem != word and stem in forms:
            return len(stem)
    return None


def secondary_stress_indexes(word: str, primary: int) -> tuple[int, ...]:
    """Vowels with a secondary stress, given the index of the primary one.

    The second vowel of a doubled-vowel pair has a secondary stress when the
    primary stress is elsewhere (aaupIn -> the second a).
    """
    word = word.casefold()
    return tuple(
        i
        for i in range(1, len(word))
        if word[i] in config.VOWELS and word[i - 1] == word[i] and primary not in (i - 1, i)
    )


def reading(stress: str) -> str:
    """Latin reading of a stressed word: primary and secondary stressed vowels in uppercase.

    `aaupIn` reads `aAupIn`; a word without a marked stress reads as it is spelled.
    """
    primary = stressed_index(stress)
    if primary is None:
        return stress
    letters = list(stress)
    for index in secondary_stress_indexes(stress, primary):
        letters[index] = letters[index].upper()
    return "".join(letters)


def ipa(word: str) -> str:
    """IPA of one word, plain or stressed (`nAro`); stress marks precede stressed syllables.

    The primary stress comes from the uppercase vowel, secondary stresses
    from `secondary_stress_indexes`. Raises ValueError for a letter that has
    no sound yet.
    """
    marks: dict[int, str] = {}
    primary = stressed_index(word)
    if primary is not None:
        for vowel in secondary_stress_indexes(word, primary):
            marks[_syllable_start(word, vowel)] = config.SECONDARY_STRESS_MARK
        marks[_syllable_start(word, primary)] = config.STRESS_MARK
    sounds = []
    for position, ch in enumerate(word.casefold()):
        if ch not in config.IPA_LETTERS:
            raise ValueError(f"{word!r}: letter {ch!r} has no IPA yet")
        sounds.append(marks.get(position, "") + config.IPA_LETTERS[ch])
    return "".join(sounds)


def phrase_ipa(words: list[str]) -> str:
    """IPA of several words, plain or stressed, separated by spaces."""
    return " ".join(ipa(w) for w in words)


def _syllable_start(word: str, vowel: int) -> int:
    """Index of the first letter of the syllable whose vowel is at `vowel`.

    Of the consonants after the previous vowel, the longest run that ends
    before `vowel` and is an allowed onset cluster opens the syllable; without
    such a cluster only the last consonant does. At the start of the word
    every consonant before the vowel belongs to the syllable.
    """
    word = word.casefold()
    previous = max((i for i in range(vowel) if word[i] in config.VOWELS), default=None)
    if previous is None:
        return 0
    cluster = word[previous + 1 : vowel]
    for length in range(len(cluster), 1, -1):
        if cluster[-length:] in config.ONSET_CLUSTERS:
            return vowel - length
    return vowel - min(len(cluster), 1)
