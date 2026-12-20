from paths import FIXTURES_ROOT
import os
"""Deterministic M-C selector checks. Cases are SYNTHETIC stand-ins named after the real
failure cases (Anker, GPU, 卜辞, 大众, FDE); no model call, no private data written."""
import copy,datetime,json,unittest
import pytest
from pathlib import Path
import focus_brief as fb
import research_focus

RF_FIXTURE=(FIXTURES_ROOT / 'rf-synthetic.json')
RF=research_focus.validate(json.loads(RF_FIXTURE.read_text()))
RF={**RF,'_sha256':'test'}

def fact(title,source,coverage='RSS_TEXT_SAVED',chars=5000):
    f={'item_key':'TEST:'+title,'title':title,'source_name':source,'kind':'episode' if coverage=='DESCRIPTION_ONLY' else 'article','coverage':coverage,'limitations':[]}
    if coverage!='DESCRIPTION_ONLY':f['text_chars']=chars
    return f
FACTS={'C01':fact('速成车','晚点'),'C02':fact('GPU 软件账','晚点'),'C03':fact('表演 AI 提效','虎嗅'),'C04':fact('具身吃灰','甲子光年'),
       'C05':fact('大众九子夺嫡','虎嗅'),'C06':fact('浙创投专访','ZF'),'C07':fact('AI 对人意味着什么','腾讯'),'C08':fact('卜辞土方','腾讯',chars=672),
       'C09':fact('安克 Agent 预测','虎嗅'),'C10':fact('FDE 县城老板','虎嗅2'),'C11':fact('纪律.md','面基','DESCRIPTION_ONLY'),'C12':fact('东北到东亚','面基','DESCRIPTION_ONLY'),
       'C13':fact('Genie 4','卡兹克')}
def a(card,quality,links=(),role='OTHER',**kw):
    return {'card':card,'quality':quality,'learn':'TEST_ONLY learn','focus_links':[{'target':t,'relation':'ADVANCES','justification':'TEST_ONLY 具体依据'} for t in links],'new_lead':'',
            'suggested_role':role,'deep_ready':'YES','deep_ready_reason':'TEST_ONLY','limitation_note':'TEST_ONLY',**kw}
def model():
    return {'generic_ranking':['C01','C02','C03','C04','C05','C06','C07','C08'],
            'assessments':[a('C01',4,['QT1']),a('C02',5,['QT1']),a('C03',4,['Q2','L1']),a('C04',3),a('C05',4,['Q3b']),a('C06',3,['Q7']),a('C07',3,['Q4']),a('C08',4,role='EXPLORATION'),
                           a('C09',4,['Q1']),a('C10',3,['L1']),a('C11',4,['Q7'],role='PRIORITY'),a('C12',4,['Q8']),a('C13',3)],
            'rescue_requests':[{'card':'C09','target':'Q1','justification':'TEST_ONLY 预测与权限'},{'card':'C10','target':'L1','justification':'TEST_ONLY 指标替代'},{'card':'C13','target':'QT2','justification':'TEST_ONLY'}],'risks':''}
def cards(sel):return [r['card'] for r in sel['top']+sel['additional']]
def actions(sel,act):return [x['card'] for x in sel['log'] if x['action']==act]

