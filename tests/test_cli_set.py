from unittest import mock

from tests.test_cli import CliCase
from tests.test_cli_remove import DICTIONARY, KOMO, MI, NARO

AAU = "aau\t8\t-\tдієслово\tгавкати\taAu\tДієслова\taau\t-tai -pin\t\n"
AAUKANO = "aaukano\t11\t-\tіменник\tсобака\taAukano\tІменники\taau + -kano\t\t\n"


class SetCase(CliCase):
    def setUp(self) -> None:
        super().setUp()
        self.write(DICTIONARY)
        self.assertEqual(self.run_cli("normalize"), (0, f"{self.path}: already canonical\n"))

    def set(self, *args: str, table: str = "") -> str:
        if table:
            self.stdin(table.encode("utf-8"))
        code, out = self.run_cli("set", *args)
        self.assertEqual(code, 0, out)
        self.assertEqual(self.run_cli("normalize")[1].split(": ")[1], "already canonical\n")
        return out

    def refused(self, *args: str, table: str = "", code: int = 1) -> str:
        if table:
            self.stdin(table.encode("utf-8"))
        return self.fails("set", *args, code=code)

    def line(self, form: str) -> list[str]:
        return next(r for r in self.lines() if r[0] == form)

    def lines(self) -> list[list[str]]:
        return [line.split("\t") for line in self.read().splitlines()]


class SetTest(SetCase):
    def test_only_the_told_columns_change(self) -> None:
        out = self.set("Komo", "--uk", "споживати")
        self.assertEqual(self.read(), DICTIONARY.replace("\tїсти\t", "\tспоживати\t"))
        self.assertIn("rows changed: 1\n    komo (place 8), uk: їсти -> споживати\n", out)
        self.assertIn("huli.py generate", out)
        out = self.set("komo", "--uk", "їсти", "--nosuf=", "--nosuf", "kano", "--nosuf=-pin")
        self.assertEqual(self.read(), DICTIONARY)

    def test_an_empty_value_clears(self) -> None:
        out = self.set("komotai", "--note=")
        self.assertEqual(self.line("komotai")[9], "")
        self.assertIn('note: є **komo** -> ""', out)
        out = self.set("komo", "--nosuf=")
        self.assertEqual(self.line("komo")[8], "")
        self.assertIn('huli.py add "komo + -kano" "…"', out)
        self.assertIn('huli.py set "komo" --nosuf=-kano --note "…"', out)
        self.refused("komo", "--uk=")

    def test_nothing_to_change(self) -> None:
        out = self.set("komo", "--uk", "їсти")
        self.assertIn("nothing to change: 1 (komo)", out)
        self.assertNotIn("generate", out)

    def test_several_rows_of_a_form(self) -> None:
        out = self.refused("naro", "--uk", "стан")
        self.assertIn("place 8: мати настрій", out)
        self.assertIn("place 11: настрій", out)
        self.set("naro", "--place", "11", "--uk", "стан")
        self.assertEqual([r[4] for r in self.lines() if r[0] == "naro"], ["мати настрій", "стан"])
        for args in ((), ("--place", "8")):
            with self.subTest(args=args):
                self.write(DICTIONARY)
                self.set("naro", *args, "--stress", "narO")
                self.assertEqual([r[5] for r in self.lines() if r[0] == "naro"], ["narO", "narO"])
        self.assertIn("no row in place '9'", self.refused("naro", "--place", "9", "--uk", "x"))

    def test_two_rows_in_one_place(self) -> None:
        self.write(DICTIONARY + MI.replace("\t10\t", "\t20\t").replace("\tя\t", "\tя сам\t"))
        self.run_cli("normalize")
        self.assertIn("2 rows in place '2'", self.refused("mi", "--place", "2", "--uk", "x"))

    def test_the_order_and_the_place(self) -> None:
        self.set("mi", "--after", "mi urra")
        self.assertEqual((self.line("mi urra")[2], self.line("mi")[2]), ("15", "20"))
        out = self.set("mi urra", "--n", "20")
        self.assertEqual((self.line("mi urra")[2], self.line("mi")[2]), ("20", "10"))
        self.assertIn("place 2 is renumbered", out)
        self.set("mi", "--to-place", "11")
        self.assertEqual(self.line("mi")[1:3], ["11", "20"])
        self.set("komotaipin", "--to-place", "8")
        self.assertEqual(self.line("komotaipin")[1:3], ["8", "-"])
        self.assertIn("no row in place", self.refused("mi", "--after", "komo"))

    def test_a_suffix_row(self) -> None:
        self.set("-tai", "--uk", "бажання")
        self.assertEqual(self.line("-tai")[4], "бажання")

    def test_from_is_corrected_in_all_rows_and_checked(self) -> None:
        self.assertIn("spells", self.refused("komotaipin", "--from", "komo + -pin"))
        self.assertIn("one step", self.refused("komotaipin", "--from", "komo + -tai + -pin"))
        out = self.set("komotaipin", "--from", "komotaipin", "--stress", "?")
        self.assertIn("from: komotai + -pin -> komotaipin", out)

    def test_a_middle_word_that_comes_later(self) -> None:
        rows = DICTIONARY.replace("komotai + -pin", "komo + -tai + -pin").splitlines(True)
        self.write("".join(row for row in rows if not row.startswith("komotai\t")))
        code, out = self.run_cli("add", "komo + -tai", "голодний")
        self.assertEqual(code, 0, out)
        self.assertIn("from: komo + -tai + -pin -> komotai + -pin", out)
        self.assertEqual(self.line("komotaipin")[7], "komotai + -pin")

    def test_stresses_of_derived_words(self) -> None:
        self.write(DICTIONARY + AAU.replace("aau", "zemu").replace("aAu", "zEmu"))
        self.run_cli("normalize")
        self.run_cli("add", "zemu + -kano", "x", "--stress", "zEmukano")
        out = self.set("zemu", "--stress", "zemU")
        self.assertIn("zemukano is zEmukano:", out)
        self.assertIn('set "zemukano" --stress "…"', out)
        self.assertEqual(self.line("zemukano")[5], "zEmukano")
        out = self.set("zemukano", "--stress", "zemUkano")
        self.assertNotIn("derived words", out)

    def test_wrong_calls(self) -> None:
        for args, words in (
            (("komo",), "nothing to change"),
            (("--uk", "x"), "give FORM"),
            (("--place", "8"), "give FORM"),
            (("komo", "--n", "1", "--after", "mi"), "not allowed with"),
            (("komo", "--nosuf", "xyz"), "invalid choice"),
        ):
            with self.subTest(args=args):
                self.assertIn(words, self.refused(*args, code=2))

    def test_errors_name_the_word(self) -> None:
        self.assertIn("error: set 'komo': stress", self.refused("komo", "--stress", "kemO"))
        self.assertIn("set 'zemu': it is not in", self.refused("zemu", "--uk", "x"))
        self.assertIn("still '…'", self.refused("komo", "--uk", "…"))

    def test_a_dry_run(self) -> None:
        add = ("add", "nero", "x", "--place", "8", "--stress", "?")
        for args in (("set", "komo", "--uk", "x"), add):
            with self.subTest(args=args):
                code, dry = self.run_cli(*args, "--dry-run")
                self.assertEqual((code, self.read()), (0, DICTIONARY), dry)
                self.assertEqual(dry.splitlines()[0], "dry run, nothing is written")
                self.assertEqual(dry.splitlines()[1:], self.run_cli(*args)[1].splitlines())
                self.write(DICTIONARY)


