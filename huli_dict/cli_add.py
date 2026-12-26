"""The command `python huli.py add`: a word, or rows of the input."""

import argparse
from collections.abc import Iterable, Sequence
from pathlib import Path

from . import config, files
from .cli_edit import (
    add_column_options,
    add_command,
    given_columns,
    new_rows,
    print_changes,
    print_generate_reminder,
    print_missing_forms,
    read_rows,
    read_sound,
    refuse,
    save,
)
from .console import EXIT_ERRORS, EXIT_OK
from .derivation import is_formula
from .edit import (
    EditError,
    LooksDerivedError,
    PlaceRequiredError,
    new_row,
    place_after,
    shorten_formulas,
)
from .model import Entry, Issue
from .tsv import parse_new_rows

PROMPT = (
    f"paste rows of {config.DICTIONARY_FILE}, with a tab between the columns:\n"
    f"    {'  '.join(config.COLUMNS)}\n"
    "empty columns at the end of a row may be left out; finish with an empty line"
)


def add_parser(
    commands: "argparse._SubParsersAction[argparse.ArgumentParser]",
    common: argparse.ArgumentParser,
) -> None:
    """Add the command to the command line; `common` holds the shared options."""
    add = commands.add_parser(
        "add",
        parents=[common],
        help=f"add a word, or rows from the input, to {config.DICTIONARY_FILE}",
        usage="%(prog)s WORD MEANING [options]\n       %(prog)s [--root DIR] < ROWS",
        description=(
            "Add one row to the dictionary and normalize it. Without WORD and MEANING, add rows "
            "written as in the dictionary file: paste them at the prompt or pipe them in; a "
            "header line is optional, and nothing gets a default. A formula ('komo + -tai') gives "
            "the form, 'from' and, by its suffix, the place, 'pos', 'theme' and 'n'; for a word "
            "without a formula the place gives what is usual there. An option overrides a "
            "default; --pos= sets an empty value. If the dictionary has errors, or would have "
            "them with the new rows, nothing is written. In the end the suffix forms still "
            "missing are listed as commands."
        ),
    )
    for name, metavar, text in (
        ("word", "WORD", "a form (komo) or a formula ('komo + -tai')"),
        ("uk", "MEANING", "the meaning in Ukrainian"),
    ):
        # Not nargs="?": argparse may take such an argument for absent when options precede it.
        add.add_argument(name, metavar=metavar, help=text).required = False
    add.add_argument(
        "--place", help="place in the reference (8, 11.days); required without a formula"
    )
    add_column_options(add)
    add.add_argument(
        "--underived",
        action="store_true",
        help="the word only looks like a word with a suffix, it is not derived",
    )
    add.set_defaults(run=run_add, parser=add)


def run_add(args: argparse.Namespace) -> int:
    """Add the word of the command line or the rows of the input, or tell why not."""
    parser: argparse.ArgumentParser = args.parser
    pasted = args.word is None
    if pasted and (given_columns(args, "place") or args.after is not None or args.underived):
        parser.error("the options describe one word: give WORD and MEANING too")
    if not pasted and args.uk is None:
        parser.error("MEANING is required after WORD")
    if not pasted and args.underived and is_formula(args.word):
        parser.error("--underived does not go with a formula")

    path = args.root / config.DICTIONARY_FILE
    before = read_sound(path)
    if before is None:
        return EXIT_ERRORS
    try:
        rows = (
            read_rows(PROMPT, "new row", parse_new_rows)
            if pasted
            else (_word_row(args, before.entries),)
        )
    except PlaceRequiredError:
        parser.error("--place is required for a word without a formula")
    except EditError as error:
        return refuse(path, [Issue(f"new row {args.word!r}", 0, error.message, error.hint)])
    if not rows:
        return refuse(path, [])
    known = shorten_formulas(before.entries, rows)
    after = save(path, known, rows, write=not args.dry_run)
    if after is None:
        return EXIT_ERRORS
    if args.dry_run:
        print("dry run, nothing is written")
    _print_added(path, before.entries, after.entries)
    print_changes(path, before.entries, after.entries)
    print_missing_forms(args.root, after.entries, [e.form for e in new_rows(after.entries)])
    print_generate_reminder(args.root)
    return EXIT_OK


def _word_row(args: argparse.Namespace, entries: Sequence[Entry]) -> Entry:
    """The row of the word on the command line; raises EditError if there can be none."""
    try:
        row = new_row(
            entries, args.word, given_columns(args, "uk", "place"), underived=args.underived
        )
    except LooksDerivedError as error:
        error.hint = _derived_hint([add_command(f, args.uk, args.root) for f in error.formulas])
        raise
    return row if args.after is None else place_after(entries, row, args.after)


def _derived_hint(commands: Iterable[str]) -> str:
    lines = [
        "if it is derived, add it by its formula, with the other options you need:",
        *(f"  {command}" for command in commands),
        "if the likeness is accidental, repeat your command with --underived",
    ]
    return "\n    ".join(lines)


def _print_added(path: Path, before: Sequence[Entry], after: Iterable[Entry]) -> None:
    for row in new_rows(after):
        print(f"{files.display(path)}: added {row.huli!r}: {row.uk}")
        columns = ("place", "n", "pos", "theme", "stress", "from", "nosuf")
        print("    " + ", ".join(f"{c} {row.value(c)}" for c in columns if row.value(c)))
        if earlier := [e for e in before if e.form == row.form]:
            places = "; ".join(f"place {e.place}, {e.uk}" for e in earlier)
            print(f"    the form already had rows, 'stress' and 'from' are shared: {places}")
