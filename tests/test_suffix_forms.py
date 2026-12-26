import unittest

from huli_dict.model import Entry
from huli_dict.suffix_forms import MissingForms, SkippedForm, missing_forms, skipped_forms


def word(huli: str, line: int, pos: str, nosuf: str = "", from_: str = "") -> Entry:
    return Entry(huli, "8", "слово", line=line, pos=pos, nosuf=nosuf, from_=from_ or huli)


class MissingFormsTest(unittest.TestCase):
    def found(self, *entries: Entry) -> list[tuple[int, str, tuple[str, ...]]]:
        return [(m.line, m.word, m.forms) for m in missing_forms(entries)]

    def test_verb_forms(self) -> None:
        self.assertEqual(
            self.found(word("stul", 2, "дієслово"), word("stulkano", 3, "іменник")),
            [(2, "stul", ("stulnan", "stultai", "stulpin"))],
        )

    def test_state_forms(self) -> None:
        self.assertEqual(
            self.found(word("vema", 2, "стан"), word("vemasta", 3, "стан", from_="vema + -sta")),
            [(2, "vema", ("vemapin",)), (3, "vemasta", ("vemastapin",))],
        )

    def test_a_word_does_not_expect_the_suffix_it_is_made_with(self) -> None:
        self.assertEqual(
            self.found(word("dubatai", 2, "стан", from_="duba + -tai")),
            [(2, "dubatai", ("dubataista", "dubataipin"))],
        )
        self.assertEqual(
            self.found(word("dubataista", 2, "стан", from_="dubatai + -sta")),
            [(2, "dubataista", ("dubataistapin",))],
        )
        self.assertEqual(
            self.found(word("stultaipin", 2, "дієслово", from_="stultai + -pin")),
            [(2, "stultaipin", ("stultaipinkano", "stultaipinnan", "stultaipintai"))],
        )

    def test_the_form_decides_not_the_letters(self) -> None:
        self.assertEqual(
            self.found(word("sta", 2, "стан"), word("tai", 3, "стан", from_="tai")),
            [(2, "sta", ("stasta", "stapin")), (3, "tai", ("taista", "taipin"))],
        )
        self.assertEqual(
            self.found(word("dua", 2, "стан", from_="du + -a")),
            [(2, "dua", ("duasta", "duapin"))],
            "an ending is not a suffix the word could take",
        )

    def test_nosuf_and_other_parts_of_speech(self) -> None:
        entries = [
            word("Stul", 2, "дієслово", "-kano -nan -tai"),
            word("stul", 3, "дієслово", "-pin"),
            word("naro", 4, "іменник"),
            word("ni bomela", 5, "стан"),
            word("kee", 6, ""),
        ]
        self.assertEqual(self.found(*entries), [])

    def test_one_item_per_word(self) -> None:
        entries = [
            word("naro", 2, "іменник"),
            word("naro", 3, "дієслово", "-kano -nan -tai"),
            word("naro", 4, "дієслово"),
            word("naro", 5, "стан"),
        ]
        self.assertEqual(self.found(*entries), [(3, "naro", ("naropin", "narosta"))])

    def test_items_go_by_line(self) -> None:
        entries = [word("stul", 5, "дієслово"), word("vema", 2, "стан")]
        self.assertEqual([m.line for m in missing_forms(entries)], [2, 5])

    def test_issue(self) -> None:
        issue = MissingForms(3, "Stul", ("-tai", "-pin")).issue("d.tsv")
        self.assertEqual((issue.path, issue.line), ("d.tsv", 3))
        self.assertEqual(issue.message, "'Stul' lacks suffix forms: stultai, stulpin")
        self.assertIn("'nosuf'", issue.hint)


class SkippedFormsTest(unittest.TestCase):
    def test_forms_left_out_through_nosuf_once_and_by_line(self) -> None:
        entries = [
            word("vema", 5, "стан", "-sta"),
            Entry("Stul", "8", "x", line=2, nosuf="-kano -pin", note="чому"),
            word("stul", 3, "дієслово", "-pin"),
            word("komo", 4, "дієслово"),
        ]
        self.assertEqual(
            skipped_forms(entries),
            [
                SkippedForm(2, "stul", "-kano", "stulkano", "чому"),
                SkippedForm(2, "stul", "-pin", "stulpin", "чому"),
                SkippedForm(5, "vema", "-sta", "vemasta", ""),
            ],
        )

    def test_a_form_with_a_row_is_not_skipped(self) -> None:
        entries = [word("stul", 2, "дієслово", "-pin"), word("stulpin", 3, "іменник")]
        self.assertEqual(skipped_forms(entries), [])


if __name__ == "__main__":
    unittest.main()
