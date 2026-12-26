"""Golden tests on the real files of the repository."""

import json
import re
import unittest
from collections.abc import Iterator
from typing import Any
from urllib.parse import unquote

from huli_dict import config, files
from huli_dict.blocks import update_blocks
from huli_dict.build import build_data, build_sections, to_json
from huli_dict.dictionary import process
from huli_dict.model import Entry
from huli_dict.phonetics import syllable_count
from huli_dict.render import renderer
from huli_dict.suffix_forms import missing_forms
from tests.html_check import html_problems


class RepositoryTest(unittest.TestCase):
    def setUp(self) -> None:
        text = files.read_text(files.REPO_ROOT / config.DICTIONARY_FILE)
        self.text = text
        self.result = process(text, config.DICTIONARY_FILE)

    def test_dictionary_is_canonical_and_valid(self) -> None:
        self.assertEqual(self.result.errors, ())
        self.assertEqual(self.result.canonical, self.text)

    def test_every_word_of_several_syllables_has_a_stress_or_says_it_is_unknown(self) -> None:
        unset = [
            e.huli
            for e in self.result.entries
            if not (e.stress or e.is_multiword or e.is_suffix) and syllable_count(e.huli) > 1
        ]
        self.assertEqual(unset, [])

    def test_no_suffix_form_is_missing(self) -> None:
        self.assertEqual(missing_forms(self.result.entries), [])

    def test_every_suffix_and_ending_has_defaults_of_a_new_row(self) -> None:
        self.assertEqual(set(config.AFFIX_DEFAULTS), {*config.KNOWN_SUFFIXES, *config.ENDINGS})
        self.assertLessEqual(set(config.PLACE_DEFAULTS), set(config.PLACES))
        for defaults in config.AFFIX_DEFAULTS.values():
            self.assertIn(defaults["place"], config.PLACES)
        for defaults in (*config.AFFIX_DEFAULTS.values(), *config.PLACE_DEFAULTS.values()):
            with self.subTest(defaults=defaults):
                self.assertLessEqual(set(defaults), {"place", "pos", "theme", "n"})
                self.assertIn(defaults.get("pos", ""), {"", *config.PARTS_OF_SPEECH})
                self.assertIn(defaults.get("theme", ""), {"", *config.THEMES})
                self.assertIn(defaults.get("n", ""), {"", config.AUTO_POSITION})

    def test_generated_blocks_are_up_to_date(self) -> None:
        render = renderer(self.result.entries)
        for name, keys in config.GENERATED_BLOCKS.items():
            with self.subTest(file=name):
                text = files.read_text(files.REPO_ROOT / name)
                updated = update_blocks(text, name, keys, render)
                self.assertEqual(updated.issues, ())
                self.assertEqual(updated.text, text)


