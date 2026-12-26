"""What the commands that change dictionary rows share: reading, saving and output."""

import argparse
from collections import Counter
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import replace
from pathlib import Path
from typing import TypeVar

from . import config, files
from .check_filter import CheckFilter
from .console import EXIT_ERRORS, read_file, read_input, report, suffix_name
from .derivation import Derivations, Formula
from .dictionary import Processed, process, process_rows
from .model import Entry, Issue
from .phonetics import rule_stress, syllable_count
from .suffix_forms import MissingForms, missing_forms
from .tsv import CLEAR, FieldError, Table

T = TypeVar("T")

PLACEHOLDER = "…"
"""Stands in a printed command for a value the author has to write."""


def accept_suffixes(parser: argparse.ArgumentParser, dest: str) -> None:
    """Let a suffix (`-tai`) reach the command as `dest`, to get its explanation there.

    argparse takes it for an option, so it is declared as one: otherwise the
    answer would be a usage error that explains nothing.
    """
    for suffix in config.KNOWN_SUFFIXES:
        parser.add_argument(
            suffix, dest=dest, action="store_const", const=suffix, help=argparse.SUPPRESS
        )


def add_column_options(parser: argparse.ArgumentParser) -> None:
    """The options for the columns that `add` and `set` write alike; see `given_columns`."""
    parser.add_argument("--pos", help="part of speech")
    parser.add_argument("--theme", help="theme of section 14")
    order = parser.add_mutually_exclusive_group()
    order.add_argument(
        "--n",
        help=f"position in the place: a number, or {config.AUTO_POSITION} for the alphabet; "
        "--n= puts the row at the end of the place",
    )
    order.add_argument("--after", metavar="FORM", help="put the row right after this word")
    parser.add_argument(
        "--stress",
        help=f'the form with the stressed vowel in uppercase: kOmo; "{config.UNKNOWN_STRESS}", '
        "in quotes, if the stress is not known yet",
    )
    parser.add_argument(
        "--nosuf",
        action="append",
        type=suffix_name,
        choices=(*config.KNOWN_SUFFIXES, ""),
        metavar="SUFFIX",
        help="a suffix the word does not take: --nosuf=-pin or --nosuf pin; repeat it for "
        "several, together they are the whole list",
    )
    parser.add_argument("--note", help="comment, e.g. why the word does not take a suffix")
    add_dry_run(parser)


def add_dry_run(parser: argparse.ArgumentParser) -> None:
    """The option of every command that changes rows."""
    parser.add_argument(
        "--dry-run", action="store_true", help="print what would be done, change nothing"
    )


def given_columns(args: argparse.Namespace, *more: str) -> dict[str, str]:
    """The columns told by options (`more` are those of one command); one left out is absent."""
    values = {c: getattr(args, c) for c in (*more, "pos", "theme", "n", "stress", "note")}
    values["nosuf"] = None if args.nosuf is None else " ".join(args.nosuf)
    return {column: value for column, value in values.items() if value is not None}


def read_rows(prompt: str, kind: str, parse: Callable[[str, str], Table[T]]) -> tuple[T, ...]:
    """The rows of the standard input; none after printing what is wrong, or after Ctrl+C.

    `kind` names a row in messages: `new row` gives `new row 2`.
    """
    try:
        text = read_input(prompt)
    except KeyboardInterrupt:
        print()
        return ()
    if text is None:
        return ()
    table = parse(text, f"{kind}s")
    if table.issues:
        report([replace(i, path=f"{kind} {i.line}", line=0) if i.line else i for i in table.issues])
        return ()
    if not table.entries:
        report([Issue(f"{kind}s", 0, "the input has no rows", prompt)])
    return table.entries


def read_sound(path: Path) -> Processed | None:
    """The dictionary, normalized, with the line numbers of the file; None if it has errors."""
    text = read_file(path)
    if text is None:
        return None
    result = process(text, files.display(path))
    if result.errors:
        report(result.errors)
        print(f"{files.display(path)}: not changed, fix its errors first")
        return None
    return result


def save(
    path: Path,
    rows: Sequence[Entry],
    new: Sequence[Entry] = (),
    *,
    labels: Mapping[int, str] | None = None,
    write: bool = True,
) -> Processed | None:
    """Normalize, check and write `rows` of the file and `new` ones, numbered from line -1 down.

    With any error print it and write nothing; without `write` only check.
    Messages name a row of the file by its label, if `labels` has one for its
    line, or by the line, and a new row by its number and form.
    """
    numbered = [replace(row, line=-number) for number, row in enumerate(new, start=1)]
    try:
        result = process_rows([*rows, *numbered], files.display(path))
        errors = [
            Issue(
                files.display(path),
                row.line,
                f"the meaning is still {PLACEHOLDER!r}",
                "write the meaning instead",
            )
            for row in result.entries
            if row.uk.strip() == PLACEHOLDER
        ]
        errors += result.errors
    except FieldError as error:
        hint = "write the value in one line, without tabs"
        result, errors = None, [Issue(files.display(path), error.line, str(error), hint)]
    if result is None or result.canonical is None or errors:
        names = dict(labels or {})
        for row in numbered:
            number = f" {-row.line}" if len(new) > 1 else ""
            names[row.line] = f"new row{number} {row.huli!r}"
        order = {line: index for index, line in enumerate(names)}
        errors.sort(key=lambda i: (i.line not in order, order.get(i.line, i.line)))
        refuse(
            path, [replace(i, path=names[i.line], line=0) if i.line in names else i for i in errors]
        )
        return None
    if write:
        files.write_text(path, result.canonical)
    return result


