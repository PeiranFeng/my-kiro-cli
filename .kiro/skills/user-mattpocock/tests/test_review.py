import contextlib
import io
import json
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / 'scripts'))
import review  # noqa: E402

D = date(2030, 1, 10)
CARRIERS = {'cloze': 'closed', 'dictation': 'closed', 'compose': 'open', 'translate': 'open'}


class Workspace:
    def __init__(self, test: unittest.TestCase, config=None):
        self._tmp = tempfile.TemporaryDirectory()
        test.addCleanup(self._tmp.cleanup)
        self.path = Path(self._tmp.name)
        (self.path / 'review').mkdir()
        self.write_config({'carriers': CARRIERS} if config is None else config)

    def write_config(self, config: dict):
        (self.path / 'review' / 'config.json').write_text(json.dumps(config), encoding='utf-8')

    def state(self) -> dict:
        return json.loads((self.path / 'review' / 'state.json').read_text(encoding='utf-8'))

    def item(self, item_id: str) -> dict:
        return next(i for i in self.state()['items'] if i['id'] == item_id)

    def run(self, *args, today='2030-01-10'):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = review.main(['--workspace', str(self.path), '--today', today, *args])
        return code, (json.loads(out.getvalue()) if out.getvalue() else None), err.getvalue()

    def add(self, item_id='a', carriers='cloze,dictation,compose', today='2030-01-10'):
        code, _, err = self.run('add', '--id', item_id, '--text', f'text {item_id}', '--carriers', carriers, today=today)
        assert code == 0, err

    def answers(self, name: str, practice_date: str, reviews: list) -> Path:
        path = self.path / name
        path.write_text(json.dumps({'lesson': '0001', 'practice_date': practice_date, 'reviews': reviews}), encoding='utf-8')
        return path


def rv(item_id, carrier, correct):
    return {'item_id': item_id, 'carrier': carrier, 'correct': correct}


class TestConfig(unittest.TestCase):
    def load(self, config):
        ws = Workspace(self, config)
        return review.load_config(ws.path / 'review' / 'config.json')

    def test_missing_file_gives_the_defaults(self):
        ws = Workspace(self)
        (ws.path / 'review' / 'config.json').unlink()
        cfg = review.load_config(ws.path / 'review' / 'config.json')
        self.assertEqual(cfg['intervals'], [1, 3, 7, 14, 30, 60])
        self.assertEqual(cfg['minutes'], {'closed': 1, 'open': 3})
        self.assertEqual((cfg['new_content_limit_minutes'], cfg['daily_limit_minutes']), (45, 90))
        self.assertEqual(cfg['carriers'], {})

    def test_user_values_override_and_partial_minutes_keep_the_other_default(self):
        cfg = self.load({'carriers': CARRIERS, 'intervals': [2, 5], 'minutes': {'open': 4}, 'daily_limit_minutes': 30})
        self.assertEqual((cfg['intervals'], cfg['minutes'], cfg['daily_limit_minutes']), ([2, 5], {'closed': 1, 'open': 4}, 30))

    def test_rejects_bad_values_with_a_message_naming_the_problem(self):
        cases = {
            'unknown key': ({'interval': [1]}, 'unknown keys'),
            'unsorted intervals': ({'intervals': [3, 1]}, 'strictly increasing'),
            'zero interval': ({'intervals': [0, 1]}, 'strictly increasing'),
            'empty intervals': ({'intervals': []}, 'strictly increasing'),
            'bad carrier type': ({'carriers': {'x': 'maybe'}}, 'carrier types'),
            'non-positive minutes': ({'minutes': {'closed': 0}}, 'minutes'),
            'limit below one item': ({'daily_limit_minutes': 2}, 'daily_limit_minutes'),
            'non-positive new limit': ({'new_content_limit_minutes': 0}, 'new_content_limit_minutes'),
        }
        for name, (config, expected) in cases.items():
            with self.assertRaisesRegex(review.ReviewError, expected, msg=name):
                self.load(config)

    def test_invalid_json_is_reported_with_the_line(self):
        ws = Workspace(self)
        (ws.path / 'review' / 'config.json').write_text('{\n"a":', encoding='utf-8')
        with self.assertRaisesRegex(review.ReviewError, 'invalid JSON at line 2'):
            review.load_config(ws.path / 'review' / 'config.json')