class FocusSelectorTest(unittest.TestCase):
    def test_quality_five_backfill_over_a_direction_cap_is_a_logged_exception(self):
        # Seen on the first real canonical snapshot: fewer than 6 picks, and the best remaining candidate exceeds the D1 cap.
        d1=[q['id'] for q in RF['questions'] if q['direction']=='D1']
        m={'generic_ranking':['C01','C03'],'rescue_requests':[],'risks':'','assessments':[a('C01',4,[d1[0]]),a('C03',4,[d1[0]]),a('C06',5,[d1[-1]])]}
        sel=fb.select(m,FACTS,RF);fb.check(sel,RF)
        self.assertEqual(sel['direction_counts']['D1'],3)
        self.assertTrue(any(x['action']=='ADD_BACKFILL' and '例外' in x['reason'] for x in sel['log']))
    def test_anker_rescued_for_its_question_and_bounded(self):
        sel=fb.select(model(),FACTS,RF);fb.check(sel,RF)
        self.assertIn('C09',cards(sel))
        add=[x for x in sel['log'] if x['action']=='ADD_RESCUE'];self.assertEqual([x['card'] for x in add],['C09']);self.assertEqual(add[0]['target'],'Q1')
        self.assertEqual(sel['count'],8);self.assertLessEqual(sel['rescues'],2)
    def test_exploration_buci_is_never_displaced(self):
        sel=fb.select(model(),FACTS,RF)
        self.assertIn('C08',cards(sel));self.assertNotIn('C08',actions(sel,'DISPLACED'))
        self.assertEqual([r['role'] for r in sel['additional'] if r['card']=='C08'],['EXPLORATION'])
        self.assertEqual(actions(sel,'DISPLACED'),['C04'],'weakest unprotected pick gives way; C07 is kept as the only D3 representative')
    def test_d1_cap_refuses_fde_and_keeps_dazhong(self):
        sel=fb.select(model(),FACTS,RF)
        self.assertNotIn('C10',cards(sel));self.assertIn('C05',cards(sel))
        self.assertIn('C10',actions(sel,'RESCUE_REFUSED'));self.assertLessEqual(sel['direction_counts'].get('D1',0),2)
    def test_d1_cap_binds_during_rescue_then_allows_audited_backfill(self):
        m=model();m['generic_ranking']=['C01','C02','C03','C05','C08']
        sel=fb.select(m,FACTS,RF);fb.check(sel,RF)
        self.assertIn('C09',actions(sel,'ADD_RESCUE'));self.assertIn('C10',actions(sel,'BACKFILL'))
        self.assertTrue(any(x['card']=='C10' and 'D1' in x['reason'] for x in sel['log'] if x['action']=='RESCUE_REFUSED'))
        self.assertEqual(sel['direction_counts']['D1'],3)
    def test_rescue_never_displaces_a_stronger_pick(self):
        m=model();m['generic_ranking']=['C01','C02','C03','C05','C08','C11','C13','C04']
        for x in m['assessments']:
            if x['card'] in ('C13','C04'):x['quality']=4
        m['rescue_requests']=[{'card':'C10','target':'L1','justification':'x'}]
        sel=fb.select(m,FACTS,RF)
        self.assertNotIn('C10',cards(sel),'quality-3 FDE cannot push out quality-4 picks')
    def test_model_cannot_exceed_two_rescues_or_displace_silently(self):
        m=model();m['generic_ranking']=['C01','C02','C04','C05','C06','C07','C08','C13']
        m['assessments'].append(a('C14',4,['Q6']));FACTS2={**FACTS,'C14':fact('人才','X')}
        m['rescue_requests']=[{'card':'C09','target':'Q1','justification':'x'},{'card':'C12','target':'Q8','justification':'x'},{'card':'C14','target':'Q6','justification':'x'},{'card':'C03','target':'Q2','justification':'x'}]
        sel=fb.select(m,FACTS2,RF);fb.check(sel,RF)
        self.assertLessEqual(sel['rescues'],2);self.assertEqual(len(actions(sel,'DISPLACED')),sum(1 for x in sel['log'] if x['action']=='ADD_RESCUE' and x['displaced']))
        self.assertEqual(sel['count'],len(cards(sel)));self.assertLessEqual(sel['count'],8)
    def test_description_only_podcast_only_transcribe_first(self):
        m=model();m['generic_ranking']=['C11','C12','C01','C02','C03','C05','C07','C08']
        sel=fb.select(m,FACTS,RF);fb.check(sel,RF)
        rows=[r for r in sel['top']+sel['additional'] if r['facts']['coverage']=='DESCRIPTION_ONLY']
        self.assertEqual(len(rows),1);self.assertEqual(rows[0]['role'],'TRANSCRIBE_FIRST');self.assertEqual(rows[0]['deep_ready'],'AFTER_TRANSCRIPT')
        self.assertNotIn(rows[0]['card'],[r['card'] for r in sel['top']]);self.assertIn('C12',actions(sel,'TRANSCRIBE_CAP'))
        m['rescue_requests']=[{'card':'C12','target':'Q8','justification':'x'}]
        self.assertTrue(any(x['card']=='C12' and '先转录' in x['reason'] for x in fb.select(m,FACTS,RF)['log'] if x['action']=='RESCUE_REFUSED'))
    def test_assessed_podcast_gets_a_free_transcribe_place_but_never_displaces(self):
        # Ranked articles fill 6 of 8; the podcast was only assessed (not ranked), as in the real Chase case.
        m={'generic_ranking':['C01','C02','C03','C04','C05','C07'],'assessments':[a('C01',4),a('C02',5),a('C03',4),a('C04',3),a('C05',4),a('C07',3),a('C11',3,role='TRANSCRIBE_FIRST')],'rescue_requests':[],'risks':''}
        sel=fb.select(m,FACTS,RF);fb.check(sel,RF)
        row=next(r for r in sel['top']+sel['additional'] if r['card']=='C11')
        self.assertEqual((row['role'],row['basis'],row['deep_ready']),('TRANSCRIBE_FIRST','TRANSCRIBE_FIRST','AFTER_TRANSCRIPT'))
        self.assertIn('C12',sel['not_assessed']);self.assertNotIn('C11',sel['not_assessed'])
        full=copy.deepcopy(m);full['generic_ranking']+=['C06','C08'];full['assessments']+=[a('C06',3),a('C08',4)]
        sel=fb.select(full,FACTS,RF);fb.check(sel,RF)
        self.assertNotIn('C11',cards(sel));self.assertIn('C11',actions(sel,'TRANSCRIBE_NO_ROOM'))
        low=copy.deepcopy(m);low['assessments'][-1]['quality']=2
        self.assertNotIn('C11',cards(fb.select(low,FACTS,RF)),'an unqualified podcast is never forced in')
    def test_fact_contradictions_are_flagged(self):
        f=FACTS['C11'];self.assertTrue(fb.lint(a('C11',4,limitation_note='节目中明确提醒了过拟合'),f))
        self.assertTrue(fb.lint(a('C01',4,limitation_note='只有部分内容'),{**FACTS['C01'],'text_chars':13325}))
        self.assertFalse(fb.lint(a('C08',4,limitation_note='可能是节选'),FACTS['C08']),'short text may legitimately be an excerpt')
        self.assertIn('600 字',fb.lint(a('C01',4,limitation_note='节选中未给出'),{**FACTS['C01'],'text_chars':6050})[0])
    def test_r4_only_one_opens_link_per_assessment_and_the_prompt_asks_for_a_sub_question(self):
        m=model();x=a('C01',4,['Q1','Q2','QT1']);x['focus_links'][0]['relation']='OPENS';x['focus_links'][1]['relation']='OPENS';x['focus_links'][2]['relation']='ADVANCES'
        m['assessments'][0]=x
        sel=fb.select(m,FACTS,RF)
        row=next(r for r in sel['top']+sel['additional'] if r['card']=='C01')
        self.assertEqual([l['relation'] for l in row['focus_links']],['OPENS','ADVANCES'])
        self.assertEqual(row['focus_links'][0]['target'],'Q1','the first OPENS link is kept')
        self.assertIn(fb.OPENS_CAP_FLAG,row['fact_flags'])
        self.assertIn('C01',actions(sel,'LINK_DROPPED'))
        text=fb.prompt([],RF,datetime.date(2026,12,6))
        self.assertIn('新的子问题：',text);self.assertIn('不能用“可据此追问”',text)
        self.assertEqual(fb.PROMPT_REV,'r4-1206');self.assertEqual(fb.VERSION,'focus-brief-v1')
    def test_unjustified_or_unknown_links_cannot_drive_a_rescue(self):
        m=model();m['assessments'][8]=a('C09',4,['Q1']);m['assessments'][8]['focus_links'][0]['justification']=' '
        sel=fb.select(m,FACTS,RF)
        self.assertNotIn('C09',cards(sel));self.assertIn('C09',actions(sel,'LINK_DROPPED'))
    def test_shortfall_is_reported_not_padded(self):
        m={'generic_ranking':['C01','C02','C08'],'assessments':[a('C01',4),a('C02',4),a('C08',4),a('C13',2)],'rescue_requests':[],'risks':''}
        sel=fb.select(m,FACTS,RF);fb.check(sel,RF)
        self.assertEqual(sel['count'],3);self.assertIn('不足',sel['shortfall'])
    def test_quality_five_generic_may_exceed_cap_but_rescue_never(self):
        m=model();m['generic_ranking']=['C03','C09','C10','C01','C02','C05','C07','C08']
        for x in m['assessments']:
            if x['card']=='C10':x['quality']=5
        m['rescue_requests']=[]
        sel=fb.select(m,FACTS,RF);fb.check(sel,RF)
        self.assertIn('C10',cards(sel));self.assertTrue(any('例外' in x['reason'] for x in sel['log'] if x['card']=='C10'))

    def test_labelling_everything_exploration_cannot_shield_it(self):
        m=model()
        for x in m['assessments']:x['suggested_role']='EXPLORATION'
        sel=fb.select(m,FACTS,RF);fb.check(sel,RF)
        rows=sel['top']+sel['additional']
        self.assertLessEqual(sum(r['role']=='EXPLORATION' for r in rows),RF['rules']['exploration_max'])
        self.assertEqual(len(sel['top']),4,'overflow exploration picks become ordinary and can fill Priority Reading')
        self.assertTrue(actions(sel,'ROLE_CAP'))

