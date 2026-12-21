"""Generated blocks in Markdown files: markers, hashes, updates (pure).

A block is wrapped in marker lines that do not show in the rendered page:

    <!-- generated: table 8 hash=0123456789ab -->
    ...content...
    <!-- /generated -->

The hash is computed from the content the generator wrote. If the content no
longer matches it, someone edited the block by hand, and the update stops
instead of overwriting the edit. A block with no content (or only blank
lines) is filled without a check.
"""

import hashlib
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from .model import Issue

END_MARKER = "<!-- /generated -->"
_START = re.compile(r"<!-- generated: (?P<key>\S(?:.*?\S)?)(?: hash=(?P<hash>[0-9a-f]{12}))? -->")
_HASH_LENGTH = 12

Render = Callable[[str], Sequence[str]]


@dataclass(frozen=True)
class Block:
    """A block found in a file; `start` and `end` are 0-based indexes of its marker lines."""

    key: str
    start: int
    end: int
    hash: str | None


@dataclass(frozen=True)
class Updated:
    """Result of updating the blocks of a file: the new text, or None if there are issues."""

    text: str | None
    issues: tuple[Issue, ...]


def content_hash(lines: Sequence[str]) -> str:
    """Hash of block content lines, independent of the file's line ends."""
    return hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()[:_HASH_LENGTH]


def start_marker(key: str, lines: Sequence[str]) -> str:
    """The start marker line for a block with the given content."""
    return f"<!-- generated: {key} hash={content_hash(lines)} -->"


def find_blocks(lines: Sequence[str], path: str) -> tuple[list[Block], list[Issue]]:
    """Blocks in the lines of a file, and problems with their markers."""
    blocks: list[Block] = []
    issues: list[Issue] = []
    opened: tuple[int, re.Match[str]] | None = None
    for index, line in enumerate(lines):
        match = _START.fullmatch(line.rstrip())
        if match:
            if opened:
                issues.append(_marker_issue(path, opened[0], "block is not closed"))
            opened = (index, match)
        elif line.rstrip() == END_MARKER:
            if opened is None:
                issues.append(_marker_issue(path, index, "end marker without a start marker"))
                continue
            start, found = opened
            blocks.append(Block(found["key"], start, index, found["hash"]))
            opened = None
    if opened:
        issues.append(_marker_issue(path, opened[0], "block is not closed"))
    return blocks, issues


def generated_lines(lines: Sequence[str], path: str) -> set[int]:
    """1-based numbers of the lines of every block, its marker lines included."""
    blocks, _ = find_blocks(lines, path)
    return {n + 1 for b in blocks for n in range(b.start, b.end + 1)}


def update_blocks(text: str, path: str, expected: Sequence[str], render: Render | None) -> Updated:
    """Check the blocks of a file and fill them with fresh content.

    `expected` are the keys the file must contain, each once. With `render`
    None the blocks are only checked (markers, hand edits) and the text is
    returned unchanged. The file's line ends (LF or CRLF) are kept.
    """
    crlf = "\r\n" in text
    lines = text.replace("\r\n", "\n").split("\n")
    blocks, issues = find_blocks(lines, path)
    issues += _check_keys(blocks, expected, path)

    replacements: dict[int, list[str]] = {}
    for block in blocks:
        content = lines[block.start + 1 : block.end]
        if any(line.strip() for line in content) and block.hash != content_hash(content):
            issues.append(
                Issue(
                    path,
                    block.start + 1,
                    f"block {block.key!r} was edited by hand",
                    "move the change into dictionary.tsv, then empty the block "
                    "(keep its marker lines) and run: python huli.py generate",
                )
            )
        elif render is not None and block.key in expected:
            try:
                fresh = list(render(block.key))
            except ValueError as error:
                issues.append(Issue(path, block.start + 1, f"block {block.key!r}: {error}"))
                continue
            replacements[block.start] = [start_marker(block.key, fresh), *fresh, END_MARKER]

    if issues:
        return Updated(None, tuple(issues))
    ends = {b.start: b.end for b in blocks}
    result: list[str] = []
    index = 0
    while index < len(lines):
        if index in replacements:
            result += replacements[index]
            index = ends[index] + 1
        else:
            result.append(lines[index])
            index += 1
    joined = "\n".join(result)
    return Updated(joined.replace("\n", "\r\n") if crlf else joined, ())


def _check_keys(blocks: Sequence[Block], expected: Sequence[str], path: str) -> list[Issue]:
    issues = []
    seen: set[str] = set()
    for block in blocks:
        if block.key not in expected:
            issues.append(
                Issue(
                    path,
                    block.start + 1,
                    f"unknown block {block.key!r}",
                    "known blocks here: " + ", ".join(expected),
                )
            )
        elif block.key in seen:
            issues.append(Issue(path, block.start + 1, f"block {block.key!r} appears twice"))
        seen.add(block.key)
    for key in expected:
        if key not in seen:
            issues.append(
                Issue(
                    path,
                    0,
                    f"block {key!r} is missing",
                    f"add the lines '<!-- generated: {key} -->' and '{END_MARKER}' "
                    "where it belongs, then run: python huli.py generate",
                )
            )
    return issues


def _marker_issue(path: str, index: int, message: str) -> Issue:
    return Issue(path, index + 1, message, f"every block ends with the line {END_MARKER}")
