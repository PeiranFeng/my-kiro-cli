import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
import html_pen as pen  # noqa: E402

LESSON = ('<!DOCTYPE html><html><head><title>t</title><style>p{color:red}</style></head>'
          '<body><p>hello</p><script>var quiz = 1;</script></body></html>')


class TestInject(unittest.TestCase):
    def test_css_goes_before_head_end_and_markup_before_body_end(self):
        out = pen.inject(LESSON)
        self.assertEqual(out.count(f'<style>{pen.PEN_CSS}</style></head>'), 1)
        self.assertTrue(out.endswith(f'{pen.markup()}</body></html>'))

    def test_the_docs_own_scripts_and_text_are_untouched(self):
        out = pen.inject(LESSON)
        self.assertIn('<p>hello</p><script>var quiz = 1;</script>', out)
        self.assertEqual(out.count('<script'), 3)

    def test_closing_tags_are_matched_case_insensitively_and_the_last_body_end_wins(self):
        out = pen.inject('<HTML><HEAD></HEAD><BODY>a</body >b</BODY></HTML>')
        self.assertEqual(out.count(pen.markup()), 1)
        self.assertLess(out.index('a</body >b'), out.index('id="pen-root"'))

    def test_rejects_a_doc_that_already_has_the_pen(self):
        for doc in (pen.inject(LESSON), LESSON.replace('<script>', '<script id="pen-script">'),
                    LESSON.replace('<script>', '<script id="pen-data">')):
            with self.assertRaises(ValueError):
                pen.inject(doc)

    def test_rejects_a_doc_without_head_end_or_body_end_or_in_the_wrong_order(self):
        for doc in ('<head></head><body>', '<body></body>', '<body></body><head></head>', 'plain'):
            with self.assertRaises(ValueError):
                pen.inject(doc)


class TestPenSource(unittest.TestCase):
    def test_script_has_no_literal_script_tag_and_reaches_nothing_outside_the_page(self):
        self.assertNotIn('<script', pen.PEN_JS)
        self.assertNotIn('</script', pen.PEN_JS)
        self.assertIsNone(pen.SCRIPT_EXTERNAL.search(pen.PEN_JS))

    def test_regions_marked_data_pen_skip_are_skipped_by_the_text_node_index(self):
        self.assertRegex(pen.PEN_JS, re.compile(r"const SKIP = '[^']*\[data-pen-skip\]"))

    def test_data_problem_accepts_only_a_marks_and_notes_object(self):
        self.assertIsNone(pen.data_problem(pen.EMPTY_DATA))
        for text in ('{', '{}', '"x"', '[]', '{"marks":[]}', '{"marks":{},"notes":[]}', '{"marks":[],"notes":"x"}'):
            self.assertEqual(pen.data_problem(text), pen.DATA_PROBLEM, text)


if __name__ == '__main__':
    unittest.main()
