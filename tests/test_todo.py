import unittest
from unittest import mock

from huli_dict import config, todo
from huli_dict.derivation import Derivations
from huli_dict.model import Entry
from huli_dict.todo import (
    CYRILLIC_READING,
    IPA_MISMATCH,
    NO_POS,
    STALE_GAP,
    STRESS_GAP,
    SUFFIX_FORM,
    SUFFIX_ROW,
    Todo,
    TodoFilter,
    dictionary_todos,
    format_report,
    missing_pos,
    pronunciation_todos,
    stress_gaps,
    suffix_forms,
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


def word(huli: str, line: int, pos: str, nosuf: str = "", from_: str = "") -> Entry:
    return Entry(huli, "8", "слово", line=line, pos=pos, nosuf=nosuf, from_=from_ or huli)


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


class SuffixFormTest(unittest.TestCase):
    def found(self, *entries: Entry) -> list[tuple[int, str, str]]:
        return [(t.line, t.message, t.suggestion) for t in suffix_forms(entries, PATH)]

    def test_verb_forms(self) -> None:
        self.assertEqual(
            self.found(word("stul", 2, "дієслово"), word("stulkano", 3, "іменник")),
            [(2, "stul", "stultai"), (2, "stul", "stulpin")],
        )

    def test_state_forms(self) -> None:
        self.assertEqual(
            self.found(word("vema", 2, "стан"), word("vemasta", 3, "стан", from_="vema + -sta")),
            [(2, "vema", "vemapin"), (3, "vemasta", "vemastapin")],
        )

    def test_a_word_does_not_expect_the_suffix_it_is_made_with(self) -> None:
        self.assertEqual(
            self.found(word("dubatai", 2, "стан", from_="duba + -tai")),
            [(2, "dubatai", "dubataista"), (2, "dubatai", "dubataipin")],
        )
        self.assertEqual(
            self.found(word("dubataista", 2, "стан", from_="dubatai + -sta")),
            [(2, "dubataista", "dubataistapin")],
        )
        self.assertEqual(
            self.found(word("stultaipin", 2, "дієслово", from_="stultai + -pin")),
            [(2, "stultaipin", "stultaipinkano"), (2, "stultaipin", "stultaipintai")],
        )

    def test_the_form_decides_not_the_letters(self) -> None:
        self.assertEqual(
            self.found(word("sta", 2, "стан"), word("tai", 3, "стан", from_="tai")),
            [
                (2, "sta", "stasta"),
                (2, "sta", "stapin"),
                (3, "tai", "taista"),
                (3, "tai", "taipin"),
            ],
        )
        self.assertEqual(
            self.found(word("dua", 2, "стан", from_="du + -a")),
            [(2, "dua", "duasta"), (2, "dua", "duapin")],
            "an ending is not a suffix the word could take",
        )

    def test_nosuf_and_other_parts_of_speech(self) -> None:
        entries = [
            word("Stul", 2, "дієслово", "-kano -tai"),
            word("stul", 3, "дієслово", "-pin"),
            word("naro", 4, "іменник"),
            word("ni bomela", 5, "стан"),
            word("kee", 6, ""),
        ]
        self.assertEqual(self.found(*entries), [])

    def test_one_item_per_form_and_part_of_speech(self) -> None:
        entries = [word("naro", 2, "дієслово", "-kano -tai"), word("naro", 3, "дієслово")]
        self.assertEqual(self.found(*entries), [(2, "naro", "naropin")])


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


class TodoFilterTest(unittest.TestCase):
    def setUp(self) -> None:
        self.entries = [
            word("komo", 2, "дієслово"),
            word("komotai", 3, "стан", from_="komo + -tai"),
            word("komotaista", 4, "стан", from_="komotai + -sta"),
            word("stul", 5, "дієслово", nosuf="-kano"),
            word("tute", 6, ""),
        ]
        self.derivations = Derivations.from_entries(self.entries)
        with mock.patch.object(config, "KNOWN_STRESS_GAPS", frozenset()):
            found = dictionary_todos(self.entries, PATH)
        self.todos = [
            *found,
            Todo(CYRILLIC_READING, "pronunciation.md", 9, "«мі»", "mi"),
            Todo(STALE_GAP, todo.CONFIG_FILE, 0, "'gone' is not in the dictionary"),
        ]

    def found(self, todo_filter: TodoFilter) -> list[tuple[str, str]]:
        """(kind, base -> form or message) of the items the filter keeps."""
        return [
            (t.kind, f"{t.message} -> {t.suggestion}" if t.suggestion else t.message)
            for t in todo_filter.apply(self.todos, self.derivations)
        ]

    def test_no_condition_keeps_everything(self) -> None:
        self.assertFalse(TodoFilter().active)
        self.assertEqual(TodoFilter().apply(self.todos, self.derivations), self.todos)

    def test_kinds(self) -> None:
        self.assertEqual(
            self.found(TodoFilter(kinds=frozenset({NO_POS, STALE_GAP}))),
            [(NO_POS, "tute"), (STALE_GAP, "'gone' is not in the dictionary")],
        )

    def test_word_takes_the_words_derived_from_it(self) -> None:
        self.assertEqual(
            self.found(TodoFilter(forms=frozenset({"komo"}))),
            [
                (SUFFIX_FORM, "komo -> komokano"),
                (SUFFIX_FORM, "komo -> komopin"),
                (SUFFIX_FORM, "komotai -> komotaipin"),
                (SUFFIX_FORM, "komotaista -> komotaistapin"),
            ],
        )
        self.assertEqual(
            self.found(TodoFilter(forms=frozenset({"komotaista", "tute"}))),
            [(NO_POS, "tute"), (SUFFIX_FORM, "komotaista -> komotaistapin")],
        )

    def test_suffix_and_depth_keep_only_missing_suffix_forms(self) -> None:
        self.assertEqual(
            self.found(TodoFilter(suffixes=frozenset({"-pin"}))),
            [
                (SUFFIX_FORM, "komo -> komopin"),
                (SUFFIX_FORM, "komotai -> komotaipin"),
                (SUFFIX_FORM, "komotaista -> komotaistapin"),
                (SUFFIX_FORM, "stul -> stulpin"),
            ],
        )
        self.assertEqual(
            self.found(TodoFilter(max_depth=0)),
            [
                (SUFFIX_FORM, "komo -> komokano"),
                (SUFFIX_FORM, "komo -> komopin"),
                (SUFFIX_FORM, "stul -> stultai"),
                (SUFFIX_FORM, "stul -> stulpin"),
            ],
        )

    def test_conditions_combine(self) -> None:
        both = TodoFilter(forms=frozenset({"komo"}), suffixes=frozenset({"-pin"}), max_depth=1)
        self.assertTrue(both.active)
        self.assertEqual(
            self.found(both),
            [(SUFFIX_FORM, "komo -> komopin"), (SUFFIX_FORM, "komotai -> komotaipin")],
        )

    def test_unknown_forms(self) -> None:
        todo_filter = TodoFilter(forms=frozenset({"komo", "zzz", "aaa"}))
        self.assertEqual(todo_filter.unknown_forms(self.entries), ["aaa", "zzz"])


class FormatReportTest(unittest.TestCase):
    def test_empty(self) -> None:
        self.assertEqual(format_report([]), [])

    def test_groups_in_kind_order_with_counts(self) -> None:
        todos = [
            Todo(SUFFIX_FORM, PATH, 3, "stul", "stultai"),
            Todo(NO_POS, PATH, 4, "tute"),
            Todo(SUFFIX_FORM, PATH, 3, "stul", "stulpin"),
            Todo(SUFFIX_FORM, PATH, 6, "vema", "vemapin"),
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
        self.assertTrue(lines[8].startswith("suffix forms missing from the dictionary: 3"))
        self.assertEqual(
            lines[9:],
            [
                "    dictionary.tsv:3: stul -> stultai, stulpin",
                "    dictionary.tsv:6: vema -> vemapin",
            ],
        )

    def test_long_gap_list_is_packed(self) -> None:
        todos = [Todo(STRESS_GAP, PATH, n, f"word{n}") for n in range(40)]
        lines = format_report(todos)[2:]
        self.assertLess(len(lines), 10)
        self.assertTrue(all(len(line) <= 96 for line in lines))
        self.assertTrue(all(line.endswith(",") for line in lines[:-1]))


if __name__ == "__main__":
    unittest.main()
