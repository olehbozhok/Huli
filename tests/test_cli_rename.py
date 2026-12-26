from unittest import mock

from huli_dict import config
from tests.test_cli import CliCase
from tests.test_cli_remove import DICTIONARY

TEXT = "**Mi komo** — Я їм.\r\n**komotai** [kɔmɔˈtai]\r\nkOmo\r\n"


class RenameTest(CliCase):
    def setUp(self) -> None:
        super().setUp()
        self.write(DICTIONARY)
        self.assertEqual(self.run_cli("normalize"), (0, f"{self.path}: already canonical\n"))
        self.text = self.root / config.TRANSLATE_FILE
        self.text.write_bytes(TEXT.encode("utf-8"))

    def state(self) -> list[bytes]:
        return [p.read_bytes() for p in sorted(self.root.iterdir())]

    def test_the_dictionary_and_the_texts_change_together(self) -> None:
        code, out = self.run_cli("rename", "komo", "kemo", "--stress", "kEmo")
        self.assertEqual(code, 0, out)
        self.assertEqual(
            self.text.read_bytes().decode("utf-8"),
            "**Mi kemo** — Я їм.\r\n**kemotai** [kɔmɔˈtai]\r\nkOmo\r\n",
        )
        self.assertNotIn("komo", self.read())
        self.assertIn("komotaipin -> kemotaipin, stress komotaipIn -> kemotaipIn", out)
        self.assertIn("note: є **{komo -> kemo}**", out)
        self.assertIn("to_translate.md:1: **Mi {komo -> kemo}** — Я їм.", out)
        self.assertIn("look: IPA in brackets", out)
        self.assertIn("look: 'kOmo' is left", out)
        self.assertIn("huli.py generate", out)

        code, out = self.run_cli("rename", "kemo", "komo", "--stress", "kOmo")
        self.assertEqual((code, self.read()), (0, DICTIONARY), out)
        self.assertEqual(self.text.read_bytes().decode("utf-8"), TEXT)

    def test_a_dry_run_prints_the_same_and_writes_nothing(self) -> None:
        before = self.state()
        args = ("rename", "komo", "kemo", "--stress", "kEmo")
        code, dry = self.run_cli(*args, "--dry-run")
        self.assertEqual((code, self.state()), (0, before))
        self.assertIn("dry run, nothing is written", dry)
        self.assertEqual(dry.splitlines()[1:], self.run_cli(*args)[1].splitlines()[1:])

    def test_a_refusal_changes_no_file(self) -> None:
        before = self.state()
        for args, words in (
            (("komo", "kemo"), "--stress"),
            (("komo", "kemo", "--stress", "nAro"), "stress"),
            (("komo", "naro", "--stress", "?"), "in the dictionary already"),
            (("komotai", "kemotai"), "rename komo"),
            (("-tai", "lai"), "a suffix is not a word"),
        ):
            with self.subTest(args=args):
                self.assertIn(words, self.fails("rename", *args))
                self.assertEqual(self.state(), before)

    def test_a_file_that_cannot_be_written(self) -> None:
        before = self.state()
        with mock.patch("huli_dict.files.write_together", side_effect=PermissionError("in use")):
            out = self.fails("rename", "komo", "kemo", "--stress", "kEmo")
        self.assertIn("in use", out)
        self.assertEqual(self.state(), before)

    def test_both_words_are_required(self) -> None:
        self.fails("rename", "komo", code=2)
