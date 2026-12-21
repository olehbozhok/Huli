import unittest

from huli_dict.dictionary import process

HEADER = "huli\tplace\tn\tpos\tuk\tstress\ttheme\tfrom\tnosuf\tnote\n"
OLD_HEADER = "huli\tplace\tuk\tstress\ttheme\tfrom\n"


class ProcessTest(unittest.TestCase):
    def test_canonical_text(self) -> None:
        result = process(OLD_HEADER + "naro\t8\tx\tnAro\t\tnaro\nmi\t2\tя\t\t\tmi\n", "d.tsv")
        self.assertEqual(
            result.canonical,
            HEADER + "mi\t2\t10\t\tя\t\t\tmi\t\t\nnaro\t8\t10\t\tx\tnAro\t\tnaro\t\t\n",
        )
        self.assertEqual(result.errors, ())

    def test_broken_rows_do_not_hide_other_errors(self) -> None:
        text = OLD_HEADER + "naro\t99\tx\tnAro\t\tnaro\nmi\t2\n\t11\tx\t\t\t\n"
        result = process(text, "d.tsv")
        self.assertIsNone(result.canonical)
        self.assertEqual(
            [(i.line, i.message) for i in result.errors],
            [
                (2, "unknown place '99'"),
                (3, "2 columns instead of 6"),
                (4, "empty 'huli'"),
            ],
        )

    def test_header_errors_stop_everything(self) -> None:
        result = process("huli\tbogus\nmi\tx\n", "d.tsv")
        self.assertIsNone(result.canonical)
        self.assertEqual([i.message for i in result.errors], ["unknown column 'bogus'"])


if __name__ == "__main__":
    unittest.main()
