"""The restricted Markdown of the reference: sections, inline markup, HTML (pure).

Only what consolidated_rules.md uses is supported: headings, paragraphs, `\\`
at the end of a line as a line break, bullet and numbered lists with nesting,
tables, `**bold**`, `*emphasis*`, `[text](url)`, `>` quotes and `<!-- -->`
comments, which are dropped. Anything else is shown as the text it is.

Every piece of text is escaped; tags come only from this module. A bold
dictionary form becomes a link to its card (`#w=form`); bold text without
Cyrillic letters is marked as Huli (`lang`). A link keeps its target only for
http(s), `#` and relative addresses without backslashes, control characters
or spaces. A table is wrapped in a labelled region that scrolls.
"""

import html
import re
from collections.abc import Callable, Container, Iterator, Sequence
from dataclasses import dataclass
from urllib.parse import quote, urlsplit

from . import config

TEXT = "text"
BOLD = "bold"
EMPHASIS = "em"
LINK = "link"


@dataclass(frozen=True)
class Token:
    """A piece of a line: plain text, bold, emphasis or a link (`url` set)."""

    kind: str
    text: str
    url: str = ""


@dataclass(frozen=True)
class Section:
    """A `##` section of a document: its heading and the lines up to the next `#`/`##`.

    `id` is the section number (`11c`), or the plain heading text when the
    heading has no number. `start` and `end` are 0-based line indexes, `end`
    exclusive; `anchor` is the heading's anchor on GitHub (`heading_anchors`).
    """

    id: str
    title: str
    start: int
    end: int
    anchor: str


_INLINE = re.compile(
    r"\[(?P<label>[^\]\n]+)\]\((?P<url>[^()\s]+)\)"
    r"|\*\*(?P<bold>\S(?:[^\n]*?\S)??)\*\*"
    r"|(?<![*\w])\*(?P<em>[^*\s](?:[^*\n]*?[^*\s])?)\*(?![*\w])"
)
_COMMENT = re.compile(r"<!--.*?-->")
_HEADING = re.compile(r"^(?P<level>#{1,6})[ \t]+(?P<text>.*?)(?:[ \t]+#+)?[ \t]*$")
_SECTION = re.compile(r"^##[ \t]+(?:(?P<id>\d[0-9A-Za-z]*)\.[ \t]+)?(?P<title>.*?)[ \t]*$")
_ITEM = re.compile(
    r"^(?P<indent>[ \t]*)(?:(?P<bullet>[-+*])|(?P<number>\d{1,9})[.)])(?:[ \t]+(?P<text>.*))?$"
)
_QUOTE = re.compile(r"^[ ]{0,3}>[ ]?(?P<text>.*)$")
_TABLE_SEPARATOR = re.compile(r"^[ \t]*\|?(?:[ \t]*:?-+:?[ \t]*\|)+(?:[ \t]*:?-+:?[ \t]*)?$")
_CELL_SPLIT = re.compile(r"(?<!\\)\|")
_SAFE_SCHEMES = frozenset({"http", "https"})
_URL_FORBIDDEN = re.compile(r"[\\\x00-\x20\x7f\s]")
_CYRILLIC = re.compile(r"[\u0400-\u04ff]")
TABLE_LABEL = "Таблиця"
"""Accessible name of the scrolling region around a table."""
_LINE_BREAK = "\\"
_VOID = "<br>"


# --- Inline markup ---


def inline_tokens(text: str) -> list[Token]:
    """Split a line into text, bold, emphasis and link tokens, in order.

    Markup that is not closed stays in the text as it is.
    """
    tokens: list[Token] = []
    position = 0
    for match in _INLINE.finditer(text):
        if match.start() > position:
            tokens.append(Token(TEXT, text[position : match.start()]))
        if match["label"] is not None:
            tokens.append(Token(LINK, match["label"], match["url"]))
        elif match["bold"] is not None:
            tokens.append(Token(BOLD, match["bold"]))
        else:
            tokens.append(Token(EMPHASIS, match["em"]))
        position = match.end()
    if position < len(text):
        tokens.append(Token(TEXT, text[position:]))
    return tokens