class TestAdd(unittest.TestCase):
    def test_new_item_starts_at_stage_1_and_is_due_the_next_day(self):
        ws = Workspace(self)
        code, out, _ = ws.run('add', '--id', 'a', '--text', 'in charge of', '--carriers', 'cloze, dictation,compose')
        self.assertEqual((code, out), (0, {'id': 'a', 'next_due': '2030-01-11'}))
        self.assertEqual(ws.item('a'), {'id': 'a', 'text': 'in charge of', 'stage': 1, 'last_reviewed': '2030-01-10',
                                        'next_due': '2030-01-11', 'carriers': ['cloze', 'dictation', 'compose'], 'history': []})

    def test_rejects_duplicate_id_too_few_duplicate_and_undefined_carriers(self):
        ws = Workspace(self)
        ws.add('a')
        cases = {
            'duplicate id': ('a', 'cloze,dictation,compose', 'already exists'),
            'two carriers': ('b', 'cloze,dictation', 'at least 3'),
            'repeated carrier': ('c', 'cloze,cloze,dictation', 'distinct'),
            'undefined carrier': ('d', 'cloze,dictation,speak', r"\['speak'\] are not defined"),
        }
        for name, (item_id, carriers, expected) in cases.items():
            code, _, err = ws.run('add', '--id', item_id, '--text', 't', '--carriers', carriers)
            self.assertEqual(code, 2, name)
            self.assertRegex(err, expected, name)
        self.assertEqual([i['id'] for i in ws.state()['items']], ['a'])

    def test_a_workspace_without_carriers_in_config_cannot_add(self):
        ws = Workspace(self, {})
        code, _, err = ws.run('add', '--id', 'a', '--text', 't', '--carriers', 'x,y,z')
        self.assertEqual(code, 2)
        self.assertIn('not defined in config.json', err)

    def test_an_item_whose_carrier_was_removed_from_config_stops_every_command(self):
        ws = Workspace(self)
        ws.add('a')
        ws.write_config({'carriers': {'cloze': 'closed', 'dictation': 'closed'}})
        code, _, err = ws.run('due')
        self.assertEqual(code, 2)
        self.assertIn("'compose'", err)


class TestRecord(unittest.TestCase):
    def setUp(self):
        self.ws = Workspace(self)
        self.ws.add('a')

    def record(self, day, correct, item='a', carrier='cloze'):
        return self.ws.run('record', '--item', item, '--carrier', carrier, '--correct', correct, '--date', day)

    def test_correct_answers_climb_the_intervals_and_stay_at_the_top(self):
        days = ['2030-01-11', '2030-01-14', '2030-01-21', '2030-02-04', '2030-03-06', '2030-05-05', '2030-07-04']
        expected = [(2, '2030-01-14'), (3, '2030-01-21'), (4, '2030-02-04'), (5, '2030-03-06'),
                    (6, '2030-05-05'), (6, '2030-07-04'), (6, '2030-09-02')]
        for day, (stage, due) in zip(days, expected):
            self.assertEqual(self.record(day, 'true')[:2], (0, {'recorded': 1, 'skipped': 0}))
            item = self.ws.item('a')
            self.assertEqual((item['stage'], item['next_due'], item['last_reviewed']), (stage, due, day))

    def test_a_wrong_answer_returns_to_stage_1_and_due_one_day_later(self):
        self.record('2030-01-11', 'true')
        self.record('2030-01-14', 'true')
        self.record('2030-01-21', 'false')
        item = self.ws.item('a')
        self.assertEqual((item['stage'], item['next_due']), (1, '2030-01-22'))

    def test_a_long_overdue_correct_answer_climbs_one_stage_only(self):
        self.record('2030-03-01', 'true')
        item = self.ws.item('a')
        self.assertEqual((item['stage'], item['next_due']), (2, '2030-03-04'))

    def test_history_keeps_every_result(self):
        self.record('2030-01-11', 'true', carrier='compose')
        self.record('2030-01-14', 'false')
        self.assertEqual([(h['date'], h['carrier'], h['correct']) for h in self.ws.item('a')['history']],
                         [('2030-01-11', 'compose', True), ('2030-01-14', 'cloze', False)])

    def test_the_same_manual_result_is_recorded_once(self):
        self.record('2030-01-11', 'true')
        code, out, _ = self.record('2030-01-11', 'true')
        self.assertEqual((code, out), (0, {'recorded': 0, 'skipped': 1}))
        self.assertEqual(self.ws.item('a')['stage'], 2)

    def test_the_same_answer_file_is_recorded_once(self):
        self.ws.add('b')
        reviews = [rv('a', 'cloze', True), rv('b', 'dictation', False)]
        first = self.ws.answers('0001-2030-01-11.json', '2030-01-11', reviews)
        self.assertEqual(self.ws.run('record', '--file', str(first))[:2], (0, {'recorded': 2, 'skipped': 0}))
        self.assertEqual(self.ws.run('record', '--file', str(first))[:2], (0, {'recorded': 0, 'skipped': 2}))
        self.assertEqual((self.ws.item('a')['stage'], self.ws.item('b')['stage']), (2, 1))

    def test_unknown_item_ids_are_listed_and_nothing_is_written(self):
        before = self.ws.state()
        path = self.ws.answers('x.json', '2030-01-11', [rv('a', 'cloze', True), rv('zz', 'cloze', True), rv('yy', 'cloze', True)])
        code, _, err = self.ws.run('record', '--file', str(path))
        self.assertEqual(code, 2)
        self.assertIn("['yy', 'zz']", err)
        self.assertEqual(self.ws.state(), before)

    def test_a_late_failure_in_the_batch_leaves_earlier_results_unwritten(self):
        self.ws.add('b')
        before = self.ws.state()
        path = self.ws.answers('x.json', '2030-01-11', [rv('a', 'cloze', True), rv('b', 'speak', True)])
        code, _, err = self.ws.run('record', '--file', str(path))
        self.assertEqual(code, 2)
        self.assertIn("no carrier 'speak'", err)
        self.assertEqual(self.ws.state(), before)

    def test_a_practice_date_not_after_the_last_review_is_rejected(self):
        for day in ('2030-01-10', '2030-01-09'):
            code, _, err = self.record(day, 'true')
            self.assertEqual(code, 2)
            self.assertIn('is not later', err)
        self.assertEqual(self.ws.item('a')['stage'], 1)

    def test_malformed_answer_files_are_rejected(self):
        bad = {
            'missing practice_date': ({'reviews': []}, "missing field 'practice_date'"),
            'missing reviews': ({'practice_date': '2030-01-11'}, "missing field 'reviews'"),
            'bad date': ({'practice_date': '11/01/2030', 'reviews': []}, 'YYYY-MM-DD'),
            'correct not boolean': ({'practice_date': '2030-01-11', 'reviews': [{'item_id': 'a', 'carrier': 'cloze', 'correct': 'yes'}]}, r'reviews\[0\]'),
            'missing item_id': ({'practice_date': '2030-01-11', 'reviews': [{'carrier': 'cloze', 'correct': True}]}, r'reviews\[0\]'),
        }
        for name, (content, expected) in bad.items():
            path = self.ws.path / 'bad.json'
            path.write_text(json.dumps(content), encoding='utf-8')
            code, _, err = self.ws.run('record', '--file', str(path))
            self.assertEqual(code, 2, name)
            self.assertRegex(err, expected, name)

    def test_file_and_manual_arguments_cannot_be_mixed_or_left_incomplete(self):
        path = self.ws.answers('x.json', '2030-01-11', [])
        code, _, err = self.ws.run('record', '--file', str(path), '--item', 'a')
        self.assertEqual((code, 'not both' in err), (2, True))
        code, _, err = self.ws.run('record', '--item', 'a', '--carrier', 'cloze')
        self.assertEqual((code, 'are required' in err), (2, True))