class PoolTest(unittest.TestCase):
    def test_as_of_ignores_later_deep_and_never_uses_interest(self):
        t=datetime.datetime(2026,10,28,19,39,tzinfo=datetime.timezone.utc)
        item={'_key':'TEST:x','_analyses':[{'origin':'model-cache','status':'SUCCESS','generated_at':'2026-10-29T12:44:17+00:00'}]}
        self.assertFalse(fb.deep_before(fb.as_of_item(item,t)))
        self.assertTrue(fb.deep_before(fb.as_of_item(item,t+datetime.timedelta(days=1))))
        self.assertNotIn('interest',fb.prompt([],RF,t).lower().replace('interest_reset',''))

class GenerateGateTest(unittest.TestCase):
    """The explicit action: one call per snapshot, a hard budget, no silent retry, cache-visible output."""
    def setUp(self):
        import tempfile,shutil
        self.tmp=Path(tempfile.mkdtemp());self.key='K'*64
        (self.tmp/'editorial/batches').mkdir(parents=True);(self.tmp/'research-focus').mkdir()
        shutil.copy(RF_FIXTURE,self.tmp/'research-focus/rf-synthetic.json')
        (self.tmp/'editorial/batches'/f'brief-{self.key}.json').write_text(json.dumps({'input_key':self.key,'generated_at':'2026-10-30T08:00:00+00:00','inputs':[]}))
        self.state={'daily_brief':{'publication_key':self.key},'items':[],'events':[]}
        self.calls=0;self.real=fb.run_model
    def tearDown(self):fb.run_model=self.real
    def ledger(self,n,key=None):
        fb.store(self.tmp).mkdir(parents=True,exist_ok=True)
        with open(fb.store(self.tmp)/'usage-ledger.jsonl','a') as f:
            for _ in range(n):f.write(json.dumps({'publication_key':key or 'OTHER','error':None,'at':datetime.datetime.now(datetime.timezone.utc).isoformat()})+'\n')
    def counting(self,*a,**k):self.calls+=1;raise AssertionError('must not be reached')
    def test_budget_reached_refuses_without_calling(self):
        self.ledger(fb.daily_budget());fb.run_model=self.counting
        with self.assertRaises(fb.FocusRefused):fb.generate(state=self.state,data=self.tmp)
        self.assertEqual(self.calls,0)
    def test_budget_is_daily_not_cumulative(self):
        old=(datetime.datetime.now(datetime.timezone.utc)-datetime.timedelta(days=1)).isoformat()
        fb.store(self.tmp).mkdir(parents=True,exist_ok=True)
        with open(fb.store(self.tmp)/'usage-ledger.jsonl','a') as f:
            for _ in range(20):f.write(json.dumps({'publication_key':'OLD','error':None,'at':old})+'\n')
        gate=fb.availability(self.tmp,self.key)
        self.assertEqual(gate['calls_used'],0);self.assertTrue(gate['allowed'])
    def test_budget_is_configurable(self):
        os.environ['PERSONAL_INSIGHT_FOCUS_DAILY_CALLS']='1'
        try:
            self.ledger(1);self.assertFalse(fb.availability(self.tmp,self.key)['allowed'])
        finally:del os.environ['PERSONAL_INSIGHT_FOCUS_DAILY_CALLS']
    def test_interrupted_call_counts_once_and_is_not_repeated(self):
        fb.store(self.tmp).mkdir(parents=True,exist_ok=True);at=datetime.datetime.now(datetime.timezone.utc).isoformat()
        with open(fb.store(self.tmp)/'usage-ledger.jsonl','a') as f:f.write(json.dumps({'call':'focus-brief','call_id':'c1','publication_key':self.key,'status':'IN_FLIGHT','error':None,'at':at})+'\n')
        gate=fb.availability(self.tmp,self.key)
        self.assertTrue(gate['interrupted']);self.assertTrue(gate['needs_retry_confirmation']);self.assertEqual(gate['calls_used'],1)
        with open(fb.store(self.tmp)/'usage-ledger.jsonl','a') as f:f.write(json.dumps({'call':'focus-brief','call_id':'c1','publication_key':self.key,'status':'FAILED','error':'x','at':at})+'\n')
        gate=fb.availability(self.tmp,self.key)
        self.assertFalse(gate['interrupted']);self.assertEqual(gate['calls_used'],1)
    def test_selection_under_an_older_research_focus_does_not_count(self):
        fb.save_selection(self.tmp,{'publication_key':self.key,'rf_version':'rf-old','rf_sha256':'OLD','selection_id':'s'*64,'origin':{'kind':'MODEL_RUN'},'generated_at':'2026-10-30T09:00:00+00:00'})
        self.assertFalse(fb.availability(self.tmp,self.key,rf_sha256='NEW')['has_selection'])
        self.assertTrue(fb.availability(self.tmp,self.key,rf_sha256='OLD')['has_selection'])
    def test_failure_is_classified_and_never_retried_silently(self):
        def fail(**k):
            run=fb.store(self.tmp)/'runs/x';run.mkdir(parents=True);(run/'stderr.txt').write_text('ERROR: usage limit reached, try again later')
            self.ledger(1,self.key);raise fb.FocusCallFailed(fb.classify(run,'Codex failed'),'Codex failed',str(run))
        fb.run_model=fail
        with self.assertRaises(fb.FocusCallFailed) as ctx:fb.generate(state=self.state,data=self.tmp)
        self.assertEqual(ctx.exception.status,'QUOTA_OR_RATE_LIMIT')
        fb.run_model=self.counting
        with self.assertRaises(fb.FocusRefused):fb.generate(state=self.state,data=self.tmp)
        self.assertEqual(self.calls,0);self.assertTrue(fb.availability(self.tmp,self.key)['needs_retry_confirmation'])
    def test_existing_selection_blocks_a_second_call(self):
        fb.save_selection(self.tmp,{'publication_key':self.key,'rf_version':'rf-v0.2b','selection_id':'s'*64,'origin':{'kind':'MODEL_RUN'},'generated_at':'2026-10-30T09:00:00+00:00'})
        fb.run_model=self.counting
        with self.assertRaises(fb.FocusRefused):fb.generate(state=self.state,data=self.tmp,retry=True)
        self.assertFalse(fb.availability(self.tmp,self.key)['allowed']);self.assertEqual(self.calls,0)
    def test_new_selection_changes_the_cached_state_fingerprint(self):
        import state_freshness
        with state_freshness.recording() as reads:fb.records(self.tmp,self.key)
        before,_=state_freshness.fingerprint(self.tmp,*reads)
        fb.save_selection(self.tmp,{'publication_key':self.key,'rf_version':'rf-v0.2b','selection_id':'t'*64,'origin':{'kind':'MODEL_RUN'},'generated_at':'x'})
        after,_=state_freshness.fingerprint(self.tmp,*reads)
        self.assertNotEqual(before,after,'a first Focus folder/file must invalidate a state built before it existed')

