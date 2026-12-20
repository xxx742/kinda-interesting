"""12-07 r4: items the user imports by hand are treated as new on the import day (max(published_at, imported_at))."""
import datetime as dt,json,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import podcast_policy as policy,user_imports,reader_settings as settings
from daily_brief import screen_window
NOW=dt.datetime(2026,12,7,12,tzinfo=dt.timezone.utc)

class EffectiveTime(unittest.TestCase):
    def test_max_of_published_and_imported(self):
        self.assertEqual(policy.effective_at({'published_at':'2020-01-01T00:00:00Z','imported_at':'2026-12-07T09:00:00+00:00'}),'2026-12-07T09:00:00+00:00')
        self.assertEqual(policy.effective_at({'published_at':'2026-12-07T10:00:00Z','imported_at':'2026-12-07T09:00:00+00:00'}),'2026-12-07T10:00:00Z')
        self.assertEqual(policy.effective_at({'published_at':None,'imported_at':'2026-12-07T09:00:00+00:00'}),'2026-12-07T09:00:00+00:00')
        self.assertEqual(policy.effective_at({'published_at':'2020-01-01T00:00:00Z'}),'2020-01-01T00:00:00Z')
        self.assertIsNone(policy.effective_at({}));self.assertIsNone(policy.effective_at(None))
    def test_podcast_window_uses_it(self):
        old={'kind':'episode','source':{'published_at':'2020-01-01T00:00:00Z'}}
        self.assertFalse(policy.automatic(old,NOW))
        self.assertTrue(policy.automatic({**old,'source':{**old['source'],'imported_at':'2026-12-07T08:00:00+00:00'}},NOW))
        self.assertFalse(policy.automatic({**old,'source':{**old['source'],'imported_at':'2026-11-01T08:00:00+00:00'}},NOW),'it ages out like any new item')
        future={'kind':'episode','source':{'published_at':'2027-01-01T00:00:00Z','imported_at':'2026-12-07T08:00:00+00:00'}}
        self.assertEqual(policy.project(future,NOW)['_intake']['state'],'FUTURE','a future publication date is not rescued by an import')
    def test_article_window_uses_it(self):
        src={'published_at':'2026-10-01T00:00:00+00:00','captured_at':'2026-10-01T01:00:00+00:00'}
        self.assertFalse(screen_window({'source':src},NOW))
        self.assertTrue(screen_window({'source':{**src,'imported_at':'2026-12-07T08:00:00+00:00'}},NOW))

class Ledger(unittest.TestCase):
    def test_first_import_is_stored_once_with_local_day_and_never_changed(self):
        with tempfile.TemporaryDirectory() as tmp:
            from zoneinfo import ZoneInfo
            instant=dt.datetime(2026,12,7,23,30,tzinfo=dt.timezone.utc)
            first=user_imports.record(tmp,'k:1',instant)
            self.assertEqual(first['day'],instant.astimezone(ZoneInfo(policy.local_timezone_name())).date().isoformat())
            again=user_imports.record(tmp,'k:1',dt.datetime(2026,12,20,tzinfo=dt.timezone.utc));self.assertEqual(again,first)
            item=user_imports.attach({'_key':'k:1','source':{'published_at':'2020-01-01T00:00:00Z'}},user_imports.load(tmp))
            self.assertEqual(item['source']['imported_at'],first['imported_at'])
            self.assertNotIn('imported_at',user_imports.attach({'_key':'k:2','source':{}},user_imports.load(tmp))['source'])
    def test_manual_episode_records_the_import_and_stays_metadata_only(self):
        import podcast_processing as pp
        eid='2'*24;url='https://www.xiaoyuzhoufm.com/episode/'+eid
        with tempfile.TemporaryDirectory() as tmp,patch.object(pp,'fetch_episode',return_value=({'title':'Synthetic old','pubDate':'2020-01-01T00:00:00Z','description':'Synthetic old notes'},eid,url)),patch.object(pp,'download_audio') as audio,patch.object(pp,'transcribe') as asr:
            result=settings.manual_episode(Path(tmp),url);item=json.loads((Path(tmp)/result['file']).read_text())
            audio.assert_not_called();asr.assert_not_called()
            self.assertNotIn('imported_at',json.dumps(item),'the immutable import file is untouched; the ledger holds the day')
            ledger=user_imports.load(tmp);self.assertEqual(list(ledger),[item['source']['system']+':'+item['id']])
            first=ledger[item['source']['system']+':'+item['id']]
            settings.manual_episode(Path(tmp),url);self.assertEqual(user_imports.load(tmp),ledger,'a second import does not restamp')
            self.assertEqual(first['imported_at'][:10],first['imported_at'][:10])

if __name__=='__main__':unittest.main()


def test_podcast_window_and_budget_belong_to_local_calendar():
    from zoneinfo import ZoneInfo
    import youdianyisi_store as st
    instant = dt.datetime(2026,12,7,23,30,tzinfo=dt.timezone.utc)
    zone = ZoneInfo(policy.local_timezone_name())
    start, end = policy.window(instant)
    assert end == instant.astimezone(zone).date()
    assert (end - start).days == 20
    first = dt.datetime.combine(start, dt.time.min, zone)
    assert policy.eligibility(first.isoformat(), instant) == 'ACTIVE'
    before = first - dt.timedelta(seconds=1)
    assert policy.eligibility(before.isoformat(), instant) == 'ARCHIVE'
    assert st.today() == dt.datetime.now(zone).date().isoformat()
