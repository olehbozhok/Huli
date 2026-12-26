import unittest

from huli_dict.occurrences import occurrences, occurrences_in


def found(text: str, *forms: str) -> list[tuple[int, str]]:
    """(line, the text at the position) of each occurrence."""
    lines = text.replace("\r\n", "\n").split("\n")
    return [(o.line, lines[o.line - 1][o.start : o.end]) for o in occurrences(text, "t.md", forms)]


class OccurrencesTest(unittest.TestCase):
    def test_whole_words_in_any_case_with_positions(self) -> None:
        text = "- **Mi naro vema** — Я втомився.\r\n**A:** Tu naro voo?\\\r\nNaro. naroka anaro"
        self.assertEqual(found(text, "naro"), [(1, "naro"), (2, "naro"), (3, "Naro")])
        first = occurrences(text, "t.md", ["naro"])[0]
        self.assertEqual((first.start, first.end), (7, 11))

    def test_a_suffix_is_not_the_word(self) -> None:
        self.assertEqual(found("Корінь **tai** і **-tai**, **komotai**", "tai"), [(1, "tai")])

    def test_a_phrase_is_consecutive_words(self) -> None:
        text = "**Kee  loko** | **kee** **loko**\nkee, loko; loko kee; kee\nloko"
        self.assertEqual(found(text, "kee loko"), [(1, "Kee  loko"), (1, "kee** **loko")])
        self.assertEqual(
            found("lin grondo urra", "grondo", "lin grondo urra"),
            [(1, "lin grondo urra"), (1, "grondo")],
        )

    def test_where_latin_letters_are_no_huli(self) -> None:
        text = (
            "**ka** — «ка» [ka] [ka](ka.md#ka) <!-- ka\n ka --> [ka\n"
            "<!-- generated: themes -->\nka\n<!-- /generated -->\n| ka | [слово] ka"
        )
        self.assertEqual(found(text, "ka"), [(1, "ka"), (1, "ka"), (2, "ka"), (6, "ka"), (6, "ka")])

    def test_nothing_to_look_for(self) -> None:
        self.assertEqual(found("**ka**"), [])

    def test_dictionary_values(self) -> None:
        self.assertTrue(occurrences_in("mi urra", {"urra"}))
        self.assertTrue(occurrences_in("кожен; з **Urra** — усі", {"har", "urra"}))
        self.assertFalse(occurrences_in("бажання (**urrapin**)", {"urra"}))


if __name__ == "__main__":
    unittest.main()