class SameDayCarryTest(unittest.TestCase):
    """Same Europe/Paris day picks stay when a later snapshot selects again (read time only; no stored file changes)."""
    def item(self,key,chars=3000,day='2026-11-16T10:00:00+00:00'):
        return {'_key':key,'kind':'article','title':'T '+key,'source':{'name':'S '+key,'system':'WeChatRSS','published_at':day},'content':{'text':'字'*chars},'access':{'status':'full'}}
    def entry(self,item,section='ADDITIONAL',basis='GENERIC',learn='自己的理由'):
        f=fb.facts(item,datetime.datetime(2026,11,16,23,0,tzinfo=datetime.timezone.utc))
        return {'card':'C'+item['_key'],'item_key':item['_key'],'section':section,'role':'PRIORITY' if section=='TOP' else 'OTHER','basis':basis,'quality':4,'learn':learn,
                'focus_links':[],'facts':f,'fact_flags':['x'],'limitation_note':'n'}
    def record(self,sid,at,keys_entries,pool_keys,asof):
        rows=keys_entries
        return {'schema_version':fb.VERSION,'publication_key':sid,'snapshot_generated_at':at,'as_of':asof,'rf_version':'rf-v0.2b','rf_sha256':'test','origin':{'kind':'MODEL_RUN'},
                'pool':{'count':len(pool_keys),'card_map':{'C'+k:k for k in pool_keys}},'selection_id':sid,'generated_at':at,
                'selection':{'top':[e for e in rows if e['section']=='TOP'],'additional':[e for e in rows if e['section']!='TOP'],'count':len(rows),'rescues':0,'direction_counts':{},'log':[],'shortfall':''}}
    def setUp(self):
        import tempfile
        self.tmp=tempfile.TemporaryDirectory();self.data=Path(self.tmp.name)
        self.items={k:self.item(k) for k in 'abcdefghi'}
        # 23:01 UTC and 23:08 UTC on 16 Nov are both 17 Nov in Paris; the morning one is 16 Nov Paris.
        self.early=self.record('early','2026-11-16T23:01:00+00:00',[self.entry(self.items['a'],'TOP',learn='早先的理由'),self.entry(self.items['b']),self.entry(self.items['c'])],'abc','2026-11-16T23:00:00+00:00')
        self.morning=self.record('morning','2026-11-16T09:00:00+00:00',[self.entry(self.items['h'])],'h','2026-11-16T09:00:00+00:00')
        self.late=self.record('late','2026-11-16T23:08:00+00:00',[self.entry(self.items['a'],'TOP',learn='新的理由'),self.entry(self.items['d']),self.entry(self.items['e'])],'abcde','2026-11-16T23:07:00+00:00')
        for r in (self.early,self.morning,self.late):fb.save_selection(self.data,{**r,'publication_key':r['selection_id']})
    def tearDown(self):self.tmp.cleanup()
    def keys(self,r):return [e['item_key'] for e in r['selection']['top']+r['selection']['additional']]
    def test_this_selection_keeps_its_picks_and_earlier_ones_follow_with_their_own_reasons(self):
        out=fb.served(self.data,self.late,list(self.items.values()),RF)
        self.assertEqual(self.keys(out),['a','d','e','b','c'])
        rows=out['selection']['top']+out['selection']['additional']
        self.assertEqual({e['item_key']:e.get('carried_from') for e in rows},{'a':None,'d':None,'e':None,'b':'early','c':'early'})
        early={e['item_key']:e for e in self.early['selection']['top']+self.early['selection']['additional']}
        self.assertTrue(all({k:v for k,v in e.items() if k!='carried_from'}==early[e['item_key']] for e in rows if e.get('carried_from')),'carried rows keep the earlier entry as it was')
        self.assertEqual(out['selection']['top'][0]['learn'],'新的理由','an item both selections picked shows this selection\'s reason')
        self.assertEqual(out['selection']['count'],5);self.assertEqual(out['carried_from'],['early'])
        self.assertEqual(self.keys(self.late),['a','d','e'],'the stored/passed record is not modified')
    def test_other_paris_day_a_dropped_pool_item_and_changed_content_are_not_carried(self):
        out=fb.served(self.data,self.late,[i for k,i in self.items.items() if k!='b'],RF)  # b left the library
        self.assertEqual(self.keys(out),['a','d','e','c'])
        late=self.record('late2','2026-11-16T23:09:00+00:00',[self.entry(self.items['d'])],'ad','2026-11-16T23:08:00+00:00')  # pool no longer holds b, c
        self.assertEqual(self.keys(fb.served(self.data,late,list(self.items.values()),RF)),['d','a'])
        changed={**self.items,'c':self.item('c',chars=3100)}
        self.assertEqual(self.keys(fb.served(self.data,self.late,list(changed.values()),RF)),['a','d','e','b'])
        self.assertNotIn('h',self.keys(fb.served(self.data,self.late,list(self.items.values()),RF)))
    def test_cap_bounds_each_selection_not_their_union_and_top_is_this_selections(self):
        cap=RF['rules']['target_max'];many={k:self.item(k) for k in 'abcdefghijklmnop'}
        early=self.record('early','2026-11-16T23:01:00+00:00',[self.entry(many[k],'TOP') for k in 'abcdefghijkl'],'abcdefghijkl','2026-11-16T23:00:00+00:00')
        late=self.record('late','2026-11-16T23:08:00+00:00',[self.entry(many['m'])],'abcdefghijklm','2026-11-16T23:07:00+00:00')
        self.tmp.cleanup();self.setUp();fb.save_selection(self.data,{**early,'publication_key':'early'})
        out=fb.served(self.data,late,list(many.values()),RF)
        self.assertEqual(self.keys(out),['m']+list('abcdefgijkl')+['h'],'nothing picked today is dropped to fit target_max (h was picked the Paris day before, so it goes last)');self.assertGreater(len(self.keys(out)),cap)
        self.assertEqual(out['selection']['top'],late['selection']['top'])
    def test_picks_recommended_on_an_earlier_day_go_after_new_ones(self):
        # 12-17 user decision A: an item picked on an earlier Paris day stays in the list but moves behind today's new picks
        nxt=self.record('next','2026-11-17T09:00:00+00:00',[self.entry(self.items['h'],'TOP'),self.entry(self.items['f'],'TOP'),self.entry(self.items['i'])],'fhi','2026-11-17T08:59:00+00:00')
        out=fb.served(self.data,nxt,list(self.items.values()),RF)
        self.assertEqual(self.keys(out),['f','i','h'])
        self.assertEqual([e['item_key'] for e in out['selection']['top']],['f'])
        h=out['selection']['additional'][-1]
        self.assertEqual((h['section'],h['role'],h['shown_before']),('ADDITIONAL','OTHER',True))
        self.assertEqual(self.keys(nxt),['h','f','i'],'the stored record is not modified')
        only_old=self.record('old','2026-11-17T09:00:00+00:00',[self.entry(self.items['h'],'TOP')],'h','2026-11-17T08:59:00+00:00')
        self.assertIs(fb.shown_before_last(self.data,only_old),only_old,'all picks already shown: order unchanged')
    def test_no_items_or_nothing_earlier_returns_the_record_unchanged(self):
        self.assertIs(fb.served(self.data,self.late,[],RF),self.late);self.assertIs(fb.served(self.data,self.morning,list(self.items.values()),RF),self.morning)


