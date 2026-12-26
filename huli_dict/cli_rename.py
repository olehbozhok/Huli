"""The command `python huli.py rename`: a new spelling of a word everywhere it stands."""

import argparse
from collections.abc import Sequence
from pathlib import Path

from . import config, files
from .cli_edit import (
    accept_suffixes,
    add_dry_run,
    print_generate_reminder,
    read_sound,
    refuse,
    save,
)
from .console import EXIT_ERRORS, EXIT_OK, read_file
from .edit import EditError
from .markdown import lines_of
from .model import Entry, Issue
from .rename import RenamedText, Renaming, rename_rows, rename_texts, replace


def add_parser(
    commands: "argparse._SubParsersAction[argparse.ArgumentParser]",
    common: argparse.ArgumentParser,
) -> None:
    """Add the command to the command line; `common` holds the shared options."""
    rename = commands.add_parser(
        "rename",
        parents=[common],
        help="give a word another spelling in the dictionary and the texts",
        usage="%(prog)s OLD NEW [--stress S] [--dry-run] [--root DIR]",
        description=(
            "Rename a word that is not derived, together with the words derived from it: in "
            f"their rows, in the phrases, meanings and notes of {config.DICTIONARY_FILE}, and in "
            "the handwritten text of "
            + ", ".join(config.TEXT_FILES)
            + ". If the dictionary would have errors, nothing is changed in any file. Lines that "
            "need a human (IPA, Cyrillic readings, stress capitals) are listed in the end."
        ),
    )
    for name, metavar, text in (
        ("old", "OLD", "a word or a phrase of the dictionary"),
        ("new", "NEW", "its new spelling"),
    ):
        rename.add_argument(name, metavar=metavar, help=text).required = False
    accept_suffixes(rename, "suffix")
    rename.add_argument(
        "--stress",
        help="the new spelling with the stressed vowel in uppercase: kEmo; "
        f'"{config.UNKNOWN_STRESS}", in quotes, if the stress is not known yet',
    )
    add_dry_run(rename)
    rename.set_defaults(run=run_rename, parser=rename)


def run_rename(args: argparse.Namespace) -> int:
    """Rename a word, or tell why not and change nothing."""
    parser: argparse.ArgumentParser = args.parser
    old = args.suffix or args.old
    if args.suffix is None and args.new is None:
        parser.error("OLD and NEW are required")

    path = args.root / config.DICTIONARY_FILE
    before = read_sound(path)
    if before is None:
        return EXIT_ERRORS
    try:
        renaming = rename_rows(before.entries, old, args.new or "", args.stress)
    except EditError as error:
        return refuse(path, [Issue(f"rename {old!r}", 0, error.message, error.hint)])
    after = save(path, renaming.entries, write=False)
    if after is None or after.canonical is None:
        return EXIT_ERRORS

    texts: dict[str, str] = {}
    for file_name in config.TEXT_FILES:
        text_path = args.root / file_name
        if not text_path.is_file():
            print(f"{files.display(text_path)}: not found, so not changed")
            continue
        text = read_file(text_path)
        if text is None:
            return refuse(path, [])
        texts[file_name] = text
    renamed = rename_texts(texts, renaming.tree)

    if not args.dry_run:
        # The dictionary goes last: should the computer stop in between, the same command
        # still finds the old word there and finishes the work.
        contents = {args.root / n: r.text for n, r in renamed.items() if r.changed}
        try:
            files.write_together({**contents, path: after.canonical})
        except OSError as error:
            return refuse(path, [Issue("no file is changed", 0, str(error))])

    stresses = {e.form: e.stress for e in after.entries}
    _print_words(path, renaming, stresses, dry_run=args.dry_run)
    _print_rows(path, before.entries, renaming)
    _print_texts(args.root, renamed)
    print_generate_reminder(args.root)
    return EXIT_OK


def _print_words(
    path: Path, renaming: Renaming, stresses: dict[str, str], *, dry_run: bool
) -> None:
    done = "dry run, nothing is written; words to rename" if dry_run else "words renamed"
    print(f"{files.display(path)}: {done}: {len(renaming.tree)}")
    for word in renaming.tree.values():
        stress = stresses[word.new.casefold()]
        change = f", stress {word.old_stress or 'none'} -> {stress or 'none'}"
        print(f"    {word.old} -> {word.new}{change if word.old_stress != stress else ''}")
    for likeness in renaming.likenesses:
        print(f"    look: {likeness}, but it is not derived")


def _print_rows(path: Path, before: Sequence[Entry], renaming: Renaming) -> None:
    """Phrases, meanings and notes that changed, and those a human should look at."""
    lines, doubts = [], []
    for row, new in zip(before, renaming.entries, strict=True):
        columns = ("uk", "note") if row.form in renaming.tree else ("huli", "uk", "note")
        for column in columns:
            replaced = replace(row.value(column), renaming.tree)
            where = f"{new.huli} (place {new.place}), {column}: {replaced.marked}"
            if replaced.text != row.value(column):
                lines.append(where)
            reasons = list(replaced.doubts)
            if column != "huli" and _names_language(row.value(column), renaming):
                reasons.append("the word or the name of the language")
            if reasons:
                doubts.append(f"{where}\n        look: {'; '.join(reasons)}")
    if lines:
        print(f"changed in other places of {files.display(path)}: {len(lines)}")
    for line in lines:
        print(f"    {line}")
    _print_doubts(doubts, files.display(path))


def _names_language(value: str, renaming: Renaming) -> bool:
    word = renaming.tree.get(config.LANGUAGE_NAME)
    return word is not None and replace(value, {config.LANGUAGE_NAME: word}).text != value


def _print_texts(root: Path, renamed: dict[str, RenamedText]) -> None:
    for file_name, result in renamed.items():
        name = files.display(root / file_name)
        if result.changed:
            print(f"{name}: lines changed: {len(result.changed)}")
        for number, line in result.changed.items():
            print(f"    {name}:{number}: {line.strip()}")
    for file_name, result in renamed.items():
        name = files.display(root / file_name)
        lines = lines_of(result.text)
        _print_doubts(
            [
                f"{name}:{number}: {lines[number - 1].strip()}\n        look: {'; '.join(reasons)}"
                for number, reasons in result.doubts.items()
            ],
            name,
        )


def _print_doubts(doubts: Sequence[str], name: str) -> None:
    if doubts:
        print(f"to check by hand in {name}: {len(doubts)}")
    for doubt in doubts:
        print(f"    {doubt}")
