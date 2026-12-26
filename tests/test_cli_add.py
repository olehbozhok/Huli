import os
import re
import shlex
import subprocess
import sys
import unittest
from unittest import mock

from huli_dict import config, files
from huli_dict.cli_edit import quoted
from tests.test_cli import CANONICAL, HEADER, CliCase

KOMO = "komo\t8\t-\tдієслово\tїсти\tkOmo\tДієслова\tkomo\t\t\n"


class AddCase(CliCase):
    def rows(self) -> dict[str, list[str]]:
        """Form -> the columns of its last row."""
        return {line.split("\t")[0]: line.split("\t") for line in self.read().splitlines()[1:]}

    def add(self, *args: str) -> str:
        code, out = self.run_cli("add", *args)
        self.assertEqual(code, 0, out)
        self.assertEqual(self.run_cli("normalize")[1].split(": ")[1], "already canonical\n")
        return out

    def refused(self, *args: str, code: int = 1) -> str:
        """The output of an `add` that must fail and leave the file as it is."""
        return self.fails("add", *args, code=code)


class AddTest(AddCase):
    def test_a_verb_with_all_its_forms_until_check_passes(self) -> None:
        self.write(CANONICAL)
        out = self.add("komo", "їсти", "--place", "8", "--stress", "kOmo")
        self.assertIn("added 'komo': їсти\n    place 8, n -, pos дієслово", out)
        for formula in ("komo + -kano", "komo + -nan", "komo + -tai", "komo + -pin"):
            self.assertIn(f'python huli.py add "{formula}" "…"', out)
        self.assertIn("nosuf", out)
        self.assertIn("python huli.py generate", out)

        self.add("komo+-kano", "ложка", "--stress", "komokAno")
        self.add("komo+-nan", "їжа")
        self.add("komo+-pin", "з'їдене")
        out = self.add("komo+-tai", "голодний")
        self.assertEqual(out.count("huli.py add"), 2)
        self.assertIn('"komotai + -sta"', out)
        out = self.add("komotai+-pin", "голод")
        self.assertIn('"komotai + -sta"', out, "a form missing elsewhere in the family")
        out = self.add(
            "komotai+-sta", "дедалі голодніший", "--nosuf=-pin", "--note", "є **komotaipin**"
        )
        self.assertNotIn("missing", out)

        self.assertEqual(self.run_cli("generate")[0], 0)
        code, out = self.run_cli("check", "--no-todo")
        self.assertEqual(code, 0, out)
        self.assertIn(
            "komotaista\t11e\t-\tстан\tдедалі голодніший\tkomotaistA\tСтани й прикметники"
            "\tkomotai + -sta\t-pin\tє **komotaipin**\n",
            self.read(),
        )

    def test_printed_commands_run_once_filled_in(self) -> None:
        self.write(HEADER + KOMO)
        out = self.add("komo+-tai", "голодний")
        for _ in range(9):
            commands = re.findall(r"python huli\.py (add .*)", out)
            if not commands:
                break
            args = shlex.split(commands[0])
            self.assertEqual(args[-2:], ["--root", self.root.as_posix()])
            self.assertIn("still '…'", self.refused(*args[1:]))
            args[2] = "значення"
            if "--stress" in args:
                args[args.index("--stress") + 1] = "komokAno"
            out = self.add(*args[1:-2])
        self.assertIn("komotaistapin", self.rows())
        self.run_cli("generate")
        self.assertEqual(self.run_cli("check", "--no-todo")[0], 0)

    def test_place_is_required_without_a_formula(self) -> None:
        self.write(HEADER + KOMO)
        self.assertIn("--place is required", self.refused("saka", "x", code=2))
        out = self.refused("komokano", "їжа")
        self.assertIn('python huli.py add "komo + -kano" "їжа"', out)

    def test_usage_errors(self) -> None:
        self.write(CANONICAL)
        for args in (
            ("komo", "їсти", "--place", "8", "--n", "10", "--after", "naro"),
            ("komo", "їсти", "--place", "8", "--nosuf=-xyz"),
            ("naro+-tai", "x", "--underived"),
            ("komo",),
            ("--place", "8"),
            ("--n=",),
            ("--underived",),
            ("--nosuf=-pin",),
            ("komo", "їсти", "зайве", "--place", "8"),
        ):
            with self.subTest(args=args):
                self.refused(*args, code=2)

    def test_options_may_stand_anywhere(self) -> None:
        for args in (
            ("--place", "2", "tu", "ти"),
            ("tu", "--place", "2", "ти"),
            ("tu", "ти", "--place", "2"),
        ):
            with self.subTest(args=args):
                self.write(CANONICAL)
                self.add(*args)
                self.assertEqual(self.rows()["tu"][4], "ти")

    def test_a_word_that_looks_derived(self) -> None:
        self.write(HEADER + KOMO)
        out = self.refused("komotai", "голодний", "--place", "11c")
        self.assertIn('python huli.py add "komo + -tai" "голодний"', out)
        self.assertIn("--underived", out)
        self.assertIn("lacks", self.run_cli("check")[1])
        self.add("komotai", "річка", "--place", "11", "--underived", "--stress", "kOmotai")
        self.assertEqual(self.rows()["komotai"][7], "komotai")
        # Decided once, not asked again.
        out = self.add("komotai", "потік", "--place", "14", "--theme", "Відповіді")
        self.assertIn("already had rows", out)
        self.assertIn("place 11, річка", out)
        self.assertEqual(self.rows()["komotai"][5:8], ["kOmotai", "Відповіді", "komotai"])

    def test_from_of_a_known_form_is_not_contradicted(self) -> None:
        self.write(HEADER + KOMO)
        self.add("komo+-tai", "голодний")
        out = self.refused("komotai", "x", "--place", "11", "--underived")
        self.assertIn("different 'from' values", out)
        self.assertIn("(new row 1)", out)

    def test_the_end_of_the_place_and_after(self) -> None:
        self.write(CANONICAL)
        self.add("tu", "ти", "--place", "2")
        self.add("san", "він", "--place", "2", "--after", "mi")
        self.assertEqual([self.rows()[w][2] for w in ("mi", "san", "tu")], ["10", "15", "20"])
        self.add("ven", "x", "--place", "2", "--n", "15")
        self.assertEqual(
            [self.rows()[w][2] for w in ("mi", "san", "ven", "tu")], ["10", "20", "30", "40"]
        )
        self.assertIn("it is in: 2", self.refused("kin", "x", "--place", "8", "--after", "mi"))

    def test_options_override_the_defaults(self) -> None:
        self.write(HEADER + KOMO)
        self.add("komo+-pin", "x", "--place", "11f", "--theme=", "--pos", "стан", "--n=")
        self.assertEqual(self.rows()["komopin"][1:4], ["11f", "10", "стан"])
        self.assertEqual(self.rows()["komopin"][6], "")

    def test_an_unknown_stress(self) -> None:
        self.write(CANONICAL)
        self.assertIn("or '?' if", self.refused("vema", "втомлений", "--place", "9"))
        out = self.add("vema", "втомлений", "--place", "9", "--stress", "?", "--nosuf=-sta")
        self.assertIn("stress ?", out)
        out = self.add("duba", "лежати", "--place", "8", "--stress", "?")
        self.assertIn('add "duba + -kano" "…" --stress "…"', out)
        self.assertIn('add "duba + -tai" "…" --root', out)
        _, out = self.run_cli("check", "--kind", "stress-gap")
        self.assertIn("words whose stress is not known yet: 2", out)
        self.assertIn("duba (2), vema (", out)
        # A second meaning that knows the stress tells it to the first one.
        self.add("vema", "втома", "--place", "11", "--stress", "vEma")
        self.assertEqual(self.read().count("\tvEma\t"), 2)

    def test_nosuf_takes_both_spellings(self) -> None:
        self.write(CANONICAL)
        out = self.add(
            "stul", "x", "--place", "8", "--nosuf=-pin", "--nosuf", "tai", "--nosuf=-nan"
        )
        self.assertEqual(self.rows()["stul"][8], "-pin -tai -nan")
        self.assertEqual(out.count("huli.py add"), 1)

    def test_errors_before_the_change(self) -> None:
        self.write(CANONICAL.replace("Займенники", "Невідома"))
        out = self.refused("tu", "ти", "--place", "2")
        self.assertIn(":2: unknown theme 'Невідома'", out)
        self.assertIn("fix its errors first", out)

    def test_errors_of_the_new_row_name_it(self) -> None:
        self.write(CANONICAL)
        for args, message in (
            (("tu", "ти", "--place", "99"), "unknown place '99'"),
            (("tu", "ти", "--place", "2", "--pos", "x"), "unknown part of speech 'x'"),
            (("tu", "ти", "--place", "2", "--theme", "x"), "one of: Привітання"),
            (("tu", "ти", "--place", "14"), "has no theme"),
            (("tu", "", "--place", "2"), "empty 'uk'"),
            (("tu", "ти", "--place", "2", "--n", "x"), "not a positive integer"),
            (("komo", "їсти", "--place", "8"), "has no stress"),
            (("du+-tai", "x"), "'du' is not a form"),
            (("naro+-xuz", "x"), "known suffixes"),
            (("mi", "я", "--place", "2", "--n", "20"), "duplicate of line 2"),
        ):
            with self.subTest(args=args):
                self.assertRegex(self.refused(*args), f"error: new row '.*': .*(\n.*)?{message}")

    def test_a_duplicate_that_comes_first_is_the_new_row(self) -> None:
        self.write(CANONICAL)
        out = self.refused("mi", "я", "--place", "2", "--n", "5")
        self.assertIn(":2: duplicate of new row 1", out)

    def test_tabs_and_line_breaks(self) -> None:
        self.write(CANONICAL)
        for args in (
            ("tu", "т\tи", "--place", "2"),
            ("tu", "т\nи", "--place", "2"),
            ("tu", "ти", "--place", "2", "--note", "a\rb"),
            ("t\tu", "ти", "--place", "2"),
            ("na\nro+-tai", "ти"),
        ):
            with self.subTest(args=args):
                self.refused(*args)

    def test_a_missing_file(self) -> None:
        code, out = self.run_cli("add", "tu", "ти", "--place", "2")
        self.assertEqual(code, 1)
        self.assertIn(f"{config.DICTIONARY_FILE} not found", out)

    def test_quoting_for_both_shells(self) -> None:
        for value, expected in (
            ("з'їдене (те)", '"з\'їдене (те)"'),
            ("ціна $5", "'ціна $5'"),
            ("ціна $5 з'їдене", '"…"'),
            ('a "b"', '"…"'),
        ):
            with self.subTest(value=value):
                self.assertEqual(quoted(value), expected)


