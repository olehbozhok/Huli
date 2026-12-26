"""The command `python huli.py remove`: the rows of a word, and what the removal leaves behind."""

import argparse
from collections.abc import Collection, Sequence
from pathlib import Path

from . import config, files, tsv
from .cli_edit import (
    accept_suffixes,
    add_dry_run,
    command,
    print_generate_reminder,
    print_missing_forms,
    read_sound,
    refuse,
    save,
)
from .console import EXIT_ERRORS, EXIT_OK, read_file
from .derivation import formulas
from .edit import EditError, remove_rows
from .markdown import lines_of
from .model import Entry, Issue
from .occurrences import occurrences, occurrences_in


def add_parser(
    commands: "argparse._SubParsersAction[argparse.ArgumentParser]",
    common: argparse.ArgumentParser,
) -> None:
    """Add the command to the command line; `common` holds the shared options."""
    remove = commands.add_parser(
        "remove",
        parents=[common],
        help=f"remove a word from {config.DICTIONARY_FILE}",
        description=(
            "Remove the rows of a word and print them in a form that `add` takes back. If the "
            "dictionary would have errors without them, nothing is removed. Then list the "
            "suffix forms that are now missing and the places where the word is still used: "
            "in other rows of the dictionary and in "
            + ", ".join(config.TEXT_FILES)
            + ". The texts are not changed."
        ),
    )
    form = remove.add_argument("form", metavar="FORM", help="a word or a phrase of the dictionary")
    which = remove.add_mutually_exclusive_group()
    which.add_argument("--place", help="remove only the rows of this place")
    which.add_argument("--all", action="store_true", help="remove all rows of the word")
    remove.add_argument(
        "--with-derived",
        action="store_true",
        help="remove also the words derived from it, in any number of steps",
    )
    add_dry_run(remove)
    form.required = False
    accept_suffixes(remove, "form")
    remove.set_defaults(run=run_remove, parser=remove)


def run_remove(args: argparse.Namespace) -> int:
    """Remove rows, or tell why not and change nothing."""
    parser: argparse.ArgumentParser = args.parser
    if args.form is None:
        parser.error("FORM is required")
    path = args.root / config.DICTIONARY_FILE
    before = read_sound(path)
    if before is None:
        return EXIT_ERRORS
    try:
        removal = remove_rows(
            before.entries,
            args.form,
            place=args.place,
            every_row=args.all,
            with_derived=args.with_derived,
        )
    except EditError as error:
        return refuse(path, [Issue(f"remove {args.form!r}", 0, error.message, error.hint)])
    after = save(path, removal.left, write=not args.dry_run)
    if after is None:
        return EXIT_ERRORS
    _print_removed(path, args.root, removal.removed, dry_run=args.dry_run)
    left = {e.form for e in after.entries}
    bases = {f.base for form, f in formulas(removal.removed).items() if form in removal.gone}
    print_missing_forms(args.root, after.entries, bases & left)
    _print_rows_naming(path, after.entries, removal.gone)
    _print_texts_naming(args.root, removal.gone)
    print_generate_reminder(args.root)
    return EXIT_OK


def _print_removed(path: Path, root: Path, rows: Sequence[Entry], *, dry_run: bool) -> None:
    done = "dry run, nothing is written; rows to remove" if dry_run else "rows removed"
    print(f"{files.display(path)}: {done}: {len(rows)}")
    if not dry_run:
        print(f"to undo, paste them into: {command(root, 'add')}")
    print(tsv.render(rows).partition("\n")[2], end="")


def _print_rows_naming(path: Path, rows: Sequence[Entry], forms: Collection[str]) -> None:
    """The rows left that name a removed word: phrases, and texts where it has no card to lead to.

    They are sound without it, so they are only shown; a note with the word
    in bold is an error that `save` has stopped at.
    """
    found = [
        (row, column)
        for row in rows
        for column in ("huli", "uk", "note")
        if occurrences_in(row.value(column), forms)
    ]
    if found:
        print(f"still in other rows of {files.display(path)}:")
    for row, column in found:
        text = "" if column == "huli" else f", {column}: {row.value(column)}"
        print(f"    {row.huli} (place {row.place}){text}")


def _print_texts_naming(root: Path, forms: Collection[str]) -> None:
    """The handwritten lines of the reference files that have a removed word."""
    if not forms:
        return
    for file_name in config.TEXT_FILES:
        path = root / file_name
        name = files.display(path)
        text = read_file(path) if path.is_file() else None
        if text is None:
            print(f"{name}: not searched for the removed words")
            continue
        lines = lines_of(text)
        numbers = list(dict.fromkeys(o.line for o in occurrences(text, name, forms)))
        if numbers:
            print(f"still in {name}, lines: {len(numbers)}")
        for number in numbers:
            print(f"    {name}:{number}: {lines[number - 1].strip()}")
