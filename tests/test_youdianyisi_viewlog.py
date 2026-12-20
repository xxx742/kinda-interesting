import http.client, json, sys, tempfile, threading, unittest
from pathlib import Path
import youdianyisi_viewlog as vl


class ViewLogUnit(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.root = Path(self.tmp.name)
    def tearDown(self): self.tmp.cleanup()
    def lines(self): return [json.loads(l) for l in vl.path(self.root).read_text().splitlines()]

    def test_appends_valid_entries_and_flags_agent_test(self):
        vl.record(self.root, {'surface': 'today'})
        vl.record(self.root, {'surface': 'card', 'item': 'wechat:a', 'detail': 'p1'}, agent_test=True)
        rows = self.lines()
        self.assertEqual([r['surface'] for r in rows], ['today', 'card'])
        self.assertEqual([r['agent_test'] for r in rows], [False, True])
        self.assertEqual(rows[1]['item'], 'wechat:a'); self.assertNotIn('item', rows[0]); self.assertIn('at', rows[0])

    def test_every_documented_surface_is_accepted(self):
        for s in ('today', 'card', 'questions', 'question', 'deep_open', 'deep_run', 'reader_tab', 'library', 'mine', 'settings'):
            vl.record(self.root, {'surface': s})
        self.assertEqual(len(self.lines()), 10)

    def test_rejects_invalid_and_writes_nothing(self):
        for bad in ({'surface': 'nope'}, {}, [], {'surface': 'today', 'item': 3}, {'surface': 'today', 'x': 1},
                    {'surface': 'today', 'detail': 'x' * 301}, {'surface': 'card', 'item': 'x' * 3000}):
            with self.assertRaises(ValueError): vl.record(self.root, bad)
        self.assertFalse(vl.path(self.root).exists())

    def test_behaviour_reader_skips_agent_and_unknown_rows(self):
        vl.record(self.root, {'surface': 'today'})
        vl.record(self.root, {'surface': 'card'}, agent_test=True)
        with open(vl.path(self.root), 'a') as f:
            f.write(json.dumps({'at': 'x', 'surface': 'library', 'agent_test': False, 'agent_test_unknown': True}) + '\n')
            f.write('not json\n')
        self.assertEqual([r['surface'] for r in vl.read_behaviour(self.root)], ['today'])
        self.assertEqual(vl.read_behaviour(Path(self.tmp.name) / 'none'), [])

    def test_behaviour_reader_since_drops_older_and_undated_rows(self):
        vl.path(self.root).parent.mkdir(parents=True)
        with open(vl.path(self.root), 'a') as f:
            for at, surface in (('2026-12-11T09:19:59Z', 'today'), (vl.CLEAN_SINCE, 'card'), ('2026-12-12T08:00:00Z', 'library')):
                f.write(json.dumps({'at': at, 'surface': surface, 'agent_test': False}) + '\n')
            f.write(json.dumps({'at': '2026-12-12T09:00:00Z', 'surface': 'mine', 'agent_test': True}) + '\n')
            f.write(json.dumps({'surface': 'settings', 'agent_test': False}) + '\n')
        self.assertEqual(len(vl.read_behaviour(self.root)), 4)
        self.assertEqual([r['surface'] for r in vl.read_behaviour(self.root, since=vl.CLEAN_SINCE)], ['card', 'library'])
        self.assertEqual([r['surface'] for r in vl.read_behaviour(self.root, since='2026-12-12T00:00:00Z')], ['library'])


class ViewLogHttp(unittest.TestCase):
    def setUp(self):
        from server import make_server
        self.tmp = tempfile.TemporaryDirectory(); self.root = Path(self.tmp.name)
        (self.root / 'imports/wechat').mkdir(parents=True)
        self.server = make_server(self.root, 0); self.port = self.server.server_port
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
    def tearDown(self):
        self.server.shutdown(); self.server.store.close(); self.tmp.cleanup()
    def req(self, method, path, body=None, headers=None):
        c = http.client.HTTPConnection('127.0.0.1', self.port); data = json.dumps(body) if body is not None else None
        c.request(method, path, data, {'Content-Type': 'application/json', **(headers or {})}); r = c.getresponse(); out = r.read(); c.close()
        return r.status, out, r
    def post(self, body, extra=None, csrf=True):
        h = {'Origin': f'http://127.0.0.1:{self.port}', **({'X-Workspace-CSRF': self.server.token} if csrf else {}), **(extra or {})}
        return self.req('POST', '/api/view', body, h)[:2]

    def test_csrf_required(self):
        self.assertEqual(self.post({'surface': 'today'}, csrf=False)[0], 403)
        self.assertFalse(vl.path(self.root).exists())

    def test_logs_without_bumping_state_revision(self):
        s0, b0, r0 = self.req('GET', '/api/state?view=library'); v0 = json.loads(b0)['version']; etag0 = r0.getheader('ETag')
        self.assertEqual(self.post({'surface': 'today'})[0], 200)
        self.assertEqual(self.post({'surface': 'reader_tab', 'item': 'k', 'detail': 'deep'}, {'X-Agent-Test': '1'})[0], 200)
        s1, b1, r1 = self.req('GET', '/api/state?view=library', None, {'If-None-Match': etag0})
        self.assertEqual(s1, 304)  # state unchanged: same ETag
        rows = [json.loads(l) for l in vl.path(self.root).read_text().splitlines()]
        self.assertEqual([r['agent_test'] for r in rows], [False, True])
        self.assertEqual(json.loads(self.req('GET', '/api/state?view=library')[1])['version'], v0)

    def test_validation_and_size(self):
        self.assertEqual(self.post({'surface': 'bogus'})[0], 400)
        self.assertEqual(self.post({'surface': 'card', 'item': 'x' * 5000})[0], 400)
        self.assertFalse(vl.path(self.root).exists())


if __name__ == '__main__':
    unittest.main()
