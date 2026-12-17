import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
import summary_charts as charts  # noqa: E402
import summary_page as sp  # noqa: E402
sys.path.insert(0, str(Path(__file__).parents[2] / "user-html-pen" / "scripts"))
import html_pen as pen  # noqa: E402


def sample_page():
    page = sp.Page("Sample <title>", "meta")
    page.overview([("w1", "Work one", "active", "2026-01-01 10:00", "one sentence"), ("w2", "Work two", "blocked", "2026-01-02 11:00", "other")])
    page.h2("w1", "Work one", "active")
    page.conclusion("<p>done</p>")
    page.h3("w1-data", "Data")
    page.add(charts.hbar("Bars", [("a", 3), ("b", 5)]))
    page.add_table(["id", "type", "state"], [("AI-1", "AI review", "现有"), ("RUN-1", "用例运行", "现有"), ("AI-11", "AI review", "规划（#1）")],
                   filters={1: "类型", 2: "状态"}, pills={"现有": "ok", "规划": "plan"})
    page.tip("AI-1", "first AI check")
    page.tip("AI-11", "eleventh AI check")
    page.p("text mentions AI-1 and AI-11 and `AI-1` code")
    page.fold("Folded", "<p>hidden body</p>")
    page.h2("w2", "Work two", "blocked")
    page.h3("w2-risk", "Risk")
    return page


