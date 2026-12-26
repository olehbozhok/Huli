import unittest

from huli_dict.edit import (
    EditError,
    LooksDerivedError,
    PlaceRequiredError,
    new_row,
    place_after,
    remove_rows,
)
from huli_dict.model import Entry
from huli_dict.normalize import normalize

KOMO = Entry("komo", "8", "їсти", stress="kOmo", from_="komo", n="-", pos="дієслово", line=2)
KURA = Entry("kura", "11", "життя", from_="kura", n="10", line=3)
NARO = Entry("naro", "11", "настрій", from_="naro", n="20", line=4)
STUL = Entry("stul", "11", "сидіння", from_="stul", n="21", line=5)
STULPIN = Entry("stulpin", "11", "слід", from_="stul + -pin", n="-", line=6)
ROWS = (KOMO, KURA, NARO, STUL, STULPIN)


class NewRowTest(unittest.TestCase):
    def test_a_formula_gives_the_form_and_the_defaults_of_its_last_affix(self) -> None:
        states, noun, nouns = "Стани й прикметники", "іменник", "Іменники"
        for word, form, from_, place, pos, theme, n in (
            ("komo+-tai", "komotai", "komo + -tai", "11c", "стан", states, "-"),
            (" komo  +-kano", "komokano", "komo + -kano", "11", noun, nouns, "-"),
            (
                "komo + -tai+ -pin",
                "komotaipin",
                "komo + -tai + -pin",
                "11",
                "іменник",
                "Іменники",
                "-",
            ),
            ("komo + -sta", "komosta", "komo + -sta", "11e", "стан", states, "-"),
            ("du+-a", "dua", "du + -a", "10a.text", "число", "Числа", ""),
        ):
            with self.subTest(word=word):
                row = new_row(ROWS, word, {"uk": "слово"})
                expected = Entry(form, place, "слово", from_=from_, pos=pos, theme=theme, n=n)
                self.assertEqual(row, expected)
                self.assertEqual(row.line, 0)

    def test_a_form_gets_the_defaults_of_its_place(self) -> None:
        self.assertEqual(
            new_row(ROWS, "saka", {"uk": "жартувати", "place": "8"}),
            Entry("saka", "8", "жартувати", from_="saka", n="-", pos="дієслово", theme="Дієслова"),
        )
        self.assertEqual(
            new_row(ROWS, "Hou  Aro", {"uk": "свято", "place": "9.text"}),
            Entry("Hou Aro", "9.text", "свято", from_="Hou Aro"),
        )

    def test_given_columns_win_even_when_empty(self) -> None:
        given = {"uk": "x", "place": "11f", "theme": "", "n": "", "pos": "стан", "note": "чому"}
        self.assertEqual(
            new_row(ROWS, "komo + -pin", given),
            Entry("komopin", "11f", "x", from_="komo + -pin", pos="стан", note="чому"),
        )

    def test_malformed_formulas(self) -> None:
        for word in ("komo+", "+-tai", "komo+tai", "-tai + -pin", "komo + -xyz"):
            with self.subTest(word=word), self.assertRaises(EditError) as caught:
                new_row(ROWS, word, {"uk": "x"})
            self.assertTrue(caught.exception.hint)

    def test_a_form_that_looks_derived_needs_a_decision(self) -> None:
        given = {"uk": "x", "place": "11"}
        with self.assertRaises(LooksDerivedError) as caught:
            new_row(ROWS, "Komotai", given)
        self.assertEqual([str(f) for f in caught.exception.formulas], ["komo + -tai"])
        self.assertEqual(new_row(ROWS, "komotai", given, underived=True).from_, "komotai")
        self.assertEqual(new_row(ROWS, "hinpin", given).from_, "hinpin")
        self.assertEqual(new_row(ROWS, "komo komotai", given).from_, "komo komotai")

    def test_a_form_needs_a_place_unless_it_looks_derived(self) -> None:
        with self.assertRaises(PlaceRequiredError):
            new_row(ROWS, "saka", {"uk": "x"})
        with self.assertRaises(LooksDerivedError):
            new_row(ROWS, "komotai", {"uk": "x"})

    def test_from_of_a_known_form_is_left_to_its_rows(self) -> None:
        row = new_row(ROWS, "Stulpin", {"uk": "x", "place": "11f"})
        self.assertEqual(row.from_, "")
        added = next(e for e in normalize([*ROWS, row]) if not e.line)
        self.assertEqual(added.from_, "stul + -pin")


