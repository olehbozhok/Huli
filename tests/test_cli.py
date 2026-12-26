import contextlib
import io
import json
import os
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

from huli_dict import config
from huli_dict.cli import main, make_server

HEADER = "huli\tplace\tn\tpos\tuk\tstress\ttheme\tfrom\tnosuf\tnote\n"
OLD_HEADER = "huli\tplace\tuk\tstress\ttheme\tfrom\n"
"""The columns before `n`, `pos`, `nosuf` and `note`: such a file is still read."""
CANONICAL = (
    HEADER
    + "mi\t2\t10\tзайменник\tя\t\tЗайменники\tmi\t\t\n"
    + "naro\t8\t10\tдієслово\tмати настрій\tnAro\tДієслова\tnaro\t-kano -nan -tai -pin\t\n"
)
INCOMPLETE = (
    HEADER
    + "komo\t8\t10\tдієслово\tїсти\tkOmo\tДієслова\tkomo\t-nan\t\n"
    + "komotai\t11c\t-\tстан\tголодний\tkomotAi\t\tkomo + -tai\t\t\n"
    + "stul\t8\t20\tдієслово\tсидіти\t\tДієслова\tstul\t-kano -nan -tai\t\n"
)
"""Sound rows without some of their suffix forms."""
MESSY = (
    "uk\thuli\tplace\tstress\ttheme\tfrom\tpos\tnosuf\r\n"
    "мати  настрій\tnaro\t8\tnAro\tДієслова\tnaro\tдієслово\t-kano  -nan -tai -pin\r\n"
    "я\t mi\t2\t\tЗайменники\tmi \tзайменник\t\r\n"
)


def empty_blocks(file_name: str) -> str:
    """A reference file with every expected block, empty, between lines of text."""
    parts = ["# Title", ""]
    for key in config.GENERATED_BLOCKS[file_name]:
        parts += ["Text:", f"<!-- generated: {key} -->", "<!-- /generated -->", ""]
    return "\n".join(parts)


class CliCase(unittest.TestCase):
    """Runs commands on files in a temporary directory."""

    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.path = self.root / config.DICTIONARY_FILE
        self.rules = self.root / config.RULES_FILE
        self.pronunciation = self.root / config.PRONUNCIATION_FILE
        rules = empty_blocks(config.RULES_FILE).replace("\n", "\r\n")
        self.rules.write_bytes(rules.encode("utf-8"))
        self.pronunciation.write_bytes(empty_blocks(config.PRONUNCIATION_FILE).encode("utf-8"))

    def run_cli(self, *args: str) -> tuple[int, str]:
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            try:
                code = main([*args, "--root", str(self.root)])
            except SystemExit as exit_:
                code = int(exit_.code or 0)
        return code, out.getvalue()

    def write(self, text: str) -> None:
        self.path.write_bytes(text.encode("utf-8"))

    def read(self) -> str:
        return self.path.read_bytes().decode("utf-8")

    def stdin(self, data: bytes, *, terminal: bool = False) -> io.BytesIO:
        """Make `data` the standard input for the rest of the test."""
        stream = io.BytesIO(data)
        fake = mock.patch("sys.stdin", mock.Mock(buffer=stream, isatty=lambda: terminal))
        fake.start()
        self.addCleanup(fake.stop)
        return stream

    def fails(self, *args: str, code: int = 1) -> str:
        """The output of a command that must fail and leave the dictionary as it is."""
        before = self.path.read_bytes()
        result, out = self.run_cli(*args)
        self.assertEqual(result, code, out)
        self.assertEqual(self.path.read_bytes(), before)
        self.assertIn("error:", out)
        self.assertNotIn("Traceback", out)
        self.assertNotRegex(out, r"line 0|:0:")
        return out