def refuse(path: Path, issues: Sequence[Issue]) -> int:
    """Print why the dictionary stays as it is; return the exit code."""
    report(issues)
    print(f"{files.display(path)}: not changed")
    return EXIT_ERRORS


def new_first(line: int) -> tuple[bool, int]:
    """Order of rows in the output: the new ones as they were given, then those of the file."""
    return line >= 0, abs(line)


def new_rows(entries: Iterable[Entry]) -> list[Entry]:
    """The rows added by `save`, in the order they were given."""
    return sorted((e for e in entries if e.line < 0), key=lambda e: new_first(e.line))


def print_missing_forms(root: Path, entries: Sequence[Entry], forms: Iterable[str]) -> None:
    """Commands for the suffix forms still missing in the derivation trees of `forms`."""
    derivations = Derivations.from_entries(entries)
    roots = frozenset(root for form in forms for root in derivations.roots(form))
    if not roots:
        return  # to CheckFilter no forms mean no condition
    missing = CheckFilter(forms=roots).missing_forms(missing_forms(entries), derivations)
    if not missing:
        return
    known = {e.form for e in entries}
    print("suffix forms still missing:")
    for word in sorted(missing, key=lambda m: new_first(m.line)):
        for formula in word.formulas:
            needs_stress = _needs_stress(formula, known)
            print(f"    {add_command(formula, PLACEHOLDER, root, stress=needs_stress)}")
    print("    if a suffix does not fit, list it and tell the reason, e.g.:")
    print(f"    {_nosuf_command(missing[0], entries, root)}")


def _nosuf_command(word: MissingForms, entries: Sequence[Entry], root: Path) -> str:
    """The `set` command that adds the first missing suffix to `nosuf`, keeping those there."""
    rows = [e for e in entries if e.form == word.base]
    row = next(e for e in rows if e.line == word.line)
    place = [f"--place={row.place}"] if len(rows) > 1 else []
    nosuf = [f"--nosuf={suffix}" for suffix in (*row.nosuf_list, word.suffixes[0])]
    return command(root, "set", quoted(word.word), *place, *nosuf, "--note", quoted(PLACEHOLDER))


def print_changes(
    path: Path, before: Iterable[Entry], after: Iterable[Entry], asked: Collection[int] = ()
) -> int:
    """Print what changed in the rows of the file, matched by line; return the number of rows.

    Rows that only got another number, when their place was renumbered, are
    counted, except those of the lines `asked`.
    """
    old = {e.line: e for e in before}
    lines: list[str] = []
    renumbered: Counter[str] = Counter()
    changed = 0
    for new in after:
        row = old.get(new.line)
        if row is None or row == new:
            continue
        columns = [c for c in config.COLUMNS if row.value(c) != new.value(c)]
        if columns == ["n"] and new.line not in asked:
            renumbered[new.place] += 1
            continue
        changed += 1
        lines += [
            f"    {row.huli} (place {row.place}), {c}: "
            f"{row.value(c) or CLEAR} -> {new.value(c) or CLEAR}"
            for c in columns
        ]
    if changed:
        print(f"{files.display(path)}: rows changed: {changed}")
    for line in lines:
        print(line)
    for place, count in renumbered.items():
        print(f"    place {place} is renumbered, the order stays: 'n' changed in {count} more rows")
    return changed + renumbered.total()


def _needs_stress(formula: Formula, forms: set[str]) -> bool:
    """True when the author has to tell the stress of a form: no rule gives it."""
    form = formula.spelled()
    return syllable_count(form) > 1 and rule_stress(form, forms, str(formula)) is None


def add_command(formula: Formula, uk: str, root: Path, *, stress: bool = False) -> str:
    """The `add` command of a derived word, ready to paste into PowerShell or a POSIX shell."""
    options = ("--stress", quoted(PLACEHOLDER)) if stress else ()
    return command(root, "add", quoted(str(formula)), quoted(uk), *options)


def print_generate_reminder(root: Path) -> None:
    """The last line of every command that changes rows."""
    print(f"to update the tables of the reference: {command(root, 'generate')}")


def command(root: Path, *arguments: str) -> str:
    """A command line for the same dictionary: it names `root` unless that is the repository."""
    options = () if root == files.REPO_ROOT else ("--root", quoted(root.as_posix()))
    return " ".join(["python huli.py", *arguments, *options])


def quoted(value: str) -> str:
    """`value` in quotes that PowerShell and POSIX shells read alike.

    Double quotes, or single ones around what is special in double quotes.
    A value neither can hold in both shells becomes PLACEHOLDER. PowerShell
    takes typographic quotes for plain ones, and its older versions lose a
    double quote inside an argument.
    """
    if any(ch in value for ch in '"“”„\t\r\n'):
        value = PLACEHOLDER
    if not any(ch in value for ch in "$`\\!"):
        return f'"{value}"'
    if not any(ch in value for ch in "'‘’‚‛"):
        return f"'{value}'"
    return f'"{PLACEHOLDER}"'
