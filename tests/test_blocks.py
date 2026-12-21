import unittest
from collections.abc import Sequence

from huli_dict.blocks import content_hash, find_blocks, start_marker, update_blocks

END = "<!-- /generated -->"


def render(key: str) -> Sequence[str]:
    if key == "bad":
        raise ValueError("cannot render")
    return [f"| {key} |", "| row |"]


def block(key: str, lines: Sequence[str]) -> str:
    return "\n".join([start_marker(key, lines), *lines, END])


class MarkerTest(unittest.TestCase):
    def test_hash_ignores_line_ends_but_not_content(self) -> None:
        self.assertEqual(len(content_hash(["a"])), 12)
        self.assertNotEqual(content_hash(["a"]), content_hash(["b"]))
        self.assertEqual(content_hash([]), content_hash([""]))

    def test_find_blocks(self) -> None:
        lines = [
            "x",
            "<!-- generated: table 8 hash=0123456789ab -->",
            "y",
            END,
            "<!-- generated: themes -->",
            END,
        ]
        blocks, issues = find_blocks(lines, "f.md")
        self.assertEqual(issues, [])
        self.assertEqual(
            [(b.key, b.start, b.end, b.hash) for b in blocks],
            [
                ("table 8", 1, 3, "0123456789ab"),
                ("themes", 4, 5, None),
            ],
        )

    def test_broken_markers(self) -> None:
        lines = [
            END,
            "<!-- generated: a -->",
            "<!-- generated: b -->",
            END,
            "<!-- generated: c -->",
        ]
        _, issues = find_blocks(lines, "f.md")
        self.assertEqual(
            [(i.line, i.message) for i in issues],
            [
                (1, "end marker without a start marker"),
                (2, "block is not closed"),
                (5, "block is not closed"),
            ],
        )


class UpdateTest(unittest.TestCase):
    def test_fills_empty_blocks_and_is_idempotent(self) -> None:
        text = "\n".join(
            [
                "Intro:",
                "<!-- generated: one -->",
                END,
                "Text",
                "<!-- generated: two -->",
                "",
                END,
                "",
            ]
        )
        first = update_blocks(text, "f.md", ["one", "two"], render)
        self.assertEqual(first.issues, ())
        expected = (
            "Intro:\n"
            + block("one", render("one"))
            + "\nText\n"
            + block("two", render("two"))
            + "\n"
        )
        self.assertEqual(first.text, expected)
        assert first.text is not None
        self.assertEqual(update_blocks(first.text, "f.md", ["one", "two"], render).text, first.text)

    def test_replaces_stale_content_written_by_the_generator(self) -> None:
        text = block("one", ["| old |"]) + "\n"
        self.assertEqual(
            update_blocks(text, "f.md", ["one"], render).text, block("one", render("one")) + "\n"
        )

    def test_keeps_crlf(self) -> None:
        text = "a\r\n<!-- generated: one -->\r\n<!-- /generated -->\r\nb\r\n"
        result = update_blocks(text, "f.md", ["one"], render).text
        assert result is not None
        self.assertEqual(
            result, ("a\n" + block("one", render("one")) + "\nb\n").replace("\n", "\r\n")
        )
        self.assertEqual(update_blocks(result, "f.md", ["one"], render).text, result)

    def test_hand_edit_stops_the_update(self) -> None:
        edited = block("one", ["| a |"]).replace("| a |", "| b |")
        for text in (edited, "<!-- generated: one -->\n| added |\n" + END):
            with self.subTest(text=text):
                result = update_blocks(text, "f.md", ["one"], render)
                self.assertIsNone(result.text)
                self.assertEqual(
                    [(i.line, i.message) for i in result.issues],
                    [(1, "block 'one' was edited by hand")],
                )

    def test_check_only(self) -> None:
        text = block("one", ["| a |"])
        self.assertEqual(update_blocks(text, "f.md", ["one"], None).text, text)

    def test_missing_unknown_duplicate_and_unrenderable_blocks(self) -> None:
        text = "\n".join(
            [
                "<!-- generated: one -->",
                END,
                "<!-- generated: one -->",
                END,
                "<!-- generated: zzz -->",
                END,
                "<!-- generated: bad -->",
                END,
            ]
        )
        result = update_blocks(text, "f.md", ["one", "two", "bad"], render)
        self.assertIsNone(result.text)
        self.assertEqual(
            sorted((i.line, i.message) for i in result.issues),
            [
                (0, "block 'two' is missing"),
                (3, "block 'one' appears twice"),
                (5, "unknown block 'zzz'"),
                (7, "block 'bad': cannot render"),
            ],
        )


if __name__ == "__main__":
    unittest.main()
