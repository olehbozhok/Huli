import unittest

from huli_dict import config, tsv
from huli_dict.model import Entry

HEADER = "huli\tplace\tn\tpos\tuk\tstress\ttheme\tfrom\tnosuf\tnote\n"


class ParseTest(unittest.TestCase):
    def test_reads_rows_with_line_numbers(self) -> None:
        text = (
            HEADER
            + "naro\t8\t10\tдієслово\tмати настрій\tnAro\tДієслова\tnaro\t-kano\tдив. **mi**\n\n"
            + "mi\t2\t20\t\tя\t\tЗайменники\t\t\t\n"
        )
        table = tsv.parse(text, "d.tsv")
        self.assertEqual(table.issues, ())
        self.assertEqual(
            table.entries,
            (
                Entry(
                    "naro", "8", "мати настрій", "nAro", "Дієслова", "naro",
                    n="10", pos="дієслово", nosuf="-kano", note="див. **mi**",
                ),
                Entry("mi", "2", "я", "", "Займенники", n="20"),
            ),
        )  # fmt: skip
        self.assertEqual([e.line for e in table.entries], [2, 4])

    def test_accepts_crlf_and_bom(self) -> None:
        text = "\ufeff" + HEADER.replace("\n", "\r\n") + "mi\t2\t\t\tя\t\t\t\t\t\r\n"
        table = tsv.parse(text, "d.tsv")
        self.assertEqual(table.issues, ())
        self.assertEqual(table.entries, (Entry("mi", "2", "я"),))

    def test_columns_in_any_order_and_missing_columns(self) -> None:
        table = tsv.parse("uk\thuli\tplace\nя\tmi\t2\n", "d.tsv")
        self.assertEqual(table.issues, ())
        self.assertEqual(table.entries, (Entry("mi", "2", "я"),))

    def test_wrong_column_count(self) -> None:
        table = tsv.parse(HEADER + "mi\t2\tя\n", "d.tsv")
        self.assertEqual(len(table.issues), 1)
        self.assertEqual(table.issues[0].line, 2)
        self.assertIn("3 columns instead of 10", table.issues[0].message)

    def test_unknown_and_repeated_columns(self) -> None:
        table = tsv.parse("huli\tplace\tuk\tgloss\tuk\n", "d.tsv")
        messages = [i.message for i in table.issues]
        self.assertEqual(messages, ["unknown column 'gloss'", "column 'uk' appears more than once"])
        self.assertEqual(table.entries, ())

    def test_missing_header(self) -> None:
        for text in ("", "\n", "\nmi\t2\tя\n"):
            with self.subTest(text=text):
                self.assertEqual(tsv.parse(text, "d.tsv").issues[0].message, "missing header line")


class RenderTest(unittest.TestCase):
    def test_canonical_layout(self) -> None:
        text = tsv.render([Entry("stulkano", "11", "стілець", from_="stul + -kano", n="40")])
        self.assertEqual(text, HEADER + "stulkano\t11\t40\t\tстілець\t\t\tstul + -kano\t\t\n")

    def test_round_trip(self) -> None:
        text = HEADER + "naro\t8\t10\tдієслово\tмати настрій\tnAro\tДієслова\t\t-tai\tx\n"
        self.assertEqual(tsv.render(tsv.parse(text, "d.tsv").entries), text)

    def test_rejects_fields_that_would_break_the_format(self) -> None:
        for bad in ("a\tb", "a\nb", "a\rb"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                tsv.render([Entry("mi", "2", bad)])

    def test_empty(self) -> None:
        self.assertEqual(tsv.render([]), HEADER)


class NewRowsTest(unittest.TestCase):
    def test_rows_without_a_header(self) -> None:
        table = tsv.parse_new_rows("mi\t2\t\t\tя\r\n\r\ntu\t2\t\t\tти\t\t\ttu\t\t\n", "new")
        self.assertEqual(table.issues, ())
        self.assertEqual(
            [(e.huli, e.uk, e.line) for e in table.entries], [("mi", "я", 1), ("tu", "ти", 2)]
        )

    def test_a_header_is_not_counted(self) -> None:
        table = tsv.parse_new_rows("uk\thuli\nя\tmi\nx\tx\tx\n", "new")
        self.assertEqual([(e.huli, e.uk, e.line) for e in table.entries], [("mi", "я", 1)])
        self.assertEqual(
            [(i.line, i.message) for i in table.issues], [(2, "3 columns instead of 2")]
        )

    def test_the_file_itself_stays_strict(self) -> None:
        text = "\t".join(config.COLUMNS) + "\nmi\t2\n"
        self.assertEqual(tsv.parse(text, "d").issues[0].message, "2 columns instead of 10")
        self.assertIn("unknown column", tsv.parse("mi\t2\n", "d").issues[0].message)


if __name__ == "__main__":
    unittest.main()
