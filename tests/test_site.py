"""Static checks of the page in site/: CSP, no inline code, relative URLs only."""

import re
import unittest
from html.parser import HTMLParser
from pathlib import Path

from huli_dict import config

SITE = Path(__file__).resolve().parents[1] / config.SITE_DIR
CSP = (
    "default-src 'self'; script-src 'self'; style-src 'self'; "
    "img-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'none'; "
    "form-action 'none'; require-trusted-types-for 'script'; trusted-types sections"
)

JS_URLS = (
    re.compile(r"""\bfrom\s*["'`]([^"'`]*)"""),
    re.compile(r"""\bimport\s*\(\s*["'`]([^"'`]*)"""),
    re.compile(r"""\bfetch\s*\(\s*["'`]([^"'`]*)"""),
    re.compile(r"""\b[A-Z_]*URL\s*=\s*["'`]([^"'`]*)"""),
    # Any other string literal that looks like an absolute address.
    re.compile(r"""["'`]((?:/|https?:)[^"'`]*)"""),
)
CSS_URL = re.compile(r"""url\(\s*["']?([^"')]*)""")
COMMENT = re.compile(r"(?s:/\*.*?\*/)|^[ \t]*//[^\n]*", re.MULTILINE)


class Page(HTMLParser):
    """Collects what the checks need from an HTML document."""

    def __init__(self) -> None:
        super().__init__()
        self.head_children: list[tuple[str, dict[str, str]]] = []
        self.urls: list[str] = []
        self.inline: list[str] = []
        self._in_head = False
        self._in_script = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = {name: value or "" for name, value in attrs}
        if self._in_head:
            self.head_children.append((tag, values))
        if tag == "head":
            self._in_head = True
        if tag == "script":
            self._in_script = True
        if tag == "style":
            self.inline.append("<style> element")
        for name, value in values.items():
            if name == "style":
                self.inline.append(f"style attribute on <{tag}>")
            if name.startswith("on"):
                self.inline.append(f"{name} handler on <{tag}>")
            if name in ("src", "href"):
                self.urls.append(value)

    def handle_endtag(self, tag: str) -> None:
        if tag == "head":
            self._in_head = False
        if tag == "script":
            self._in_script = False

    def handle_data(self, data: str) -> None:
        if self._in_script and data.strip():
            self.inline.append(f"script body {data.strip()[:40]!r}")


def page() -> Page:
    parser = Page()
    parser.feed((SITE / "index.html").read_text(encoding="utf-8"))
    parser.close()
    return parser


def site_urls() -> list[tuple[str, str]]:
    """(file, URL) for every address written in site/."""
    found = [("index.html", url) for url in page().urls]
    for path in sorted(SITE.rglob("*")):
        name = path.relative_to(SITE).as_posix()
        if path.suffix == ".js":
            code = COMMENT.sub("", path.read_text(encoding="utf-8"))
            found += [(name, m.group(1)) for rx in JS_URLS for m in rx.finditer(code)]
        elif path.suffix == ".css":
            css = COMMENT.sub("", path.read_text(encoding="utf-8"))
            found += [(name, m.group(1)) for m in CSS_URL.finditer(css)]
    return found


class SiteTest(unittest.TestCase):
    def test_csp_meta_is_the_first_element_of_head(self) -> None:
        tag, attrs = page().head_children[0]
        self.assertEqual(tag, "meta")
        self.assertEqual(attrs.get("http-equiv"), "Content-Security-Policy")
        self.assertEqual(attrs.get("content"), CSP)

    def test_the_one_html_sink_uses_the_policy_the_csp_names(self) -> None:
        code = "\n".join(p.read_text(encoding="utf-8") for p in sorted(SITE.rglob("*.js")))
        self.assertEqual(len(re.findall(r"\.innerHTML\s*=", code)), 1)
        self.assertIn("reference.innerHTML = sectionMarkup(", code)
        self.assertIn('createPolicy("sections"', code)
        for sink in ("outerHTML", "insertAdjacentHTML", "document.write", "eval(", "new Function"):
            self.assertNotIn(sink, code)

    def test_no_inline_scripts_or_styles(self) -> None:
        self.assertEqual(page().inline, [])

    def test_one_module_script(self) -> None:
        scripts = [a for t, a in page().head_children if t == "script"]
        self.assertEqual(scripts, [{"type": "module", "src": "js/app.js"}])

    def test_addresses_are_relative(self) -> None:
        urls = site_urls()
        self.assertIn(("js/app.js", "data.json"), urls)
        self.assertIn(("js/view.js", "./route.js"), urls)
        schemes = {"http:", "https:"}  # a scheme compared with, not an address
        absolute = [(f, u) for f, u in urls if u.startswith(("/", "http")) and u not in schemes]
        self.assertEqual(absolute, [])

    def test_dev_files_are_not_needed_at_run_time(self) -> None:
        # The build leaves config.SITE_DEV_FILES out: no script may load them.
        for path in sorted(SITE.rglob("*.js")):
            code = COMMENT.sub("", path.read_text(encoding="utf-8"))
            for name in config.SITE_DEV_FILES:
                with self.subTest(file=path.name, dev=name):
                    self.assertNotIn(name, code)

    def test_the_scan_finds_absolute_addresses(self) -> None:
        code = 'import x from "/a.js";\nconst URL = "https://e.org";\nfetch(`/b`);'
        found = [m.group(1) for rx in JS_URLS for m in rx.finditer(code)]
        self.assertTrue({"/a.js", "https://e.org", "/b"} <= set(found))


if __name__ == "__main__":
    unittest.main()
