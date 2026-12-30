import json
import unittest

from huli_dict import config
from huli_dict.build import (
    Reference,
    build_data,
    build_sections,
    endings,
    linkable_forms,
    mentions,
    revision_and_source,
    runs,
    sentences,
    short_meaning,
    suffixes,
    themes,
    to_json,
    unthemed,
    words,
)
from huli_dict.model import Entry

ENTRIES = (
    Entry("mi", "2", "я", theme="Займенники"),
    Entry("mi urra", "2", "ми"),
    Entry("kadi", "5.text", "«іноді»", "kAdi", "Час"),
    Entry("aau", "8", "боліти; з **fa** — завдавати болю (комусь)", "aAu", "Дієслова"),
    Entry("duba", "8", "лежати", "?", theme="Дієслова"),
    Entry("fa", "8a", "змусити когось діяти", theme="Частки"),
    Entry("aau", "11", "біль", "aAu", "Іменники"),
    Entry("Hou Aro", "9.text", "стала назва свята, як **rakto boma**"),
    Entry("dubatai", "11c", "сонний", "dubatAi", "Стани й прикметники", "duba + -tai"),
    Entry("sedau", "11.days", "сьогодні", theme="Час"),
    Entry("hou", "9", "новий", "hOu", "Стани й прикметники", "hou"),
    Entry("Huli", "14", "привіт", theme="Привітання та ввічливість"),
)
FORMS = linkable_forms(ENTRIES)


def doc(text: str) -> Reference:
    return Reference.parse(text)


class PlaceTest(unittest.TestCase):
    def test_section_of_place(self) -> None:
        cases = {"11.days": "11", "5.text": "5", "10a.text": "10a", "14": "14", "11c": "11c"}
        for place, section in cases.items():
            with self.subTest(place=place):
                self.assertEqual(config.section_of(place), section)

    def test_every_place_has_a_section(self) -> None:
        for place in config.PLACES:
            self.assertTrue(config.section_of(place))


class WordTest(unittest.TestCase):
    def setUp(self) -> None:
        self.words = {w["form"]: w for w in words(ENTRIES, FORMS)}

    def test_grouped_by_form_in_row_order(self) -> None:
        self.assertEqual(list(self.words)[:4], ["mi", "mi urra", "kadi", "aau"])
        self.assertEqual([m["place"] for m in self.words["aau"]["meanings"]], ["8", "11"])

    def test_meaning(self) -> None:
        self.assertEqual(
            self.words["aau"]["meanings"][0],
            {
                "uk": [{"t": "боліти; з "}, {"w": "fa"}, {"t": " — завдавати болю (комусь)"}],
                "short": "боліти",
                "place": "8",
                "section": "8",
                "theme": "Дієслова",
                "n": None,
                "pos": None,
                "note": None,
                "nosuf": [],
            },
        )
        self.assertEqual(self.words["sedau"]["meanings"][0]["section"], "11")
        self.assertIsNone(self.words["mi urra"]["meanings"][0]["theme"])

    def test_position_part_of_speech_note_and_nosuf(self) -> None:
        rows = [
            Entry("srafi", "11", "дівчина", "srAfi", n="20", pos="іменник", note="**sro** + x"),
            Entry("sro", "11", "сестра", n="10", pos="іменник", nosuf="-pin"),
        ]
        found = {w["form"]: w for w in words(rows, linkable_forms(rows))}
        self.assertEqual(list(found), ["sro", "srafi"], "document order: place, then n")
        [meaning] = found["srafi"]["meanings"]
        self.assertEqual(
            (meaning["n"], meaning["pos"], meaning["note"], meaning["nosuf"]),
            (20, "іменник", [{"w": "sro"}, {"t": " + x"}], []),
        )
        self.assertEqual(found["sro"]["meanings"][0]["nosuf"], ["-pin"])

    def test_automatic_position_follows_numbers_by_the_alphabet(self) -> None:
        rows = [
            Entry("vemasta", "11e", "x", n="-"),
            Entry("-sta", "11e", "суфікс", n="40"),
            Entry("bomasta", "11e", "x", n="-"),
        ]
        found = words(rows, linkable_forms(rows))
        self.assertEqual([w["form"] for w in found], ["-sta", "bomasta", "vemasta"])
        self.assertIsNone(found[1]["meanings"][0]["n"])

    def test_spelling_of_the_dictionary(self) -> None:
        self.assertEqual(self.words["hou aro"]["spelling"], "Hou Aro")
        self.assertEqual(self.words["mi"]["spelling"], "mi")
        rows = [Entry("Ukraina", "1", "Україна", "ukraIna", from_="Ukraina")]
        [word] = words(rows, linkable_forms(rows))
        self.assertEqual((word["form"], word["spelling"]), ("ukraina", "Ukraina"))
        self.assertEqual((word["reading"], word["ipa"]), ("ukraIna", "ukraˈina"))

    def test_known_stress(self) -> None:
        word = self.words["dubatai"]
        self.assertEqual(
            (word["stress"], word["reading"], word["ipa"]), ("dubatAi", "dubatAi", "dubaˈtai")
        )
        self.assertEqual(word["from"], ["duba", "-tai"])

    def test_a_word_not_derived_has_no_from(self) -> None:
        self.assertIsNone(self.words["hou"]["from"], "'from' is the form itself")

    def test_one_syllable_needs_no_stress(self) -> None:
        word = self.words["mi"]
        self.assertEqual((word["stress"], word["reading"], word["ipa"]), ("mi", "mi", "mi"))

    def test_unknown_stress_is_null(self) -> None:
        for form, transcription in (("duba", "duba"), ("huli", "xuli")):
            word = self.words[form]
            self.assertEqual(
                (word["stress"], word["reading"], word["ipa"]), (None, None, transcription)
            )

    def test_phrase_ipa_from_its_words(self) -> None:
        word = self.words["hou aro"]
        self.assertEqual((word["stress"], word["reading"], word["ipa"]), (None, None, "ˈxɔu arɔ"))

    def test_phrase_ipa_leaves_a_word_of_unknown_stress_unmarked(self) -> None:
        entries = [
            Entry("vema", "9", "x", "?"),
            Entry("mava vema", "7", "y"),
            Entry("mava", "10", "z", "mAva"),
        ]
        found = {w["form"]: w["ipa"] for w in words(entries, {e.form: e.huli for e in entries})}
        self.assertEqual(found["mava vema"], "ˈmaʋa ʋɛma")

    def test_from_is_null_unless_derived(self) -> None:
        self.assertIsNone(self.words["hou"]["from"])
        self.assertIsNone(self.words["mi"]["from"])


