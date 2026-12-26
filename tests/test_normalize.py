import unittest

from huli_dict.model import Entry
from huli_dict.normalize import (
    clean_field,
    document_order,
    normalize,
    theme_order,
    unquote_meaning,
)


class CleanFieldTest(unittest.TestCase):
    def test_spaces(self) -> None:
        self.assertEqual(clean_field("  kee   loko \u00a0"), "kee loko")

    def test_nfc(self) -> None:
        decomposed = "\u0438\u0306"  # Cyrillic i + combining breve
        self.assertEqual(clean_field(decomposed), "\u0439")

    def test_apostrophes(self) -> None:
        self.assertEqual(clean_field("ім\u2019я, з\u02bcєднувати"), "ім'я, з'єднувати")


class UnquoteMeaningTest(unittest.TestCase):
    def test_whole_meaning_in_quotes(self) -> None:
        self.assertEqual(unquote_meaning("«іноді»"), "іноді")
        self.assertEqual(unquote_meaning("«додатково, на додачу»"), "додатково, на додачу")
        self.assertEqual(unquote_meaning("«ще / досі»"), "ще / досі")

    def test_several_quoted_pieces(self) -> None:
        self.assertEqual(unquote_meaning("«що», «щоб»"), "що; щоб")

    def test_inner_quotes_stay(self) -> None:
        for value in (
            "стала назва свята «Новий рік»",
            "питальне слово «як?»",
            "«що», щоб",
            "«a «b» c»",
            "«»",
        ):
            with self.subTest(value=value):
                self.assertEqual(unquote_meaning(value), value)


