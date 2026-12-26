import unittest

from huli_dict.model import Entry
from huli_dict.render import RenderError, in_stress_table, render_block, render_stress_table

ENTRIES = (
    Entry("mi", "2", "я", theme="Займенники"),
    Entry("lin", "2", "людина", theme="Займенники"),
    Entry("ta", "5", "минуле", theme="Частки"),
    Entry("naro", "8", "мати настрій / стан", "nAro", "Дієслова"),
    Entry("maa", "7", "питальна частка", "maA", "Частки"),
    Entry("naro", "11", "настрій", "nAro", "Іменники"),
    Entry("lin", "11", "людина", theme="Іменники"),
    Entry("aau", "11", "біль", "aAu", "Іменники"),
    Entry("aaupin", "11f", "результат болю", "aaupIn"),
    Entry("bomela", "9", "радісний", "bomEla", "Стани й прикметники"),
    Entry("bomelasta", "11e", "веселішати", "bomelastA", "Стани й прикметники"),
    Entry("unu", "10a", "1", theme="Числа"),
    Entry("unua", "10a", "перший", "unUa", "Числа", "unu + -a"),
    Entry("Huli", "14", "привіт", theme="Привітання та ввічливість"),
    Entry("lu doke", "14", "будь ласка (у проханні)", theme="Привітання та ввічливість"),
    Entry("si", "14", "так", theme="Відповіді"),
)


class TableTest(unittest.TestCase):
    def test_word_table_without_n_keeps_row_order(self) -> None:
        self.assertEqual(
            render_block("table 2", ENTRIES),
            [
                "| Huli | Значення |",
                "|------|----------|",
                "| **mi** | я |",
                "| **lin** | людина |",
            ],
        )

    def test_word_table_follows_n(self) -> None:
        rows = [
            Entry("tu", "2", "ти", n="20"),
            Entry("mi", "2", "я", n="10"),
            Entry("lin", "2", "людина", n="30"),
        ]
        self.assertEqual(
            render_block("table 2", rows)[2:],
            ["| **mi** | я |", "| **tu** | ти |", "| **lin** | людина |"],
        )

    def test_themes_follow_the_alphabet(self) -> None:
        rows = [
            Entry("sedau", "11.days", "сьогодні", n="10", theme="Час"),
            Entry("rakto", "11", "ранок", "rAkto", "Час", n="20"),
            Entry("nokto", "11", "ніч", "nOkto", "Час", n="10"),
            Entry("kadi", "5.text", "іноді", "kAdi", "Час", n="10"),
        ]
        self.assertEqual(render_block("themes", rows), ["### Час", "kadi, nokto, rakto, sedau"])

    def test_themes_ignore_case_and_compare_phrases_whole(self) -> None:
        theme = "Привітання та ввічливість"
        rows = [
            Entry("lihu", "14", "бувай", n="10", theme=theme),
            Entry("Hou Aro boma", "14", "з Новим роком", n="20", theme=theme),
            Entry("huli", "14", "привіт", n="30", theme=theme),
            Entry("hou", "9", "новий", "hOu", theme=theme),
        ]
        self.assertEqual(
            render_block("themes", rows)[1:],
            [
                "- **hou** — новий",
                "- **Hou Aro boma** — з Новим роком",
                "- **huli** — привіт",
                "- **lihu** — бувай",
            ],
        )

    def test_suffix_rows_stay_out_of_tables(self) -> None:
        rows = [
            Entry("livo", "3b", "лівий", "lIvo", n="10"),
            Entry("-sta", "3b", "ставати таким", n="20", pos="суфікс"),
        ]
        self.assertEqual(render_block("table 3b", rows)[2:], ["| **livo** | лівий |"])
        self.assertEqual(render_block("themes", rows), [])
        self.assertEqual(render_block("stress", rows)[2:], ["| **livo** | lIvo | [ˈliʋɔ] |"])

    def test_layout_with_fixed_rows(self) -> None:
        self.assertEqual(
            render_block("table 5", ENTRIES),
            [
                "| Частка | Значення |",
                "|--------|----------|",
                "| **ta** | минуле |",
                "| *(без частки)* | дія саме зараз (present continuous) |",
            ],
        )

    def test_unknown_block(self) -> None:
        for key in ("table 13a", "table", "words"):
            with self.subTest(key=key), self.assertRaises(RenderError):
                render_block(key, ENTRIES)


class ThemesTest(unittest.TestCase):
    def test_themes(self) -> None:
        self.assertEqual(
            render_block("themes", ENTRIES),
            [
                "### Привітання та ввічливість",
                "- **Huli** — привіт",
                "- **lu doke** — будь ласка (у проханні)",
                "",
                "### Відповіді",
                "- **si** — так",
                "",
                "### Займенники",
                "lin, mi",
                "",
                "### Дієслова",
                "naro",
                "",
                "### Стани й прикметники",
                "bomela, bomelasta",
                "",
                "### Іменники",
                "aau, lin, naro",
                "",
                "### Числа",
                "unu, unua",
                "",
                "### Частки",
                "maa, ta",
            ],
        )


class StressTableTest(unittest.TestCase):
    def test_membership(self) -> None:
        def member(entry: Entry) -> bool:
            return in_stress_table(entry, {"bomela"})

        self.assertTrue(member(Entry("naro", "8", "x", "nAro")))
        self.assertFalse(
            member(Entry("aaupin", "11f", "x", "aaupIn", from_="aau + -pin")),
            "suffix over doubled vowel",
        )
        self.assertFalse(member(Entry("bomelasta", "11e", "x", "bomelastA")), "suffix rule")
        self.assertTrue(
            member(Entry("vemasta", "11e", "x", "vEmasta", from_="vemasta")), "not derived: no rule"
        )
        self.assertFalse(member(Entry("maa", "7", "x", "maA")), "doubled-vowel table")
        self.assertFalse(member(Entry("unua", "10a", "x", "unUa", from_="unu + -a")), "ordinal")
        self.assertFalse(member(Entry("loko", "11", "x")), "no stress")
        self.assertFalse(member(Entry("loko", "11", "x", "?")), "unknown stress")

    def test_alphabetical_one_row_per_word(self) -> None:
        self.assertEqual(
            render_stress_table(ENTRIES),
            [
                "| Huli | Як читається | МФА |",
                "|------|--------------|-----|",
                "| **bomela** | bomEla | [bɔˈmɛla] |",
                "| **naro** | nAro | [ˈnarɔ] |",
            ],
        )

    def test_letter_without_sound(self) -> None:
        with self.assertRaises(RenderError):
            render_stress_table([Entry("qaro", "11", "x", "qAro")])


if __name__ == "__main__":
    unittest.main()
