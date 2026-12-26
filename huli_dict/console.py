"""What the commands share: exit codes, reading a file or the input, printing issues."""

import sys
from collections.abc import Sequence
from pathlib import Path

from . import config, files
from .model import Issue

EXIT_OK = 0
EXIT_ERRORS = 1
EXIT_USAGE = 2  # argparse exits with this code on a wrong call


def read_file(path: Path) -> str | None:
    """Text of a UTF-8 file, or None after printing why it cannot be read."""
    name = files.display(path)
    if not path.is_file():
        print(f"error: {name} not found", file=sys.stderr)
        return None
    try:
        return files.read_text(path)
    except UnicodeDecodeError as error:
        print(f"error: {name}: not valid UTF-8 at byte {error.start}", file=sys.stderr)
        print("    hint: save the file in UTF-8 encoding", file=sys.stderr)
        return None


def read_input(prompt: str) -> str | None:
    """UTF-8 text from standard input, or None after printing why it cannot be read.

    Piped input is read to its end; at a terminal `prompt` is printed and an
    empty line ends the input too. Bytes are decoded here, as the encoding of
    `sys.stdin` depends on the system.
    """
    stream = sys.stdin.buffer
    if sys.stdin.isatty():
        print(prompt, flush=True)
        data = b""
        while (line := stream.readline()).strip():
            data += line
    else:
        data = stream.read()
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        print(f"error: the input is not valid UTF-8 at byte {error.start}", file=sys.stderr)
        return None


def report(issues: Sequence[Issue]) -> None:
    """Print issues as errors, one after another."""
    for issue in issues:
        print(f"error: {issue}")


def suffix_name(value: str) -> str:
    """A suffix argument with its leading mark, which may be left out: `tai` -> `-tai`.

    An empty one stays empty.
    """
    if not value:
        return value
    return config.SUFFIX_MARK + value.casefold().removeprefix(config.SUFFIX_MARK)
