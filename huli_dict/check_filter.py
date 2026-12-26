"""The filters of the `check` command: which findings to print (pure).

They narrow the to-do report and the lists of missing and skipped suffix
forms. What they leave out still counts: the caller counts errors before filtering.
"""

from collections.abc import Iterable
from dataclasses import dataclass, replace

from .derivation import Derivations
from .model import Entry
from .suffix_forms import MissingForms, SkippedForm
from .todo import KINDS, Todo

SUFFIX_FORM = "suffix-form"
"""The kind of the missing suffix forms, which are errors and not to-do items."""

SKIPPED_FORM = "skipped-form"
"""The kind of the suffix forms left out through `nosuf`, listed after the to-do items."""

FILTER_KINDS = (*KINDS, SUFFIX_FORM, SKIPPED_FORM)
"""The values of `check --kind`."""


@dataclass(frozen=True)
class CheckFilter:
    """Which findings to print; every condition that is set must hold (AND).

    `kinds`: only findings of these kinds (FILTER_KINDS). `forms`: only
    findings about these forms or the forms derived from them through `from`;
    to-do items not about a word are left out. `suffixes`: only missing or
    skipped forms with these suffixes. `max_depth`: only such forms whose base is at most
    this many derivation steps from a form not made by a rule
    (Derivations.depth). `suffixes` and `max_depth` speak of suffix
    forms, so they leave out every to-do item. Empty sets and None set no
    condition.
    """

    kinds: frozenset[str] = frozenset()
    forms: frozenset[str] = frozenset()
    suffixes: frozenset[str] = frozenset()
    max_depth: int | None = None

    @property
    def active(self) -> bool:
        """True when any condition is set."""
        return bool(self.kinds or self.forms or self._only_suffix_forms)

    @property
    def _only_suffix_forms(self) -> bool:
        return bool(self.suffixes) or self.max_depth is not None

    def unknown_forms(self, entries: Iterable[Entry]) -> list[str]:
        """The forms of the filter that are not in the dictionary, sorted."""
        known = {e.form for e in entries}
        return sorted(self.forms - known)

    def todos(self, todos: Iterable[Todo], derivations: Derivations) -> list[Todo]:
        """The to-do items that meet every condition, in their order."""
        if self._only_suffix_forms:
            return []
        family = self._family(derivations)
        return [t for t in todos if self._allows(t.kind, t.form, family)]

    def missing_forms(
        self, missing: Iterable[MissingForms], derivations: Derivations
    ) -> list[MissingForms]:
        """The missing forms that meet every condition; a base left with none is dropped."""
        family = self._family(derivations)
        shown = []
        for m in missing:
            if not self._allows(SUFFIX_FORM, m.base, family):
                continue
            if self.max_depth is not None and derivations.depth(m.base) > self.max_depth:
                continue
            suffixes = tuple(s for s in m.suffixes if not self.suffixes or s in self.suffixes)
            if suffixes:
                shown.append(replace(m, suffixes=suffixes))
        return shown

    def skipped_forms(
        self, skipped: Iterable[SkippedForm], derivations: Derivations
    ) -> list[SkippedForm]:
        """The forms left out through `nosuf` that meet every condition, in their order."""
        family = self._family(derivations)
        return [
            s
            for s in skipped
            if self._allows(SKIPPED_FORM, s.base, family)
            and (not self.suffixes or s.suffix in self.suffixes)
            and (self.max_depth is None or derivations.depth(s.base) <= self.max_depth)
        ]

    def _family(self, derivations: Derivations) -> set[str]:
        return {f for form in self.forms for f in (form, *derivations.family(form))}

    def _allows(self, kind: str, form: str, family: set[str]) -> bool:
        """True when `kinds` and `forms` let a finding of this kind about this form through."""
        return (not self.kinds or kind in self.kinds) and (not self.forms or form in family)