class SetTableTest(SetCase):
    def test_many_rows_at_once(self) -> None:
        out = self.set(
            table="huli\tplace\tuk\tstress\tnote\r\n"
            "komo\t\tспоживати\r\n\r\n"
            "naro\t11\tстан\tnarO\n"
            'komotai\t\t\t\t""\n'
            "mi\n"
        )
        self.assertIn("rows changed: 4", out)
        self.assertIn("nothing to change: 1 (mi)", out)
        self.assertEqual(self.line("komo"), KOMO.replace("їсти", "споживати")[:-1].split("\t"))
        self.assertEqual([r[5] for r in self.lines() if r[0] == "naro"], ["narO", "narO"])
        self.assertEqual(self.line("komotai")[9], "")

    def test_rows_of_the_file_can_be_pasted_back(self) -> None:
        header = DICTIONARY.splitlines()[0]
        self.set(table=f"{header}\n{NARO}".replace("мати настрій", "почуватися"))
        self.assertEqual(self.read(), DICTIONARY.replace("мати настрій", "почуватися"))

    def test_a_new_place(self) -> None:
        self.set(table="huli\tplace\tto-place\tn\nnaro\t11\t2\t12\n")
        self.assertIn(["2", "12"], [r[1:3] for r in self.lines() if r[0] == "naro"])

    def test_all_errors_name_their_input_row_and_nothing_changes(self) -> None:
        out = self.refused(table="huli\tuk\nkomo\tx\nnaro\ty\nzemu\tz\nkomo\tw\nkomo\tx\n")
        for words in (
            "input row 2 'naro': it has 2 rows",
            "input row 3 'zemu': it is not in the dictionary",
            "input row 4 'komo': 'uk' is 'w' here, but 'x' in input row 1 'komo'",
        ):
            self.assertIn(words, out)
        self.assertNotIn("input row 5", out)
        out = self.refused(table="huli\tstress\nkomotai\nkomo\tkmO\n")
        self.assertIn("input row 2 'komo': stress 'kmO'", out)
        table = "huli\tplace\tstress\nnaro\t8\tnarO\nnaro\t11\tnAro\n"
        out = self.refused(table=table)
        self.assertIn("'stress' is 'nAro' here, but 'narO' in input row 1", out)

    def test_the_header(self) -> None:
        for table, words in (
            ("komo\tkOmo\n", "does not name the columns"),
            ("huli\tplace\nkomo\t8\n", "no column to change"),
            ("huli\tmeaning\nkomo\tx\n", "unknown column 'meaning'"),
            ("huli\tuk\nkomo\tx\ty\n", "input row 1: 3 columns instead of 2"),
            ("huli\tuk\n", "the input has no rows"),
            ("\n", "the input has no rows"),
        ):
            with self.subTest(table=table):
                self.assertIn(words, self.refused(table=table))

    def test_ctrl_c_changes_nothing(self) -> None:
        with mock.patch("huli_dict.cli_edit.read_input", side_effect=KeyboardInterrupt):
            code, _ = self.run_cli("set")
        self.assertEqual((code, self.read()), (1, DICTIONARY))