class RunsTest(unittest.TestCase):
    def test_bold_form_is_a_word_run(self) -> None:
        self.assertEqual(
            runs("з **Mi** і **thro za aro** та *так*", FORMS),
            [{"t": "з "}, {"w": "Mi"}, {"t": " і thro za aro та так"}],
        )

    def test_plain_text(self) -> None:
        self.assertEqual(runs("я", FORMS), [{"t": "я"}])
        self.assertEqual(runs("**mi**", FORMS), [{"w": "mi"}])

    def test_a_name_has_its_dictionary_spelling(self) -> None:
        self.assertEqual(runs("**hou aro**", FORMS), [{"w": "Hou Aro"}])


class ShortMeaningTest(unittest.TestCase):
    def test_equal_variants_stay(self) -> None:
        self.assertEqual(short_meaning("наповнювати; виконувати"), "наповнювати; виконувати")
        self.assertEqual(short_meaning("наповнене; виконане (розділ 11f)"), "наповнене; виконане")
        self.assertEqual(short_meaning("це; цей / ця (перед іменником)"), "це; цей / ця")
        self.assertEqual(short_meaning("багато / великий; перед станом — дуже"), "багато / великий")

    def test_variants_that_do_not_fit_are_left_out(self) -> None:
        self.assertEqual(
            short_meaning("балакати / розмовляти з кимось / спілкуватися"),
            "балакати / розмовляти з кимось",
        )

    def test_explanations_are_left_out(self) -> None:
        self.assertEqual(short_meaning("боліти; з **fa** — завдавати"), "боліти")
        self.assertEqual(short_meaning("людина (розділ 3c)"), "людина")
        self.assertEqual(short_meaning("дзвін — звук (розділ 8)"), "дзвін")
        self.assertEqual(short_meaning("кожен; з **urra** — усі"), "кожен")
        self.assertEqual(
            short_meaning("позначає приналежність: X + **de** + те, чому X належить"),
            "позначає приналежність",
        )
        self.assertEqual(
            short_meaning("питальна частка в кінці речення: позначає, що речення — питання."),
            "питальна частка в кінці речення",
        )

    def test_quotes_and_parentheses_stay_whole(self) -> None:
        self.assertEqual(
            short_meaning("питальне слово «навіщо?» / «з якою метою?»"), "питальне слово «навіщо?»"
        )
        self.assertEqual(short_meaning("слово «так: ні / хто»; x"), "слово «так: ні / хто»; x")
        long = short_meaning("дуже довге значення з назвою «перше друге третє четверте»")
        self.assertEqual(long, "дуже довге значення з назвою…")
        self.assertEqual(
            short_meaning("(перше друге третє четверте п'яте шосте сьоме)"),
            "перше друге третє четверте п'яте шосте…",
        )

    def test_markup_and_quotes(self) -> None:
        self.assertEqual(short_meaning("«іноді»"), "іноді")
        self.assertEqual(short_meaning("«що», «щоб»"), "«що», «щоб»")
        self.assertEqual(short_meaning("як **rakto boma**"), "як rakto boma")

    def test_starting_with_an_end_keeps_the_text(self) -> None:
        self.assertEqual(short_meaning("(скільки часу) тому (розділ 11)"), "(скільки часу) тому")

    def test_long_text_is_cut_after_a_word(self) -> None:
        self.assertEqual(
            short_meaning("дедалі більше хочеться подзвонити в дзвін"),
            "дедалі більше хочеться подзвонити…",
            "no preposition at the end",
        )
        long = short_meaning("стала назва свята «Новий рік», як стала фраза **rakto boma**")
        self.assertLessEqual(len(long), config.SHORT_MEANING_LENGTH)
        self.assertTrue(long.endswith("…"))
        self.assertEqual(len(short_meaning("а" * 60)), config.SHORT_MEANING_LENGTH)


