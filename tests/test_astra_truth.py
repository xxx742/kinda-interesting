"""Offline state regressions. The injected capture returns a canned empty response; it is not a provider."""
import reading_record_live as L
import youdianyisi_cards as cards
import youdianyisi_dutou as yd
import youdianyisi_net as net
import youdianyisi_net2 as n2
import youdianyisi_store as st
from test_youdianyisi import put_card
from test_youdianyisi_net2 import member, mech, write, by_mid, A, link


def test_long_document_is_limited_before_guard_without_changing_cap_or_call_count(tmp_path):
    tail = '长正文' * 7000
    item = dict(_key='a', title='独立样本', kind='article', content={'text':'原文如下。\n'+tail+'\n文末。'})
    calls = []
    def capture(root, source, stage, prompt, schema, **kw):
        calls.append((stage, prompt))
        return {'docs': [{'doc_id':'D1','points':[], 'none_reason':'fixture'}]}, 'fixture'
    options = dict(model='fixture', min_chars=0, loader=lambda root, key:item, call=capture)
    assert cards.generate(tmp_path,['a'],**options)['skipped'][0]['why'] == '制卡输入过长'
    assert not calls
    assert cards.generate(tmp_path,['a'],input_limit=2500,cap=0,**options)['reason'] == 'cap'
    assert not calls
    assert cards.generate(tmp_path,['a'],input_limit=2500,cap=100000,**options)['done']==['a']
    assert [stage for stage,_ in calls] == ['points']
    assert tail not in calls[0][1] and '文末。' in calls[0][1]


def test_active_edges_win_and_a_rejection_only_blocks_its_pair(tmp_path):
    a,b,c=member('P1','x'),member('P2','y'),member('P3','z')
    write(tmp_path,[mech('M01',[a,b,c,b,{**a,'pid':'P4','removed_by_user':True}]),mech('M02',[a])],pool_extra={
        'P1':{**a,'member':False,'blocked':['M01']}, 'P9':{'key':'not-linked','member':True,'blocked':['M01']}})
    raw=net.net_path(tmp_path).read_bytes()
    n=net.load(tmp_path);q=by_mid(n2.net2_view(tmp_path))
    assert [m['pid'] for m in n['mechanisms'][0]['members']]==['P2','P3']
    assert not q['M01']['qualified'] and q['M01']['status']=='candidate'
    assert n['pool_pids']['P1']['member'] and n['pool_pids']['P1']['blocked']==['M01']
    assert not n['pool_pids']['P9']['member'] and net.retry_state(n['pool_pids']['P9'])=='eligible'
    assert yd.counts(tmp_path,'x')['attached']==1 and yd.counts(tmp_path,'not-linked')['attached']==0
    assert net.net_path(tmp_path).read_bytes()==raw


def test_core_uses_distinct_answers_and_not_source_read_elsewhere(tmp_path):
    a,b,c=member('P1','x'),member('P2','y'),member('P3','z')
    write(tmp_path,[mech('M01',[a,b,c]),mech('M02',[a,b,c])],integrate={
      'items':{'A0':A('A0','x')},'links':[link('A0','M01','实例')], 'relations':[]})
    def rec(k,rows):
        st.write_json(L.record_path(tmp_path,k),{'key':k,'up':rows})
    def answer(mid,verified=None):
        return {'qid':mid,'answer':{'text':'一道回答'},'verified':verified}
    rec('x',[answer('M02'),answer('M02')]); rec('y',[answer('M01',{'answers':False})]);rec('z',[answer('M01')])
    q=by_mid(n2.net2_view(tmp_path))
    assert q['M01']['criteria']['read_source_articles']==3
    assert q['M01']['criteria']['deep_dive_articles']==1 and not q['M01']['criteria']['deep_dive']
    assert q['M02']['criteria']['deep_dive_articles']==1
    rec('y',[answer('M01',{'answers':True})])
    assert by_mid(n2.net2_view(tmp_path))['M01']['criteria']['deep_dive']