class CarryForwardTest(unittest.TestCase):
    """12-11 (user): nothing new to choose from -> the previous selection is kept and no model is called. SYNTHETIC items; pool() is stubbed."""
    def item(self,key,screening='初筛'):
        return {'_key':key,'kind':'article','title':'T '+key,'source':{'name':'S '+key,'system':'WeChatRSS','published_at':'2026-12-11T06:00:00+00:00'},'content':{'text':'字'*3000},'access':{'status':'full'},'_screening':{'priority':'READ','reason':screening,'attention_value':screening}}
    def setUp(self):
        import tempfile,shutil
        self.tmp=Path(tempfile.mkdtemp());self.data=self.tmp;self.real_pool=fb.pool;self.real_run=fb.run_model
        (self.data/'editorial/batches').mkdir(parents=True);(self.data/'research-focus').mkdir()
        shutil.copy(RF_FIXTURE,self.data/'research-focus/rf-synthetic.json')
        self.rf=research_focus.load(self.data);self.items=[self.item(k) for k in 'abcdef']
        self.calls=0
        def no_model(**k):self.calls+=1;raise AssertionError('model must not be called')
        fb.run_model=no_model
        fb.pool=lambda items,snap,events,as_of:sorted(self.items,key=lambda i:i['_key'])
        self.prev=self.previous('K1'*32,self.items)
    def tearDown(self):
        fb.pool=self.real_pool;fb.run_model=self.real_run;import shutil;shutil.rmtree(self.tmp,ignore_errors=True)
    def snapshot(self,key):
        (self.data/'editorial/batches'/f'brief-{key}.json').write_text(json.dumps({'input_key':key,'generated_at':'2026-12-12T00:17:00+00:00','inputs':[]}))
        return {'daily_brief':{'publication_key':key},'items':[],'events':[]}
    def previous(self,key,items,**over):
        as_of=datetime.datetime(2026,12,11,20,0,tzinfo=datetime.timezone.utc)
        from unittest.mock import patch
        with patch.object(fb,'pool',return_value=items):
            _,crd,_=fb.update_material(items,{},[],as_of,self.rf)
        pk=[crd[0]['item_key'],crd[1]['item_key']]
        def entry(k,section):return {'card':'x','item_key':k,'section':section,'role':'OTHER','basis':'GENERIC','quality':4,'learn':'l','focus_links':[],'facts':{},'fact_flags':[],'limitation_note':''}
        rec={'schema_version':fb.VERSION,'prompt_rev':fb.PROMPT_REV,'publication_key':key,'snapshot_generated_at':'2026-12-11T20:00:00+00:00','as_of':as_of.isoformat(),'rf_version':self.rf['rf_version'],'rf_sha256':self.rf['_sha256'],
             'origin':{'kind':'MODEL_RUN','note':'n'},'run':'r','usage':{'input_tokens':1},'pool':{'count':len(crd),'card_map':{c['card']:c['item_key'] for c in crd},'card_sha':fb.card_sha(crd),'prompt_sha256':'p'},
             'model_output':{'m':1},'selection':{'top':[entry(pk[0],'TOP')],'additional':[entry(pk[1],'ADDITIONAL')],'count':2,'rescues':0,'direction_counts':{},'log':[],'shortfall':''},
             'interest_signals_used':False,'generated_at':'2026-12-11T00:01:00+00:00','selection_id':'sel-'+key[:6]}
        rec.update(over)
        if over.get('nosha'):rec['pool'].pop('card_sha');rec.pop('nosha')
        fb.save_selection(self.data,rec);return rec
    def carry(self,key='K2'*32):return fb.carry_forward(state=self.snapshot(key),data=self.data)
    def test_aged_out_unpicked_item_carries_the_selection_without_a_model(self):
        self.items=[i for i in self.items if i['_key']!='f']
        rec=self.carry();key='K2'*32
        self.assertIsNotNone(rec);self.assertEqual(self.calls,0)
        self.assertEqual(rec['origin']['kind'],'CARRIED_FORWARD');self.assertEqual(rec['origin']['from_selection_id'],self.prev['selection_id'])
        self.assertEqual(rec['selection'],self.prev['selection']);self.assertEqual(rec['model_output'],self.prev['model_output'])
        self.assertEqual((rec['run'],rec['usage'],rec['publication_key'],rec['pool']['count']),(None,None,key,5))
        self.assertEqual(rec['pool']['carried_card_map'],self.prev['pool']['card_map'])
        self.assertTrue(fb.availability(self.data,key,rf_sha256=self.rf['_sha256'])['has_selection'])
        self.assertEqual(fb.records(self.data,key)[0]['selection_id'],rec['selection_id'])
        self.assertEqual(fb.served(self.data,rec,self.items,self.rf)['selection']['count'],2)
        # a carried record is itself a valid source for the next carry
        self.items=[i for i in self.items if i['_key']!='e'];self.assertEqual(self.carry('K3'*32)['origin']['from_selection_id'],rec['selection_id'])
    def test_a_new_item_goes_to_the_model_path(self):
        self.items.append(self.item('g'));self.assertIsNone(self.carry())
    def test_a_changed_card_goes_to_the_model_path(self):
        self.items[5]=self.item('f','另一个初筛');self.assertIsNone(self.carry())
    def test_a_picked_item_missing_from_the_pool_goes_to_the_model_path(self):
        self.items=[i for i in self.items if i['_key']!='a'];self.assertIsNone(self.carry())
    def test_previous_record_without_card_sha_is_not_reusable(self):
        import shutil;shutil.rmtree(fb.store(self.data)/'selections');self.previous('K1'*32,self.items,nosha=True);self.assertIsNone(self.carry())
    def test_a_different_research_focus_or_prompt_is_not_reusable(self):
        import shutil;shutil.rmtree(fb.store(self.data)/'selections');self.previous('K1'*32,self.items,rf_sha256='other');self.assertIsNone(self.carry())
        shutil.rmtree(fb.store(self.data)/'selections');self.previous('K1'*32,self.items,prompt_rev='old');self.assertIsNone(self.carry())
    def test_empty_pool_is_not_reusable(self):
        self.items=[];self.assertIsNone(self.carry())

