"""12-19: a fresh install without local transcription tools gets a plain message before any download. No ASR, network or models."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import podcast_jobs as jobs


class MissingTools(unittest.TestCase):
    def test_names_every_missing_piece_in_user_words(self):
        with tempfile.TemporaryDirectory() as d, patch('podcast_jobs.shutil.which', return_value=None), \
                patch.object(jobs.pp, '_resolve_tool', side_effect=lambda exe, name: exe):
            missing = jobs.missing_tools(Path(d) / 'absent.bin')
        self.assertEqual(missing, ['whisper.cpp', 'ffmpeg', '转录模型文件'])
        text = jobs.TOOLS_MISSING.format('、'.join(missing))
        self.assertIn('安装指南', text)
        self.assertNotRegex(text, r'SHA|已批准')

    def test_nothing_missing_when_tools_and_model_exist(self):
        with tempfile.TemporaryDirectory() as d, patch('podcast_jobs.shutil.which', return_value='/usr/bin/x'):
            model = Path(d) / 'm.bin'; model.write_bytes(b'x')
            self.assertEqual(jobs.missing_tools(model), [])

    def test_preflight_runs_before_the_model_hash_and_any_download(self):
        src = Path(jobs.__file__).read_text()
        work = src[src.index('def work():'):]
        self.assertLess(work.index('missing_tools(model)'), work.index('sha256_file(model)'))
        self.assertLess(work.index('missing_tools(model)'), work.index('_publisher_draft('))


if __name__ == '__main__':
    unittest.main()
