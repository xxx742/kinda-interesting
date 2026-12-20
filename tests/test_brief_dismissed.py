"""12-07 不再提示: dismissal list, sha re-show, healed tasks, and the server endpoint's CSRF guard."""
from paths import APP_ROOT, SERVER_FILE
import json, re, tempfile, unittest
from pathlib import Path
import brief_dismissed as bd

def brief(sha='aaa', quick=None):
    t = {'id': 'quick-1', 'item': 'X:1', 'title': 't', 'status': 'FAILED', 'attempts': 2, 'source_revision': sha, 'quick_path': quick or 'insight-results/quick-1.json'}
    ok = {'id': 'quick-2', 'item': 'X:2', 'status': 'DONE', 'attempts': 1, 'source_revision': 'b', 'quick_path': 'insight-results/quick-2.json'}
    return {'status': 'PARTIAL', 'tasks': [t, ok], 'counts': {'failed': 1, 'pending': 0, 'done': 1}}

class Dismissed(unittest.TestCase):
    def test_dismiss_removes_from_counts_and_persists(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(bd.apply(brief(), d)['counts']['failed'], 1)
            self.assertEqual(bd.dismiss(d, brief()), 1)
            self.assertEqual(bd.dismiss(d, brief()), 0)
            out = bd.apply(brief(), d)
            self.assertEqual(out['counts']['failed'], 0)
            self.assertEqual([t['status'] for t in out['tasks']], ['DISMISSED', 'DONE'])
            self.assertTrue(bd.is_dismissed(d, brief()['tasks'][0]))

    def test_new_failure_with_different_sha_shows_again(self):
        with tempfile.TemporaryDirectory() as d:
            bd.dismiss(d, brief('aaa'))
            self.assertEqual(bd.apply(brief('bbb'), d)['counts']['failed'], 1)

    def test_failed_task_with_valid_record_counts_as_done(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / 'insight-results').mkdir()
            (Path(d) / 'insight-results/quick-1.json').write_text(json.dumps({'status': 'SUCCESS', 'quick_insight': 'x', 'source_revision': 'aaa'}))
            out = bd.apply(brief(), d)
            self.assertEqual((out['counts']['failed'], out['counts']['done']), (0, 2))
            (Path(d) / 'insight-results/quick-1.json').write_text(json.dumps({'status': 'SUCCESS', 'quick_insight': 'x', 'source_revision': 'other'}))
            self.assertEqual(bd.apply(brief(), d)['counts']['failed'], 1)

    def test_only_failed_tasks_are_dismissed_and_ids_filter(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(bd.dismiss(d, brief(), ids={'quick-2'}), 0)
            self.assertEqual(bd.dismiss(d, brief(), ids={'quick-1'}), 1)

    def test_server_endpoint_is_csrf_guarded_and_never_calls_a_model(self):
        src = SERVER_FILE.read_text()
        post = src[src.index('def do_POST'):]
        self.assertRegex(post[:400], r"X-Workspace-CSRF'\)!=self\.server\.token")
        branch = post[post.index("self.path=='/api/brief-dismiss'"):][:420]
        self.assertIn('dismiss_failed', branch)
        self.assertNotRegex(branch, r'refresh\.start|_call|invoke')
        r = (APP_ROOT / 'refresh.py').read_text()
        body = r[r.index('def dismiss_failed'):r.index('def start(')]
        self.assertNotRegex(body, r'self\.start|_call\(|invoke')

if __name__ == '__main__':
    unittest.main()
