"""The `from` column: formulas of one derivation step and the links they form (pure).

A formula is a word of the dictionary followed by one or more suffixes,
each with a leading '-', joined with " + ": `stul + -kano` -> stulkano. The
last part may be an ending instead (config.ENDINGS): `du + -a` -> dua. Only
derivation by a rule (a suffix or an ending) has a formula; anything else is
told in the `note` column.

A word that is not derived by a rule (a root word, a fixed phrase, a
suffix row) has its own form in `from`, so every chain of `from` values ends
at a form that refers to itself. An empty value is an error of the dictionary.
"""

from collections.abc import Collection, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from typing import Self

from . import config
from .model import Entry


@dataclass(frozen=True)
class Formula:
    """A parsed `from` value: the base word and its affixes."""

    parts: tuple[str, ...]

    @property
    def base(self) -> str:
        """The word the form is derived from, lowercase."""
        return self.parts[0].casefold()

    @property
    def affixes(self) -> tuple[str, ...]:
        """The parts after the word, lowercase, with their leading '-': suffixes and endings.

        Which of them are suffixes and which endings is config's business
        (KNOWN_SUFFIXES, ENDINGS); a valid formula has an ending only last.
        """
        return tuple(p.casefold() for p in self.parts[1:])

    def spelled(self) -> str:
        """The form the formula spells: the word and the affix letters joined."""
        letters = [s.removeprefix(config.SUFFIX_MARK) for s in self.affixes]
        return "".join([self.base, *letters])

    def __str__(self) -> str:
        return config.FORMULA_JOIN.join(self.parts)


class FormulaError(ValueError):
    """A `from` value that is not a well-formed formula."""


def is_formula(value: str) -> bool:
    """True if a `from` value is written as a formula (has a '+'), well-formed or not.

    A form never contains '+', so neither the form itself nor an empty value is a formula.
    """
    return "+" in value


def is_self(value: str, form: str) -> bool:
    """True if a `from` value is the form itself, ignoring case: the word is not derived."""
    return bool(value) and value.casefold() == form.casefold()


def canonical_formula(value: str) -> str:
    """Spacing of a formula made canonical (`stul+-kano` -> `stul + -kano`).

    Values that are not formulas, or have an empty part, are returned as is.
    """
    if not is_formula(value):
        return value
    parts = [p.strip() for p in value.split("+")]
    return config.FORMULA_JOIN.join(parts) if all(parts) else value


def parse_formula(value: str) -> Formula:
    """Parse a formula; raises FormulaError with a readable reason."""
    parts = tuple(value.split(config.FORMULA_JOIN))
    if len(parts) < 2:
        raise FormulaError("a formula has at least two parts joined by ' + '")
    for part in parts:
        letters = part.removeprefix(config.SUFFIX_MARK).casefold()
        if not letters or any(ch not in config.ALPHABET for ch in letters):
            raise FormulaError(f"part {part!r} is not a word or a '-suffix'")
    if _is_affix(parts[0]):
        raise FormulaError("a formula starts with a word")
    if not all(_is_affix(p) for p in parts[1:]):
        raise FormulaError("a formula is one word followed by suffixes")
    return Formula(parts)


def is_ending(part: str) -> bool:
    """True for a formula part that is an ending (`-a`), not a suffix."""
    return part.casefold() in config.ENDINGS


def is_word(form: str) -> bool:
    """True for a single word of Huli letters: not a phrase, not a suffix."""
    return bool(form) and all(ch in config.ALPHABET for ch in form.casefold())


def likely_formulas(form: str, forms: Iterable[str]) -> list[Formula]:
    """The formulas a form looks made by: a word of `forms` and known suffixes.

    The likeness may be accidental, so a human decides. Phrases and suffix
    rows are not derived by a rule and give none.
    """
    if not is_word(form):
        return []
    return suffix_formulas(form.casefold(), forms, config.KNOWN_SUFFIXES)


def suffix_formulas(form: str, forms: Iterable[str], suffixes: Iterable[str]) -> list[Formula]:
    """One-step formulas `word + -suffix ...` that spell `form`, nearest existing word first.

    Suffixes are peeled from the end; the first remainder that is a form
    ends the search on that branch, so no formula skips an existing form.
    """
    known = set(forms)
    ordered: Sequence[str] = sorted(set(suffixes))
    found: list[Formula] = []
    stack: list[tuple[str, tuple[str, ...]]] = [(form, ())]
    while stack:
        rest, peeled = stack.pop()
        for suffix in ordered:
            letters = suffix.removeprefix(config.SUFFIX_MARK)
            stem = rest.removesuffix(letters)
            if stem == rest or not stem:
                continue
            chain = (suffix, *peeled)
            if stem in known and stem != form:
                found.append(Formula((stem, *chain)))
            else:
                stack.append((stem, chain))
    return sorted(found, key=lambda f: (len(f.parts), str(f)))