KOMO_FAMILY = (
    # In no particular order: a note names a word that comes later.
    "komotaista\t11e\t-\tстан\tдедалі голодніший\t\t\tkomotai+-sta\t-pin\tє **komotaipin**\n"
    "komo\t8\t-\tдієслово\tїсти\tkOmo\tДієслова\tkomo\n"
    "komotaipin\t11\t-\tіменник\tголод\t\tІменники\tkomotai + -pin\n"
    "komotai\t11c\t-\tстан\tголодний\t\t\tkomo + -tai\n"
    "komokano\t11\t-\tіменник\tложка\tkomokAno\tІменники\tkomo + -kano\n"
    "komonan\t11\t-\tіменник\tїжа\t\tІменники\tkomo + -nan\n"
    "komopin\t11\t-\tіменник\tз'їдене\t\tІменники\tkomo + -pin\n"
)


class AddRowsTest(AddCase):
    def paste(self, text: str) -> str:
        self.stdin(text.encode("utf-8"))
        return self.add()

    def refused_rows(self, text: str) -> str:
        self.stdin(text.encode("utf-8"))
        return self.refused()

    def test_one_row_goes_to_its_place(self) -> None:
        self.write(CANONICAL)
        out = self.paste("tu\t2\t\tзайменник\t«ти»\t\tЗайменники\ttu\t\t\n")
        self.assertIn("added 'tu': ти\n    place 2, n 20, pos займенник", out)
        self.assertEqual(
            self.read(), CANONICAL + "tu\t2\t20\tзайменник\tти\t\tЗайменники\ttu\t\t\n"
        )

    def test_a_number_of_a_neighbour_puts_the_row_after_it(self) -> None:
        self.write(CANONICAL)
        self.paste("tu\t2\t\t\tти\t\t\ttu\n")
        self.paste("san\t2\t10\t\tвін\t\t\tsan\n")
        self.assertEqual([self.rows()[w][2] for w in ("mi", "san", "tu")], ["10", "20", "30"])

    def test_a_family_in_any_order_with_stripped_tabs(self) -> None:
        self.write(CANONICAL)
        out = self.paste(KOMO_FAMILY)
        self.assertEqual(out.count("added"), 7)
        self.assertLess(out.index("added 'komotaista'"), out.index("added 'komo'"))
        self.assertNotIn("missing", out)
        self.assertEqual(out.count("huli.py generate"), 1)
        self.assertEqual(self.rows()["komotaista"][5:8], ["komotaistA", "", "komotai + -sta"])
        self.run_cli("generate")
        self.assertEqual(self.run_cli("check", "--no-todo")[0], 0)

    def test_missing_forms_are_listed_once(self) -> None:
        self.write(CANONICAL)
        out = self.paste("".join(KOMO_FAMILY.splitlines(keepends=True)[i] for i in (1, 3, 4)))
        self.assertEqual(out.count("still missing"), 1)
        for formula in ("komo + -pin", "komotai + -sta", "komotai + -pin"):
            self.assertEqual(out.count(f'add "{formula}"'), 1)

    def test_a_header_names_the_columns(self) -> None:
        self.write(CANONICAL)
        self.paste("\ufeffuk\thuli\tfrom\tplace\r\n\r\nти\ttu\ttu\t2\r\nвін\tsan\tsan\t2")
        self.assertEqual(self.rows()["tu"][:5], ["tu", "2", "20", "", "ти"])
        self.assertEqual(self.rows()["san"][2], "30")
        self.assertIn("unknown column 'x'", self.refused_rows("huli\tuk\tx\nven\tзнати\t\n"))

    def test_errors_name_the_row(self) -> None:
        self.write(CANONICAL)
        good = "tu\t2\t\t\tти\t\t\ttu\n"
        for second, message in (
            ("komo\t8\t-\t\tїсти\t\t\tkomo\n", "new row 2 'komo': 'komo' has no stress"),
            ("mi\t2\t\t\tя\n", "new row 2 'mi': duplicate of line 2"),
            (good, "new row 2 'tu': duplicate of new row 1"),
            ("narotai\t11c\t-\t\tx\n", "new row 2 'narotai': 'narotai' is 'naro + -tai', but"),
            ("san\t2\t\t\tвін\t\t\tsan" + "\t" * 3 + "\n", "new row 2: 11 columns instead of 10"),
            ("san\t2\t\t\t…\t\t\tsan\n", "new row 2 'san': the meaning is still"),
            ("san\t2\t\t\tв\rін\t\t\tsan\n", "new row 2 'san': 'san': column 'uk' contains"),
        ):
            with self.subTest(second=second):
                self.assertIn(f"error: {message}", self.refused_rows(good + "\n" + second))

    def test_empty_input(self) -> None:
        self.write(CANONICAL)
        for text in ("", "\n \n", HEADER):
            with self.subTest(text=text):
                self.assertIn("the input has no rows", self.refused_rows(text))

    def test_input_that_is_not_utf8(self) -> None:
        self.write(CANONICAL)
        self.stdin("tu\t2\t\t\tти".encode("cp1251"))
        self.assertIn("not valid UTF-8", self.refused())

    def test_a_terminal_reads_to_an_empty_line(self) -> None:
        self.write(CANONICAL)
        stream = self.stdin("tu\t2\t\t\tти\t\t\ttu\r\n\r\nrest\r\n".encode(), terminal=True)
        out = self.add()
        self.assertLess(out.index("finish with an empty line"), out.index("added 'tu'"))
        self.assertEqual(stream.read(), b"rest\r\n")

    def test_ctrl_c_changes_nothing(self) -> None:
        self.write(CANONICAL)
        self.stdin(b"", terminal=True)
        with mock.patch("huli_dict.cli_edit.read_input", side_effect=KeyboardInterrupt):
            self.assertEqual(self.run_cli("add"), (1, f"\n{self.path}: not changed\n"))
        self.assertEqual(self.read(), CANONICAL)

    def test_a_real_pipe_is_read_as_utf8(self) -> None:
        self.write(CANONICAL)
        env = {k: v for k, v in os.environ.items() if k not in ("PYTHONIOENCODING", "PYTHONUTF8")}
        done = subprocess.run(
            [sys.executable, str(files.REPO_ROOT / "huli.py"), "add", "--root", str(self.root)],
            input=KOMO_FAMILY.replace("\n", "\r\n").encode("utf-8"),
            capture_output=True,
            env=env,
        )
        out = done.stdout.decode("utf-8")
        self.assertEqual(done.returncode, 0, out + done.stderr.decode("utf-8"))
        self.assertIn("added 'komopin': з'їдене", out)
        self.assertEqual(self.rows()["komo"][4], "їсти")


if __name__ == "__main__":
    unittest.main()
