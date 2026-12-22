import unittest

from huli_dict.markdown import (
    heading_anchors,
    lines_of,
    plain,
    safe_url,
    sections_html,
    split_sections,
    to_html,
    without_comments,
    word_href,
)
from tests.html_check import html_problems

FORMS = frozenset({"mi", "tu", "lu doke", "-tai", "huli"})


def convert(text: str, base: str = "") -> str:
    kept = [line for line in without_comments(lines_of(text)) if line is not None]
    return to_html(kept, FORMS, base)


WRAP = '<div class="table-wrap" role="region" tabindex="0" aria-label="Таблиця">\n'


class InlineTest(unittest.TestCase):
    def test_everything_is_escaped(self) -> None:
        self.assertEqual(
            convert('a < b & "c" <script>alert(1)</script>'),
            "<p>a &lt; b &amp; &quot;c&quot; &lt;script&gt;alert(1)&lt;/script&gt;</p>",
        )

    def test_bold_forms_link_to_their_cards(self) -> None:
        self.assertEqual(
            convert("**Mi** і **lu doke**, а **вільний** — ні"),
            '<p><a href="#w=mi" lang="art-x-huli"><strong>Mi</strong></a> і '
            '<a href="#w=lu%20doke" lang="art-x-huli"><strong>lu doke</strong></a>, '
            "а <strong>вільний</strong> — ні</p>",
        )

    def test_suffix_link(self) -> None:
        self.assertIn('href="#w=-tai"', convert("суфікс **-tai**"))

    def test_bold_text_is_escaped(self) -> None:
        self.assertEqual(convert("**<b>**"), '<p><strong lang="art-x-huli">&lt;b&gt;</strong></p>')

    def test_bold_without_cyrillic_is_huli(self) -> None:
        self.assertEqual(
            convert("**hou aro** і **слово**"),
            '<p><strong lang="art-x-huli">hou aro</strong> і <strong>слово</strong></p>',
        )

    def test_one_letter_bold_ends_at_its_own_marks(self) -> None:
        self.assertEqual(
            convert("без **c**, **w** і **y**"),
            '<p>без <strong lang="art-x-huli">c</strong>, '
            '<strong lang="art-x-huli">w</strong> і <strong lang="art-x-huli">y</strong></p>',
        )

    def test_unclosed_bold_stays_as_text(self) -> None:
        self.assertEqual(convert("**mi та"), "<p>**mi та</p>")

    def test_emphasis(self) -> None:
        self.assertEqual(convert("| *(без частки)* |"), "<p>| <em>(без частки)</em> |</p>")
        self.assertEqual(convert("2 * 3 * 4"), "<p>2 * 3 * 4</p>")

    def test_safe_links(self) -> None:
        base = "https://github.com/x/y/blob/main/"
        self.assertEqual(
            convert("[p](pronunciation.md) [s](#s=5) [h](https://example.org/a?b=1&c=2)", base),
            '<p><a href="https://github.com/x/y/blob/main/pronunciation.md">p</a> '
            '<a href="#s=5">s</a> <a href="https://example.org/a?b=1&amp;c=2">h</a></p>',
        )

    def test_unsafe_link_schemes_are_text(self) -> None:
        for url in ("javascript:alert(1)", "JavaScript:alert(1)", "data:text/html,x", "//evil"):
            with self.subTest(url=url):
                result = convert(f"[x]({url})")
                self.assertNotIn("<a", result)
                self.assertIn(f"[x]({url})", result)

    def test_link_text_does_not_nest_links(self) -> None:
        self.assertEqual(
            convert("[**mi**](#s=2)"),
            '<p><a href="#s=2"><strong lang="art-x-huli">mi</strong></a></p>',
        )

    def test_safe_url(self) -> None:
        self.assertEqual(safe_url("a.md"), "a.md")
        self.assertEqual(safe_url("/a.md", "B/"), "B/a.md")
        self.assertIsNone(safe_url("vbscript:x"))
        self.assertIsNone(safe_url("ftp://host/x"))
        for url in (
            "https://a.org\\@evil.org",
            "/\\evil.org",
            "java\tscript:x",
            "a\nb.md",
            "a b.md",
            "#x\x00",
            "https://a.org/\x7f",
            "a\u00a0b",
        ):
            with self.subTest(url=url):
                self.assertIsNone(safe_url(url))

    def test_word_href(self) -> None:
        self.assertEqual(word_href("lu doke"), "#w=lu%20doke")
        self.assertEqual(word_href("mi'"), "#w=mi%27")

    def test_plain(self) -> None:
        self.assertEqual(plain("**Mi** [ти](#x) *так*\\"), "Mi ти так")