def plain(text: str) -> str:
    """Text of a line without markup: bold, emphasis and links keep only their text."""
    return "".join(plain_token(t) for t in inline_tokens(text.removesuffix(_LINE_BREAK)))


def plain_token(token: Token) -> str:
    """Text of one token without markup."""
    return plain(token.text) if token.kind == LINK else token.text


def form_key(text: str) -> str:
    """Text compared with dictionary forms: lowercase, canonical apostrophes."""
    key = text.casefold()
    for variant, canonical in config.APOSTROPHES.items():
        key = key.replace(variant, canonical)
    return key


def word_href(form: str) -> str:
    """Address of the card of a form on the page: `#w=lu%20doke`."""
    return "#w=" + quote(form, safe="-")


def safe_url(url: str, base: str = "") -> str | None:
    """The address a link may lead to, or None for an unsafe scheme such as `javascript:`.

    http(s) and `#` addresses are kept; a relative address is resolved
    against `base` (the repository), because the page itself has no files
    of the reference. A backslash, an ASCII control character or whitespace
    anywhere makes the address unsafe: browsers read them in ways that differ.
    """
    if _URL_FORBIDDEN.search(url):
        return None
    if url.startswith("#"):
        return url
    parts = urlsplit(url)
    if parts.scheme in _SAFE_SCHEMES and parts.netloc:
        return url
    if parts.scheme or parts.netloc:
        return None
    return base + url.lstrip("/") if base else url


# --- Documents and sections ---


def lines_of(text: str) -> list[str]:
    """Lines of a text, whatever its line ends."""
    return text.replace("\r\n", "\n").split("\n")


def split_sections(lines: Sequence[str]) -> list[Section]:
    """The `##` sections of a document in order; `###` subsections stay inside theirs."""
    anchors = heading_anchors(lines)
    sections: list[Section] = []
    opened: tuple[int, re.Match[str]] | None = None
    for index, line in enumerate([*lines, "# end"]):
        heading = _HEADING.match(line)
        if heading is None or len(heading["level"]) > 2:
            continue
        if opened is not None:
            start, match = opened
            title = plain(match["title"])
            sections.append(Section(match["id"] or title, title, start, index, anchors[start]))
            opened = None
        section = _SECTION.match(line)
        if section is not None and index < len(lines):
            opened = (index, section)
    return sections


_NOT_IN_ANCHOR = re.compile(r"[^\w\- ]")


def heading_anchors(lines: Sequence[str]) -> dict[int, str]:
    """The anchor GitHub gives each heading of a rendered file, by 0-based line index.

    The heading text without markup, in lowercase; letters, digits, `_` and
    `-` stay, a space becomes `-`, the rest is dropped. A repeated anchor gets
    `-1`, `-2`… in document order, whatever the level of the headings.
    """
    anchors: dict[int, str] = {}
    seen: dict[str, int] = {}
    for index, line in enumerate(lines):
        heading = _HEADING.match(line)
        if heading is None:
            continue
        anchor = _NOT_IN_ANCHOR.sub("", plain(heading["text"]).lower()).replace(" ", "-")
        repeated = seen.get(anchor, 0)
        seen[anchor] = repeated + 1
        anchors[index] = f"{anchor}-{repeated}" if repeated else anchor
    return anchors


def without_comments(lines: Sequence[str]) -> list[str | None]:
    """The lines with `<!-- -->` comments removed, also those spanning lines.

    A line that held only a comment becomes None, so that it does not split
    a paragraph or a table; the other lines keep their index.
    """
    result: list[str | None] = []
    in_comment = False
    for line in lines:
        rest = line
        kept = ""
        had_comment = in_comment
        while rest:
            if in_comment:
                end = rest.find("-->")
                if end < 0:
                    rest = ""
                    break
                rest = rest[end + 3 :]
                in_comment = False
                continue
            start = rest.find("<!--")
            if start < 0:
                kept += rest
                break
            had_comment = True
            kept += rest[:start]
            rest = rest[start + 4 :]
            in_comment = True
        result.append(None if had_comment and not kept.strip() else kept)
    return result


