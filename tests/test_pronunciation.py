import unittest

from huli_dict.pronunciation import (
    Example,
    example_stresses,
    examples,
    stress_from_reading,
    words_of,
)


class ExamplesTest(unittest.TestCase):
    def test_table_rows_and_inline_readings(self) -> None:
        text = "\r\n".join(
            [
                "| Huli | Як читається | МФА |",
                "| **naro** | нАро | [ˈnarɔ] |",
                "Слова: **dubatai** — «дубатАі», **thro** — «тхро» [txrɔ].",
                "Приклад: **Tu naro voo?** — «ту нАро воО» [tu ˈnarɔ ʋɔˈɔ] — Як справи?",
                "| th | тх | [tx] | **thro** — «тхро» [txrɔ] |",
                "**ke** — один склад",
            ]
        )
        self.assertEqual(
            examples(text),
            [
                Example(2, "naro", "нАро", "ˈnarɔ"),
                Example(3, "dubatai", "дубатАі", None),
                Example(3, "thro", "тхро", "txrɔ"),
                Example(4, "Tu naro voo?", "ту нАро воО", "tu ˈnarɔ ʋɔˈɔ"),
                Example(5, "thro", "тхро", "txrɔ"),
            ],
        )

    def test_words_of(self) -> None:
        self.assertEqual(words_of("Tu naro voo?"), ["Tu", "naro", "voo"])


class StressFromReadingTest(unittest.TestCase):
    def test_primary_stress(self) -> None:
        cases = {
            ("naro", "нАро"): "nAro",
            ("juva", "Юва"): "jUva",
            ("Huli", "хУлі"): "hUli",
            ("sondo", "сондо"): "sondo",
            ("aaupin", "аАупІн"): "aaupIn",
            ("naro", "nAro"): "nAro",
            ("aaupin", "aAupIn"): "aaupIn",
        }
        for (word, cyrillic), stress in cases.items():
            with self.subTest(word=word):
                self.assertEqual(stress_from_reading(word, cyrillic), stress)

    def test_example_stresses(self) -> None:
        example = Example(1, "Tu naro voo?", "ту нАро воО", None)
        self.assertEqual(example_stresses(example), ["tu", "nAro", "voO"])
        with self.assertRaises(ValueError):
            example_stresses(Example(1, "Tu naro", "ту", None))

    def test_readings_that_do_not_fit(self) -> None:
        for word, cyrillic in (("zai", "зАй"), ("naro", "нАрО")):
            with self.subTest(word=word), self.assertRaises(ValueError):
                stress_from_reading(word, cyrillic)


if __name__ == "__main__":
    unittest.main()
