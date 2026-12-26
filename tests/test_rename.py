import unittest

from huli_dict import config, files
from huli_dict.dictionary import process, process_rows
from huli_dict.edit import EditError
from huli_dict.rename import Renamed, RenamedText, Renaming, Tree, rename_rows, rename_texts
from tests.test_cli import HEADER


def row(huli: str, stress: str = "", from_: str = "", uk: str = "слово", note: str = "") -> str:
    return "\t".join([huli, "1", "", "іменник", uk, stress, "", from_ or huli, "", note]) + "\n"


def rename(rows: str, old: str, new: str, stress: str | None = None) -> Renaming:
    return rename_rows(process(HEADER + rows, "d.tsv").entries, old, new, stress)


def stresses(renaming: Renaming) -> dict[str, str]:
    return {w.new: w.new_stress for w in renaming.tree.values()}


KOMO = (
    row("komo", "kOmo")
    + row("komokano", "komokAno", "komo + -kano")
    + row("komotai", "komotAi", "komo + -tai")
    + row("komotaista", "komotaistA", "komotai + -sta")
)


class RenameRowsTest(unittest.TestCase):
    def test_the_tree_gets_new_forms_formulas_and_stresses(self) -> None:
        renaming = rename(KOMO, "komo", "kasemo", "kasEmo")
        self.assertEqual(
            {(e.huli, e.from_, e.stress) for e in renaming.entries},
            {
                ("kasemo", "kasemo", "kasEmo"),
                ("kasemokano", "kasemo + -kano", "kasemokAno"),
                ("kasemotai", "kasemo + -tai", "kasemotAi"),
                ("kasemotaista", "kasemotai + -sta", "kasemotaistA"),
            },
        )

    def test_a_stress_in_the_base_follows_the_base(self) -> None:
        kvar = row("kvar") + row("kvara", "kvAra", "kvar + -a")
        self.assertEqual(stresses(rename(kvar, "kvar", "zemun", "zemUn"))["zemuna"], "zemUna")
        self.assertEqual(stresses(rename(kvar, "kvar", "zemun", "?"))["zemuna"], "?")
        self.assertEqual(stresses(rename(kvar, "kvar", "zem"))["zema"], "zEma")
        aau = row("aau", "aAu") + row("aaukano", "aAukano", "aau + -kano")
        self.assertEqual(stresses(rename(aau, "aau", "zemu", "zemU"))["zemukano"], "zemUkano")

    def test_an_unknown_stress_stays_unknown(self) -> None:
        renaming = rename(row("naro", "?") + row("narokano", "?", "naro + -kano"), "naro", "nero")
        self.assertEqual(stresses(renaming), {"nero": "?", "nerokano": "?"})

    def test_the_stress_is_told_or_follows_a_rule(self) -> None:
        with self.assertRaises(EditError) as raised:
            rename(KOMO, "komo", "kemo")
        self.assertIn("--stress", raised.exception.hint)
        self.assertEqual(stresses(rename(KOMO, "komo", "kemoo"))["kemoo"], "kemoO")
        self.assertEqual(stresses(rename(KOMO, "komo", "kem"))["kem"], "")

    def test_a_change_of_case_alone(self) -> None:
        rows = row("ukraina", "ukraIna") + row("ukrainakano", "ukraInakano", "ukraina + -kano")
        renaming = rename(rows, "ukraina", "Ukraina")
        self.assertEqual([e.huli for e in renaming.entries], ["Ukraina", "ukrainakano"])
        self.assertEqual(renaming.entries[1].from_, "Ukraina + -kano")
        self.assertEqual(stresses(renaming), {"Ukraina": "ukraIna", "ukrainakano": "ukraInakano"})

    def test_phrases_meanings_and_notes(self) -> None:
        rows = (
            row("mi")
            + row("urra", "Urra", uk="багато; **mi urra**", note="не **urrakano**")
            + row("mi urra", uk="ми")
        )
        renaming = rename(rows, "urra", "orra", "Orra")
        self.assertEqual(
            [(e.huli, e.from_, e.uk, e.note) for e in renaming.entries if e.form != "mi"],
            [
                ("mi orra", "mi orra", "ми", ""),
                ("orra", "orra", "багато; **mi orra**", "не **urrakano**"),
            ],
        )
        phrase = rename(rows, "mi urra", "mi orra")
        self.assertEqual({e.huli for e in phrase.entries}, {"mi", "urra", "mi orra"})

    def test_all_collisions_are_named(self) -> None:
        rows = KOMO + row("kemo", "kEmo") + row("kemotai", "kemotAi", "kemo + -tai")
        with self.assertRaises(EditError) as raised:
            rename(rows, "komo", "kemo", "kEmo")
        self.assertIn("komo -> kemo", raised.exception.hint)
        self.assertIn("komotai -> kemotai", raised.exception.hint)

    def test_what_cannot_be_renamed(self) -> None:
        for old, new, words in (
            ("komotaista", "kemo", ("it is derived", "rename komo,")),
            ("-tai", "kemo", ("a suffix is not a word",)),
            ("komo", "-tai", ("cannot become a suffix",)),
            ("zemu", "kemo", ("not in the dictionary",)),
            ("komo", "komo", ("spelled so already",)),
        ):
            with self.subTest(old=old, new=new), self.assertRaises(EditError) as raised:
                rename(KOMO, old, new, "?")
            for part in words:
                self.assertIn(part, f"{raised.exception.message} {raised.exception.hint}")

    def test_a_word_that_now_looks_derived_is_named(self) -> None:
        rows = row("komo", "kOmo") + row("zemotai", "zemotAi", "zemotai")
        renaming = rename(rows, "komo", "zemo", "?")
        self.assertEqual(renaming.likenesses, ("zemotai looks like zemo + -tai",))


