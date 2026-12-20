"""Synthetic timestamp fixtures; not evidence of personal recommendation quality."""
import copy
import unittest
from datetime import datetime, timedelta, timezone
from daily_brief import build, instant
from editorial import revision,digest

class DailyBriefTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026,10,17,12,tzinfo=timezone.utc)
    def item(self, hours, key='a'):
        return {'_key':key, 'source':{'record_id':key,'published_at':(self.now-timedelta(hours=hours)).isoformat(),'captured_at':self.now.isoformat()},'content':{'sha256':'hash'}}
    def snapshot(self, items, hours=0):
        rows=[{'record_id':i['_key'],'content_sha256':i['content']['sha256'],'item_key':i['_key'],'source_revision':revision(i),'quick_version':digest(i.get('_quick',{}))} for i in items]
        return {'generated_at':(self.now-timedelta(hours=hours)).isoformat(),'picks':[{**r,'reason':'synthetic','grounding_status':'VERIFIED'} for r in rows], 'inputs':rows}
    def test_47_48_49_hour_boundaries(self):
        items=[self.item(h,str(h)) for h in [47,48,49]]
        view=build(items,self.snapshot(items),now=self.now)
        self.assertEqual(view['item_keys'],['47','48'])
        self.assertEqual(len(view['picks']),2)
    def test_exact_boundary_and_microsecond(self):
        item=self.item(48)
        self.assertEqual(len(build([item],self.snapshot([item]),now=self.now)['picks']),1)
        self.assertEqual(build([item],None,now=self.now+timedelta(microseconds=1))['item_keys'],[])
    def test_missing_invalid_naive_and_future_never_use_capture(self):
        items=[]
        for n,value in enumerate([None,'bad','2026-10-17','2026-10-17T10:00:00',(self.now+timedelta(seconds=1)).isoformat()]):
            item=self.item(1,str(n));item['source']['published_at']=value;items.append(item)
        view=build(items,None,now=self.now)
        self.assertEqual(view['item_keys'],[])
        self.assertEqual(view['excluded'],{'missing_or_invalid':4,'future':1,'expired':0})
    def test_timezones_compare_instants(self):
        item=self.item(48);item['source']['published_at']='2026-10-15T14:00:00+02:00'
        self.assertEqual(build([item],None,now=self.now)['item_keys'],['a'])
    def test_no_snapshot_recent_fallback(self):
        item=self.item(1);view=build([item],None,now=self.now)
        self.assertEqual(view['mode'],'recent_fallback');self.assertEqual(view['picks'],[])
        self.assertEqual(view['item_keys'],['a'])
    def test_stale_and_invalid_snapshots_keep_recent_library(self):
        item=self.item(1);snapshot=self.snapshot([item],49);before=copy.deepcopy(snapshot)
        view=build([item],snapshot,now=self.now)
        self.assertEqual(view['picks'],[]);self.assertEqual(view['item_keys'],['a']);self.assertEqual(snapshot,before)
        snapshot['generated_at']=None
        self.assertEqual(build([item],snapshot,now=self.now)['picks'],[])
    def test_expired_pick_not_backfilled_and_changed_body_not_recommended(self):
        old=self.item(49);new=self.item(1,'new');snapshot=self.snapshot([old])
        self.assertEqual(build([old,new],snapshot,now=self.now)['picks'],[])
        snapshot=self.snapshot([new]);new['content']['sha256']='changed'
        self.assertEqual(build([new],snapshot,now=self.now)['picks'],[])
    def test_interest_feedback_reorders_hides_and_clears_only_item(self):
        items=[self.item(1,'a'),self.item(2,'b')];snapshot=self.snapshot(items)
        events=[{'action':'feedback','item':'b','text':'interested'}]
        self.assertEqual([p['record_id'] for p in build(items,snapshot,events,self.now)['picks']],['b','a'])
        events.append({'action':'feedback','item':'b','text':'not_interested'})
        self.assertEqual([p['record_id'] for p in build(items,snapshot,events,self.now)['picks']],['a'])
        events.append({'action':'feedback','item':'b','text':'interest_reset'})
        self.assertEqual(len(build(items,snapshot,events,self.now)['picks']),2)
        self.assertEqual(len(build(items,snapshot,events,self.now)['item_keys']),2)

    def deep(self,item,**extra):
        item['_analyses']=[{'origin':'model-cache','status':'SUCCESS',**extra}];return item
    def test_completed_deep_leaves_editor_picks_but_stays_recent(self):
        done=self.deep(self.item(1,'done'));fresh=self.item(2,'fresh')
        view=build([done,fresh],self.snapshot([done,fresh]),now=self.now)
        self.assertEqual([p['record_id'] for p in view['picks']],['fresh'])
        self.assertEqual(view['item_keys'],['done','fresh'])
        self.assertEqual(view['deep_completed_keys'],['done'])
    def test_only_successful_full_deep_counts_as_completed(self):
        rows=[self.item(1,'failed'),self.item(2,'frozen'),self.item(3,'preview'),self.item(4,'description'),self.item(5,'opened')]
        rows[0]['_analyses']=[{'origin':'failed-research-draft','status':'FAILED'}]
        rows[1]['_analyses']=[{'origin':'frozen-example'}]
        rows[2]['_analyses']=[{'origin':'model-cache','status':'READ_ONLY_NOT_ADOPTED'}]
        self.deep(rows[3],mode='DESCRIPTION_EXPLORATION')
        view=build(rows,self.snapshot(rows),[{'action':'feedback','item':'opened','text':'interested'}],self.now)
        self.assertEqual(len(view['picks']),4);self.assertEqual(view['deep_completed_keys'],[])
    def test_published_brief_backfills_from_remaining_ranked_inputs(self):
        from unittest import mock
        rows=[self.item(h,'k'+str(h)) for h in range(1,7)];self.deep(rows[0]);self.deep(rows[2])
        snapshot={**self.snapshot(rows),'schema_version':'daily-brief-v1'}
        ranked=lambda candidates,now:[{'item_key':i['_key'],'record_id':i['_key']} for i in candidates][:4]
        with mock.patch('lean_editorial.picks',side_effect=ranked):
            view=build(rows,snapshot,now=self.now)
        self.assertEqual([p['item_key'] for p in view['picks']],['k2','k4','k5','k6'])
        self.assertEqual(len(view['item_keys']),6)
        with mock.patch('lean_editorial.picks',side_effect=ranked):
            self.assertEqual(len(build([rows[0],rows[1],rows[2]],snapshot,now=self.now)['picks']),1)