def shorter_step(formula: Formula, forms: Collection[str]) -> Formula | None:
    """The formula from the nearest word of `forms` that this one skips, None if it skips none.

    With `komotai` in the dictionary `komo + -tai + -sta` is `komotai + -sta`.
    """
    affixes = formula.affixes
    for count in range(len(affixes) - 1, 0, -1):
        middle = Formula((formula.base, *affixes[:count])).spelled()
        if middle in forms:
            return Formula((middle, *affixes[count:]))
    return None


def formulas(entries: Iterable[Entry]) -> dict[str, Formula]:
    """Form -> its formula, for the rows whose `from` parses; the first row of a form wins."""
    result: dict[str, Formula] = {}
    for e in entries:
        if e.form in result or not is_formula(e.from_):
            continue
        try:
            result[e.form] = parse_formula(e.from_)
        except FormulaError:
            continue
    return result


def cycles(links: Mapping[str, Formula]) -> list[list[str]]:
    """Groups of forms that derive from each other, each in link order (Tarjan's SCC)."""
    index: dict[str, int] = {}
    low: dict[str, int] = {}
    stack: list[str] = []
    on_stack: set[str] = set()
    found: list[list[str]] = []

    def visit(form: str) -> None:
        index[form] = low[form] = len(index)
        stack.append(form)
        on_stack.add(form)
        parents = (links[form].base,) if form in links else ()
        for parent in parents:
            if parent not in index:
                visit(parent)
                low[form] = min(low[form], low[parent])
            elif parent in on_stack:
                low[form] = min(low[form], index[parent])
        if low[form] == index[form]:
            group = []
            while True:
                member = stack.pop()
                on_stack.discard(member)
                group.append(member)
                if member == form:
                    break
            if len(group) > 1 or form in parents:
                found.append(group[::-1])

    for form in links:
        if form not in index:
            visit(form)
    return found


@dataclass(frozen=True)
class Derivations:
    """Derivation links between forms, for questions about roots and families.

    Forms are compared ignoring case and returned lowercase.
    """

    links: Mapping[str, Formula]

    @classmethod
    def from_entries(cls, entries: Iterable[Entry]) -> Self:
        """Links from the rows whose `from` is a well-formed formula."""
        return cls(formulas(entries))

    def roots(self, form: str) -> tuple[str, ...]:
        """The form that `form` comes from in any number of steps and that is not derived.

        A form that is not derived is its own root. A tuple, so that a cycle
        of links (an error of the dictionary) gives no root instead of hanging.
        """
        result: list[str] = []
        for root in self._walk_up(form.casefold(), set()):
            if root not in result:
                result.append(root)
        return tuple(result)

    def family(self, form: str) -> tuple[str, ...]:
        """Every form derived from `form` in one or more steps, nearest first."""
        start = form.casefold()
        children: dict[str, list[str]] = {}
        for derived, formula in self.links.items():
            children.setdefault(formula.base, []).append(derived)
        seen = {start}
        result: list[str] = []
        level = [start]
        while level:
            following = []
            for parent in level:
                for child in children.get(parent, []):
                    if child not in seen:
                        seen.add(child)
                        following.append(child)
            result += following
            level = following
        return tuple(result)

    def depth(self, form: str) -> int:
        """Derivation steps from a form not made by a rule: the affixes of each formula, summed.

        `iritai` (`iri + -tai`) is 1, `iritaista` (`iritai + -sta`) is 2; a
        form that is not derived, or not known, is 0. A cycle of links (an
        error of the dictionary) stops the count where it closes. This is
        derivationDepths of site/js/search.js for a single word.
        """
        steps = 0
        seen: set[str] = set()
        current = form.casefold()
        while current not in seen and (formula := self.links.get(current)) is not None:
            seen.add(current)
            steps += len(formula.affixes)
            current = formula.base
        return steps

    def with_suffix(self, suffix: str) -> tuple[str, ...]:
        """Forms whose formula uses `suffix` (with or without the leading '-')."""
        wanted = config.SUFFIX_MARK + suffix.casefold().removeprefix(config.SUFFIX_MARK)
        return tuple(form for form, f in self.links.items() if wanted in f.affixes)

    def _walk_up(self, form: str, seen: set[str]) -> Iterator[str]:
        if form in seen:
            return
        seen.add(form)
        formula = self.links.get(form)
        if formula is None:
            yield form
            return
        yield from self._walk_up(formula.base, seen)


def _is_affix(part: str) -> bool:
    return part.startswith(config.SUFFIX_MARK)