class BlockTest(unittest.TestCase):
    def test_headings_and_paragraphs(self) -> None:
        self.assertEqual(
            convert("## 2. **mi**\nперший\nдругий\n\n### Під"),
            '<h2>2. <a href="#w=mi" lang="art-x-huli"><strong>mi</strong></a></h2>\n'
            "<p>перший\nдругий</p>\n<h3>Під</h3>",
        )

    def test_line_breaks(self) -> None:
        self.assertEqual(
            convert("**A:** Huli!\\\n— Привіт!\\\n**B:** Mi.\\"),
            '<p><strong lang="art-x-huli">A:</strong> Huli!<br>\n— Привіт!<br>\n'
            '<strong lang="art-x-huli">B:</strong> Mi.</p>',
        )

    def test_nested_lists(self) -> None:
        self.assertEqual(
            convert("Текст:\n- один\n  - вкладений\n- два\n1. перший\n1. другий"),
            "<p>Текст:</p>\n<ul>\n<li>один\n<ul>\n<li>вкладений</li>\n</ul></li>\n"
            "<li>два</li>\n</ul>\n<ol>\n<li>перший</li>\n<li>другий</li>\n</ol>",
        )

    def test_ordered_list_start_and_continuation(self) -> None:
        self.assertEqual(
            convert("3. три\nдалі\n4. чотири"),
            '<ol start="3">\n<li>три\nдалі</li>\n<li>чотири</li>\n</ol>',
        )

    def test_table(self) -> None:
        self.assertEqual(
            convert("Слова:\n| Huli | Значення |\n|------|:--:|\n| **mi** | я \\| ми |\n| x |"),
            "<p>Слова:</p>\n"
            f"{WRAP}<table>\n<thead><tr><th>Huli</th><th>Значення</th></tr></thead>\n"
            '<tbody>\n<tr><td><a href="#w=mi" lang="art-x-huli"><strong>mi</strong></a></td>'
            "<td>я | ми</td></tr>\n<tr><td>x</td></tr>\n</tbody>\n</table>\n</div>",
        )

    def test_pipe_line_without_separator_is_a_paragraph(self) -> None:
        self.assertEqual(convert("| a | b |\n| c | d |"), "<p>| a | b |\n| c | d |</p>")

    def test_quote(self) -> None:
        self.assertEqual(
            convert("> Увага: **tu**\n> - пункт"),
            "<blockquote>\n<p>Увага: "
            '<a href="#w=tu" lang="art-x-huli"><strong>tu</strong></a></p>\n'
            "<ul>\n<li>пункт</li>\n</ul>\n</blockquote>",
        )

    def test_comments_are_dropped(self) -> None:
        text = (
            "до<!-- x --> після\n<!-- generated: table 2 -->\n| a |\n|---|\n"
            "<!--\nбагато\n-->\nкінець"
        )
        self.assertEqual(
            convert(text),
            f"<p>до після</p>\n{WRAP}<table>\n<thead><tr><th>a</th></tr></thead>\n<tbody>\n"
            "</tbody>\n</table>\n</div>\n<p>кінець</p>",
        )

    def test_unknown_constructs_become_paragraphs(self) -> None:
        result = convert("```\ncode <x>\n```\n\n---\n\n<div>html</div>")
        self.assertEqual(
            result,
            "<p>```\ncode &lt;x&gt;\n```</p>\n<p>---</p>\n<p>&lt;div&gt;html&lt;/div&gt;</p>",
        )
        self.assertEqual(html_problems(result)[0], [])


class SectionTest(unittest.TestCase):
    TEXT = (
        "# Довідник\n> вступ\n\n## 1. Перший\nтекст\n### Підрозділ\nще\n"
        "## 11c. Словотвір, стан: **-tai**\n- **mi** — я\n## Без номера\nкінець"
    )

    def test_split_sections(self) -> None:
        found = [(s.id, s.title, s.start, s.anchor) for s in split_sections(lines_of(self.TEXT))]
        self.assertEqual(
            found,
            [
                ("1", "Перший", 3, "1-перший"),
                ("11c", "Словотвір, стан: -tai", 7, "11c-словотвір-стан--tai"),
                ("Без номера", "Без номера", 9, "без-номера"),
            ],
        )

    def test_heading_anchors_as_on_github(self) -> None:
        text = (
            "# Мова Huli — довідник\nтекст\n## 3c. **ho** — щось, хтось\n### Час\n"
            "## 11a. Словотвір, річ: **-kano**\n## Час\n### *a_b* [c](d.md) «час?»\n# Час\n"
        )
        self.assertEqual(
            heading_anchors(lines_of(text)),
            {
                0: "мова-huli--довідник",
                2: "3c-ho--щось-хтось",
                3: "час",
                4: "11a-словотвір-річ--kano",
                5: "час-1",
                6: "a_b-c-час",
                7: "час-2",
            },
        )

    def test_sections_html_holds_subsections(self) -> None:
        result = sections_html(self.TEXT, FORMS)
        self.assertEqual(list(result), ["1", "11c", "Без номера"])
        self.assertEqual(
            result["1"], "<h2>1. Перший</h2>\n<p>текст</p>\n<h3>Підрозділ</h3>\n<p>ще</p>"
        )
        self.assertIn('<a href="#w=-tai"', result["11c"])

    def test_without_comments_keeps_line_indexes(self) -> None:
        self.assertEqual(
            without_comments(["a", "<!-- b -->", "c <!-- d", "e", "f --> g", "h"]),
            ["a", None, "c ", None, " g", "h"],
        )


if __name__ == "__main__":
    unittest.main()