class NormalizeTest(unittest.TestCase):
    def test_cleans_every_column(self) -> None:
        entry = Entry(
            " naro ", " 8", "мати  настрій", " nAro", "Дієслова ", " naro ",
            n=" 010", pos=" дієслово ", nosuf=" -Kano  -tai -kano", note=" див.  **naro** ",
        )  # fmt: skip
        self.assertEqual(
            normalize([entry]),
            (
                Entry(
                    "naro", "8", "мати настрій", "nAro", "Дієслова", "naro",
                    n="10", pos="дієслово", nosuf="-kano -tai", note="див. **naro**",
                ),
            ),
        )  # fmt: skip

    def test_sorts_by_form_then_place_then_n(self) -> None:
        rows = [
            Entry("naro", "11", "настрій", n="10"),
            Entry("Mi", "2", "я", n="20"),
            Entry("gova", "11", "голова", n="20"),
            Entry("naro", "8", "мати настрій", n="10"),
            Entry("x", "99", "?", n="10"),
            Entry("kee loko", "7", "де?", n="20"),
            Entry("keeloko", "7", "?", n="30"),
            Entry("kee", "7", "що?", n="10"),
            Entry("lin", "2", "b", n="30"),
            Entry("lin", "2", "a", n="10"),
        ]
        self.assertEqual(
            [(e.huli, e.place, e.n) for e in normalize(rows)],
            [
                ("gova", "11", "20"),
                ("kee", "7", "10"),
                ("kee loko", "7", "20"),
                ("keeloko", "7", "30"),
                ("lin", "2", "10"),
                ("lin", "2", "30"),
                ("Mi", "2", "20"),
                ("naro", "8", "10"),
                ("naro", "11", "10"),
                ("x", "99", "10"),
            ],
        )

    def test_empty_n_goes_to_the_end_of_its_place(self) -> None:
        rows = [
            Entry("tu", "2", "ти"),
            Entry("mi", "2", "я", n="10"),
            Entry("san", "2", "він", n="25"),
            Entry("lin", "2", "людина"),
            Entry("naro", "8", "мати настрій"),
        ]
        numbers = {e.huli: e.n for e in normalize(rows)}
        self.assertEqual(numbers, {"mi": "10", "san": "25", "tu": "30", "lin": "40", "naro": "10"})

    def test_existing_numbers_are_kept(self) -> None:
        rows = [Entry("mi", "2", "я", n="10"), Entry("tu", "2", "ти", n="15")]
        self.assertEqual([e.n for e in normalize(rows)], ["10", "15"])

    def test_shared_number_renumbers_the_place(self) -> None:
        # No free number between 10 and 11: the new row took 11 as well.
        rows = [
            Entry("mi", "2", "я", n="10"),
            Entry("tu", "2", "ти", n="11"),
            Entry("lin", "2", "людина", n="11"),
            Entry("san", "2", "він", n="12"),
            Entry("naro", "8", "мати настрій", n="7"),
        ]
        numbers = {e.huli: e.n for e in normalize(rows)}
        self.assertEqual(numbers, {"mi": "10", "tu": "20", "lin": "30", "san": "40", "naro": "7"})

    def test_place_with_an_invalid_n_is_not_numbered(self) -> None:
        rows = [Entry("mi", "2", "я", n="x"), Entry("tu", "2", "ти")]
        self.assertEqual([e.n for e in normalize(rows)], ["x", ""])

    def test_automatic_rows_are_not_numbered(self) -> None:
        # Numbering ignores `-` rows: the empty `n` follows the last number, 20.
        rows = [
            Entry("tu", "2", "ти", n="-"),
            Entry("mi", "2", "я", n="20"),
            Entry("lin", "2", "людина"),
            Entry("san", "2", "він", n="-"),
        ]
        numbers = {e.huli: e.n for e in normalize(rows)}
        self.assertEqual(numbers, {"tu": "-", "mi": "20", "lin": "30", "san": "-"})

    def test_automatic_rows_do_not_count_as_a_shared_number(self) -> None:
        rows = [Entry("mi", "2", "я", n="10"), Entry("tu", "2", "ти", n="-")]
        rows.append(Entry("san", "2", "він", n="-"))
        self.assertEqual([e.n for e in normalize(rows)], ["10", "-", "-"])

    def test_automatic_rows_follow_numbers_in_the_file(self) -> None:
        rows = [Entry("naro", "11", "настрій", n="-"), Entry("naro", "11", "мати", n="10")]
        self.assertEqual([e.uk for e in normalize(rows)], ["мати", "настрій"])

    def test_automatic_rows_come_after_numbered_ones_by_the_alphabet(self) -> None:
        rows = normalize(
            [
                Entry("kale", "11c", "навіть", n="-"),
                Entry("-tai", "11c", "суфікс", n="40"),
                Entry("Ka ven", "11c", "спілкуватися", n="-"),
                Entry("aau", "11c", "біль", n="-"),
                Entry("aau", "11c", "боліти", n="-"),
                Entry("zahu", "11c", "кінець", n="10"),
                Entry("gova", "11", "голова", n="-"),
            ]
        )
        self.assertEqual(
            [(e.huli, e.uk) for e in document_order(rows)],
            [
                ("gova", "голова"),
                ("zahu", "кінець"),
                ("-tai", "суфікс"),
                ("aau", "біль"),
                ("aau", "боліти"),
                ("Ka ven", "спілкуватися"),
                ("kale", "навіть"),
            ],
        )

    def test_document_order(self) -> None:
        rows = normalize(
            [
                Entry("naro", "11", "настрій", n="20"),
                Entry("gova", "11", "голова", n="10"),
                Entry("tu", "2", "ти", n="20"),
                Entry("mi", "2", "я", n="10"),
                Entry("x", "99", "?", n="10"),
            ]
        )
        self.assertEqual([e.huli for e in document_order(rows)], ["mi", "tu", "gova", "naro", "x"])

    def test_theme_order(self) -> None:
        rows = [
            Entry("kale", "13a", "навіть", n="10"),
            Entry("Ka ven", "8.text", "спілкуватися", n="10"),
            Entry("aau", "11", "біль", n="20"),
            Entry("aau", "8", "боліти", n="30"),
            Entry("Huli", "14", "привіт", n="10"),
            Entry("hou", "9", "новий", n="10"),
        ]
        self.assertEqual(
            [(e.huli, e.place) for e in theme_order(rows)],
            [
                ("aau", "8"),
                ("aau", "11"),
                ("hou", "9"),
                ("Huli", "14"),
                ("Ka ven", "8.text"),
                ("kale", "13a"),
            ],
        )

    def test_strips_quotes_around_the_whole_meaning(self) -> None:
        rows = normalize([Entry("kadi", "5.text", "«іноді»", n="10")])
        self.assertEqual(rows[0].uk, "іноді")

    def test_copies_shared_columns_to_rows_of_the_same_form(self) -> None:
        rows = [
            Entry("naro", "8", "мати настрій", "nAro"),
            Entry("Naro", "11", "настрій", from_="Naro"),
            Entry("naro", "14", "щось"),
        ]
        result = normalize(rows)
        self.assertEqual([e.stress for e in result], ["nAro"] * 3)
        self.assertEqual([e.from_ for e in result], ["Naro"] * 3)

    def test_does_not_copy_conflicting_values(self) -> None:
        rows = [
            Entry("naro", "8", "a", "nAro"),
            Entry("naro", "11", "b", "narO"),
            Entry("naro", "14", "c"),
        ]
        self.assertEqual([e.stress for e in normalize(rows)], ["nAro", "narO", ""])

    def test_a_known_stress_replaces_an_unknown_one(self) -> None:
        for given, expected in (
            (["?", "nAro", ""], ["nAro"] * 3),
            (["", "?", ""], ["?"] * 3),
            (["nAro", "?", "narO"], ["nAro", "?", "narO"]),
        ):
            with self.subTest(given=given):
                rows = [
                    Entry("naro", place, "x", stress)
                    for place, stress in zip(("8", "11", "14"), given, strict=True)
                ]
                self.assertEqual([e.stress for e in normalize(rows)], expected)

    def test_a_rule_replaces_an_unknown_stress(self) -> None:
        rows = [
            Entry("maa", "7", "a", "?"),
            Entry("vema", "9", "b", "?"),
            Entry("vemakano", "11", "c", "?", from_="vema + -kano"),
            Entry("vemasta", "11e", "d", "?", from_="vema + -sta"),
        ]
        self.assertEqual([e.stress for e in normalize(rows)], ["maA", "?", "?", "vemastA"])

    def test_fills_stress_given_by_a_rule(self) -> None:
        # vemasta keeps an empty stress: without vema it is not a suffixed word.
        # aau keeps its explicit stress; contradictions are for validate to report.
        rows = [
            Entry("maa", "7", "a"),
            Entry("bomela", "9", "b", "bomEla"),
            Entry("bomelasta", "11e", "c"),
            Entry("vemasta", "11e", "d"),
            Entry("aau", "8", "e", "Aau"),
        ]
        self.assertEqual(
            [e.stress for e in normalize(rows)], ["Aau", "bomEla", "bomelastA", "maA", ""]
        )

    def test_formula_spacing(self) -> None:
        self.assertEqual(
            normalize([Entry("stulkano", "11", "x", from_="stul+-kano")])[0].from_, "stul + -kano"
        )

    def test_idempotent(self) -> None:
        rows = [
            Entry(" naro", "11", "x", from_="naro"),
            Entry("mi", "2", "я"),
            Entry("naro", "8", "y"),
        ]
        once = normalize(rows)
        self.assertEqual(normalize(once), once)

    def test_keeps_line_numbers(self) -> None:
        rows = [Entry("naro", "11", "x", line=2), Entry("mi", "2", "я", line=3)]
        self.assertEqual([e.line for e in normalize(rows)], [3, 2])


if __name__ == "__main__":
    unittest.main()
