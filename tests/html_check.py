"""A strict check of the HTML the Markdown converter writes, for the tests."""

from html.parser import HTMLParser

ALLOWED: dict[str, frozenset[str]] = {
    "h1": frozenset(),
    "h2": frozenset(),
    "h3": frozenset(),
    "h4": frozenset(),
    "h5": frozenset(),
    "h6": frozenset(),
    "p": frozenset(),
    "br": frozenset(),
    "ul": frozenset(),
    "ol": frozenset({"start"}),
    "li": frozenset(),
    "table": frozenset(),
    "thead": frozenset(),
    "tbody": frozenset(),
    "tr": frozenset(),
    "th": frozenset(),
    "td": frozenset(),
    "blockquote": frozenset(),
    "strong": frozenset({"lang"}),
    "div": frozenset({"class", "role", "tabindex", "aria-label"}),
    "em": frozenset(),
    "a": frozenset({"href", "lang"}),
}
VOID = frozenset({"br"})
SAFE_HREF = ("#", "http://", "https://")


class _Checker(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=False)
        self.stack: list[str] = []
        self.problems: list[str] = []
        self.text: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag not in ALLOWED:
            self.problems.append(f"tag <{tag}> is not allowed")
        for name, value in attrs:
            if name not in ALLOWED.get(tag, frozenset()):
                self.problems.append(f"attribute {name} on <{tag}> is not allowed")
            if name == "href" and not (value or "").startswith(SAFE_HREF):
                self.problems.append(f"unsafe href {value!r}")
        if tag == "a" and "a" in self.stack:
            self.problems.append("<a> inside <a>")
        if tag not in VOID:
            self.stack.append(tag)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.problems.append(f"self-closing <{tag}/>")

    def handle_endtag(self, tag: str) -> None:
        if not self.stack or self.stack[-1] != tag:
            self.problems.append(f"</{tag}> does not close {self.stack[-1:] or 'anything'}")
            return
        self.stack.pop()

    def handle_data(self, data: str) -> None:
        if "<" in data or ">" in data:
            self.problems.append(f"unescaped bracket in {data!r}")
        self.text.append(data)

    def handle_comment(self, data: str) -> None:
        self.problems.append(f"comment {data!r}")

    def unknown_decl(self, data: str) -> None:
        self.problems.append(f"declaration {data!r}")


def html_problems(html: str) -> tuple[list[str], str]:
    """Problems of an HTML fragment (bad nesting, tags, attributes, raw brackets) and its text."""
    checker = _Checker()
    checker.feed(html)
    checker.close()
    if checker.stack:
        checker.problems.append(f"not closed: {checker.stack}")
    if checker.rawdata:
        checker.problems.append(f"unparsed rest {checker.rawdata!r}")
    return checker.problems, "".join(checker.text)
