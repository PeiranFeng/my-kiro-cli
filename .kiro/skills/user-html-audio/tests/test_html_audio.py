import base64
import re
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
import html_audio as audio  # noqa: E402

MP3 = b'\xff\xf3dfake-mp3'
SRC = f'data:audio/mpeg;base64,{base64.b64encode(MP3).decode()}'


def page(body: str) -> str:
    return f'<!DOCTYPE html><html><head><title>t</title></head><body>{body}<script>var x = 1;</script></body></html>'


def fake_run(calls=None, returncode=0, stderr=''):
    def run(cmd, **kwargs):
        if calls is not None:
            calls.append(cmd)
        if returncode == 0:
            Path(cmd[cmd.index('--write-media') + 1]).write_bytes(MP3)
        return SimpleNamespace(returncode=returncode, stderr=stderr)
    return run


class TestCollect(unittest.TestCase):
    def test_text_is_the_elements_text_with_tags_dropped_and_whitespace_collapsed(self):
        doc = page('<p data-say>Hello,\n   <b>big</b>  world.</p>')
        self.assertEqual(audio.collect(doc), [audio.Item('Hello, big world.', 'female')])

    def test_the_attribute_value_overrides_the_text_and_data_voice_picks_the_voice(self):
        doc = page('<span data-say="Doctor Smith" data-voice="male">Dr. Smith</span>')
        self.assertEqual(audio.collect(doc), [audio.Item('Doctor Smith', 'male')])

    def test_items_are_distinct_and_in_document_order(self):
        doc = page('<p data-say>b</p><p data-say>a</p><p data-say>b</p><p data-say data-voice="male">b</p>')
        self.assertEqual(audio.collect(doc), [audio.Item('b', 'female'), audio.Item('a', 'female'), audio.Item('b', 'male')])

    def test_a_same_name_tag_inside_the_element_does_not_end_it_early(self):
        doc = page('<div data-say>one <div>two</div> three</div>')
        self.assertEqual(audio.collect(doc), [audio.Item('one two three', 'female')])

    def test_rejects_an_unknown_voice_a_nested_marker_and_an_empty_element(self):
        for body in ('<p data-say data-voice="robot">x</p>', '<p data-say>a <b data-say>b</b></p>', '<p data-say> </p>'):
            with self.assertRaises(ValueError, msg=body):
                audio.collect(page(body))


class TestSynthesize(unittest.TestCase):
    def test_generates_missing_files_with_the_voice_and_skips_cached_ones(self):
        item = audio.Item('Hello.', 'male')
        with tempfile.TemporaryDirectory() as tmp:
            calls = []
            self.assertEqual(audio.synthesize([item], tmp, run=fake_run(calls)), 1)
            self.assertEqual(audio.cache_path(item, tmp).read_bytes(), MP3)
            self.assertIn(audio.VOICES['male'], calls[0])
            self.assertEqual(audio.synthesize([item], tmp, run=fake_run(calls)), 0)
            self.assertEqual(len(calls), 1)

    def test_a_failed_run_raises_and_leaves_nothing_in_the_cache(self):
        item = audio.Item('Hello.', 'female')
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(RuntimeError, 'no network'):
                audio.synthesize([item], tmp, run=fake_run(returncode=1, stderr='no network'))
            self.assertEqual(list(Path(tmp).iterdir()), [])

    def test_the_cache_key_depends_on_text_and_voice(self):
        a, b, c = audio.Item('x', 'female'), audio.Item('y', 'female'), audio.Item('x', 'male')
        self.assertEqual(len({audio.cache_path(i, '.') for i in (a, b, c)}), 3)


class TestInject(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)

    def cached(self, doc):
        audio.synthesize(audio.collect(doc), self.dir, run=fake_run())

    def test_a_control_with_the_embedded_mp3_follows_each_marked_element(self):
        doc = page('<p data-say>One.</p><p>plain</p><span data-say>Two.</span>')
        self.cached(doc)
        out = audio.inject(doc, self.dir)
        self.assertEqual(out.count('class="ha"'), 2)
        self.assertEqual(out.count(SRC), 2)
        self.assertRegex(out, r'<p data-say>One\.</p><span class="ha" data-pen-skip>')
        self.assertIn('<p>plain</p><span data-say>Two.</span><span class="ha"', out)

    def test_css_goes_before_head_end_and_panel_and_script_before_the_last_body_end(self):
        doc = page('<p data-say>One.</p>')
        self.cached(doc)
        out = audio.inject(doc, self.dir)
        self.assertEqual(out.count(f'<style>{audio.AUDIO_CSS}</style></head>'), 1)
        self.assertTrue(out.endswith(f'{audio._panel()}<script id="{audio.SCRIPT_ID}">{audio.AUDIO_JS}</script></body></html>'))
        self.assertIn('<script>var x = 1;</script>' + audio._panel(), out)

    def test_the_docs_own_text_is_untouched(self):
        doc = page('<p data-say>One <b>two</b>.</p>')
        self.cached(doc)
        stripped = re.sub(r'<span class="ha".*?</span>', '', audio.inject(doc, self.dir))
        self.assertIn('<p data-say>One <b>two</b>.</p>', stripped)

    def test_missing_cache_raises_and_names_the_text(self):
        with self.assertRaisesRegex(FileNotFoundError, 'One'):
            audio.inject(page('<p data-say>One.</p>'), self.dir)

    def test_rejects_a_doc_already_injected_without_markers_or_without_head_end_or_body_end(self):
        doc = page('<p data-say>One.</p>')
        self.cached(doc)
        bad = [audio.inject(doc, self.dir), page('<p>none</p>'),
               '<body><p data-say>x</p></body>', '<head></head><p data-say>x</p>',
               '<body><p data-say>x</p></body><head></head>']
        for text in bad:
            with self.assertRaises(ValueError, msg=text):
                audio.inject(text, self.dir)

    def test_the_last_body_end_wins_and_tags_match_case_insensitively(self):
        doc = '<HTML><HEAD></HEAD><BODY><p data-say>a</p></body >b</BODY></HTML>'
        self.cached(doc)
        out = audio.inject(doc, self.dir)
        self.assertLess(out.index('</body >b'), out.index('id="ha-root"'))


class TestSource(unittest.TestCase):
    def test_script_has_no_literal_script_tag_and_reaches_nothing_outside_the_page(self):
        self.assertNotIn('<script', audio.AUDIO_JS)
        self.assertNotIn('</script', audio.AUDIO_JS)
        self.assertIsNone(audio.SCRIPT_EXTERNAL.search(audio.AUDIO_JS))

    def test_every_element_id_the_script_looks_up_exists_in_the_panel(self):
        panel = audio._panel()
        for name in re.findall(r"getElementById\('([^']+)'\)", audio.AUDIO_JS):
            self.assertIn(f'id="{name}"', panel)

    def test_the_script_and_panel_offer_the_same_playback_rates(self):
        listed = re.search(r'var RATES = \[([^\]]*)\]', audio.AUDIO_JS).group(1)
        self.assertEqual([float(x) for x in listed.split(',')], [float(r) for r in audio.RATES])
        for rate in audio.RATES:
            self.assertIn(f'data-rate="{rate}"', audio._panel())

    def test_the_whole_audio_ui_is_marked_data_pen_skip(self):
        self.assertIn('id="ha-root" data-pen-skip', audio._panel())
        self.assertIn('<span class="ha" data-pen-skip>', audio._control(MP3))


if __name__ == '__main__':
    unittest.main()
