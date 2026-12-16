"""Markdown parsing: fences, info strings, inline spans, edge cases."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from errata import (CodeBlock, block_is_pythonish, block_is_shellish,
                    parse_markdown)


class FencesTest(unittest.TestCase):
    def test_simple_fence(self):
        blocks, _, _ = parse_markdown("```bash\npython a.py\n```\n")
        self.assertEqual(len(blocks), 1)
        self.assertEqual(blocks[0].lang, "bash")
        self.assertEqual(blocks[0].lines, [(2, "python a.py")])

    def test_bare_fence_has_empty_lang(self):
        blocks, _, _ = parse_markdown("```\npython a.py\n```\n")
        self.assertEqual(blocks[0].lang, "")
        self.assertTrue(block_is_shellish(blocks[0]))
        self.assertTrue(block_is_pythonish(blocks[0]))

    def test_info_string_only_first_token(self):
        blocks, _, _ = parse_markdown(
            "```python title=ex.py\nimport os\n```\n")
        self.assertEqual(blocks[0].lang, "python")
        self.assertTrue(block_is_pythonish(blocks[0]))

    def test_tilde_fence(self):
        blocks, _, _ = parse_markdown("~~~sh\nls\n~~~\n")
        self.assertEqual(blocks[0].lang, "sh")

    def test_fence_close_needs_same_char(self):
        blocks, _, _ = parse_markdown("```\ntext\n~~~\nmore\n```\n")
        self.assertEqual(len(blocks), 1)
        joined = "\n".join(t for _, t in blocks[0].lines)
        self.assertIn("~~~", joined)

    def test_fence_close_needs_length(self):
        blocks, _, _ = parse_markdown("````\n```\n````\n")
        self.assertEqual(len(blocks), 1)
        self.assertEqual(len(blocks[0].lines), 1)

    def test_unclosed_fence_keeps_block(self):
        blocks, _, _ = parse_markdown("```python\nimport os\n")
        self.assertEqual(len(blocks), 1)
        self.assertEqual(blocks[0].lines, [(2, "import os")])

    def test_indented_open_fence_allowed(self):
        blocks, _, _ = parse_markdown("  ```sh\nls\n  ```\n")
        self.assertEqual(len(blocks), 1)

    def test_four_space_indent_is_prose_not_code(self):
        blocks, inlines, prose = parse_markdown("    python a.py --flag\n")
        self.assertEqual(blocks, [])
        self.assertEqual(len(prose), 1)
        self.assertEqual(inlines, [])

    def test_block_line_numbers_track(self):
        text = "intro\n\n```sh\nls\nwhoami\n```\n\noutro\n"
        blocks, _, prose = parse_markdown(text)
        self.assertEqual(blocks[0].lines, [(4, "ls"), (5, "whoami")])
        self.assertEqual([ln for ln, _ in prose], [1, 2, 7, 8])

    def test_empty_document(self):
        self.assertEqual(parse_markdown(""), ([], [], []))

    def test_multiple_blocks(self):
        text = "```sh\nls\n```\nprose\n```python\nimport os\n```\n"
        blocks, _, _ = parse_markdown(text)
        self.assertEqual([b.lang for b in blocks], ["sh", "python"])


class InlineTest(unittest.TestCase):
    def test_inline_span_collected(self):
        _, inlines, _ = parse_markdown("see `engine.py` for details\n")
        self.assertEqual(len(inlines), 1)
        self.assertEqual(inlines[0].text, "engine.py")
        self.assertEqual(inlines[0].line, 1)

    def test_inline_not_collected_inside_fence(self):
        _, inlines, _ = parse_markdown("```\n`fenced`\n```\n")
        self.assertEqual(inlines, [])

    def test_double_backtick_is_one_span(self):
        # CommonMark: ``engine --x`` delimits the code span engine --x
        _, inlines, _ = parse_markdown("run ``engine --x`` now\n")
        self.assertEqual([s.text for s in inlines], ["engine --x"])

    def test_multiple_spans_one_line(self):
        _, inlines, _ = parse_markdown("see `a.py` and `b.py`\n")
        self.assertEqual([s.text for s in inlines], ["a.py", "b.py"])

    def test_span_offsets_tracked(self):
        _, inlines, _ = parse_markdown("see `a.py` later\n")
        span = inlines[0]
        self.assertEqual(
            "see `a.py` later"[span.start:span.end], "a.py")


class ProseTest(unittest.TestCase):
    def test_prose_excludes_fence_content(self):
        text = "one\n```sh\nls\n```\ntwo\n"
        _, _, prose = parse_markdown(text)
        self.assertEqual([t for _, t in prose], ["one", "two"])

    def test_crlf_lines_parse(self):
        blocks, _, prose = parse_markdown("a\r\n```sh\r\nls\r\n```\r\nb\r\n")
        self.assertEqual(len(blocks), 1)
        self.assertEqual(len(prose), 2)


if __name__ == "__main__":
    unittest.main()