def is_table_row(line: str) -> bool:
    """True for a line of a table: it starts with `|`."""
    return line.lstrip().startswith("|")


def is_table_separator(line: str) -> bool:
    """True for the line under a table header, e.g. `|------|:---:|`."""
    return "|" in line and _TABLE_SEPARATOR.match(line) is not None


def table_cells(line: str) -> list[str]:
    """The cells of a table row, stripped; `\\|` is a `|` inside a cell."""
    row = line.strip().removeprefix("|")
    if row.endswith("|") and not row.endswith("\\|"):
        row = row[:-1]
    return [cell.strip().replace("\\|", "|") for cell in _CELL_SPLIT.split(row)]


# --- HTML ---


def sections_html(
    text: str,
    forms: Container[str],
    base: str = "",
    section_id: Callable[[Section], str] = lambda s: s.id,
) -> dict[str, str]:
    """HTML of every `##` section with its `###` subsections, by section id.

    `forms` are the dictionary forms (see `form_key`) that bold text links to;
    `base` resolves relative links (see `safe_url`); `section_id` gives the
    key of a section (its own id by default).
    """
    lines = lines_of(text)
    kept = without_comments(lines)
    result: dict[str, str] = {}
    for section in split_sections(lines):
        body = [line for line in kept[section.start : section.end] if line is not None]
        result[section_id(section)] = to_html(body, forms, base)
    return result


def to_html(lines: Sequence[str], forms: Container[str], base: str = "") -> str:
    """HTML of Markdown lines (without comments): one element per block, joined by newlines."""
    return "\n".join(_Renderer(forms, base).blocks(list(lines)))


@dataclass(frozen=True)
class _Item:
    indent: int
    number: int | None
    lines: list[str]
    children: list["_Item"]