class GroupsTest(unittest.TestCase):
    def test_themes_in_config_order_words_by_alphabet(self) -> None:
        self.assertEqual(
            [(t["name"], t["words"]) for t in themes(ENTRIES)],
            [
                ("Привітання та ввічливість", ["huli"]),
                ("Займенники", ["mi"]),
                ("Дієслова", ["aau", "duba"]),
                ("Стани й прикметники", ["dubatai", "hou"]),
                ("Іменники", ["aau"]),
                ("Час", ["kadi", "sedau"]),
                ("Частки", ["fa"]),
            ],
        )

    def test_unthemed_forms(self) -> None:
        self.assertEqual(unthemed(ENTRIES), ["mi urra", "hou aro"])

    def test_suffix_rows_are_not_unthemed(self) -> None:
        rows = [*ENTRIES, Entry("-tai", "11c", "стан «хочеться»", pos="суфікс")]
        self.assertEqual(unthemed(rows), ["mi urra", "hou aro"])

    def test_suffixes_by_group_with_the_section_of_their_row(self) -> None:
        rows = [
            *ENTRIES,
            Entry("-tai", "11c", "стан «хочеться»", pos="суфікс"),
            Entry("-kano", "11a", "те, на чому", pos="суфікс"),
        ]
        self.assertEqual(
            [(s["form"], s["section"], s["group"]) for s in suffixes(rows)],
            [
                ("-kano", "11a", "Річ"),
                ("-nan", None, "Річ"),
                ("-pin", None, "Річ"),
                ("-tai", "11c", "Стан"),
                ("-sta", None, "Стан"),
            ],
        )
        self.assertEqual(
            [s["form"] for s in suffixes(ENTRIES)], list(config.KNOWN_SUFFIXES), "config order"
        )

    def test_endings(self) -> None:
        self.assertEqual(endings(), [{"form": "-a", "section": "10a"}])