class ScreenWindow(unittest.TestCase):
    def test_late_arrival_is_screened_but_not_listed(self):
        from daily_brief import screen_window
        now = datetime(2026, 12, 6, 12, tzinfo=timezone.utc)
        item = lambda pub, cap: {'source': {'published_at': pub, 'captured_at': cap}}
        self.assertTrue(screen_window(item('2026-12-05T12:00:00+00:00', '2026-12-05T13:00:00+00:00'), now))
        self.assertTrue(screen_window(item('2026-12-03T14:08:34+00:00', '2026-12-06T09:31:13+00:00'), now))
        self.assertFalse(screen_window(item('2026-12-03T14:08:34+00:00', '2026-12-03T15:00:00+00:00'), now))
        self.assertFalse(screen_window(item(None, '2026-12-06T09:31:13+00:00'), now))
        self.assertFalse(screen_window(item('2026-12-09T00:00:00+00:00', '2026-12-06T09:31:13+00:00'), now))

    def test_explicit_quick_skips_only_the_window(self):
        from daily_brief import admission
        now = datetime(2026, 12, 6, 12, tzinfo=timezone.utc)
        old = {'kind': 'article', 'source': {'published_at': '2026-10-01T00:00:00+00:00', 'captured_at': '2026-10-01T01:00:00+00:00', 'name': 'x'},
               'processing': {}, 'access': {'status': 'partial'}}
        self.assertEqual(admission(old, now=now), 'ARTICLE_OUTSIDE_48H')
        self.assertNotEqual(admission(old, now=now, window=False), 'ARTICLE_OUTSIDE_48H')
        self.assertEqual(admission({**old, '_discovery_hidden': True}, now=now, window=False), 'SOURCE_ARCHIVED')

    def test_metadata_only_episode_with_show_notes_is_screened(self):
        from daily_brief import admission
        from unittest import mock
        now = datetime(2026, 12, 6, 12, tzinfo=timezone.utc)
        ep = {'kind': 'episode', 'source': {'published_at': '2026-12-05T00:00:00+00:00', 'name': 'x'},
              'processing': {}, 'access': {'status': 'metadata_only'}, 'description_source': 'show-notes'}
        notes = {'evidence': [{'id': 'p1'}], 'content': {'text': '这一期聊组织里的激励机制，以及为什么好的制度会在扩张中失效。' * 3}}
        with mock.patch('transcript_evidence.quick_source', return_value=notes):
            self.assertIsNone(admission(ep, now=now))
            art = {'kind': 'article', 'source': {'published_at': '2026-12-06T10:00:00+00:00', 'captured_at': '2026-12-06T10:00:00+00:00', 'name': 'x'},
                   'processing': {}, 'access': {'status': 'metadata_only'}}
            self.assertEqual(admission(art, now=now), 'INCOMPLETE_CONTENT')
        with mock.patch('transcript_evidence.quick_source', return_value={'evidence': [], 'content': {'text': ''}}):
            self.assertEqual(admission(ep, now=now), 'INCOMPLETE_CONTENT')

if __name__=='__main__':unittest.main()
