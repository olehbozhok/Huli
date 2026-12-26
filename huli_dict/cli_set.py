"""The command `python huli.py set`: new values in rows that exist, one word or a table."""

import argparse
from collections.abc import Sequence
from pathlib import Path

from . import config
from .cli_edit import (
    PLACEHOLDER,
    accept_suffixes,
    add_column_options,
    command,
    given_columns,
    print_changes,
    print_generate_reminder,
    print_missing_forms,
    quoted,
    read_rows,
    read_sound,
    refuse,
    save,
)
from .console import EXIT_ERRORS, EXIT_OK
from .edit import Change, Changed, change_rows, stresses_to_check
from .model import Entry
from .tsv import CLEAR, TO_PLACE, Cells, parse_changes

PROMPT = (
    "paste a table with a tab between the columns. The first line names them: 'huli', 'place' "
    "if a form has several rows,\n"
    f"    and the columns to change ('{TO_PLACE}' for another place). An empty cell changes "
    f"nothing, {CLEAR} empties the column;\n"
    "    finish with an empty line"
)


_SHOWN = 10
"""How many words without a change are named; the rest are only counted."""


def add_parser(
    commands: "argparse._SubParsersAction[argparse.ArgumentParser]",
    common: argparse.ArgumentParser,
) -> None:
    """Add the command to the command line; `common` holds the shared options."""
    set_ = commands.add_parser(
        "set",
        parents=[common],
        help=f"change columns of rows in {config.DICTIONARY_FILE}",
        usage="%(prog)s FORM [options]\n       %(prog)s [--dry-run] [--root DIR] < TABLE",
        description=(
            "Change the columns told of one row and leave the others; --note= empties a column. "
            "'stress' and 'from' are written into all rows of the form. Without FORM, read a "
            "table of changes: its first line names the columns, 'huli', 'place' where a form "
            "has several rows, and those to change; an empty cell changes nothing, "
            f"{CLEAR} empties the column. If the dictionary would have errors, nothing is "
            "written. Another spelling of a word is given by `rename`."
        ),
    )
    form = set_.add_argument("form", metavar="FORM", help="a word, phrase or suffix with a row")
    form.required = False
    accept_suffixes(set_, "form")
    set_.add_argument("--place", help="the row of this place, if the form has several")
    set_.add_argument("--to-place", metavar="PLACE", help="move the row to this place")
    set_.add_argument("--uk", help="the meaning in Ukrainian")
    set_.add_argument(
        "--from",
        dest="from",
        metavar="FORMULA",
        help="how the word is derived ('komotai + -sta'), or the form itself if it is not",
    )
    add_column_options(set_)
    set_.set_defaults(run=run_set, parser=set_)


def run_set(args: argparse.Namespace) -> int:
    """Change rows, or tell why not and change nothing."""
    parser: argparse.ArgumentParser = args.parser
    values = given_columns(args, "uk", "from")
    if args.to_place is not None:
        values["place"] = args.to_place
    told = bool(values) or args.after is not None
    if args.form is None and (told or args.place is not None):
        parser.error("the options describe one word: give FORM too")
    if args.form is not None and not told:
        parser.error("nothing to change: give a column, e.g. --uk")

    path = args.root / config.DICTIONARY_FILE
    before = read_sound(path)
    if before is None:
        return EXIT_ERRORS
    if args.form is None:
        changes = [_change(cells) for cells in read_rows(PROMPT, "input row", parse_changes)]
        if not changes:
            return refuse(path, [])
    else:
        changes = [Change(f"set {args.form!r}", args.form, values, args.place, args.after)]
    changed = change_rows(before.entries, changes)
    if changed.issues:
        return refuse(path, changed.issues)
    after = save(path, changed.entries, labels=changed.labels, write=not args.dry_run)
    if after is None:
        return EXIT_ERRORS

    if args.dry_run:
        print("dry run, nothing is written")
    labels = changed.labels
    count = print_changes(path, before.entries, after.entries, labels)
    _print_unchanged(before.entries, after.entries, changes, changed)
    if not count:
        return EXIT_OK
    _print_stresses(args.root, stresses_to_check(before.entries, after.entries))
    forms = [e.form for e in after.entries if e.line in labels]
    print_missing_forms(args.root, after.entries, forms)
    print_generate_reminder(args.root)
    return EXIT_OK


def _change(cells: Cells) -> Change:
    values = {c: "" if v == CLEAR else v for c, v in cells.values.items()}
    form, place = values.pop("huli", ""), values.pop("place", None)
    if TO_PLACE in values:
        values["place"] = values.pop(TO_PLACE)
    return Change(f"input row {cells.number} {form!r}", form, values, place)


def _print_unchanged(
    before: Sequence[Entry], after: Sequence[Entry], changes: Sequence[Change], done: Changed
) -> None:
    """Count the changes that found their values there already or, in a table, had none."""
    old = {e.line: e for e in before}
    changed = {e.line for e in after if e != old[e.line]}
    same = [c.form for c in changes if not done.lines[c.label] & changed]
    if same:
        shown = [*same[:_SHOWN], *(["…"] if len(same) > _SHOWN else [])]
        print(f"nothing to change: {len(same)} ({', '.join(shown)})")


def _print_stresses(root: Path, rows: Sequence[Entry]) -> None:
    if rows:
        print("derived words whose stress may have to follow, no rule gives it:")
    for row in rows:
        line = command(root, "set", quoted(row.huli), "--stress", quoted(PLACEHOLDER))
        print(f"    {row.huli} is {row.stress}: {line}")
