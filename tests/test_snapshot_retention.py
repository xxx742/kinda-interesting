"""SYNTHETIC folders in a temp dir; the real private-data is never touched."""
import tempfile,unittest
from pathlib import Path
import snapshot_retention as sr

RUNS=['20261209T080000000001-aaaaaa','20261210T080000000001-bbbbbb','20261210T231702869552-cccccc','20261211T104344142313-dddddd']  # cut = 20261210T080000
class RetentionTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
    def tearDown(self):self.tmp.cleanup()
    def runs(self,names=RUNS):
        for n in names:(self.root/'workspace/refresh'/n).mkdir(parents=True)
    def pub(self,*names):
        for n in names:(self.root/'publisher/acquisitions'/n).mkdir(parents=True);(self.root/'publisher/acquisitions'/n/'a.xml').write_text('x')
    def wx(self,name,*xml):
        d=self.root/'wechat/acquisitions'/name;d.mkdir(parents=True)
        for x in xml:(d/x).write_text('x')
    def left(self,rel):return sorted(p.name for p in (self.root/rel).iterdir())
    def test_keeps_the_last_three_updates_in_both_folders_and_removes_the_rest(self):
        self.runs();self.pub('2026-12-09T070000.1+0000','2026-12-10T070000.1+0000','2026-12-10T090000.1+0000','2026-12-11T104351.668790+0000')
        self.wx('20261209T070000.1+0000','a.sanitized.xml');self.wx('20261210T090000.1+0000','a.sanitized.xml');self.wx('20261211T104344.7+0000','a.sanitized.xml')
        out=sr.prune(self.root)
        self.assertEqual(self.left('publisher/acquisitions'),['2026-12-10T090000.1+0000','2026-12-11T104351.668790+0000'])
        self.assertEqual(self.left('wechat/acquisitions'),['20261210T090000.1+0000','20261211T104344.7+0000'])
        self.assertEqual((out['removed'],out['kept']),(3,4));self.assertEqual(out['bytes'],3)
    def test_an_older_wechat_folder_holding_an_accounts_only_xml_stays(self):
        self.runs();self.wx('20261201T070000.1+0000','old.sanitized.xml');self.wx('20261202T070000.1+0000','old.sanitized.xml','gone.sanitized.xml');self.wx('20261203T070000.1+0000','a.sanitized.xml')
        self.wx('20261211T104344.7+0000','a.sanitized.xml')
        sr.prune(self.root)
        self.assertEqual(self.left('wechat/acquisitions'),['20261202T070000.1+0000','20261211T104344.7+0000'],'newest holder of each account stays; fully covered older ones go')
    def test_fewer_than_three_runs_does_nothing(self):
        self.runs(RUNS[:2]);self.pub('2026-11-01T070000.1+0000');out=sr.prune(self.root)
        self.assertEqual(self.left('publisher/acquisitions'),['2026-11-01T070000.1+0000']);self.assertEqual(out['removed'],0)
        self.assertEqual(sr.prune(self.root/'missing'),{'removed':0,'kept':0,'bytes':0})
    def test_non_matching_names_files_and_symlinks_are_ignored(self):
        self.runs();(self.root/'workspace/refresh/refresh.lock').write_text('');self.pub('2026-12-01T070000.1+0000')
        base=self.root/'publisher/acquisitions';(base/'notes').mkdir();(base/'notes/x').write_text('x');(base/'20261201.txt').write_text('x')
        target=self.root/'elsewhere';target.mkdir();(target/'keep').write_text('x');(base/'2026-12-02T070000.1+0000').symlink_to(target)
        sr.prune(self.root)
        self.assertEqual(self.left('publisher/acquisitions'),['2026-12-02T070000.1+0000','20261201.txt','notes']);self.assertTrue((target/'keep').exists())
if __name__=='__main__':unittest.main()
