import unittest
from unittest import mock

from huli_dict import config, todo
from huli_dict.model import Entry
from huli_dict.todo import (
    CYRILLIC_READING,
    IPA_MISMATCH,
    NO_POS,
    STALE_GAP,
    STRESS_GAP,
    SUFFIX_ROW,
    Todo,
    format_report,
    missing_pos,
    pronunciation_todos,
    stress_gaps,
    suffix_rows,
)

PATH = "dictionary.tsv"


def entry(huli: str, line: int, stress: str = "", from_: str = "") -> Entry:
    return Entry(huli, "8", "слово", stress, "", from_, line=line)


class StressGapTest(unittest.TestCase):
    def test_gap_without_stress_is_reported(self) -> None:
        entries = [entry("tamo", 2), entry("nAro", 3, "nAro"), entry("tamo", 4)]
        with mock.patch.object(config, "KNOWN_STRESS_GAPS", frozenset({"tamo"})):
            self.assertEqual(
                stress_gaps(entries, PATH), [Todo(STRESS_GAP, PATH, 2, "tamo", form="tamo")]
            )

    def test_stale_gaps_are_config_fixes(self) -> None:
        entries = [entry("tamo", 2, "tAmo")]
        gaps = frozenset({"tamo", "gone"})
        with mock.patch.object(config, "KNOWN_STRESS_GAPS", gaps):
            found = stress_gaps(entries, PATH)
        self.assertEqual([t.kind for t in found], [STALE_GAP, STALE_GAP])
        self.assertTrue(all(t.path == todo.CONFIG_FILE for t in found))
        self.assertIn("'gone' is not in the dictionary", found[0].message)
        self.assertIn("'tamo' has a stress now", found[1].message)


def word(huli: str, line: int, pos: str) -> Entry:
    return Entry(huli, "8", "слово", line=line, pos=pos, from_=huli)


class MissingPosTest(unittest.TestCase):
    def test_rows_without_pos(self) -> None:
        entries = [word("murr", 2, "дієслово"), word("tute", 3, ""), word("mi urra", 4, "")]
        self.assertEqual(
            missing_pos(entries, PATH),
            [
                Todo(NO_POS, PATH, 3, "tute", form="tute"),
                Todo(NO_POS, PATH, 4, "mi urra", form="mi urra"),
            ],
        )


class SuffixRowTest(unittest.TestCase):
    def test_suffixes_of_the_groups_without_a_row(self) -> None:
        entries = [Entry("-kano", "11a", "те, на чому", pos="суфікс"), Entry("-tai", "11c", "x")]
        self.assertEqual(
            suffix_rows(entries, PATH),
            [
                Todo(SUFFIX_ROW, PATH, 0, "-pin (Річ)"),
                Todo(SUFFIX_ROW, PATH, 0, "-sta (Стан)"),
            ],
        )


class PronunciationTodoTest(unittest.TestCase):
    def test_cyrillic_reading_gets_a_latin_suggestion(self) -> None:
        text = "Приклад: **dubatai** — «дубатАі».\n"
        self.assertEqual(
            pronunciation_todos(text, "p.md"),
            [Todo(CYRILLIC_READING, "p.md", 1, "«дубатАі»", "dubatAi")],
        )

    def test_secondary_stress_survives_in_the_suggestion(self) -> None:
        text = "| **aaupin** | аАупІн | [aˌauˈpin] |\n"
        self.assertEqual([t.suggestion for t in pronunciation_todos(text, "p.md")], ["aAupIn"])

    def test_latin_reading_is_not_reported(self) -> None:
        text = "| **naro** | nAro | [ˈnarɔ] |\n**voo** — «voO»\n"
        self.assertEqual(pronunciation_todos(text, "p.md"), [])

    def test_ipa_mismatch(self) -> None:
        text = "| **naro** | nAro | [ˈnaro] |\n"
        self.assertEqual(
            pronunciation_todos(text, "p.md"),
            [Todo(IPA_MISMATCH, "p.md", 1, "naro [ˈnaro]", "[ˈnarɔ]")],
        )

    def test_generated_blocks_and_letter_tables_are_skipped(self) -> None:
        text = (
            "| a | А | [a] |\n"
            "<!-- generated: stress -->\n"
            "| **naro** | нАро | [ˈnaro] |\n"
            "<!-- /generated -->\n"
        )
        self.assertEqual(pronunciation_todos(text, "p.md"), [])

    def test_stray_quote_with_stress_has_no_suggestion(self) -> None:
        text = "Слово «мАва» і літера «х».\r\n"
        self.assertEqual(
            pronunciation_todos(text, "p.md"), [Todo(CYRILLIC_READING, "p.md", 1, "«мАва»")]
        )

    def test_reading_that_does_not_fit(self) -> None:
        text = "**naro** — «нАрооо»\n"
        [found] = pronunciation_todos(text, "p.md")
        self.assertEqual(found.kind, CYRILLIC_READING)
        self.assertEqual(found.suggestion, "")
        self.assertIn("number of vowels", found.message)


class FormatReportTest(unittest.TestCase):
    def test_empty(self) -> None:
        self.assertEqual(format_report([]), [])

    def test_groups_in_kind_order_with_counts(self) -> None:
        todos = [
            Todo(NO_POS, PATH, 4, "tute"),
            Todo(STALE_GAP, todo.CONFIG_FILE, 0, "'gone' is not in the dictionary"),
            Todo(STRESS_GAP, PATH, 2, "tamo"),
            Todo(STRESS_GAP, PATH, 5, "vidi"),
        ]
        lines = format_report(todos)
        self.assertTrue(lines[0].startswith("words of several syllables without stress: 2"))
        self.assertEqual(lines[2], "    tamo (2), vidi (5)")
        self.assertTrue(lines[3].startswith("stale entries of KNOWN_STRESS_GAPS: 1"))
        self.assertEqual(lines[4], "    huli_dict/config.py: 'gone' is not in the dictionary")
        self.assertTrue(lines[5].startswith("rows without a part of speech: 1"))
        self.assertEqual(lines[7], "    tute (4)")
        self.assertEqual(len(lines), 8)

    def test_long_gap_list_is_packed(self) -> None:
        todos = [Todo(STRESS_GAP, PATH, n, f"word{n}") for n in range(40)]
        lines = format_report(todos)[2:]
        self.assertLess(len(lines), 10)
        self.assertTrue(all(len(line) <= 96 for line in lines))
        self.assertTrue(all(line.endswith(",") for line in lines[:-1]))


if __name__ == "__main__":
    unittest.main()
