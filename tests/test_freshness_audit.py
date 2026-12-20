import os
import shutil
import tempfile
import unittest

import state_freshness as sf


class AuditHookNeverRaises(unittest.TestCase):
    def test_descriptor_listing_inside_a_recorded_build(self):
        # shutil.rmtree lists by file descriptor; PDF validation cleans its temporary directory that way (11-09).
        d = tempfile.mkdtemp()
        os.mkdir(os.path.join(d, 'sub'))
        with sf.recording() as reads:
            shutil.rmtree(d)
            os.listdir(os.path.dirname(d))
        self.assertFalse(os.path.exists(d))
        self.assertIn(os.path.realpath(os.path.dirname(d)), reads[1])


if __name__ == '__main__':
    unittest.main()
