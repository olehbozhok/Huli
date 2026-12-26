"""Command line interface: `python huli.py <command>`."""

import argparse
import contextlib
import functools
import http.server
import os
import sys
from collections.abc import Callable, Sequence
from pathlib import Path

from . import cli_add, cli_remove, cli_rename, cli_set, config, files
from .blocks import update_blocks
from .build import build_data, build_sections, revision_and_source, to_json
from .check_filter import FILTER_KINDS, CheckFilter
from .console import EXIT_ERRORS, EXIT_OK, read_file, report, suffix_name
from .derivation import Derivations
from .dictionary import Processed, process
from .model import Issue
from .render import renderer
from .suffix_forms import MissingForms, missing_forms, skipped_forms
from .todo import dictionary_todos, format_report, format_skipped, pronunciation_todos


def main(argv: Sequence[str] | None = None) -> int:
    """Run the command line; return the exit code."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    args = _parser().parse_args(argv)
    command: Callable[[argparse.Namespace], int] = args.run
    return command(args)


def _parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument(
        "--root",
        type=Path,
        default=files.REPO_ROOT,
        metavar="DIR",
        help="directory with dictionary.tsv and the reference files (default: the repository)",
    )

    parser = argparse.ArgumentParser(
        prog="huli.py",
        description="Tools for the Huli dictionary and the reference generated from it.",
        epilog="Exit codes: 0 - no errors, 1 - errors found, 2 - wrong invocation.",
    )
    commands = parser.add_subparsers(title="commands", required=True, metavar="COMMAND")

    normalize = commands.add_parser(
        "normalize",
        parents=[common],
        help=f"rewrite {config.DICTIONARY_FILE} in canonical form",
        description=(
            "Rewrite the dictionary in canonical form: column order, spaces, Unicode NFC, "
            "apostrophes, formula spacing, quotes around a whole meaning, stress and 'from' "
            "shared by all rows of a form, stress given by a rule, 'n' numbered within each "
            "place ('-' stays), rows sorted by form, place and 'n'. Then report the errors it "
            "cannot fix. A file with broken rows is not rewritten."
        ),
    )
    normalize.set_defaults(run=run_normalize)

    check = commands.add_parser(
        "check",
        parents=[common],
        help="check everything without changing anything",
        description=(
            "Check the dictionary and the generated blocks of the reference: print every "
            "error with its file and line, then the to-do report: what is not an error but "
            "should be fixed or filled in, and the suffix forms not added yet (their suffix is in "
            "'nosuf'). A verb or a state without one of its suffix forms "
            "is an error here, though not in the other commands. Only errors set the exit "
            "code. Changes nothing."
        ),
    )
    check.add_argument(
        "--no-todo",
        action="store_true",
        help="print only the errors, without the to-do report",
    )
    narrow = check.add_argument_group(
        "filters",
        "Narrow what is printed of the to-do report and of the missing and not added suffix "
        "forms. Other "
        "errors are always printed; the number of errors and the exit code count everything. "
        "Filters combine (all must hold), a repeated filter adds values. Not with --no-todo.",
    )
    narrow.add_argument(
        "--kind",
        action="append",
        choices=FILTER_KINDS,
        help="only to-do items of this kind, the missing suffix forms "
        "(suffix-form), or the forms left out through 'nosuf' (skipped-form)",
    )
    narrow.add_argument(
        "--word",
        action="append",
        metavar="FORM",
        help="only what is about this word and the words derived from it through 'from'",
    )
    narrow.add_argument(
        "--suffix",
        action="append",
        type=suffix_name,
        choices=config.KNOWN_SUFFIXES,
        metavar="SUFFIX",
        help="only missing and not added suffix forms with this suffix "
        f"({', '.join(config.KNOWN_SUFFIXES)}): "
        "--suffix=-tai or --suffix tai, since argparse takes '--suffix -tai' for two options",
    )
    narrow.add_argument(
        "--max-depth",
        type=_depth,
        metavar="N",
        help="only missing and not added suffix forms of words at most N derivation steps "
        "from a word not made by a rule (0: forms of such words only; komotai is 1)",
    )
    check.set_defaults(run=run_check, parser=check)

    generate = commands.add_parser(
        "generate",
        parents=[common],
        help="update the generated blocks of the reference",
        description=(
            "Fill the generated blocks of "
            + ", ".join(config.GENERATED_BLOCKS)
            + " from the dictionary. Stops on dictionary errors and on blocks edited by hand."
        ),
    )
    generate.add_argument(
        "--check",
        action="store_true",
        help="only report blocks that are out of date; change nothing",
    )
    generate.set_defaults(run=run_generate)

    cli_add.add_parser(commands, common)
    cli_remove.add_parser(commands, common)
    cli_rename.add_parser(commands, common)
    cli_set.add_parser(commands, common)

    site = argparse.ArgumentParser(add_help=False)
    site.add_argument(
        "--out",
        type=Path,
        metavar="DIR",
        help=f"build directory (default: {config.BUILD_DIR} in the repository); "
        "an earlier build there is replaced",
    )

    build = commands.add_parser(
        "build",
        parents=[common, site],
        help="build the dictionary page",
        description=(
            f"Copy {config.SITE_DIR}/ into the build directory and write {config.DATA_FILE} "
            f"and {config.SECTIONS_FILE} there. Writes nothing if the dictionary has errors. "
            "In GitHub Actions the page names the built commit (GITHUB_SHA)."
        ),
    )
    build.set_defaults(run=run_build)

    serve = commands.add_parser(
        "serve",
        parents=[common, site],
        help="build the dictionary page and serve it locally",
        description="Run build, then serve the build directory over HTTP until Ctrl+C.",
    )
    serve.add_argument("--port", type=int, default=8000, help="port (default: 8000)")
    serve.add_argument(
        "--bind",
        default="127.0.0.1",
        metavar="ADDRESS",
        help="address to listen on (default: 127.0.0.1, this computer only)",
    )
    serve.set_defaults(run=run_serve)
    return parser


def run_normalize(args: argparse.Namespace) -> int:
    """Rewrite the dictionary canonically, then report what remains wrong."""
    path = args.root / config.DICTIONARY_FILE
    text = read_file(path)
    if text is None:
        return EXIT_ERRORS
    name = files.display(path)
    result = process(text, name)
    if result.canonical is None:
        report(result.errors)
        print(f"{name}: not rewritten, fix the broken rows first")
        return EXIT_ERRORS
    changed = files.write_text(path, result.canonical)
    print(f"{name}: {'normalized' if changed else 'already canonical'}")
    # Validate the written text, so that line numbers point into the file as it is now.
    errors = process(result.canonical, name).errors
    report(errors)
    return EXIT_ERRORS if errors else EXIT_OK


def run_check(args: argparse.Namespace) -> int:
    """Report every error in the dictionary and the generated blocks; change nothing."""
    parser: argparse.ArgumentParser = args.parser
    check_filter = CheckFilter(
        kinds=frozenset(args.kind or ()),
        forms=frozenset(form.casefold() for form in args.word or ()),
        suffixes=frozenset(args.suffix or ()),
        max_depth=args.max_depth,
    )
    if args.no_todo and check_filter.active:
        parser.error("the filters do not go with --no-todo: drop one or the other")
    path = args.root / config.DICTIONARY_FILE
    text = read_file(path)
    if text is None:
        return EXIT_ERRORS
    name = files.display(path)
    result = process(text, name)
    if unknown := check_filter.unknown_forms(result.entries):
        parser.error(f"--word: not in the dictionary: {', '.join(unknown)}")
    errors = list(result.errors)
    if result.canonical is not None and result.canonical != text:
        errors.insert(0, Issue(name, 0, "not in canonical form", "run: python huli.py normalize"))
    report(errors)
    form_errors = _check_suffix_forms(result, name, check_filter)
    # Blocks are compared with fresh content only when the dictionary is sound;
    # missing suffix forms do not matter here, as they do not stop `generate`.
    block_errors = _update_all_blocks(args.root, result if not errors else None, write=False)
    total = len(errors) + form_errors + block_errors
    print(f"{name}: {len(result.entries)} rows, {total} errors")
    if not args.no_todo:
        _print_todo(args.root, result, check_filter)
    return EXIT_ERRORS if total else EXIT_OK


def run_generate(args: argparse.Namespace) -> int:
    """Fill the generated blocks from the dictionary (or report stale ones with --check)."""
    path = args.root / config.DICTIONARY_FILE
    text = read_file(path)
    if text is None:
        return EXIT_ERRORS
    result = process(text, files.display(path))
    if result.errors:
        report(result.errors)
        print("not generated: fix the dictionary errors first")
        return EXIT_ERRORS
    errors = _update_all_blocks(args.root, result, write=not args.check)
    return EXIT_ERRORS if errors else EXIT_OK


def run_build(args: argparse.Namespace) -> int:
    """Build the page into the build directory; write nothing if the dictionary has errors."""
    root: Path = args.root
    path = root / config.DICTIONARY_FILE
    text = read_file(path)
    rules = read_file(root / config.RULES_FILE)
    pronunciation = read_file(root / config.PRONUNCIATION_FILE)
    if text is None or rules is None or pronunciation is None:
        return EXIT_ERRORS
    result = process(text, files.display(path))
    if result.errors:
        report(result.errors)
        print("not built: fix the dictionary errors first")
        return EXIT_ERRORS
    try:
        revision, source = revision_and_source(os.environ)
    except ValueError as error:
        print(f"error: {error}", file=sys.stderr)
        return EXIT_ERRORS
    try:
        data = to_json(
            build_data(
                result.entries,
                rules,
                pronunciation=pronunciation,
                revision=revision,
                source=source,
            )
        )
        sections = to_json(build_sections(result.entries, rules, source, pronunciation))
    except ValueError as error:
        print(f"error: {error}", file=sys.stderr)
        return EXIT_ERRORS

    out = _out_dir(args)
    site = root / config.SITE_DIR
    try:
        files.reset_build_dir(out, [root, site], [site])
    except ValueError as error:
        print(f"error: {error}", file=sys.stderr)
        return EXIT_ERRORS
    copied = files.copy_tree(site, out, config.SITE_DEV_FILES) if site.is_dir() else []
    files.write_text(out / config.DATA_FILE, data)
    files.write_text(out / config.SECTIONS_FILE, sections)
    print(
        f"{files.display(out)}: {len(copied)} page files, "
        f"{config.DATA_FILE} {len(data.encode())} bytes, "
        f"{config.SECTIONS_FILE} {len(sections.encode())} bytes (revision {revision})"
    )
    return EXIT_OK


def run_serve(args: argparse.Namespace) -> int:
    """Build the page, then serve the build directory until interrupted."""
    code = run_build(args)
    if code != EXIT_OK:
        return code
    server = make_server(_out_dir(args), args.bind, args.port)
    print(f"serving on http://{args.bind}:{server.server_port}/ (Ctrl+C to stop)", flush=True)
    with server, contextlib.suppress(KeyboardInterrupt):
        server.serve_forever()
    return EXIT_OK


_CONTENT_TYPES = {
    **http.server.SimpleHTTPRequestHandler.extensions_map,
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".mjs": "text/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
}
"""Content types of the page files, fixed here: the system's MIME table (on Windows,
the registry) may say text/plain for .js, and browsers refuse such module scripts."""


class _PageHandler(http.server.SimpleHTTPRequestHandler):
    extensions_map = _CONTENT_TYPES

    def list_directory(self, path: str | os.PathLike[str]) -> None:
        """No listings: a directory without index.html is not found."""
        self.send_error(http.HTTPStatus.NOT_FOUND)


def make_server(directory: Path, bind: str, port: int) -> http.server.ThreadingHTTPServer:
    """An HTTP server of the files in `directory`; port 0 picks a free port."""
    handler = functools.partial(_PageHandler, directory=str(directory))
    return http.server.ThreadingHTTPServer((bind, port), handler)


def _out_dir(args: argparse.Namespace) -> Path:
    out: Path | None = args.out
    return out if out is not None else args.root / config.BUILD_DIR


def _update_all_blocks(root: Path, result: Processed | None, *, write: bool) -> int:
    """Update or verify the blocks of every generated file; return the number of errors.

    With `result` None only markers and hand edits are checked. Without
    `write`, a block whose content would change counts as an error.
    """
    render = renderer(result.entries) if result is not None else None
    errors = 0
    for file_name, keys in config.GENERATED_BLOCKS.items():
        path = root / file_name
        text = read_file(path)
        if text is None:
            errors += 1
            continue
        name = files.display(path)
        updated = update_blocks(text, name, keys, render)
        report(updated.issues)
        errors += len(updated.issues)
        if updated.text is None or updated.text == text:
            continue
        if write:
            files.write_text(path, updated.text)
            print(f"{name}: generated blocks updated")
        else:
            report(
                [Issue(name, 0, "generated blocks are out of date", "run: python huli.py generate")]
            )
            errors += 1
    return errors


def _check_suffix_forms(result: Processed, name: str, check_filter: CheckFilter) -> int:
    """Report the words that lack suffix forms; return their number, one error per word.

    The filter narrows only what is printed. With broken rows nothing is
    checked: a form could be missing only because its row cannot be read.
    """
    if result.canonical is None:
        print(f"{name}: suffix forms not checked, fix the broken rows first")
        return 0
    missing = missing_forms(result.entries)
    shown = check_filter.missing_forms(missing, Derivations.from_entries(result.entries))
    report([m.issue(name) for m in shown])
    if hidden := _count_forms(missing) - _count_forms(shown):
        print(f"{name}: missing suffix forms hidden by the filters: {hidden}")
    return len(missing)


def _count_forms(missing: Sequence[MissingForms]) -> int:
    return sum(len(m.suffixes) for m in missing)


def _print_todo(root: Path, result: Processed, check_filter: CheckFilter) -> None:
    """Print the to-do report, narrowed by the filter; it never changes the exit code."""
    todos = dictionary_todos(result.entries, files.display(root / config.DICTIONARY_FILE))
    path = root / config.PRONUNCIATION_FILE
    if path.is_file():
        with contextlib.suppress(UnicodeDecodeError):
            todos += pronunciation_todos(files.read_text(path), files.display(path))
    shown = check_filter.todos(todos, Derivations.from_entries(result.entries))
    print()
    if check_filter.active:
        print(f"to do: {len(shown)} of {len(todos)}")
    else:
        print(f"to do: {len(todos)}" if todos else "to do: nothing")
    for line in format_report(shown):
        print(line)
    _print_skipped(result, files.display(root / config.DICTIONARY_FILE), check_filter)


def _print_skipped(result: Processed, name: str, check_filter: CheckFilter) -> None:
    """Print the suffix forms `nosuf` leaves out; for a word or a suffix, with the reasons."""
    derivations = Derivations.from_entries(result.entries)
    skipped = check_filter.skipped_forms(skipped_forms(result.entries), derivations)
    if not skipped:
        return
    reasons = bool(check_filter.forms or check_filter.suffixes)
    print()
    print(f"suffix forms not added: {len(skipped)} (left out through 'nosuf')")
    for line in format_skipped(skipped, name, reasons=reasons):
        print(line)
    if not reasons:
        print("    the reasons: check --kind skipped-form --suffix kano, or --word FORM")


def _depth(value: str) -> int:
    """A number of derivation steps: an integer, 0 or more."""
    if not (value.isascii() and value.isdigit()):
        raise argparse.ArgumentTypeError(f"not a whole number 0 or more: {value!r}")
    return int(value)
