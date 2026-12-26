import unittest
from dataclasses import replace
from unittest import mock

from huli_dict import config
from huli_dict.model import Entry
from huli_dict.validate import validate


def messages(*entries: Entry, fill_from: bool = True) -> list[str]:
    """Validate rows placed on lines 2, 3, ... and return 'line: message' strings.

    An empty `from` becomes the form itself (not derived), unless `fill_from` is False.
    """
    numbered = [
        replace(e, line=n, from_=e.from_ or (e.huli if fill_from else ""))
        for n, e in enumerate(entries, start=2)
    ]
    return [f"{i.line}: {i.message}" for i in validate(numbered, "d.tsv")]


class ValidateTest(unittest.TestCase):
    def test_valid_rows(self) -> None:
        rows = [
            Entry("naro", "8", "мати настрій", "nAro", "Дієслова"),
            Entry("naro", "11", "настрій", "nAro", "Іменники"),
            Entry("Huli", "14", "привіт", "hUli", "Привітання та ввічливість"),
            Entry("kee loko", "7", "де?"),
            Entry("-kano", "11a", "те, що"),
            Entry("maa", "7", "питальна частка", "maA"),
        ]
        self.assertEqual(messages(*rows), [])

    def test_required_columns(self) -> None:
        self.assertEqual(
            messages(Entry("", "2", "я"), Entry("mi", "2", "")),
            ["2: empty 'huli'", "3: empty 'uk'"],
        )

    def test_unknown_place_and_theme(self) -> None:
        self.assertEqual(
            messages(Entry("mi", "99", "я", theme="Займенник")),
            ["2: unknown place '99'", "2: unknown theme 'Займенник'"],
        )

    def test_place_14_needs_theme(self) -> None:
        self.assertEqual(
            messages(Entry("si", "14", "так"), Entry("nu", "14", "ні", theme="Відповіді")),
            ["2: 'si' in place '14' has no theme"],
        )

    def test_letters_outside_alphabet(self) -> None:
        self.assertEqual(
            messages(Entry("cawy", "2", "x"), Entry("mi'a", "2", "y"), Entry("мі", "2", "z")),
            [
                "2: 'cawy': characters outside the Huli alphabet: 'c' 'w' 'y'",
                '3: "mi\'a": characters outside the Huli alphabet: "\'"',
                "4: 'мі': characters outside the Huli alphabet: 'м' 'і'",
            ],
        )

    def test_malformed_forms(self) -> None:
        self.assertEqual(
            messages(Entry("-", "11a", "x"), Entry("mi--tu", "2", "y")),
            ["2: '-': malformed form", "3: 'mi--tu': characters outside the Huli alphabet: '-'"],
        )

    def test_onset_clusters(self) -> None:
        self.assertEqual(
            messages(
                Entry("stul", "8", "a"),
                Entry("plumo", "11", "b", "plUmo"),
                Entry("mava plumo", "10", "c"),
                Entry("Plumo", "9", "d", "plUmo"),
                Entry("mrr", "8", "e"),
                Entry("-pko", "11a", "f"),
                Entry("cl", "8", "g"),
            ),
            [
                "3: 'plumo' starts with the cluster 'pl', which is not in ONSET_CLUSTERS",
                "4: 'mava plumo' starts with the cluster 'pl', which is not in ONSET_CLUSTERS",
                "6: 'mrr' starts with the cluster 'mrr', which is not in ONSET_CLUSTERS",
                "7: suffix '-pko' is in no group",
                "8: 'cl': characters outside the Huli alphabet: 'c'",
            ],
        )

    def test_stress_format(self) -> None:
        self.assertEqual(
            messages(
                Entry("naro", "8", "a", "nAro"),
                Entry("naro", "8", "b", "nArO"),
                Entry("loko", "11", "c", "lOka"),
                Entry("mava", "10", "d", "Mava"),
                Entry("bomela", "9", "e", "bomela"),
                Entry("kee loko", "7", "f", "kEe loko"),
            ),
            [
                "2: 'naro' has different 'stress' values: 'nAro' (line 2), 'nArO' (line 3)",
                "3: stress 'nArO' must mark exactly one vowel in uppercase",
                "4: stress 'lOka' does not spell 'loko'",
                "5: stress 'Mava' must mark exactly one vowel in uppercase",
                "6: stress 'bomela' must mark exactly one vowel in uppercase",
                "7: 'kee loko': a form of several words takes no stress",
            ],
        )

    def test_one_syllable_takes_no_stress(self) -> None:
        self.assertEqual(
            messages(Entry("mi", "2", "я", "mI"), Entry("murr", "8", "чути", "mUrr")),
            [
                "2: 'mi': a word of one syllable takes no stress",
                "3: 'murr': a word of one syllable takes no stress",
            ],
        )

    def test_a_stress_not_set_is_an_error(self) -> None:
        entries = [Entry("loko", "11", "місце", line=2), Entry("boma", "9", "добре", "?", line=3)]
        [issue] = [i for i in validate(entries, "d.tsv") if "stress" in i.message]
        self.assertEqual((issue.line, issue.message), (2, "'loko' has no stress"))
        self.assertIn("'nAro'", issue.hint)
        self.assertIn("'?'", issue.hint)

    def test_an_unknown_stress_only_where_a_stress_can_be(self) -> None:
        self.assertEqual(
            messages(
                Entry("mi", "2", "я", "?"),
                Entry("kee loko", "7", "де?", "?"),
                Entry("-kano", "11a", "те, на чому", "?"),
                Entry("-tai", "11c", "хочеться", "-tAi"),
                Entry("-pin", "11f", "річ"),
            ),
            [
                "2: 'mi': a word of one syllable takes no stress",
                "3: 'kee loko': a form of several words takes no stress",
                "4: '-kano': a suffix row takes no stress",
                "5: '-tai': a suffix row takes no stress",
            ],
        )

    def test_stress_contradicting_a_rule(self) -> None:
        self.assertEqual(
            messages(
                Entry("maa", "7", "a", "mAa"),
                Entry("rado", "9", "b", "?"),
                Entry("radosta", "11e", "c", "rAdosta", from_="rado + -sta"),
                Entry("aaupin", "11f", "d", "aAupin", from_="aau + -pin"),
                Entry("aau", "8", "e", "aAu"),
            ),
            [
                "2: stress 'mAa' contradicts the rule of pronunciation.md: 'maA'",
                "4: stress 'rAdosta' contradicts the rule of pronunciation.md: 'radostA'",
                "5: stress 'aAupin' contradicts the rule of pronunciation.md: 'aaupIn'",
            ],
        )

    def test_two_doubled_vowels_need_an_explicit_stress(self) -> None:
        self.assertEqual(
            messages(Entry("maaroo", "11", "a"), Entry("maaree", "11", "b", "maarEe")),
            ["2: 'maaroo' has no stress"],
        )

    def test_from_valid(self) -> None:
        self.assertEqual(
            messages(
                Entry("stul", "8", "сидіти", from_="stul"),
                Entry("stulkano", "11", "стілець", "stulkAno", from_="stul + -kano"),
                Entry("unu", "10", "1", "?"),
                Entry("unua", "10a", "перший", "unUa", from_="unu + -a"),
                Entry("-kano", "11a", "суфікс"),
                Entry("stultai", "11c", "y", "stultAi", from_="stul + -tai"),
                Entry("stultaista", "11e", "z", "stultaistA", from_="stultai + -sta"),
            ),
            [],
        )

    def test_an_ending_comes_last_and_is_no_suffix(self) -> None:
        self.assertEqual(
            messages(
                Entry("du", "10", "2"),
                Entry("dua", "10a", "другий", "dUa", from_="du + -a"),
                Entry("duapin", "11f", "x", "duapIn", from_="du + -a + -pin"),
                Entry("vema", "9", "втомлений", "?", nosuf="-a -pin"),
                Entry("bo", "11", "b", note="число + **-a**"),
            ),
            [
                "4: 'from' of 'duapin': the ending '-a' is not the last part",
                "4: 'from' of 'duapin': 'dua' is in the dictionary; write one step: 'dua + -pin'",
                "5: 'nosuf' of 'vema': '-a' is an ending, not a suffix",
                "6: note of 'bo': **-a** is not a form in the dictionary",
            ],
        )

    def test_suffix_rows_and_groups(self) -> None:
        self.assertEqual(
            messages(
                Entry("-kano", "11a", "те, на чому"),
                Entry("-lo", "11", "суфікс"),
                Entry("-a", "10a", "порядкове число"),
            ),
            ["3: suffix '-lo' is in no group", "4: '-a' is an ending, not a suffix: it has no row"],
        )
        groups = {"Річ": ("-kano", "-pin"), "Інше": ("-kano",)}
        with mock.patch.object(config, "SUFFIX_GROUPS", groups):
            self.assertEqual(
                messages(Entry("-kano", "11a", "те, на чому"), Entry("-kano", "11b", "x")),
                ["2: suffix '-kano' is in several groups: Річ, Інше"],
            )

    def test_from_problems(self) -> None:
        self.assertEqual(
            messages(
                Entry("stul", "8", "сидіти"),
                Entry("stulkano", "11", "a", "stulkAno", from_="stul + -kan"),
                Entry("stulkana", "11", "b", "stulkAna", from_="stul + -kano"),
                Entry("brafi", "11", "c", "brAfi", from_="bro + rafi"),
                Entry("brofi", "11", "c", "brOfi", from_="bro + -fi"),
                Entry("kee loko", "7", "d", from_="-"),
                Entry("-kano", "11a", "e", from_="kano + -a"),
                Entry("stulka", "11", "f", "stUlka", from_="stul+"),
            ),
            [
                "3: 'from' of 'stulkano': unknown suffix '-kan'",
                "3: 'from' of 'stulkano': 'stul + -kan' spells 'stulkan', not 'stulkano'",
                "4: 'from' of 'stulkana': 'stul + -kano' spells 'stulkano', not 'stulkana'",
                "5: 'from' of 'brafi': a formula is one word followed by suffixes",
                "6: 'from' of 'brofi': 'bro' is not a form in the dictionary",
                "6: 'from' of 'brofi': unknown suffix '-fi'",
                "7: 'from' of 'kee loko': a form of several words is not derived by a rule, "
                "but 'from' is '-'",
                "8: 'from' of '-kano': a suffix row is not derived by a rule, "
                "but 'from' is 'kano + -a'",
                "9: 'from' of 'stulka': a formula has at least two parts joined by ' + '",
            ],
        )

    def test_from_skipping_an_existing_form(self) -> None:
        self.assertEqual(
            messages(
                Entry("duba", "8", "лежати", "dUba"),
                Entry("dubatai", "11c", "сонний", "dubatAi", from_="duba + -tai"),
                Entry("dubataipin", "11f", "сонливість", "dubataipIn", from_="duba + -tai + -pin"),
            ),
            [
                "4: 'from' of 'dubataipin': 'dubatai' is in the dictionary; "
                "write one step: 'dubatai + -pin'"
            ],
        )

    def test_from_several_suffixes_without_intermediate_form(self) -> None:
        self.assertEqual(
            messages(
                Entry("duba", "8", "лежати", "dUba"),
                Entry("dubataipin", "11f", "сонливість", "dubataipIn", from_="duba + -tai + -pin"),
            ),
            [],
        )

    def test_from_cycle(self) -> None:
        self.assertEqual(
            messages(
                Entry("lista", "9", "a", "listA", from_="li + -sta"),
                Entry("li", "11", "b", from_="lista + -sta"),
            ),
            [
                "2: 'from' links form a cycle: lista <- li <- lista",
                "3: 'from' of 'li': 'lista + -sta' spells 'listasta', not 'li'",
            ],
        )

    def test_suffixed_form_needs_from(self) -> None:
        self.assertEqual(
            messages(
                Entry("duba", "8", "лежати", "dUba", from_="duba"),
                Entry("dubatai", "11c", "сонний", "dubatAi"),
                Entry("dubataipin", "11f", "сонливість", "dubataipIn"),
                Entry("stul", "8", "сидіти", from_="stul"),
                Entry("stulpin", "11f", "x", "stulpIn", from_="stulpin"),
                Entry("stulpin", "11", "y", "stulpIn"),
                Entry("ka duba", "8", "z", from_="ka duba"),
                fill_from=False,
            ),
            [
                "3: 'dubatai' is 'duba + -tai', but 'from' is empty",
                "4: 'dubataipin' is 'dubatai + -pin', but 'from' is empty",
            ],
        )

    def test_from_of_a_word_not_derived_is_the_form_itself(self) -> None:
        self.assertEqual(
            messages(
                Entry("stul", "8", "сидіти", from_="stul"),
                Entry("Ukraina", "1", "Україна", "ukraIna", from_="Ukraina"),
                Entry("Hou Aro", "9.text", "Новий рік", from_="hou aro"),
                Entry("-kano", "11a", "те, на чому", from_="-kano"),
                fill_from=False,
            ),
            [],
        )

    def test_from_empty_or_dash_is_an_error(self) -> None:
        issues = validate(
            [
                Entry("stul", "8", "сидіти", line=2),
                Entry("kee loko", "7", "де?", line=3),
                Entry("vema", "9", "втомлений", "?", from_="-", line=4),
            ],
            "d.tsv",
        )
        self.assertEqual(
            [f"{i.line}: {i.message}" for i in issues],
            [
                "2: 'from' of 'stul' is empty",
                "3: 'from' of 'kee loko' is empty",
                "4: 'from' of 'vema': '-' is no longer used",
            ],
        )
        self.assertIn("'stul'", issues[0].hint)
        self.assertIn("'vema'", issues[2].hint)

    def test_from_naming_another_word_without_a_formula(self) -> None:
        self.assertEqual(
            messages(
                Entry("stul", "8", "сидіти"),
                Entry("stulka", "11", "x", "stUlka", from_="stul"),
                Entry("vema", "9", "втомлений", "?", from_="vemo"),
            ),
            [
                "3: 'from' of 'stulka': a formula has at least two parts joined by ' + '",
                "4: 'from' of 'vema': a formula has at least two parts joined by ' + '",
            ],
        )

    def test_suffix_likeness_with_the_form_itself_is_accepted(self) -> None:
        self.assertEqual(
            messages(
                Entry("vema", "9", "втомлений", "?", from_="vema"),
                Entry("vemasta", "11e", "x", "vEmasta", from_="vemasta"),
                fill_from=False,
            ),
            [],
        )

    def test_hint_for_an_accidental_suffix_likeness(self) -> None:
        issues = validate(
            [
                Entry("duba", "8", "лежати", "dUba", from_="duba", line=2),
                Entry("dubatai", "11c", "сонний", "dubatAi", line=3),
            ],
            "d.tsv",
        )
        self.assertEqual(len(issues), 1)
        self.assertIn("'dubatai'", issues[0].hint)

    def test_part_of_speech(self) -> None:
        self.assertEqual(
            messages(
                Entry("mi", "2", "я", pos="займенник"),
                Entry("tu", "2", "ти", pos="noun"),
                Entry("tute", "3a", "тут", "tUte", pos="прислівник"),
            ),
            ["3: unknown part of speech 'noun'"],
        )

    def test_position(self) -> None:
        self.assertEqual(
            messages(
                Entry("mi", "2", "я", n="10"),
                Entry("tu", "2", "ти", n="x"),
                Entry("san", "2", "він", n="0"),
                Entry("saan", "2", "вона", "saAn"),
                Entry("lin", "2", "людина", n="-"),
                Entry("ti", "2", "ти", n="--"),
            ),
            [
                "3: 'n' of 'tu' is 'x', not a positive integer or '-'",
                "4: 'n' of 'san' is '0', not a positive integer or '-'",
                "7: 'n' of 'ti' is '--', not a positive integer or '-'",
            ],
        )

    def test_nosuf_against_a_form_that_exists(self) -> None:
        self.assertEqual(
            messages(
                Entry("komo", "8", "їсти", "kOmo", nosuf="-tai -pin"),
                Entry("komotai", "11c", "голодний", "komotAi", from_="komo + -tai"),
                Entry("komopin", "11", "річка", "kOmopin"),  # not derived from komo
            ),
            ["2: 'nosuf' of 'komo' has '-tai', but 'komotai' is in the dictionary"],
        )

    def test_nosuf(self) -> None:
        self.assertEqual(
            messages(
                Entry("stul", "8", "сидіти", nosuf="-kano -tai"),
                Entry("murr", "8", "чути", nosuf="-sta kano -xyz"),
            ),
            [
                "3: 'nosuf' of 'murr': unknown suffix 'kano'",
                "3: 'nosuf' of 'murr': unknown suffix '-xyz'",
            ],
        )

    def test_note_words_exist(self) -> None:
        self.assertEqual(
            messages(
                Entry("sro", "11", "сестра"),
                Entry("rafi", "11", "друг", "rAfi"),
                Entry("kee loko", "7", "де?"),
                Entry("srafi", "11", "дівчина", "srAfi", note="**Sro** + **rafi**"),
                Entry("x", "11", "a", note="як **kee loko**, суфікс **-tai**; ko(mo)"),
                Entry("bo", "11", "b", note="з **ko**(mo) + **nomo**"),
            ),
            [
                "7: note of 'bo': **ko** is not a form in the dictionary",
                "7: note of 'bo': **nomo** is not a form in the dictionary",
            ],
        )

    def test_duplicates_ignore_case_of_form(self) -> None:
        self.assertEqual(
            messages(Entry("mi", "2", "я"), Entry("Mi", "2", "я"), Entry("mi", "13", "я")),
            ["3: duplicate of line 2: 'Mi' in place '2'"],
        )

    def test_shared_from(self) -> None:
        self.assertEqual(
            messages(
                Entry("kura", "8", "жити", "kUra", from_="kura"),
                Entry("kura", "11", "життя", "kUra", from_="ku + -ra"),
            ),
            ["2: 'kura' has different 'from' values: 'kura' (line 2), 'ku + -ra' (line 3)"],
        )

    def test_shared_from_ignores_case(self) -> None:
        self.assertEqual(
            messages(
                Entry("Huli", "1", "мова Huli", "hUli", from_="Huli"),
                Entry("huli", "14", "привіт", "hUli", "Привітання та ввічливість", "huli"),
            ),
            [],
        )


if __name__ == "__main__":
    unittest.main()
