"""12-09: whisper.cpp's -pp progress reaches the caller; failures and timeouts behave as before. No real ASR."""
import os, stat, subprocess, sys, tempfile, unittest
from pathlib import Path
import podcast_processing as pp

FAKE = '''#!/bin/sh
for p in 0 5 5 30 77 100; do echo "whisper_print_progress_callback: progress = $p%" 1>&2; done
echo "some stdout"
exit ${FAKE_RC:-0}
'''

class AsrProgress(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp()); self.exe = self.d / 'fake-whisper'
        self.exe.write_text(FAKE); self.exe.chmod(self.exe.stat().st_mode | stat.S_IEXEC)
        self.fd = os.open(self.d / 'lock', os.O_CREAT | os.O_RDWR)
        self.addCleanup(os.close, self.fd)

    def test_progress_reported_once_per_new_value(self):
        seen = []
        rc, err = pp._run_with_progress([str(self.exe)], 10, self.fd, seen.append)
        self.assertEqual(rc, 0); self.assertEqual(seen, [0, 5, 30, 77, 100]); self.assertIn('progress = 100%', err)

    def test_failure_keeps_stderr_tail(self):
        os.environ['FAKE_RC'] = '3'; self.addCleanup(os.environ.pop, 'FAKE_RC')
        rc, err = pp._run_with_progress([str(self.exe)], 10, self.fd, lambda v: None)
        self.assertEqual(rc, 3); self.assertIn('progress', err)

    def test_callback_error_does_not_break_run(self):
        def boom(v): raise RuntimeError('display')
        rc, _ = pp._run_with_progress([str(self.exe)], 10, self.fd, boom)
        self.assertEqual(rc, 0)

    def test_timeout_kills(self):
        slow = self.d / 'slow'; slow.write_text('#!/bin/sh\nsleep 5\n'); slow.chmod(0o755)
        with self.assertRaises(subprocess.TimeoutExpired):
            pp._run_with_progress([str(slow)], 0.5, self.fd, lambda v: None)

if __name__ == '__main__': unittest.main()
