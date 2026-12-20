"""Book chapters reach the same user-started Deep v2 contract; the 4393 fixture replaces only the model call. SYNTHETIC."""
import json, os, tempfile, time, unittest
from pathlib import Path
from unittest.mock import patch
import shared_intelligence_v2 as si
import deep_fixture
from book_intake import parse
from test_book_intake import epub
from thinking_objective import prepare as task

OPEN = task('open_discovery', {})


def chapter():
    _, items = parse(epub())
    item = {**items[0], '_key': 'book:' + items[0]['id']}
    item['_revision'] = __import__('source_locations').revision(item)
    return item


class BookDeep(unittest.TestCase):
    def test_fixture_record_is_valid_marked_and_never_shares_the_real_cache(self):
        item = chapter()
        with tempfile.TemporaryDirectory() as root:
            rec = si.run(item, deep_fixture.config(si.REVISION), root, OPEN)
            self.assertEqual(rec['status'], 'SUCCESS')
            self.assertTrue(rec['test_fixture'])
            self.assertEqual(rec['provider'], 'fixture')
            si.validate_record(rec, item)
            files = [p.name for p in (Path(root) / 'insight-results').glob('*.json')]
            self.assertEqual(len(files), 1)
            self.assertTrue(files[0].startswith('deep-shared-v2-fixture-'))
            self.assertTrue(all(m['name'].startswith(deep_fixture.LABEL) for m in rec['methods']))
            # Every quote in the record is the book's own text.
            for a in rec['anchors']:
                for e in a['evidence']:
                    self.assertIn(e['quote'], item['content']['text'])
            run = Path(rec['run'])
            self.assertEqual(json.loads((run / 'execution.json').read_text())['model_called'], False)

    def test_fixture_needs_the_server_switch(self):
        import candidate_clicks as clicks
        item = chapter()
        body = {'contract': si.VERSION, 'provider_choice': 'luna56', 'thinking_objective': 'open_discovery', 'decision_context': {}, 'fixture': True}
        with tempfile.TemporaryDirectory() as root, patch('codex_backend.capability', return_value={'available': True}):
            with patch.dict(os.environ, {'PERSONAL_INSIGHT_DEEP_FIXTURE': ''}):
                with self.assertRaisesRegex(ValueError, '测试夹具未在此运行环境启用'):
                    clicks.start(root, item, body)
            with patch.dict(os.environ, {'PERSONAL_INSIGHT_DEEP_FIXTURE': '1'}):
                job = clicks.start(root, item, body)
                self.assertEqual(job['provider'], 'fixture')
                for _ in range(50):
                    if clicks.read(root, job['id'])['status'] != 'RUNNING':
                        break
                    time.sleep(.05)
                self.assertEqual(clicks.read(root, job['id'])['status'], 'SUCCESS')


if __name__ == '__main__':
    unittest.main()