class PlaceAfterTest(unittest.TestCase):
    def order(self, after: str) -> list[tuple[str, str]]:
        """(form, n) of the numbered rows of place 11 with a new row put after a form."""
        row = place_after(ROWS, Entry("anu", "11", "x", from_="anu"), after)
        rows = [e for e in normalize([*ROWS, row]) if e.place == "11" and e.position]
        return [(e.huli, e.n) for e in sorted(rows, key=lambda e: e.position or 0)]

    def test_a_free_number_is_taken(self) -> None:
        self.assertEqual(
            self.order("Kura"), [("kura", "10"), ("anu", "15"), ("naro", "20"), ("stul", "21")]
        )

    def test_without_a_free_number_the_place_is_renumbered(self) -> None:
        self.assertEqual(
            self.order("naro"), [("kura", "10"), ("naro", "20"), ("anu", "30"), ("stul", "40")]
        )

    def test_after_the_last_row(self) -> None:
        self.assertEqual(self.order("stul")[2:], [("stul", "21"), ("anu", "30")])

    def test_errors(self) -> None:
        row = Entry("anu", "11", "x")
        for form, message, hint in (
            ("komo", "has no row in place '11'", "it is in: 8"),
            ("zzz", "has no row in place '11'", "not in the dictionary"),
            ("stulpin", "ordered by the alphabet", "leave --after out"),
        ):
            with self.subTest(form=form), self.assertRaises(EditError) as caught:
                place_after(ROWS, row, form)
            self.assertIn(message, caught.exception.message)
            self.assertIn(hint, caught.exception.hint)


NARO_VERB = Entry("naro", "8", "мати настрій", from_="naro", n="-", line=7)
STULPINSTA = Entry("stulpinsta", "11e", "x", from_="stulpin + -sta", n="-", line=8)
ALL_ROWS = (*ROWS, NARO_VERB, STULPINSTA)


class RemoveRowsTest(unittest.TestCase):
    def test_the_only_row(self) -> None:
        removal = remove_rows(ALL_ROWS, " Kura")
        self.assertEqual(removal.removed, (KURA,))
        self.assertEqual(len(removal.left), len(ALL_ROWS) - 1)
        self.assertEqual(removal.gone, {"kura"})

    def test_several_rows_need_a_choice(self) -> None:
        with self.assertRaises(EditError) as caught:
            remove_rows(ALL_ROWS, "naro")
        self.assertIn("place 11: настрій", caught.exception.hint)
        self.assertIn("place 8: мати настрій", caught.exception.hint)
        one = remove_rows(ALL_ROWS, "naro", place="8")
        self.assertEqual((one.removed, one.gone), ((NARO_VERB,), frozenset()))
        both = remove_rows(ALL_ROWS, "naro", every_row=True)
        self.assertEqual((both.removed, both.gone), ((NARO, NARO_VERB), {"naro"}))

    def test_derived_words(self) -> None:
        with self.assertRaises(EditError) as caught:
            remove_rows(ALL_ROWS, "stul")
        self.assertIn("--with-derived", caught.exception.hint)
        self.assertIn("stulpin = stul + -pin: слід", caught.exception.hint)
        self.assertIn("stulpinsta = stulpin + -sta: x", caught.exception.hint)
        removal = remove_rows(ALL_ROWS, "stul", with_derived=True)
        self.assertEqual(removal.removed, (STUL, STULPIN, STULPINSTA))
        self.assertEqual(removal.gone, {"stul", "stulpin", "stulpinsta"})

    def test_derived_words_stay_while_the_form_has_a_row(self) -> None:
        verb = Entry("stul", "8", "сидіти", from_="stul", n="-", line=9)
        for derived in (False, True):
            removal = remove_rows((*ALL_ROWS, verb), "stul", place="11", with_derived=derived)
            self.assertEqual((removal.removed, removal.gone), ((STUL,), frozenset()))

    def test_errors(self) -> None:
        for form, place, message in (
            ("zzz", None, "not in the dictionary"),
            ("kura", "8", "no row in place '8'"),
            ("-pin", None, "not a word"),
        ):
            with self.subTest(form=form), self.assertRaises(EditError) as caught:
                remove_rows(ALL_ROWS, form, place=place)
            self.assertIn(message, caught.exception.message)


if __name__ == "__main__":
    unittest.main()