class SentenceTest(unittest.TestCase):
    def found(self, body: str) -> list[tuple[str, str, str]]:
        return [
            (s["huli"], s["uk"], s["kind"]) for s in sentences(doc("## 5. Час\n" + body), FORMS)
        ]

    def test_example_with_place(self) -> None:
        result = sentences(
            doc("# T\n- **Mi** — я\n## 5. Час\n\n- **Mi luma** — Я говорю (саме зараз)."), FORMS
        )
        self.assertEqual(
            result,
            [
                {
                    "huli": "Mi luma",
                    "uk": "Я говорю (саме зараз).",
                    "section": "5",
                    "line": 5,
                    "kind": "example",
                }
            ],
        )

    def test_variants_are_separate_sentences(self) -> None:
        self.assertEqual(
            self.found(
                "- **Mi murr tu** = **Mi tu murr** — Я чую тебе.\n  - **A b** / **B a** — X"
            ),
            [
                ("Mi murr tu", "Я чую тебе.", "example"),
                ("Mi tu murr", "Я чую тебе.", "example"),
                ("A b", "X", "example"),
                ("B a", "X", "example"),
            ],
        )

    def test_question_and_answer_stay_together(self) -> None:
        self.assertEqual(
            self.found("- **Tu murr mi maa?** — **Si.** — Ти мене чуєш? — Так."),
            [("Tu murr mi maa? — Si.", "Ти мене чуєш? — Так.", "example")],
        )

    def test_several_examples_in_one_item(self) -> None:
        self.assertEqual(
            self.found(
                "- місце — **lena**: **Mi lena tute** — Я тут; **Mi ta lena tamo** — Я був там; "
                "так само: **Voe lena tute maa?** — Тут є вода?, **Voe ni lena tute** — Немає;\n"
                "- **stul** (сидіти) → **stulkano** — стілець;\n"
                "- **dek unu** — 11, **dudek** — 20"
            ),
            [
                ("Mi lena tute", "Я тут", "example"),
                ("Mi ta lena tamo", "Я був там", "example"),
                ("Voe lena tute maa?", "Тут є вода?", "example"),
                ("Voe ni lena tute", "Немає", "example"),
                ("stulkano", "стілець", "example"),
                ("dek unu", "11", "example"),
                ("dudek", "20", "example"),
            ],
        )

    def test_parentheses_are_not_split(self) -> None:
        self.assertEqual(
            self.found("- **Tu naro voo?** — Як справи? (відповідь: **Mi naro vema**)"),
            [("Tu naro voo?", "Як справи? (відповідь: Mi naro vema)", "example")],
        )

    def test_translation_ends_where_prose_begins(self) -> None:
        self.assertEqual(
            self.found(
                "- **Mi ven tu kura** — Я знаю. Окреме речення **Tu kura** — це інше.\n"
                "- **Vidi do mi!** — Дивись! (**Mi vidi do** прочиталося б як «я». Тому **x**.)"
            ),
            [("Mi ven tu kura", "Я знаю.", "example"), ("Vidi do mi!", "Дивись!", "example")],
        )

    def test_a_translation_has_no_more_sentences_than_the_huli_text(self) -> None:
        self.assertEqual(
            self.found(
                "- Назви: **Hou aro boma!** — З роком! Слово пишуть з великої: **Mi es x** — Я.\n"
                "- **Mi vidi. Har es boma** — Я бачу. Усе добре. Це проза.\n"
                "- **Par do!** — Вибач! / Вибачте!\n"
                "- **Mi luma** — Я говорю (зараз. Не завжди)."
            ),
            [
                ("Hou aro boma!", "З роком!", "example"),
                ("Mi es x", "Я.", "example"),
                ("Mi vidi. Har es boma", "Я бачу. Усе добре.", "example"),
                ("Par do!", "Вибач! / Вибачте!", "example"),
                ("Mi luma", "Я говорю (зараз. Не завжди).", "example"),
            ],
        )

    def test_patterns_and_formulas_are_not_sentences(self) -> None:
        self.assertEqual(
            self.found("- **na + дієслово** — дія\n- **duba** + **-tai** — x\n- текст **mi** — я"),
            [],
        )

    def test_a_dictionary_form_alone_is_a_definition(self) -> None:
        self.assertEqual(
            self.found(
                "- **duba** — лежати\n- **Mi urra,** — ми\n- **-tai** — «хочеться»\n"
                "- **Huli!** — Привіт!\n- **Hou Aro.** — Новий рік.\n- **tai** — x\n"
                "- **mi duba** — я лежу\n\n"
                "| Huli | Переклад |\n|---|---|\n| **Huli** | Привіт |"
            ),
            [
                ("Huli!", "Привіт!", "example"),
                ("Hou Aro.", "Новий рік.", "example"),
                ("tai", "x", "example"),
                ("mi duba", "я лежу", "example"),
                ("Huli", "Привіт", "phrase"),
            ],
        )

    def test_generated_blocks_are_skipped(self) -> None:
        body = "<!-- generated: themes -->\n- **Huli** — привіт\n<!-- /generated -->\n"
        self.assertEqual(self.found(body), [])

    def test_phrase_table(self) -> None:
        self.assertEqual(
            self.found(
                "| Huli | Переклад |\n|---|---|\n"
                "| **Mi murr tu** / **Mi tu murr** | Я чую тебе |\n"
                "| **Doke** | Дякую |\n| нема | x |\n\n"
                "| a | b | c |\n|---|---|---|\n| **x** | y | z |"
            ),
            [
                ("Mi murr tu", "Я чую тебе", "phrase"),
                ("Mi tu murr", "Я чую тебе", "phrase"),
                ("Doke", "Дякую", "phrase"),
            ],
        )

    def test_dialog_pairs(self) -> None:
        self.assertEqual(
            self.found(
                "**A:** Huli! Tu naro voo?\\\n— Привіт! Як ти?\\\n"
                "**B:** Mi naro boma.\\\n"  # no translation line: skipped
                "**A:** Tu iri maa?\\\n— Ти йдеш?"
            ),
            [
                ("Huli! Tu naro voo?", "Привіт! Як ти?", "dialog"),
                ("Tu iri maa?", "Ти йдеш?", "dialog"),
            ],
        )