class _Renderer:
    def __init__(self, forms: Container[str], base: str) -> None:
        self.forms = forms
        self.base = base

    def blocks(self, lines: list[str]) -> Iterator[str]:
        index = 0
        while index < len(lines):
            line = lines[index]
            if not line.strip():
                index += 1
            elif heading := _HEADING.match(line):
                level = len(heading["level"])
                yield f"<h{level}>{self.inline(heading['text'])}</h{level}>"
                index += 1
            elif _QUOTE.match(line):
                end = _end(lines, index, lambda i: _QUOTE.match(lines[i]) is not None)
                inner = [_quote_text(s) for s in lines[index:end]]
                yield "<blockquote>\n" + "\n".join(self.blocks(inner)) + "\n</blockquote>"
                index = end
            elif _is_table_start(lines, index):
                end = _end(lines, index, lambda i: is_table_row(lines[i]))
                yield self.table(lines[index:end])
                index = end
            elif _ITEM.match(line):
                end = _end(lines, index, lambda i: not _starts_block(lines, i, items=False))
                yield from self.lists(lines[index:end])
                index = end
            else:
                end = _end(lines, index, lambda i: not _starts_block(lines, i))
                yield f"<p>{self.text_lines(lines[index:end])}</p>"
                index = end

    def text_lines(self, lines: Sequence[str]) -> str:
        """Lines of one paragraph or list item; a final `\\` is a line break."""
        parts = []
        for number, line in enumerate(lines):
            text = line.strip()
            last = number == len(lines) - 1
            if text.endswith(_LINE_BREAK):
                text = text.removesuffix(_LINE_BREAK).rstrip()
                parts.append(self.inline(text) + ("" if last else _VOID))
            else:
                parts.append(self.inline(text))
        return "\n".join(parts)

    def table(self, rows: Sequence[str]) -> str:
        header, body = table_cells(rows[0]), [table_cells(r) for r in rows[2:]]
        head = "".join(f"<th>{self.inline(c)}</th>" for c in header)
        wrap = f'<div class="table-wrap" role="region" tabindex="0" aria-label="{TABLE_LABEL}">'
        lines = [wrap, "<table>", f"<thead><tr>{head}</tr></thead>", "<tbody>"]
        for cells in body:
            lines.append("<tr>" + "".join(f"<td>{self.inline(c)}</td>" for c in cells) + "</tr>")
        return "\n".join([*lines, "</tbody>", "</table>", "</div>"])

    def lists(self, lines: Sequence[str]) -> Iterator[str]:
        roots: list[_Item] = []
        stack: list[_Item] = []
        for line in lines:
            match = _ITEM.match(line)
            if match is None:  # a continuation line of the item above
                stack[-1].lines.append(line)
                continue
            number = match["number"]
            item = _Item(
                len(match["indent"].expandtabs(4)),
                int(number) if number is not None else None,
                [match["text"] or ""],
                [],
            )
            while stack and stack[-1].indent >= item.indent:
                stack.pop()
            (stack[-1].children if stack else roots).append(item)
            stack.append(item)
        yield from self.siblings(roots)

    def siblings(self, items: Sequence[_Item]) -> Iterator[str]:
        """Lists of items on one level; a change between bullets and numbers starts a new list."""
        index = 0
        while index < len(items):
            ordered = items[index].number is not None
            end = index
            while end < len(items) and (items[end].number is not None) == ordered:
                end += 1
            group = items[index:end]
            first = group[0].number
            if first is None:
                opening, closing = "<ul>", "</ul>"
            else:
                opening = "<ol>" if first == 1 else f'<ol start="{first}">'
                closing = "</ol>"
            parts = [opening]
            for item in group:
                nested = "\n".join(self.siblings(item.children))
                inner = self.text_lines(item.lines) + (f"\n{nested}" if nested else "")
                parts.append(f"<li>{inner}</li>")
            parts.append(closing)
            yield "\n".join(parts)
            index = end

    def inline(self, text: str, *, words: bool = True) -> str:
        """HTML of one line of text; with `words`, bold dictionary forms become links."""
        parts = []
        for token in inline_tokens(text):
            if token.kind == TEXT:
                parts.append(html.escape(token.text))
            elif token.kind == EMPHASIS:
                parts.append(f"<em>{html.escape(token.text)}</em>")
            elif token.kind == BOLD:
                parts.append(self.bold(token.text, words=words))
            else:
                parts.append(self.link(token))
        return "".join(parts)

    def bold(self, text: str, *, words: bool) -> str:
        key = form_key(text)
        if not words or key not in self.forms:
            lang = "" if _CYRILLIC.search(text) else f' lang="{config.HULI_LANG}"'
            return f"<strong{lang}>{html.escape(text)}</strong>"
        strong = f"<strong>{html.escape(text)}</strong>"
        href = html.escape(word_href(key))
        return f'<a href="{href}" lang="{config.HULI_LANG}">{strong}</a>'

    def link(self, token: Token) -> str:
        url = safe_url(token.url, self.base)
        if url is None:
            return html.escape(f"[{token.text}]({token.url})")
        label = self.inline(token.text, words=False)
        return f'<a href="{html.escape(url)}">{label}</a>'


def _end(lines: Sequence[str], start: int, belongs: Callable[[int], bool]) -> int:
    """Index after the block starting at `start`: it ends at a blank line or a foreign line."""
    end = start + 1
    while end < len(lines) and lines[end].strip() and belongs(end):
        end += 1
    return end


def _quote_text(line: str) -> str:
    match = _QUOTE.match(line)
    return match["text"] if match else line


def _is_table_start(lines: Sequence[str], index: int) -> bool:
    return (
        is_table_row(lines[index])
        and index + 1 < len(lines)
        and is_table_separator(lines[index + 1])
    )


def _starts_block(lines: Sequence[str], index: int, *, items: bool = True) -> bool:
    """Whether a line starts a block that interrupts a paragraph (or, without `items`, a list)."""
    line = lines[index]
    return bool(
        _HEADING.match(line)
        or _QUOTE.match(line)
        or _is_table_start(lines, index)
        or (items and _ITEM.match(line))
    )