def strings(value: object) -> Iterator[str]:
    """Every string inside a JSON value, keys included."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for key, item in value.items():
            yield key
            yield from strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from strings(item)


class PageDataTest(unittest.TestCase):
    """build and the Markdown converter on the real dictionary and reference."""

    entries: tuple[Entry, ...]
    data: dict[str, Any]
    sections: dict[str, str]

    @classmethod
    def setUpClass(cls) -> None:
        cls.entries = process(
            files.read_text(files.REPO_ROOT / config.DICTIONARY_FILE), config.DICTIONARY_FILE
        ).entries
        rules = files.read_text(files.REPO_ROOT / config.RULES_FILE)
        sounds = files.read_text(files.REPO_ROOT / config.PRONUNCIATION_FILE)
        source = "https://example.org/blob/main/"
        data = build_data(cls.entries, rules, pronunciation=sounds, revision="r", source=source)
        cls.data = json.loads(to_json(data))
        cls.sections = build_sections(cls.entries, rules, source, sounds)

    def test_every_form_has_a_word(self) -> None:
        forms = [w["form"] for w in self.data["words"]]
        self.assertEqual(len(forms), len(set(forms)))
        self.assertEqual(set(forms), {e.form for e in self.entries})
        meanings = sum(len(w["meanings"]) for w in self.data["words"])
        self.assertEqual(meanings, len(self.entries))

    def test_every_form_can_be_browsed(self) -> None:
        listed = {f for t in self.data["themes"] for f in t["words"]} | set(self.data["unthemed"])
        listed |= {s["form"] for s in self.data["suffixes"]}
        self.assertEqual(listed, {e.form for e in self.entries})

    def test_references_lead_to_sections(self) -> None:
        ids = [s["id"] for s in self.data["sections"]]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(set(ids), set(self.sections))
        for word in self.data["words"]:
            for meaning in word["meanings"]:
                self.assertIn(meaning["section"], ids, word["form"])
        for sentence in self.data["sentences"]:
            self.assertIn(sentence["section"], ids)
        for suffix in [*self.data["suffixes"], *self.data["endings"]]:
            self.assertIn(suffix["section"], ids, suffix["form"])
        for form, found in self.data["mentions"].items():
            self.assertTrue(set(found) <= set(ids), form)

    def test_both_references_have_sections(self) -> None:
        by_file: dict[str, list[str]] = {}
        for section in self.data["sections"]:
            by_file.setdefault(section["file"], []).append(section["id"])
        self.assertEqual(set(by_file), set(config.SECTION_FILES))
        prefix = config.PRONUNCIATION_ID_PREFIX
        self.assertTrue(all(i.startswith(prefix) for i in by_file[config.PRONUNCIATION_KIND]))
        self.assertFalse(any(i.startswith(prefix) for i in by_file[config.RULES_KIND]))

    def test_section_links_resolve(self) -> None:
        ids = {s["id"] for s in self.data["sections"]}
        for section, html in self.sections.items():
            for target in re.findall(r'href="#s=([^"]*)"', html):
                self.assertIn(unquote(target), ids, section)

    def test_sentences(self) -> None:
        kinds = {s["kind"] for s in self.data["sentences"]}
        self.assertEqual(kinds, {"example", "phrase", "dialog"})
        for sentence in self.data["sentences"]:
            self.assertTrue(sentence["huli"].strip() and sentence["uk"].strip(), sentence)
            self.assertNotIn(" / ", sentence["huli"], sentence)

    def test_short_meanings_are_whole(self) -> None:
        for word in self.data["words"]:
            for meaning in word["meanings"]:
                short = meaning["short"]
                with self.subTest(form=word["form"], short=short):
                    self.assertTrue(0 < len(short) <= config.SHORT_MEANING_LENGTH)
                    self.assertEqual(short.count("«"), short.count("»"))
                    self.assertEqual(short.count("("), short.count(")"))
                    self.assertNotRegex(short, r"[,:;/—]…?$")

    def test_word_links_lead_to_words(self) -> None:
        forms = {w["form"] for w in self.data["words"]}
        cards = forms | {s["form"] for s in self.data["suffixes"]}
        endings = {e["form"] for e in self.data["endings"]}
        for word in self.data["words"]:
            for part in word["from"] or []:
                self.assertIn(part, cards | endings, word["form"])
            for meaning in word["meanings"]:
                for run in [*meaning["uk"], *(meaning["note"] or [])]:
                    self.assertIn(run.get("w", next(iter(forms))).casefold(), cards)

    def test_suffix_groups_are_those_of_section_11d(self) -> None:
        groups = [s["group"] for s in self.data["suffixes"]]
        self.assertEqual(list(dict.fromkeys(groups)), list(config.SUFFIX_GROUPS))
        self.assertEqual([s["form"] for s in self.data["suffixes"]], list(config.KNOWN_SUFFIXES))
        self.assertEqual(len(config.KNOWN_SUFFIXES), len(set(config.KNOWN_SUFFIXES)))
        self.assertFalse(set(config.ENDINGS) & set(config.KNOWN_SUFFIXES))
        rules = files.read_text(files.REPO_ROOT / config.RULES_FILE)
        section = rules.split("## 11d.", 1)[1].split("\n## ", 1)[0]
        for name in config.SUFFIX_GROUPS:
            self.assertIn(f"\n{name}:", section.replace("**", ""), name)

    def test_no_markup_left_in_the_data(self) -> None:
        for text in strings(self.data):
            self.assertNotIn("**", text)

    def test_sections_html_is_well_formed(self) -> None:
        for section, html in self.sections.items():
            with self.subTest(section=section):
                problems, text = html_problems(html)
                self.assertEqual(problems, [])
                self.assertNotIn("**", text)


if __name__ == "__main__":
    unittest.main()
