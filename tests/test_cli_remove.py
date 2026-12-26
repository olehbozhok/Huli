import unittest

from huli_dict import config
from tests.test_cli import HEADER, CliCase

STATES = "Стани й прикметники"
KOMO = "komo\t8\t-\tдієслово\tїсти\tkOmo\tДієслова\tkomo\t-kano -pin\t\n"
KOMOTAI = f"komotai\t11c\t-\tстан\tголодний\tkomotAi\t{STATES}\tkomo + -tai\t-sta\tє **komo**\n"
KOMOTAIPIN = "komotaipin\t11\t-\tіменник\tголод\tkomotaipIn\tІменники\tkomotai + -pin\t\t\n"
MI = "mi\t2\t10\tзайменник\tя\t\tЗайменники\tmi\t\t\n"
MI_URRA = "mi urra\t2\t15\tзайменник\tми; багато **mi**\t\t\tmi urra\t\t\n"
NARO = (
    "naro\t8\t-\tдієслово\tмати настрій\tnAro\tДієслова\tnaro\t-kano -tai -pin\t\n"
    "naro\t11\t10\tіменник\tнастрій\tnAro\tІменники\tnaro\t\t\n"
)
SUFFIX = "-tai\t11c\t10\tсуфікс\tхочеться\t\t\t-tai\t\t\n"
DICTIONARY = HEADER + SUFFIX + KOMO + KOMOTAI + KOMOTAIPIN + MI + MI_URRA + NARO


class RemoveTest(CliCase):
    def setUp(self) -> None:
        super().setUp()
        self.write(DICTIONARY)
        self.assertEqual(self.run_cli("normalize"), (0, f"{self.path}: already canonical\n"))

    def remove(self, *args: str) -> str:
        code, out = self.run_cli("remove", *args)
        self.assertEqual(code, 0, out)
        self.assertIn("huli.py generate", out)
        return out

    def test_a_removal_is_undone_by_pasting_the_rows(self) -> None:
        for args, rows in (
            (("Mi",), MI),
            (("mi urra",), MI_URRA),
            (("naro", "--place", "11"), NARO.splitlines(keepends=True)[1]),
            (("naro", "--all"), NARO),
            (("komo", "--with-derived"), KOMO + KOMOTAI + KOMOTAIPIN),
        ):
            with self.subTest(args=args):
                out = self.remove(*args)
                self.assertIn("huli.py add --root", out)
                removed = set(rows.splitlines())
                self.assertLessEqual(removed, set(out.splitlines()))
                self.assertFalse(removed & set(self.read().splitlines()))
                pasted = "".join(f"{line}\n" for line in out.splitlines() if line.count("\t") == 9)
                self.stdin(pasted.encode("utf-8"))
                self.assertEqual(self.run_cli("add")[0], 0)
                self.assertEqual(self.read(), DICTIONARY)

    def test_a_dry_run_writes_nothing(self) -> None:
        dry = self.remove("komotaipin", "--dry-run")
        self.assertEqual(self.read(), DICTIONARY)
        self.assertIn("dry run, nothing is written", dry)
        self.assertNotIn("to undo", dry)
        real = self.remove("komotaipin")
        self.assertEqual(dry.splitlines()[1:], real.splitlines()[2:])

    def test_a_removed_suffix_form_is_missing(self) -> None:
        out = self.remove("komotaipin")
        self.assertIn('python huli.py add "komotai + -pin" "…" --root', out)
        self.assertNotIn("missing", self.remove("naro", "--all"))

    def test_refusals(self) -> None:
        for args, message in (
            (("naro",), "place 11: настрій"),
            (("komo",), "komotaipin = komotai + -pin: голод"),
            (("zzz",), "not in the dictionary"),
            (("mi", "--place", "8"), "place 2: я"),
            (("-tai",), "SUFFIX_GROUPS"),
            (("--dry-run", "naro"), "--all"),
        ):
            with self.subTest(args=args):
                self.assertIn(message, self.fails("remove", *args))

    def test_a_note_that_names_the_word_stops_the_removal(self) -> None:
        self.write(DICTIONARY.replace("\tmi\t\t\n", "\tmi\t\tдив. **naro**\n"))
        for args in (("naro", "--all"), ("naro", "--all", "--dry-run")):
            out = self.fails("remove", *args)
            self.assertIn("note of 'mi': **naro** is not a form in the dictionary", out)
        self.remove("naro", "--place", "8")

    def test_usage_errors(self) -> None:
        for args in ((), ("mi", "tu"), ("naro", "--all", "--place", "8"), ("-xuz",)):
            with self.subTest(args=args):
                self.fails("remove", *args, code=2)

    def test_where_the_word_is_still_named(self) -> None:
        self.run_cli("generate")
        rules = self.rules.read_bytes().decode("utf-8")
        self.rules.write_bytes((rules + "\r\n- **Mi komo** — Я їм.\r\n**tu urra**").encode("utf-8"))
        translate = self.root / config.TRANSLATE_FILE
        translate.write_bytes("Mi mi.\\\nЯ.\n".encode())
        (self.root / "decisions.md").write_bytes(b"mi")
        texts = {p: p.read_bytes() for p in self.root.glob("*.md")}
        out = self.remove("mi")
        self.assertIn("    mi urra (place 2)\n    mi urra (place 2), uk: ми; багато **mi**\n", out)
        number = len(rules.split("\r\n")) + 1
        self.assertIn(f"{config.RULES_FILE}:{number}: - **Mi komo** — Я їм.\n", out)
        self.assertIn(f"{config.TRANSLATE_FILE}, lines: 1\n", out)
        self.assertIn(f"{config.TRANSLATE_FILE}:1: Mi mi.\\\n", out)
        self.assertNotIn("decisions", out)
        self.assertEqual(texts, {p: p.read_bytes() for p in self.root.glob("*.md")})
        # The word is still in the dictionary: nothing in the texts is out of place.
        self.assertNotIn("still in", self.remove("naro", "--place", "8"))

    def test_a_text_that_is_not_there(self) -> None:
        self.assertIn(f"{config.TRANSLATE_FILE}: not searched", self.remove("mi"))


if __name__ == "__main__":
    unittest.main()