TREE: Tree = {
    "komo": Renamed("komo", "kemo", "kOmo", "kEmo"),
    "komotai": Renamed("komotai", "kemotai", "komotAi", "kemotAi"),
}


def in_text(text: str, tree: Tree = TREE, name: str = config.RULES_FILE) -> RenamedText:
    return rename_texts({name: text}, tree)[name]


class RenameTextsTest(unittest.TestCase):
    def test_words_change_and_all_else_stays(self) -> None:
        result = in_text("**Komo**,  mi komotai\\\r\nkomon, -komo, `komo`, komo.md [komo]\nkomo")
        self.assertEqual(
            result.text, "**Kemo**,  mi kemotai\\\r\nkomon, -komo, `komo`, komo.md [komo]\nkemo"
        )
        self.assertEqual(
            result.changed,
            {1: "**{Komo -> Kemo}**,  mi {komotai -> kemotai}\\", 3: "{komo -> kemo}"},
        )
        self.assertEqual(result.doubts, {})

    def test_generated_blocks_are_left(self) -> None:
        text = "<!-- generated: themes -->\nkomo\n<!-- /generated -->\n"
        self.assertEqual(in_text(text).text, text)

    def test_lines_to_look_at(self) -> None:
        for line, after, reason in (
            ("komo (kOmo)", "kemo (kOmo)", "'kOmo' is left"),
            ("**komo** [ˈkɔmɔ]", "**kemo** [ˈkɔmɔ]", "IPA in brackets"),
            ("**komo** — «кОмо»", "**kemo** — «кОмо»", "a Cyrillic reading"),
            ("| **komo** | кОмо |", "| **kemo** | кОмо |", "a Cyrillic reading"),
            ("**ko**(mo) + **nomo**", "**ko**(mo) + **nomo**", "'komo' written in parts"),
            ("komo, kemo", "kemo, kemo", "'kemo' was here before"),
        ):
            with self.subTest(line=line):
                result = in_text(line)
                self.assertEqual(result.text, after)
                self.assertEqual(result.doubts, {1: (reason,)})
        self.assertEqual(in_text("komo [їсти] «їжа»").doubts, {})

    def test_a_capital_that_may_be_the_stress(self) -> None:
        result = in_text("Ake", {"ake": Renamed("ake", "eke", "Ake", "eKe")})
        self.assertEqual(result.text, "Eke")
        self.assertIn("may be its stress", result.doubts[1][0])

    def test_the_name_of_the_language_is_left(self) -> None:
        text = "Huli, komo"
        result = in_text(text, {"huli": Renamed("huli", "holi", "?", "?")})
        self.assertEqual((result.text, result.changed, list(result.doubts)), (text, {}, [1]))

    def test_a_link_to_a_changed_heading(self) -> None:
        texts = {
            "a.md": "## Слово komo\n[тут](#слово-komo)\n",
            "b.md": "[там](a.md#слово-komo) [інше](b.md#слово-komo)\n",
        }
        result = rename_texts(texts, TREE)
        self.assertEqual(result["b.md"].text, texts["b.md"])
        self.assertIn("is broken", result["a.md"].doubts[2][0])
        self.assertEqual(len(result["b.md"].doubts[1]), 1)


class RoundTripTest(unittest.TestCase):
    def test_there_and_back_restores_the_real_files(self) -> None:
        """A few words of different kinds; the whole dictionary takes too long for a test."""
        dictionary = files.read_text(files.REPO_ROOT / config.DICTIONARY_FILE)
        entries = process(dictionary, "d.tsv").entries
        texts = {n: files.read_text(files.REPO_ROOT / n) for n in config.TEXT_FILES}
        chosen = [e for e in entries if e.huli in ("komo", "mi", "kvar", "Ukraina", "urra")]
        self.assertTrue(chosen)
        for word in {e.form: e for e in chosen}.values():
            with self.subTest(word=word.huli):
                target = "Zemupu" if word.huli[0].isupper() else "zemupu"
                there = rename_rows(entries, word.huli, target, "zemUpu")
                renamed = process_rows(there.entries, "d.tsv")
                self.assertEqual(renamed.errors, ())
                new_texts = {n: r.text for n, r in rename_texts(texts, there.tree).items()}
                self.assertNotEqual(new_texts, texts)
                back = rename_rows(renamed.entries, target, word.huli, word.stress)
                self.assertEqual(process_rows(back.entries, "d.tsv").canonical, dictionary)
                restored = rename_texts(new_texts, back.tree)
                self.assertEqual({n: r.text for n, r in restored.items()}, texts)