if __name__=='__main__':unittest.main()


def test_podcast_description_limitation_distinguishes_transcript_presence():
    at=datetime.datetime(2026,12,14,tzinfo=datetime.timezone.utc)
    item={'_key':'test:episode','title':'测试节目','kind':'episode',
          'source':{'name':'测试来源','system':'test'},'content':{'text':'已有简介'}}
    no_transcript=fb.facts(item,at)
    partial=fb.facts({**item,'transcript':{'coverage':'PARTIAL'}},at)
    full=fb.facts({**item,'transcript':{'coverage':'FULL_ASR_UNREVIEWED'},
                  '_transcript_status':{'valid':True}},at)
    assert no_transcript['coverage']==partial['coverage']=='DESCRIPTION_ONLY'
    assert '未转录' in no_transcript['limitations'][0]
    assert partial['limitations'][0].startswith('依据节目简介')
    assert all('未转录' not in line for line in partial['limitations'])
    assert full['coverage']=='ASR_TRANSCRIPT_UNREVIEWED'


def test_lean_gate_checks_generic_backfill_and_rescue_but_exempts_podcast():
    facts = {**FACTS, 'C11': {**FACTS['C11'], 'description_chars': 200},
             'C01': {**FACTS['C01'], 'text_chars': 800}}
    output = {'generic_ranking': ['C01', 'C08'],
              'assessments': [a('C01', 4), a('C08', 5, ['Q1']), a('C11', 4)],
              'rescue_requests': [{'card': 'C08', 'target': 'Q1', 'justification': 'fixture'}]}
    selection = fb.select(output, facts, RF, min_article_chars=800)
    assert set(cards(selection)) == {'C01', 'C11'}
    assert actions(selection, 'SOURCE_TOO_SHORT') == ['C08']
    assert actions(selection, 'RESCUE_REFUSED') == ['C08']

    output.update(generic_ranking=['C01'], rescue_requests=[])
    selection = fb.select(output, facts, RF, min_article_chars=800)
    assert set(cards(selection)) == {'C01', 'C11'}


