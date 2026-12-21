import re
import unittest
from pathlib import Path

from huli_dict import config
from huli_dict.phonetics import (
    ipa,
    mark_stress,
    phrase_ipa,
    reading,
    rule_stress,
    secondary_stress_indexes,
    stressed_index,
    syllable_count,
)
from huli_dict.pronunciation import (
    CYRILLIC_VOWELS,
    Example,
    example_stresses,
    examples,
)

PRONUNCIATION = Path(__file__).resolve().parent.parent / "pronunciation.md"


def computed_ipa(example: Example) -> str:
    """IPA of an example computed from its words and the stresses of its reading."""
    return phrase_ipa(example_stresses(example))


class SyllableTest(unittest.TestCase):
    def test_every_vowel_is_a_syllable(self) -> None:
        cases = {"sta": 1, "dau": 2, "hou": 2, "aau": 3, "Huli": 2, "murr": 1, "piupiu": 4}
        for word, count in cases.items():
            with self.subTest(word=word):
                self.assertEqual(syllable_count(word), count)


class StressTest(unittest.TestCase):
    def test_stressed_index(self) -> None:
        self.assertEqual(stressed_index("nAro"), 1)
        self.assertEqual(stressed_index("naro"), None)

    def test_mark_stress(self) -> None:
        self.assertEqual(mark_stress("Huli", 1), "hUli")
        with self.assertRaises(ValueError):
            mark_stress("naro", 0)

    def test_secondary_stress_indexes(self) -> None:
        self.assertEqual(secondary_stress_indexes("aaupin", 4), (1,))
        self.assertEqual(secondary_stress_indexes("aaupin", 1), ())
        self.assertEqual(secondary_stress_indexes("aaupin", 0), ())
        self.assertEqual(secondary_stress_indexes("naro", 1), ())

    def test_reading(self) -> None:
        self.assertEqual(reading("aaupIn"), "aAupIn")
        self.assertEqual(reading("nAro"), "nAro")
        self.assertEqual(reading("maA"), "maA")
        self.assertEqual(reading("mi"), "mi")

    def test_doubled_vowel(self) -> None:
        for word, stress in {"maa": "maA", "saan": "saAn", "aau": "aAu", "kee": "keE"}.items():
            with self.subTest(word=word):
                self.assertEqual(rule_stress(word, set()), stress)

    def test_doubled_consonant_is_no_rule(self) -> None:
        self.assertIsNone(rule_stress("urra", set()))
        self.assertIsNone(rule_stress("addo", set()))

    def test_stressed_suffixes_need_an_existing_stem(self) -> None:
        forms = {"duba", "dubatai", "vema", "pango"}
        self.assertEqual(rule_stress("dubatai", forms), "dubatAi")
        self.assertEqual(rule_stress("dubataipin", forms), "dubataipIn")
        self.assertEqual(rule_stress("vemasta", forms), "vemastA")
        self.assertEqual(rule_stress("pangopin", forms), "pangopIn")
        self.assertIsNone(rule_stress("lotai", forms))

    def test_from_decides_whether_a_word_is_suffixed(self) -> None:
        forms = {"vema", "lotai"}
        self.assertEqual(rule_stress("vemasta", forms, "vema + -sta"), "vemastA")
        self.assertEqual(rule_stress("vemasta", set(), "vema + -sta"), "vemastA", "stem unused")
        self.assertEqual(rule_stress("lotaipin", set(), "lotai + -pin"), "lotaipIn")
        self.assertIsNone(rule_stress("vemasta", forms, "vemasta"), "not derived: the form itself")
        self.assertIsNone(rule_stress("vemasta", forms, "Vemasta"), "the form itself, any case")
        self.assertIsNone(rule_stress("vemasta", forms, "vem + asta"), "not a suffix formula")
        self.assertIsNone(rule_stress("vemasta", forms, "vema + -pin"), "spells another word")
        self.assertIsNone(rule_stress("dubakano", forms, "duba + -kano"), "unstressed suffix")
        self.assertIsNone(rule_stress("vemasta", forms, "vema +"), "malformed")

    def test_stressed_suffix_wins_over_doubled_vowel(self) -> None:
        self.assertEqual(rule_stress("aaupin", {"aau"}), "aaupIn")
        self.assertEqual(rule_stress("aaupin", set(), "aau + -pin"), "aaupIn")
        self.assertEqual(rule_stress("aaupin", set()), "aAupin", "not suffixed: no stem")
        self.assertEqual(rule_stress("maasta", {"maa"}), "maastA")
        self.assertEqual(rule_stress("aaupin", {"aau"}, "aaupin"), "aAupin", "not derived")

    def test_no_rule(self) -> None:
        forms = {"aau", "tai"}
        self.assertIsNone(rule_stress("naro", forms))
        self.assertIsNone(rule_stress("maa urra", forms), "several words")
        self.assertIsNone(rule_stress("-kano", forms), "suffix")
        self.assertIsNone(rule_stress("tai", forms), "the suffix alone is no suffixed word")
        self.assertIsNone(rule_stress("aauu", forms), "two doubled vowels")


