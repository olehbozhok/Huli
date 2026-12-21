import unittest
from dataclasses import fields

from huli_dict import config
from huli_dict.model import Entry, Issue


class EntryTest(unittest.TestCase):
    def test_fields_cover_config_columns(self) -> None:
        names = [f.metadata.get("column", f.name) for f in fields(Entry) if f.name != "line"]
        self.assertEqual(sorted(names), sorted(config.COLUMNS))

    def test_position(self) -> None:
        self.assertEqual(Entry("mi", "2", "я", n="20").position, 20)
        for n in ("", "0", "x", "-5", "1.5", "²"):
            with self.subTest(n=n):
                self.assertIsNone(Entry("mi", "2", "я", n=n).position)

    def test_nosuf_list(self) -> None:
        self.assertEqual(Entry("stul", "8", "x", nosuf="-Kano -tai").nosuf_list, ("-kano", "-tai"))
        self.assertEqual(Entry("stul", "8", "x").nosuf_list, ())

    def test_from_values_fills_missing_columns(self) -> None:
        entry = Entry.from_values({"huli": "naro", "from": "x"}, line=3)
        self.assertEqual(entry, Entry("naro", "", "", from_="x"))
        self.assertEqual(entry.line, 3)

    def test_line_is_not_part_of_the_value(self) -> None:
        self.assertEqual(Entry("mi", "2", "я", line=1), Entry("mi", "2", "я", line=9))

    def test_value_and_with_values(self) -> None:
        entry = Entry("mi", "2", "я").with_values({"from": "mi", "stress": ""})
        self.assertEqual(entry.value("from"), "mi")
        self.assertEqual(entry.from_, "mi")

    def test_form_ignores_case(self) -> None:
        self.assertEqual(Entry("Huli", "14", "привіт").form, "huli")

    def test_is_multiword(self) -> None:
        self.assertTrue(Entry("kee loko", "7", "де?").is_multiword)
        self.assertFalse(Entry("-kano", "11a", "x").is_multiword)


class IssueTest(unittest.TestCase):
    def test_str_with_line_and_hint(self) -> None:
        issue = Issue("d.tsv", 4, "bad", "fix it")
        self.assertEqual(str(issue), "d.tsv:4: bad\n    hint: fix it")

    def test_str_without_line(self) -> None:
        self.assertEqual(str(Issue("d.tsv", 0, "bad")), "d.tsv: bad")


if __name__ == "__main__":
    unittest.main()