def test_lean_rescues_compete_by_priority_then_length():
    facts = {'C01': {**FACTS['C01'], 'text_chars': 20000},
             'C02': {**FACTS['C02'], 'text_chars': 1500},
             'C03': {**FACTS['C03'], 'text_chars': 5000}}
    output = {'generic_ranking': [], 'assessments': [a(c, 4, ['Q1']) for c in facts],
              'rescue_requests': [{'card': c, 'target': 'Q1', 'justification': 'fixture'} for c in facts]}
    rf = {**RF, 'rules': {**RF['rules'], 'max_focus_rescues': 1}}
    selection = fb.select(output, facts, rf, min_article_chars=800,
                          screening_priorities={'C01': 'SKIM', 'C02': 'READ', 'C03': 'READ'})
    assert actions(selection, 'ADD_RESCUE') == ['C03']


def test_saved_t10q_response_backfills_direction_starvation():
    # Saved AI response about public sources, with synthetic facts and Research Focus text.
    # This fixture is replay evidence for the selector, not accepted editorial evidence.
    saved = FIXTURES_ROOT / 'focus-t10q-round6-public-sources-response.json'
    if not saved.is_file():
        pytest.skip('saved model response is development evidence, not shipped in the release copy')
    response = json.loads(saved.read_text())
    source_groups = {
        'A': ('C18', 'C19'),
        'B': ('C26', 'C28', 'C33', 'C37', 'C45', 'C47'),
        'C': ('C51', 'C52'),
        'D': ('C50',),
        'E': ('C16',),
        'F': ('C54',),
    }
    facts = {card: fact(card, source, 'DESCRIPTION_ONLY' if card in ('C16', 'C54') else 'RSS_TEXT_SAVED')
             for source, group in source_groups.items() for card in group}
    facts['C45']['text_chars'] = 7066
    facts['C33']['text_chars'] = 4374
    rf = {**RF, 'rules': {**RF['rules'], 'max_per_question': 2, 'background_max': 1},
          'questions': [*RF['questions'], {**next(q for q in RF['questions'] if q['id'] == 'Q3b'), 'id': 'Q3'}]}
    priorities = dict.fromkeys(facts, 'READ')
    selection = fb.select(response, facts, rf, min_article_chars=800, screening_priorities=priorities)
    fb.check(selection, rf)
    assert selection['count'] == 8
    assert actions(selection, 'ADD_GENERIC') == ['C18', 'C47', 'C52']
    backfill = actions(selection, 'BACKFILL')
    # A READ research rescue (C45) comes before READ leftovers of the generic ranking.
    assert 'C45' in backfill and len(backfill) == 5
    assert backfill.index('C45') < min(backfill.index(c) for c in backfill if c in ('C51', 'C50', 'C26', 'C28'))