class TestSummaryPage(unittest.TestCase):
    def test_rendered_page_passes_its_own_check(self):
        self.assertEqual(sp.check(sample_page().render()), [])

    def test_sidebar_has_every_heading_and_status_dot(self):
        doc = sample_page().render()
        for target in ("w1", "w1-data", "w2", "w2-risk"):
            self.assertIn(f'href="#{target}"', doc)
            self.assertIn(f'id="{target}"', doc)
        self.assertIn('class="l1 s-blocked" href="#w2"', doc)
        self.assertIn('class="l1 s-active" href="#w1"', doc)

    def test_overview_links_to_sections_and_shows_status(self):
        doc = sample_page().render()
        self.assertIn('<a href="#w2">Work two</a>', doc)
        self.assertIn("暂停", doc)

    def test_page_has_only_the_pen_scripts_and_loads_nothing_external(self):
        doc = sample_page().render()
        self.assertEqual(re.findall(r"<script([^>]*)>", doc), [' type="application/json" id="pen-data"', ' id="pen-script"'])
        self.assertNotIn("<link", doc)
        self.assertNotIn("src=", doc)

    def test_pen_ui_is_outside_the_content_and_the_script_has_no_literal_script_tag(self):
        doc = sample_page().render()
        self.assertGreater(doc.index('id="pen-root"'), doc.index('class="content"'))
        for element_id in ("pen-fab", "pen-palette", "pen-menu", "pen-msg", "pen-menu-note", "pen-menu-unnote",
                           "pen-note-panel", "pen-note-text", "pen-note-all", "pen-note-ok", "pen-note-cancel", "pen-note-tip",
                           "pen-del-panel", "pen-del-list", "pen-del-all", "pen-del-ok", "pen-del-cancel"):
            self.assertEqual(doc.count(f'id="{element_id}"'), 1)
        self.assertNotIn("<script", pen.PEN_JS)
        self.assertNotIn("</script", pen.PEN_JS)

    def test_pen_data_block_is_an_empty_marks_and_notes_object(self):
        self.assertIn('<script type="application/json" id="pen-data">{"marks":[],"notes":[]}</script>', sample_page().render())

    def test_tips_wrap_longest_key_and_skip_code_headings_and_tags(self):
        doc = sample_page().render()
        self.assertIn('<abbr class="tip" data-note="eleventh AI check">AI-11</abbr>', doc)
        self.assertEqual(len(re.findall(r'data-note="first AI check"', doc)), 2)  # table cell and paragraph; the code span stays plain
        self.assertIn("<code>AI-1</code>", doc)
        self.assertNotIn('<h2 id="w1"><abbr', doc)

    def test_filter_generates_one_radio_and_rule_per_value(self):
        page = sample_page()
        doc = page.render()
        self.assertEqual(len(re.findall(r'type="radio"', doc)), 6)  # (all + 2 types) + (all + 2 states)
        self.assertIn('tr:not([data-v1="0"])', doc)
        self.assertIn('tr:not([data-v2="1"])', doc)
        rows = re.findall(r'<tr data-v1="(\d)" data-v2="(\d)">', doc)
        self.assertEqual(rows, [("0", "0"), ("1", "0"), ("0", "1")])

    def test_filter_with_too_many_values_is_rejected(self):
        page = sp.Page("t")
        rows = [(str(i),) for i in range(sp.MAX_FILTER_VALUES + 1)]
        with self.assertRaises(ValueError):
            page.table(["v"], rows, filters={0: "v"})

    def test_pills_turn_prefix_matches_into_badges(self):
        doc = sample_page().render()
        self.assertIn('<span class="badge b-plan">规划（#1）</span>', doc)
        self.assertIn('<span class="badge b-ok">现有</span>', doc)

    def test_check_reports_dangling_anchor_duplicate_id_script_and_bad_svg(self):
        self.assertIn("anchor #nope has no id", sp.check('<a href="#nope">x</a>'))
        self.assertIn("duplicate id a", sp.check('<p id="a"></p><p id="a"></p>'))
        self.assertTrue(sp.check("<script>1</script>"))
        self.assertTrue(any("invalid SVG" in p for p in sp.check("<svg><g></svg>")))
        self.assertTrue(sp.check("<style>@import url(x)</style>"))

    def test_check_accepts_the_pen_scripts_and_rejects_any_other_script(self):
        data = '<script type="application/json" id="pen-data">{"marks": [[0, 0, 1, "#ffe066"]], "notes": [[0, 0, 1, "n"]]}</script>'
        self.assertEqual(sp.check(data + '<script id="pen-script">var a = 1;</script>'), [])
        for bad in ('<script id="other">1</script>',
                    '<script id="pen-script" src="x.js"></script>',
                    '<script type="module" id="pen-script">1</script>',
                    '<script type="application/json" id="pen-script">{"marks":[],"notes":[]}</script>',
                    '<script id="pen-script">1</script><script id="pen-script">2</script>'):
            self.assertTrue(sp.check(bad), bad)

    def test_check_rejects_pen_data_that_is_not_a_marks_and_notes_object(self):
        problem = 'pen data block is not an object with "marks" and "notes" arrays'
        for text in ("{", "{}", '"x"', "[]", '{"marks":[]}', '{"notes":[]}', '{"marks":{},"notes":[]}', '{"marks":[],"notes":"x"}'):
            self.assertIn(problem, sp.check(f'<script type="application/json" id="pen-data">{text}</script>'), text)

    def test_check_rejects_pen_script_that_reaches_outside_the_page(self):
        for code in ('fetch("a")', 'x = "https://a"', 'new XMLHttpRequest()', 'import("a")', 'new WebSocket("a")', 'navigator.sendBeacon("a")'):
            problems = sp.check(f'<script id="pen-script">{code}</script>')
            self.assertTrue(any("external resource" in p for p in problems), code)

    def test_svg_and_import_scans_ignore_script_text(self):
        self.assertEqual(sp.check('<script id="pen-script">var s = "<svg>"; var c = "@import";</script>'), [])

    def test_render_refuses_a_broken_page(self):
        page = sp.Page("t")
        page.add('<a href="#missing">x</a>')
        with self.assertRaises(ValueError):
            page.render()

    def test_h3_without_h2_is_rejected(self):
        with self.assertRaises(ValueError):
            sp.Page("t").h3("x", "x")

    def test_render_is_deterministic(self):
        self.assertEqual(sample_page().render(), sample_page().render())


if __name__ == "__main__":
    unittest.main()