class TestDue(unittest.TestCase):
    def test_an_empty_workspace_has_nothing_due_and_allows_new_content(self):
        ws = Workspace(self)
        self.assertEqual(ws.run('due')[:2], (0, {'date': '2030-01-10', 'due_minutes': 0, 'allow_new': True, 'items': [], 'deferred': []}))

    def test_only_items_due_today_or_earlier_are_listed_most_overdue_first(self):
        ws = Workspace(self)
        ws.add('late', today='2030-01-01')
        ws.add('older', today='2029-12-20')
        ws.add('today', today='2030-01-09')
        ws.add('future', today='2030-01-10')
        _, out, _ = ws.run('due')
        self.assertEqual([(i['id'], i['overdue_days']) for i in out['items']], [('older', 20), ('late', 8), ('today', 0)])

    def test_equally_overdue_items_are_ordered_by_id(self):
        ws = Workspace(self)
        ws.add('b', today='2030-01-01')
        ws.add('a', today='2030-01-01')
        self.assertEqual([i['id'] for i in ws.run('due')[1]['items']], ['a', 'b'])

    def test_the_first_review_uses_the_first_listed_carrier_with_its_type_and_minutes(self):
        ws = Workspace(self)
        ws.add('a', carriers='compose,cloze,dictation', today='2030-01-01')
        item = ws.run('due')[1]['items'][0]
        self.assertEqual((item['text'], item['carrier'], item['type'], item['minutes']), ('text a', 'compose', 'open', 3))

    def test_carriers_rotate_to_the_one_unused_longest_and_never_repeat_the_last(self):
        ws = Workspace(self)
        ws.add('a', carriers='cloze,dictation,compose', today='2030-01-01')
        used = []
        for day in ('2030-01-02', '2030-01-05', '2030-01-12', '2030-01-26', '2030-02-25'):
            carrier = ws.run('due', today=day)[1]['items'][0]['carrier']
            used.append(carrier)
            ws.run('record', '--item', 'a', '--carrier', carrier, '--correct', 'true', '--date', day)
        self.assertEqual(used, ['cloze', 'dictation', 'compose', 'cloze', 'dictation'])

    def test_a_never_used_carrier_wins_over_one_used_before(self):
        ws = Workspace(self)
        ws.add('a', carriers='cloze,dictation,compose', today='2030-01-01')
        ws.run('record', '--item', 'a', '--carrier', 'dictation', '--correct', 'true', '--date', '2030-01-02')
        ws.run('record', '--item', 'a', '--carrier', 'cloze', '--correct', 'true', '--date', '2030-01-05')
        self.assertEqual(ws.run('due', today='2030-01-12')[1]['items'][0]['carrier'], 'compose')

    def test_the_day_budget_is_filled_in_overdue_order_and_the_rest_is_deferred(self):
        ws = Workspace(self, {'carriers': CARRIERS, 'daily_limit_minutes': 7})
        for n, start in enumerate(['2030-01-01', '2030-01-02', '2030-01-03', '2030-01-04']):
            ws.add(f'i{n}', carriers='compose,cloze,dictation', today=start)
        _, out, _ = ws.run('due')
        self.assertEqual([i['id'] for i in out['items']], ['i0', 'i1'])
        self.assertEqual((out['deferred'], out['due_minutes']), (['i2', 'i3'], 12))

    def test_new_content_is_allowed_up_to_and_including_the_threshold(self):
        ws = Workspace(self, {'carriers': CARRIERS, 'new_content_limit_minutes': 6})
        for n in range(2):
            ws.add(f'i{n}', carriers='compose,cloze,dictation', today='2030-01-01')
        self.assertEqual(ws.run('due')[1]['allow_new'], True)
        ws.add('i2', carriers='cloze,dictation,compose', today='2030-01-01')
        out = ws.run('due')[1]
        self.assertEqual((out['due_minutes'], out['allow_new']), (7, False))

    def test_due_does_not_change_the_state_file(self):
        ws = Workspace(self)
        ws.add('a', today='2030-01-01')
        before = (ws.path / 'review' / 'state.json').read_bytes()
        ws.run('due')
        self.assertEqual((ws.path / 'review' / 'state.json').read_bytes(), before)