class IpaTest(unittest.TestCase):
    def test_letters_and_combinations(self) -> None:
        self.assertEqual(ipa("thro"), "txrɔ")
        self.assertEqual(ipa("tsent"), "tsɛnt")
        self.assertEqual(ipa("bemm"), "bɛmm")
        self.assertEqual(ipa("Huli"), "xuli")

    def test_stress_mark_and_syllable_boundary(self) -> None:
        cases = {
            "nAro": "ˈnarɔ",
            "stulkAno": "stulˈkanɔ",
            "vemastA": "ʋɛmaˈsta",
            "bemmkAno": "bɛmmˈkanɔ",
            "daU": "daˈu",
            "maA": "maˈa",
            "zdorpIn": "zdɔrˈpin",
            "mnEmo": "ˈmnɛmɔ",
            "anthrO": "anˈtxrɔ",
        }
        for word, expected in cases.items():
            with self.subTest(word=word):
                self.assertEqual(ipa(word), expected)

    def test_secondary_stress(self) -> None:
        self.assertEqual(ipa("aaupIn"), "aˌauˈpin")
        self.assertEqual(ipa("maA"), "maˈa")
        self.assertEqual(ipa("Aau"), "ˈaau", "the pair holds the primary stress")

    def test_letter_without_sound(self) -> None:
        for word in ("qa", "xa"):
            with self.subTest(word=word), self.assertRaises(ValueError):
                ipa(word)

    def test_phrase(self) -> None:
        self.assertEqual(phrase_ipa(["tu", "nAro", "voO"]), "tu ˈnarɔ ʋɔˈɔ")


class PronunciationFileTest(unittest.TestCase):
    """The computed IPA agrees with pronunciation.md, except the approved fixes."""

    def test_letter_table(self) -> None:
        text = PRONUNCIATION.read_text(encoding="utf-8")
        table = dict(re.findall(r"^\| ([a-z]) \| [^|]+ \| \[([^\]]+)\] \|", text, re.MULTILINE))
        self.assertEqual(table, config.IPA_LETTERS)

    def test_handwritten_examples(self) -> None:
        """Every example with a Cyrillic reading and IPA; generated tables use Latin readings."""
        handwritten = [
            e
            for e in examples(PRONUNCIATION.read_text(encoding="utf-8"))
            if e.ipa is not None and any(ch.casefold() in CYRILLIC_VOWELS for ch in e.reading)
        ]
        self.assertGreater(len(handwritten), 20)
        self.assertIn("aaupin", {e.text for e in handwritten})
        for example in handwritten:
            with self.subTest(line=example.line, text=example.text):
                self.assertEqual(computed_ipa(example), example.ipa)


if __name__ == "__main__":
    unittest.main()
