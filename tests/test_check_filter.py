import unittest

from huli_dict.check_filter import SKIPPED_FORM, SUFFIX_FORM, CheckFilter
from huli_dict.derivation import Derivations
from huli_dict.model import Entry
from huli_dict.suffix_forms import missing_forms, skipped_forms
from huli_dict.todo import CYRILLIC_READING, NO_POS, SUFFIX_ROW, Todo


def word(huli: str, line: int, pos: str, nosuf: str = "", from_: str = "") -> Entry:
    return Entry(huli, "8", "слово", line=line, pos=pos, nosuf=nosuf, from_=from_ or huli)


class CheckFilterTest(unittest.TestCase):
    def setUp(self) -> None:
        self.entries = [
            word("komo", 2, "дієслово", nosuf="-nan"),
            word("komotai", 3, "стан", from_="komo + -tai"),
            word("komotaista", 4, "стан", from_="komotai + -sta"),
            word("stul", 5, "дієслово", nosuf="-kano -nan"),
            word("tute", 6, ""),
        ]
        self.derivations = Derivations.from_entries(self.entries)
        self.missing = missing_forms(self.entries)
        self.items = [
            Todo(NO_POS, "dictionary.tsv", 6, "tute", form="tute"),
            Todo(CYRILLIC_READING, "pronunciation.md", 9, "«мі»", "mi"),
            Todo(SUFFIX_ROW, "dictionary.tsv", 0, "-pin (Річ)"),
        ]

    def todos(self, check_filter: CheckFilter) -> list[str]:
        return [t.kind for t in check_filter.todos(self.items, self.derivations)]

    def forms(self, check_filter: CheckFilter) -> list[tuple[str, ...]]:
        return [m.forms for m in check_filter.missing_forms(self.missing, self.derivations)]

    def test_no_condition_keeps_everything(self) -> None:
        nothing = CheckFilter()
        self.assertFalse(nothing.active)
        self.assertEqual(nothing.todos(self.items, self.derivations), self.items)
        self.assertEqual(nothing.missing_forms(self.missing, self.derivations), self.missing)

    def test_kinds(self) -> None:
        todo_kinds = CheckFilter(kinds=frozenset({NO_POS, SUFFIX_ROW}))
        self.assertEqual(self.todos(todo_kinds), [NO_POS, SUFFIX_ROW])
        self.assertEqual(self.forms(todo_kinds), [])
        suffix_forms = CheckFilter(kinds=frozenset({SUFFIX_FORM}))
        self.assertEqual(self.todos(suffix_forms), [])
        self.assertEqual(len(self.forms(suffix_forms)), len(self.missing))

    def test_word_takes_the_words_derived_from_it(self) -> None:
        komo = CheckFilter(forms=frozenset({"komo"}))
        self.assertEqual(self.todos(komo), [])
        self.assertEqual(
            self.forms(komo), [("komokano", "komopin"), ("komotaipin",), ("komotaistapin",)]
        )
        two = CheckFilter(forms=frozenset({"komotaista", "tute"}))
        self.assertEqual(self.todos(two), [NO_POS])
        self.assertEqual(self.forms(two), [("komotaistapin",)])

    def test_suffix_and_depth_keep_only_missing_suffix_forms(self) -> None:
        pin = CheckFilter(suffixes=frozenset({"-pin"}))
        self.assertEqual(self.todos(pin), [])
        self.assertEqual(
            self.forms(pin), [("komopin",), ("komotaipin",), ("komotaistapin",), ("stulpin",)]
        )
        roots = CheckFilter(max_depth=0)
        self.assertTrue(roots.active)
        self.assertEqual(self.todos(roots), [])
        self.assertEqual(self.forms(roots), [("komokano", "komopin"), ("stultai", "stulpin")])

    def test_skipped_forms(self) -> None:
        skipped = skipped_forms(self.entries)

        def forms(check_filter: CheckFilter) -> list[str]:
            return [s.form for s in check_filter.skipped_forms(skipped, self.derivations)]

        self.assertEqual(forms(CheckFilter()), ["komonan", "stulkano", "stulnan"])
        self.assertEqual(forms(CheckFilter(kinds=frozenset({SKIPPED_FORM}))), forms(CheckFilter()))
        self.assertEqual(forms(CheckFilter(kinds=frozenset({SUFFIX_FORM}))), [])
        self.assertEqual(forms(CheckFilter(forms=frozenset({"stul"}))), ["stulkano", "stulnan"])
        self.assertEqual(
            forms(CheckFilter(suffixes=frozenset({"-nan"}), max_depth=0)), ["komonan", "stulnan"]
        )

    def test_conditions_combine(self) -> None:
        both = CheckFilter(forms=frozenset({"komo"}), suffixes=frozenset({"-pin"}), max_depth=1)
        self.assertEqual(self.forms(both), [("komopin",), ("komotaipin",)])

    def test_unknown_forms(self) -> None:
        check_filter = CheckFilter(forms=frozenset({"komo", "zzz", "aaa"}))
        self.assertEqual(check_filter.unknown_forms(self.entries), ["aaa", "zzz"])


if __name__ == "__main__":
    unittest.main()