class TestStatus(unittest.TestCase):
    def test_counts_stages_backlog_and_the_last_seven_days(self):
        ws = Workspace(self)
        for item_id in ('a', 'b', 'c'):
            ws.add(item_id, today='2030-01-01')
        ws.run('record', '--item', 'a', '--carrier', 'cloze', '--correct', 'true', '--date', '2030-01-02')
        ws.run('record', '--item', 'b', '--carrier', 'cloze', '--correct', 'false', '--date', '2030-01-05')
        ws.run('record', '--item', 'b', '--carrier', 'dictation', '--correct', 'true', '--date', '2030-01-06')
        out = ws.run('status', today='2030-01-10')[1]
        self.assertEqual(out['stages'], {'1': 1, '2': 2, '3': 0, '4': 0, '5': 0, '6': 0})
        self.assertEqual((out['due_count'], out['due_minutes']), (3, 5))
        self.assertEqual(out['recent'], {'days': 7, 'correct': 1, 'total': 2})

    def test_the_seven_day_window_includes_the_oldest_day_and_excludes_the_one_before(self):
        ws = Workspace(self)
        ws.add('a', today='2030-01-01')
        ws.run('record', '--item', 'a', '--carrier', 'cloze', '--correct', 'true', '--date', '2030-01-03')
        ws.run('record', '--item', 'a', '--carrier', 'dictation', '--correct', 'true', '--date', '2030-01-04')
        self.assertEqual(ws.run('status', today='2030-01-10')[1]['recent']['total'], 1)
        self.assertEqual(ws.run('status', today='2030-01-09')[1]['recent']['total'], 2)


class TestMain(unittest.TestCase):
    def test_a_bad_today_is_an_error_exit_2(self):
        ws = Workspace(self)
        code, out, err = ws.run('due', today='soon')
        self.assertEqual((code, out), (2, None))
        self.assertIn('--today', err)

    def test_without_today_the_beijing_date_is_used(self):
        ws = Workspace(self)
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = review.main(['--workspace', str(ws.path), 'due'])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out.getvalue())['date'], review.beijing_today().isoformat())

    def test_state_json_is_written_through_an_atomic_replace_leaving_no_temp_files(self):
        ws = Workspace(self)
        ws.add('a')
        self.assertEqual(sorted(p.name for p in (ws.path / 'review').iterdir()), ['config.json', 'state.json'])


if __name__ == '__main__':
    unittest.main()