class CliTest(CliCase):
    def test_normalize_rewrites_and_is_idempotent(self) -> None:
        self.write(MESSY)
        code, out = self.run_cli("normalize")
        self.assertEqual((code, self.read()), (0, CANONICAL))
        self.assertIn("normalized", out)
        code, out = self.run_cli("normalize")
        self.assertEqual((code, self.read()), (0, CANONICAL))
        self.assertIn("already canonical", out)

    def test_normalize_brings_a_file_of_the_old_columns_to_the_new_ones(self) -> None:
        self.write(OLD_HEADER + "tu\t2\tти\t\t\ttu\nmi\t2\t«я»\t\t\tmi\nnaro\t8\tx\tnAro\t\tnaro\n")
        code, out = self.run_cli("check", "--no-todo")
        self.assertEqual(code, 1)
        self.assertIn("not in canonical form", out)
        self.assertEqual(self.run_cli("normalize")[0], 0)
        self.assertEqual(
            self.read(),
            HEADER
            + "mi\t2\t20\t\tя\t\t\tmi\t\t\n"
            + "naro\t8\t10\t\tx\tnAro\t\tnaro\t\t\n"
            + "tu\t2\t10\t\tти\t\t\ttu\t\t\n",
        )

    def test_normalize_reports_errors_with_new_line_numbers(self) -> None:
        self.write(OLD_HEADER + "naro\t8\tx\t\tНевідома\t\nmi\t2\tя\t\t\t\n")
        code, out = self.run_cli("normalize")
        self.assertEqual(code, 1)
        self.assertIn(":3: unknown theme 'Невідома'", out)

    def test_normalize_does_not_rewrite_broken_rows(self) -> None:
        broken = OLD_HEADER + "mi\t2\n"
        self.write(broken)
        code, out = self.run_cli("normalize")
        self.assertEqual((code, self.read()), (1, broken))
        self.assertIn("not rewritten", out)

    def test_check_ok(self) -> None:
        self.write(CANONICAL)
        self.assertEqual(self.run_cli("generate")[0], 0)
        code, out = self.run_cli("check")
        self.assertEqual(code, 0, out)
        self.assertIn("2 rows, 0 errors", out)

    def test_check_prints_the_todo_report_after_the_errors(self) -> None:
        self.write(
            CANONICAL
            + "dubatai\t8\t20\tдієслово\tслово\tdubatAi\tДієслова\t\t-kano -nan -tai -pin\t\n"
            + "duba\t8\t30\tдієслово\tслово\t\tДієслова\tduba\t-kano -nan -pin\t\n"
        )
        self.run_cli("normalize")
        self.run_cli("generate")
        self.pronunciation.write_bytes(
            (self.pronunciation.read_text("utf-8") + "Приклад: **mi** — «мі»\n").encode("utf-8")
        )
        code, out = self.run_cli("check")
        self.assertEqual(code, 1, out)
        self.assertLess(out.index("error:"), out.index("to do:"))
        self.assertIn("'dubatai' is 'duba + -tai', but 'from' is empty", out)
        self.assertIn("pronunciation.md:", out)
        self.assertIn("«мі» -> mi", out)

        code, out = self.run_cli("check", "--no-todo")
        self.assertEqual(code, 1, out)
        self.assertNotIn("to do", out)

    def test_todo_does_not_change_the_exit_code(self) -> None:
        self.write(CANONICAL)
        self.run_cli("generate")
        self.pronunciation.write_bytes(
            (self.pronunciation.read_text("utf-8") + "**mi** — «мі»\n").encode("utf-8")
        )
        code, out = self.run_cli("check")
        self.assertEqual(code, 0, out)
        self.assertIn("«мі» -> mi", out)

    def test_generate_fills_blocks_keeps_line_ends_and_is_idempotent(self) -> None:
        self.write(CANONICAL)
        code, out = self.run_cli("generate", "--check")
        self.assertEqual(code, 1)
        self.assertIn("out of date", out)

        code, out = self.run_cli("generate")
        self.assertEqual(code, 0, out)
        rules = self.rules.read_bytes().decode("utf-8")
        self.assertIn("| **mi** | я |\r\n", rules)
        self.assertNotIn("\r\r", rules)
        self.assertIn("| **naro** | nAro | [ˈnarɔ] |\n", self.pronunciation.read_text("utf-8"))

        before = (self.rules.read_bytes(), self.pronunciation.read_bytes())
        self.assertEqual(self.run_cli("generate")[0], 0)
        self.assertEqual(self.run_cli("generate", "--check")[0], 0)
        self.assertEqual((self.rules.read_bytes(), self.pronunciation.read_bytes()), before)

    def test_generate_stops_on_hand_edit(self) -> None:
        self.write(CANONICAL)
        self.run_cli("generate")
        edited = self.pronunciation.read_text("utf-8").replace("nAro", "nArO")
        self.pronunciation.write_bytes(edited.encode("utf-8"))
        code, out = self.run_cli("generate")
        self.assertEqual(code, 1)
        self.assertIn("block 'stress' was edited by hand", out)
        self.assertEqual(self.pronunciation.read_text("utf-8"), edited)
        code, out = self.run_cli("check")
        self.assertEqual(code, 1)
        self.assertIn("edited by hand", out)

    def test_generate_refuses_a_dictionary_with_errors(self) -> None:
        self.write(OLD_HEADER + "mi\t99\tя\t\t\t\n")
        before = self.rules.read_bytes()
        code, out = self.run_cli("generate")
        self.assertEqual((code, self.rules.read_bytes()), (1, before))
        self.assertIn("fix the dictionary errors first", out)

    def test_check_changes_nothing_and_reports(self) -> None:
        self.write(MESSY)
        code, out = self.run_cli("check")
        self.assertEqual((code, self.read()), (1, MESSY))
        self.assertIn("not in canonical form", out)

    def test_not_utf8(self) -> None:
        self.path.write_bytes(OLD_HEADER.encode("utf-8") + "mi\t2\tя\t\t\t\n".encode("cp1251"))
        code, out = self.run_cli("check")
        self.assertEqual(code, 1)
        self.assertIn("not valid UTF-8", out)
        self.assertIn("hint:", out)

    def test_missing_file(self) -> None:
        code, out = self.run_cli("check")
        self.assertEqual(code, 1)
        self.assertIn("not found", out)

    def write_incomplete(self) -> None:
        """A sound dictionary with up-to-date blocks and three words that lack 5 forms."""
        self.write(INCOMPLETE)
        self.assertEqual(self.run_cli("generate")[0], 0)

    def test_missing_suffix_forms_are_errors_of_check(self) -> None:
        self.write_incomplete()
        code, out = self.run_cli("check")
        self.assertEqual(code, 1, out)
        self.assertIn(":2: 'komo' lacks suffix forms: komokano, komopin\n    hint: ", out)
        self.assertIn(":3: 'komotai' lacks suffix forms: komotaista, komotaipin\n", out)
        self.assertIn(":4: 'stul' lacks suffix forms: stulpin\n", out)
        self.assertIn("3 rows, 3 errors", out)
        self.assertNotIn("hidden", out)
        self.assertNotIn("komopin", out.split("to do: ")[1])

        errors = out.split("\nto do: ")[0]
        self.assertEqual(self.run_cli("check", "--no-todo"), (1, errors))

    def test_a_row_or_nosuf_settles_a_missing_form(self) -> None:
        self.write(
            HEADER
            + "stul\t8\t20\tдієслово\tсидіти\t\tДієслова\tstul\t-kano -nan -tai\t\n"
            + "stulpin\t11\t10\tіменник\tслід\tstulpIn\t\tstul + -pin\t\t\n"
        )
        self.run_cli("generate")
        code, out = self.run_cli("check", "--no-todo")
        self.assertEqual(code, 0, out)

    def test_forms_left_out_through_nosuf_are_listed_after_the_todo(self) -> None:
        self.write(CANONICAL)
        self.run_cli("generate")
        code, out = self.run_cli("check")
        self.assertEqual(code, 0, out)
        self.assertIn("suffix forms not added: 4 (left out through 'nosuf')\n", out)
        self.assertIn("  -nan: 1\n    naronan (3)\n", out)
        _, out = self.run_cli("check", "--word", "naro", "--suffix", "kano")
        self.assertIn("suffix forms not added: 1 ", out)
        self.assertIn(":3: narokano: no reason given\n", out)
        self.assertNotIn("not added", self.run_cli("check", "--kind", "no-pos")[1])
        self.assertNotIn("not added", self.run_cli("check", "--no-todo")[1])

    def test_missing_suffix_forms_do_not_stop_the_other_commands(self) -> None:
        self.write_incomplete()
        for command in (("normalize",), ("generate",), ("generate", "--check"), ("build",)):
            with self.subTest(command=command):
                code, out = self.run_cli(*command)
                self.assertEqual(code, 0, out)
                self.assertNotIn("suffix forms", out)

    def test_check_compares_the_blocks_of_a_dictionary_with_missing_forms(self) -> None:
        self.write(INCOMPLETE)
        code, out = self.run_cli("check")
        self.assertEqual(code, 1, out)
        self.assertEqual(out.count("generated blocks are out of date"), 2)
        self.assertIn("3 rows, 5 errors", out)

    def test_check_with_other_errors_still_reports_missing_forms(self) -> None:
        self.write(INCOMPLETE.replace("\t8\t20\t", "\t99\t20\t"))
        _, out = self.run_cli("check", "--no-todo")
        self.assertIn("unknown place '99'", out)
        self.assertIn("'stul' lacks suffix forms", out)

    def test_check_with_broken_rows_does_not_look_for_missing_forms(self) -> None:
        self.write(INCOMPLETE + "komopin\t11\n")
        code, out = self.run_cli("check")
        self.assertEqual(code, 1, out)
        self.assertIn("suffix forms not checked, fix the broken rows first", out)
        self.assertNotIn("lacks suffix forms", out)
        self.assertIn("3 rows, 1 errors", out)

    def test_filters_narrow_the_print_but_not_the_result_of_check(self) -> None:
        self.write_incomplete()
        # (arguments, what is printed of the missing forms, hidden forms)
        cases: tuple[tuple[tuple[str, ...], list[str], int], ...] = (
            (("--kind", "suffix-form"), ["komokano, komopin", "komotaista, komotaipin"], 0),
            (("--suffix=-pin",), ["komopin", "komotaipin", "stulpin"], 2),
            (("--word", "Komo", "--suffix=-pin"), ["komopin", "komotaipin"], 3),
            (("--max-depth", "0"), ["komokano, komopin", "stulpin"], 2),
            (("--kind", "no-pos"), [], 5),
            (("--suffix", "kano", "--kind", "no-pos"), [], 5),
        )
        for args, printed, hidden in cases:
            with self.subTest(args=args):
                code, out = self.run_cli("check", *args)
                self.assertEqual(code, 1, out)
                self.assertIn("3 rows, 3 errors", out)
                for forms in printed:
                    self.assertIn(f"lacks suffix forms: {forms}\n", out)
                if hidden:
                    self.assertEqual(out.count("lacks suffix forms"), len(printed))
                    self.assertIn(f"missing suffix forms hidden by the filters: {hidden}\n", out)
                else:
                    self.assertNotIn("hidden", out)

    def test_filters_never_hide_other_errors(self) -> None:
        self.write(INCOMPLETE.replace("\t8\t20\t", "\t99\t20\t"))
        code, out = self.run_cli("check", "--word", "komo", "--suffix=-pin")
        self.assertEqual(code, 1, out)
        self.assertIn("unknown place '99'", out)

    def test_filters_narrow_the_todo_report(self) -> None:
        self.write(CANONICAL + "tu\t2\t20\t\tти\t\t\ttu\t\t\n")
        self.run_cli("generate")
        code, out = self.run_cli("check")
        self.assertEqual(code, 0, out)
        total = int(out.split("to do: ")[1].split()[0])
        code, out = self.run_cli("check", "--kind", "no-pos")
        self.assertEqual(code, 0, out)
        self.assertIn(f"to do: 1 of {total}\n", out)
        self.assertIn("tu (4)", out)
        _, out = self.run_cli("check", "--suffix=-pin")
        self.assertIn(f"to do: 0 of {total}\n", out)

    def test_check_filter_usage_errors(self) -> None:
        self.write(CANONICAL)
        for args in (
            ("--no-todo", "--kind", "no-pos"),
            ("--word", "zzz"),
            ("--kind", "nothing"),
            ("--suffix", "-xyz"),
            ("--suffix", "-tai"),
            ("--max-depth", "-1"),
        ):
            with self.subTest(args=args):
                code, out = self.run_cli("check", *args)
                self.assertEqual(code, 2, out)
                self.assertIn("error:", out)
                self.assertNotIn("rows,", out)

    def test_wrong_invocation(self) -> None:
        out = io.StringIO()
        with contextlib.redirect_stderr(out), self.assertRaises(SystemExit) as raised:
            main(["frobnicate"])
        self.assertEqual(raised.exception.code, 2)


