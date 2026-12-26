"""The pre-commit hook, run by git in a throwaway repository."""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from huli_dict import config

REPO = Path(__file__).resolve().parent.parent
GIT = shutil.which("git")
# Git for Windows runs hooks with its own sh, which need not be on PATH.
SH = shutil.which("sh") or (os.name == "nt" and GIT)

HEADER = "huli\tplace\tn\tpos\tuk\tstress\ttheme\tfrom\tnosuf\tnote\n"
DICTIONARY = (
    HEADER
    + "mi\t2\t10\tзайменник\tя\t\tЗайменники\tmi\t\t\n"
    + "naro\t8\t10\tдієслово\tмати настрій\tnAro\tДієслова\tnaro\t-kano -nan -tai -pin\t\n"
)


def empty_blocks(file_name: str) -> str:
    parts = ["# Title", ""]
    for key in config.GENERATED_BLOCKS.get(file_name, ()):
        parts += ["Text:", f"<!-- generated: {key} -->", "<!-- /generated -->", ""]
    return "\n".join(parts)


@unittest.skipUnless(GIT and SH, "git or sh is not available")
class PreCommitHookTest(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        shutil.copytree(
            REPO / "huli_dict",
            self.root / "huli_dict",
            ignore=shutil.ignore_patterns("__pycache__"),
        )
        shutil.copytree(REPO / ".githooks", self.root / ".githooks")
        for name in ("huli.py", "format_md.py", ".gitignore"):
            shutil.copy(REPO / name, self.root / name)
        for name in (config.RULES_FILE, config.PRONUNCIATION_FILE, "to_translate.md"):
            self.write(name, empty_blocks(name))
        self.write(config.DICTIONARY_FILE, DICTIONARY)

        # The hook looks for python3 or python: put the running interpreter first.
        self.env = dict(os.environ)
        self.env["PATH"] = os.pathsep.join([str(Path(sys.executable).parent), self.env["PATH"]])
        self.env.pop("GIT_DIR", None)
        self.env.pop("GIT_INDEX_FILE", None)
        self.git("init", "-q")
        for key, value in (
            ("user.name", "test"),
            ("user.email", "test@example.invalid"),
            ("core.autocrlf", "false"),
            ("core.hooksPath", ".githooks"),
            ("commit.gpgsign", "false"),
        ):
            self.git("config", key, value)
        self.git("add", "-A")
        commit = self.commit()
        self.assertEqual(commit.returncode, 0, commit.stderr)
        self.assertEqual(self.status(), "")

    def write(self, name: str, text: str) -> None:
        (self.root / name).write_bytes(text.encode("utf-8"))

    def git(self, *args: str) -> str:
        done = subprocess.run(
            [str(GIT), *args],
            cwd=self.root,
            env=self.env,
            capture_output=True,
            encoding="utf-8",
            check=True,
        )
        return done.stdout

    def commit(self) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [str(GIT), "commit", "-q", "-m", "change"],
            cwd=self.root,
            env=self.env,
            capture_output=True,
            encoding="utf-8",
            check=False,
        )

    def status(self) -> str:
        return self.git("status", "--porcelain")

    def committed(self, name: str) -> str:
        return self.git("show", f"HEAD:{name}")

    def test_setup_commit_generated_the_blocks(self) -> None:
        self.assertIn("| **naro** | nAro |", self.committed(config.PRONUNCIATION_FILE))

    def test_unrelated_file_is_committed_as_is(self) -> None:
        before = self.git("rev-parse", "HEAD")
        self.write("notes.txt", "notes\n")
        self.git("add", "notes.txt")
        done = self.commit()
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertNotIn("pre-commit:", done.stderr)
        self.assertEqual(self.git("diff", "--name-only", before.strip(), "HEAD"), "notes.txt\n")
        self.assertEqual(self.status(), "")

    def test_dictionary_edit_is_normalized_and_generated_into_the_commit(self) -> None:
        self.write(config.DICTIONARY_FILE, DICTIONARY + " tu \t2\t\t\tти\t\tЗайменники\ttu\t\t\r\n")
        self.git("add", config.DICTIONARY_FILE)
        done = self.commit()
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn(
            "tu\t2\t20\t\tти\t\tЗайменники\ttu\t\t\n", self.committed(config.DICTIONARY_FILE)
        )
        self.assertIn("| **tu** | ти |", self.committed(config.RULES_FILE))
        self.assertEqual(self.status(), "")

    def test_dictionary_of_the_old_columns_is_brought_to_the_new_ones(self) -> None:
        old = "huli\tplace\tuk\tstress\ttheme\tfrom\nmi\t2\tя\t\tЗайменники\tmi\n"
        self.write(config.DICTIONARY_FILE, old + "naro\t8\tмати настрій\tnAro\tДієслова\tnaro\n")
        self.git("add", config.DICTIONARY_FILE)
        done = self.commit()
        self.assertEqual(done.returncode, 0, done.stderr)
        without_pos = DICTIONARY.replace("займенник", "").replace("дієслово", "")
        without_pos = without_pos.replace("-kano -nan -tai -pin", "")
        self.assertEqual(self.committed(config.DICTIONARY_FILE), without_pos)
        self.assertEqual(self.status(), "")

    def test_unstaged_edits_are_refused(self) -> None:
        before = self.git("rev-parse", "HEAD")
        self.write(config.DICTIONARY_FILE, DICTIONARY + "tu\t2\t20\t\tти\t\tЗайменники\ttu\t\t\n")
        self.git("add", config.DICTIONARY_FILE)
        rules = (self.root / config.RULES_FILE).read_text("utf-8")
        self.write(config.RULES_FILE, rules + "\nunstaged\n")
        done = self.commit()
        self.assertEqual(done.returncode, 1)
        self.assertIn("pre-commit: unstaged changes in: consolidated_rules.md", done.stderr)
        self.assertIn("git stash -k", done.stderr)
        self.assertEqual(self.git("rev-parse", "HEAD"), before)
        self.assertTrue((self.root / config.RULES_FILE).read_text("utf-8").endswith("unstaged\n"))

    def test_partially_staged_markdown_file_is_refused(self) -> None:
        before = self.git("rev-parse", "HEAD")
        self.write("to_translate.md", "# Title\n\nstaged\n")
        self.git("add", "to_translate.md")
        self.write("to_translate.md", "# Title\n\nstaged\n\nunstaged\n")
        done = self.commit()
        self.assertEqual(done.returncode, 1)
        self.assertIn("pre-commit: unstaged changes in: to_translate.md", done.stderr)
        self.assertIn("git stash -k", done.stderr)
        self.assertEqual(self.git("rev-parse", "HEAD"), before)
        self.assertNotIn("unstaged", self.git("show", ":to_translate.md"))

    def test_check_error_blocks_the_commit_and_leaves_the_index(self) -> None:
        before = self.git("rev-parse", "HEAD")
        # Not canonical (spaces, CRLF), so normalize rewrites the working copy.
        self.write(config.DICTIONARY_FILE, DICTIONARY + " tu \t99\t\t\tти\t\t\t\t\t\r\n")
        self.git("add", config.DICTIONARY_FILE)
        staged = self.git("diff", "--cached")
        done = self.commit()
        self.assertEqual(done.returncode, 1)
        self.assertIn("error:", done.stderr)  # git sends hook output to stderr
        self.assertIn("pre-commit: dictionary.tsv has errors", done.stderr)
        self.assertEqual(self.git("rev-parse", "HEAD"), before)
        self.assertEqual(self.git("diff", "--cached"), staged)

    def test_missing_suffix_form_blocks_the_commit_and_leaves_the_index(self) -> None:
        before = self.git("rev-parse", "HEAD")
        self.write(
            config.DICTIONARY_FILE, DICTIONARY.replace("-kano -nan -tai -pin", "-kano -nan -tai")
        )
        self.git("add", config.DICTIONARY_FILE)
        staged = self.git("diff", "--cached")
        done = self.commit()
        self.assertEqual(done.returncode, 1)
        self.assertIn("'naro' lacks suffix forms: naropin", done.stderr)
        self.assertIn("pre-commit: fix the errors above", done.stderr)
        self.assertEqual(self.git("rev-parse", "HEAD"), before)
        self.assertEqual(self.git("diff", "--cached"), staged)

    def test_hand_edited_block_blocks_the_commit_and_leaves_the_index(self) -> None:
        rules = (self.root / config.RULES_FILE).read_text("utf-8")
        self.write(config.RULES_FILE, rules.replace("| **mi** | я |", "| **mi** | я, мене |"))
        self.write(config.DICTIONARY_FILE, DICTIONARY + "tu\t2\t20\t\tти\t\tЗайменники\ttu\t\t\n")
        self.git("add", config.RULES_FILE, config.DICTIONARY_FILE)
        staged = self.git("diff", "--cached")
        done = self.commit()
        self.assertEqual(done.returncode, 1)
        self.assertIn("edited by hand", done.stderr)
        self.assertIn("pre-commit: the generated blocks were not updated", done.stderr)
        self.assertEqual(self.git("diff", "--cached"), staged)


if __name__ == "__main__":
    unittest.main()