def test_quoted_record_solution_is_a_pointer_not_a_vote(tmp_path):
    write(tmp_path,[mech('M01',[member('1','a'),member('2','b'),member('3','c')])])
    def row(q='M01',quote='原文',pid='P1'):
        return {'qid':q,'solution':'从原文推得的解法','quotes':[{'quote':quote,'paragraph_id':pid}]}
    r={'key':'source','title':'本篇','generated_at':'t0','paragraphs':{'P1':'这一段原文。'},
       'solutions':[row(),row(quote='不存在'),row(q='D1'),row(pid='P99'),row(quote='')]}
    st.write_json(L.record_path(tmp_path,'source'),r)
    v=n2.net2_view(tmp_path);q=by_mid(v)['M01']
    assert [(s['article'],s['index'],s['verified']) for s in q['record_solutions']]==[('source',0,False)]
    assert q['record_solutions'][0]['quotes'][0]['quote']=='原文'
    assert v['counts']['materials']['solution']==0 and q['links']==0 and not q['criteria']['solution_or_counterexample']
    assert q['total']==3 and q['status']=='established'
    r['revision']={'status':'DEFERRED_TRIAL'};st.write_json(L.record_path(tmp_path,'source'),r)
    assert not by_mid(n2.net2_view(tmp_path))['M01']['record_solutions']


def test_receipts_separate_added_reused_and_unrelated_edges(tmp_path):
    put_card(tmp_path,'src',[('已有','有意思',True)])
    a=member('P1','src')
    write(tmp_path,[mech('M01',[a])])
    before=yd.snapshot(tmp_path,'src')
    b=member('P2','src')
    write(tmp_path,[mech('M01',[a,b]),mech('M02',[a])])
    out=yd.receipt(tmp_path,'src',before,'reading',{'attach':{'added':[{'mid':'M01','pid':'P2'}]}})
    assert (out['points'],out['new_points'],out['reused_points'])==(1,0,1)
    assert (out['attached'],out['new_attached'],out['reused_attached'])==(3,1,1)
    st.write_json(yd.status_path(tmp_path),{'src':{'state':'DONE','points':99,'attached':99}})
    old=yd.public(tmp_path,'src')
    assert not old['delta_known'] and 'new_points' not in old and (old['points'],old['attached'])==(1,3)


def test_retry_limit_is_not_a_future_promise_and_uses_directory_denominator(tmp_path):
    a=member('P1','x')
    write(tmp_path,[mech('M01',[a])],pool_extra={
       '2':{'key':'x','sid':'x-1','tries':3},'3':{'key':'x','sid':'x-2','tries':2},
       '4':{'key':'y','tries':3,'retired':True},'5':{'key':'x','sid':'hidden','tries':4}},
       cards={'x':['有意思','有意思']})
    v=n2.net2_view(tmp_path)
    assert v['pool_retry']=={'eligible':1,'exhausted':1,'retired':1}
    assert v['pool_unattached']==sum(v['pool_retry'].values())==3
    assert v['by_source']['x']['pool_stopped']=={'x-1':'exhausted'}


def test_restoring_visibility_of_an_old_point_is_not_a_new_point(tmp_path):
    put_card(tmp_path,'src',[('旧点','不要',True)])
    before=yd.snapshot(tmp_path,'src',include_hidden=True)
    assert yd.counts(tmp_path,'src')['points']==0
    e=member('P1','src')
    raw=st.read_json(cards.card_path(tmp_path,'src'))['points'][0]
    write(tmp_path,[mech('M01',[e])],pool_extra={'P1':{**e,'member':True,'sid':raw['sid']}})
    out=yd.receipt(tmp_path,'src',before,'reading',{'attach':{'added':[{'mid':'M01','pid':'P1'}]}})
    assert (out['new_points'],out['reused_points'],out['new_attached'],out['reused_attached'])==(0,1,1,0)