class BuildTest(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "repo"
        self.root.mkdir()
        (self.root / config.DICTIONARY_FILE).write_bytes(CANONICAL.encode("utf-8"))
        rules = "# Довідник\n## 2. Займенники\n- **Mi naro** — Мій настрій\n## 8. Дієслова\n"
        (self.root / config.RULES_FILE).write_bytes(rules.encode("utf-8"))
        sounds = "# Вимова\n## 5. Наголос\n**mi** — «мі»\n"
        (self.root / config.PRONUNCIATION_FILE).write_bytes(sounds.encode("utf-8"))
        self.site = self.root / config.SITE_DIR
        (self.site / "js").mkdir(parents=True)
        (self.site / "index.html").write_bytes(b"<!DOCTYPE html>")
        (self.site / "js" / "app.js").write_bytes(b"// app")
        (self.site / "jsconfig.json").write_bytes(b"{}")
        (self.site / "js" / "types.js").write_bytes(b"export {};")
        self.out = Path(temp.name) / "out"
        environment = mock.patch.dict(os.environ)
        environment.start()
        self.addCleanup(environment.stop)
        for name in ("GITHUB_SHA", "GITHUB_REPOSITORY", "GITHUB_SERVER_URL"):
            os.environ.pop(name, None)

    def run_cli(self, *args: str) -> tuple[int, str]:
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = main([*args, "--root", str(self.root)])
        return code, out.getvalue()

    def built(self) -> list[str]:
        found = [p for p in self.out.rglob("*") if p.is_file()]
        return sorted(p.relative_to(self.out).as_posix() for p in found)

    def test_build_writes_the_page(self) -> None:
        code, out = self.run_cli("build", "--out", str(self.out))
        self.assertEqual(code, 0, out)
        self.assertEqual(
            self.built(),
            [config.BUILD_MARKER, "data.json", "index.html", "js/app.js", "sections.json"],
        )
        data = json.loads((self.out / config.DATA_FILE).read_bytes().decode("utf-8"))
        self.assertEqual(data["revision"], "local")
        self.assertEqual([w["form"] for w in data["words"]], ["mi", "naro"])
        self.assertEqual(data["sentences"][0]["huli"], "Mi naro")
        sections = json.loads((self.out / config.SECTIONS_FILE).read_bytes().decode("utf-8"))
        self.assertEqual(list(sections), ["2", "8", "p5"])

    def test_build_is_deterministic_and_replaces_an_earlier_build(self) -> None:
        self.run_cli("build", "--out", str(self.out))
        first = {name: (self.out / name).read_bytes() for name in self.built()}
        (self.out / "stale.js").write_bytes(b"old")
        code, _ = self.run_cli("build", "--out", str(self.out))
        self.assertEqual(code, 0)
        self.assertEqual({name: (self.out / name).read_bytes() for name in self.built()}, first)
        self.assertTrue(first["data.json"].endswith(b"}\n"))
        self.assertNotIn(b"\r", first["data.json"])

    def test_build_in_actions_names_the_commit(self) -> None:
        os.environ.update({"GITHUB_SHA": "0123456789abcdef", "GITHUB_REPOSITORY": "o/r"})
        self.run_cli("build", "--out", str(self.out))
        data = json.loads((self.out / config.DATA_FILE).read_bytes().decode("utf-8"))
        self.assertEqual(
            (data["revision"], data["source"]),
            ("0123456", "https://github.com/o/r/blob/main/"),
        )

    def test_build_without_site_dir(self) -> None:
        for path in sorted(self.site.rglob("*"), reverse=True):
            path.rmdir() if path.is_dir() else path.unlink()
        self.site.rmdir()
        self.assertEqual(self.run_cli("build", "--out", str(self.out))[0], 0)
        self.assertEqual(self.built(), [config.BUILD_MARKER, "data.json", "sections.json"])

    def test_build_writes_nothing_on_dictionary_errors(self) -> None:
        dictionary = OLD_HEADER + "mi\t99\tя\t\t\t\n"
        (self.root / config.DICTIONARY_FILE).write_bytes(dictionary.encode())
        code, out = self.run_cli("build", "--out", str(self.out))
        self.assertEqual(code, 1)
        self.assertIn("not built", out)
        self.assertFalse(self.out.exists())

    def test_build_refuses_a_foreign_directory(self) -> None:
        self.out.mkdir()
        (self.out / "notes.txt").write_bytes(b"mine")
        code, out = self.run_cli("build", "--out", str(self.out))
        self.assertEqual(code, 1)
        self.assertIn("holds no earlier build", out)
        self.assertEqual(self.built(), ["notes.txt"])
        (self.out / "notes.txt").unlink()
        (self.out / config.DATA_FILE).write_bytes(b"{}")  # looks like a build, has no marker
        self.assertEqual(self.run_cli("build", "--out", str(self.out))[0], 1)
        self.assertEqual(self.built(), [config.DATA_FILE])
        for protected in (self.root, self.site, self.root.parent, self.site / "out"):
            with self.subTest(out=protected):
                code, out = self.run_cli("build", "--out", str(protected))
                self.assertEqual(code, 1)
                self.assertIn("choose another directory", out)
        self.assertTrue((self.site / "index.html").is_file())

    def test_build_refuses_a_source_that_is_not_https(self) -> None:
        os.environ.update({"GITHUB_SERVER_URL": "http://git.local", "GITHUB_REPOSITORY": "o/r"})
        code, out = self.run_cli("build", "--out", str(self.out))
        self.assertEqual(code, 1)
        self.assertIn("not an https:// address", out)
        self.assertFalse(self.out.exists())

    def test_default_build_dir(self) -> None:
        self.assertEqual(self.run_cli("build")[0], 0)
        self.assertTrue((self.root / config.BUILD_DIR / config.DATA_FILE).is_file())

    def test_server_serves_the_build(self) -> None:
        self.run_cli("build", "--out", str(self.out))
        server = make_server(self.out, "127.0.0.1", 0)
        self.addCleanup(server.server_close)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        address = f"http://127.0.0.1:{server.server_port}"
        cases = (
            ("data.json", "application/json; charset=utf-8"),
            ("js/app.js", "text/javascript; charset=utf-8"),
        )
        with contextlib.redirect_stderr(io.StringIO()):  # the request log
            for name, content_type in cases:
                with urllib.request.urlopen(f"{address}/{name}") as response:
                    self.assertEqual(response.headers["Content-Type"], content_type)
                    self.assertEqual(response.read(), (self.out / name).read_bytes())
            with urllib.request.urlopen(f"{address}/") as response:
                self.assertEqual(response.read(), (self.out / "index.html").read_bytes())
            with self.assertRaises(urllib.error.HTTPError) as caught:
                urllib.request.urlopen(f"{address}/js/")
            caught.exception.close()
            self.assertEqual(caught.exception.code, 404)


if __name__ == "__main__":
    unittest.main()