def test_full_selection_keeps_existing_picks_and_log():
    selection = fb.select(model(), FACTS, RF)
    assert selection['count'] == 8
    assert fb.select(model(), FACTS, RF, backfill_priorities={'C10': 'READ'}) == selection
    assert not actions(selection, 'BACKFILL')


def test_question_cap_backfill_still_checks_source_length_quality_and_transcribe_caps():
    facts = {
        'C01': fact('First generic', 'A'),
        'C02': fact('Same source', 'A'),
        'C03': fact('Existing podcast', 'B', 'DESCRIPTION_ONLY'),
        'C04': fact('Another podcast', 'C', 'DESCRIPTION_ONLY'),
        'C05': fact('Short article', 'D', chars=799),
        'C06': fact('Eligible article', 'E', chars=800),
        'C07': fact('Below minimum quality', 'F'),
        'C08': fact('Initially blocked only by question', 'G'),
        'C09': fact('Higher priority claims source', 'G'),
    }
    ranking = list(facts)
    response = {
        'generic_ranking': ranking,
        'assessments': [a(card, 2 if card == 'C07' else 4, ['Q7'] if card != 'C03' else [])
                        for card in ranking],
        'rescue_requests': [],
    }
    rf = {**RF, 'rules': {**RF['rules'], 'source_cap': 1, 'max_per_question': 1}}
    selection = fb.select(response, facts, rf, backfill_priorities={'C09': 'READ'})
    fb.check(selection, rf)
    assert set(cards(selection)) == {'C01', 'C03', 'C06', 'C09'}
    assert actions(selection, 'BACKFILL') == ['C09', 'C06']
    assert 'C08' in actions(selection, 'SOURCE_CAP')
    assert 'C05' in actions(selection, 'SOURCE_TOO_SHORT')


def test_build_record_records_excerpt_chars(monkeypatch):
    import update_preset
    as_of = datetime.datetime(2026, 12, 18, 8, 0, tzinfo=datetime.timezone.utc)
    item = {
        '_key': 'TEST:item1',
        'title': '测试文章',
        'source_name': '测试源',
        'kind': 'article',
        'published_at': '2026-12-18T06:00:00Z',
        'discovered_at': '2026-12-18T06:30:00Z',
        'source': {'record_id': 'rec-1', 'source_name': '测试源', 'published_at': '2026-12-18T06:00:00Z', 'captured_at': '2026-12-18T06:30:00Z'},
        'content': {'text': '正文内容' * 400},
        '_preview': {'priority': 'READ', 'quick_insight': '初筛要点', 'reason': '初筛理由'},
    }
    snap = {'input_key': 'snap-1', 'generated_at': as_of.isoformat(), 'inputs': [], 'items': [item['_key']], 'picks': []}
    model_out = {'generic_ranking': ['C01'], 'assessments': [a('C01', 4, ['QT1'])], 'rescue_requests': [], 'risks': ''}
    monkeypatch.setattr(update_preset, 'active', lambda: update_preset.PRESETS['lean-10'])
    rec_lean = fb.build_record(items=[item], snapshot=snap, events=[], rf=RF, model=model_out, as_of=as_of, origin={'kind': 'MODEL_RUN'})
    assert rec_lean['pool']['excerpt_chars'] == 0
    monkeypatch.setattr(update_preset, 'active', lambda: None)
    rec_default = fb.build_record(items=[item], snapshot=snap, events=[], rf=RF, model=model_out, as_of=as_of, origin={'kind': 'MODEL_RUN'})
    assert rec_default['pool']['excerpt_chars'] == 600