class MentionsTest(unittest.TestCase):
    def test_bold_forms_by_section(self) -> None:
        text = (
            "**mi** перед розділами\n## 2. Займенники\n**mi**, **Mi**, **mi urra**\n"
            "## 11c. **-tai**\n**mi** і **Mi luma** і **-tai**\n"
        )
        self.assertEqual(
            mentions([doc(text)], FORMS), {"-tai": ["11c"], "mi": ["2", "11c"], "mi urra": ["2"]}
        )

    def test_pronunciation_mentions_skip_the_stress_table(self) -> None:
        sounds = Reference.parse(PRONUNCIATION, config.PRONUNCIATION_KIND)
        found = mentions([doc("## 2. Займенники\n**mi**\n"), sounds], FORMS)
        self.assertEqual(found, {"mi": ["2", "p5"]})
        self.assertNotIn("duba", found)  # only in the generated table


PRONUNCIATION = (
    "# Вимова\n**duba** у вступі\n## 1. Абетка\nЛітери.\n## Про письмо\nТекст.\n"
    "## 5. Наголос\n**mi** — «мі»\n<!-- generated: stress hash=000000000000 -->\n"
    "| **duba** | дУба |\n<!-- /generated -->\n"
)


class PronunciationSectionsTest(unittest.TestCase):
    def test_ids_are_namespaced(self) -> None:
        sounds = Reference.parse(PRONUNCIATION, config.PRONUNCIATION_KIND)
        self.assertEqual([s.id for s in sounds.sections], ["p1", "p-про-письмо", "p5"])

    def test_data_and_html_cover_both_files(self) -> None:
        rules = "## 1. Загальні принципи\nТекст.\n## 5. Час\nТекст.\n"
        data = build_data(ENTRIES, rules, pronunciation=PRONUNCIATION, revision="r", source="s/")
        self.assertEqual(
            [(s["id"], s["file"], s["anchor"]) for s in data["sections"]],
            [
                ("1", "rules", "1-загальні-принципи"),
                ("5", "rules", "5-час"),
                ("p1", "pronunciation", "1-абетка"),
                ("p-про-письмо", "pronunciation", "про-письмо"),
                ("p5", "pronunciation", "5-наголос"),
            ],
        )
        html = build_sections(ENTRIES, rules, "s/", PRONUNCIATION)
        self.assertEqual(list(html), ["1", "5", "p1", "p-про-письмо", "p5"])
        self.assertIn("Наголос", html["p5"])

    def test_colliding_ids_are_refused(self) -> None:
        rules = "## p1\nРозділ без номера, з назвою як id вимови.\n"
        with self.assertRaises(ValueError):
            build_data(ENTRIES, rules, pronunciation=PRONUNCIATION, revision="r", source="s/")
        with self.assertRaises(ValueError):
            build_sections(ENTRIES, rules, "s/", PRONUNCIATION)


class OutputTest(unittest.TestCase):
    def test_revision_and_source(self) -> None:
        self.assertEqual(
            revision_and_source({}),
            ("local", f"{config.REPOSITORY_URL}/blob/{config.SOURCE_BRANCH}/"),
        )
        self.assertEqual(
            revision_and_source({"GITHUB_SHA": "02b3d3c0ffee", "GITHUB_REPOSITORY": "o/r"}),
            ("02b3d3c", "https://github.com/o/r/blob/main/"),
        )
        with self.assertRaises(ValueError):
            revision_and_source({"GITHUB_SERVER_URL": "http://h", "GITHUB_REPOSITORY": "o/r"})

    def test_data_layout(self) -> None:
        data = build_data(ENTRIES, "## 2. Займенники\n- **Mi** — я\n", revision="r", source="s")
        self.assertEqual(
            set(data),
            {
                "schema",
                "revision",
                "source",
                "words",
                "suffixes",
                "endings",
                "themes",
                "unthemed",
                "sections",
                "sentences",
                "mentions",
            },
        )
        self.assertEqual(data["schema"], config.DATA_SCHEMA)
        self.assertEqual(
            data["sections"],
            [{"id": "2", "title": "Займенники", "anchor": "2-займенники", "file": "rules"}],
        )

    def test_json_is_deterministic(self) -> None:
        text = to_json({"b": [1, "ї"], "a": None})
        self.assertEqual(text, '{"a":null,"b":[1,"ї"]}\n')
        self.assertEqual(json.loads(text), {"a": None, "b": [1, "ї"]})


if __name__ == "__main__":
    unittest.main()
