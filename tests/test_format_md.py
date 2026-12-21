import unittest

from format_md import format_text


class FormatMdTest(unittest.TestCase):
    def test_joins_adjacent_text_lines_with_a_break(self) -> None:
        self.assertEqual(format_text("one\ntwo\n"), "one\\\ntwo\n")

    def test_marker_lines_are_not_text(self) -> None:
        text = (
            "Для найближчих днів є окремі слова:\n"
            "<!-- generated: table 11.days hash=0123456789ab -->\n"
            "| Huli | Значення |\n"
            "<!-- /generated -->\n"
            "Далі текст.\n"
        )
        self.assertEqual(format_text(text), text)

    def test_keeps_crlf(self) -> None:
        self.assertEqual(format_text("one\r\ntwo\r\n"), "one\\\r\ntwo\r\n")


if __name__ == "__main__":
    unittest.main()
