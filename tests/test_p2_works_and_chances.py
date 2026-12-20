import json
from pathlib import Path
import pytest
import youdianyisi_net as net
import youdianyisi_net2 as net2
import youdianyisi_store as st
from net_opportunities import declined, reconstruct
from net_works import identities
from test_youdianyisi import seeded_net, three_new_cards, FakeNet


def put(root,folder,iid,system,rec,**kw):
    p=root/'imports'/folder/(iid+'--v1.json');p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps({'id':iid,'source':{'system':system,'record_id':rec},'kind':folder,**kw}))
    return system+':'+iid

def test_work_aliases_preserve_reader_keys_and_do_not_use_titles(tmp_path):
    a=put(tmp_path,'book','one','book','1',book={'work_id':'work'});b=put(tmp_path,'book','two','book','2',book={'work_id':'work'})
    c=put(tmp_path,'wechat','a','WeChatRSS','wechat:G:3:1');d=put(tmp_path,'wechat','b','WeChatRSS','wechat:G:3:1')
    e=put(tmp_path,'wechat','c','WeChatRSS','wechat:G:3:2')
    assert len(identities(tmp_path,[a,b,c,d,e]))==3
    rows=[{'pid':str(i),'key':k,'domain':str(i%2),'origin':'GENERATED','condition':'x','text':'x','quote':'x','title':'same','role':'例证'} for i,k in enumerate([a,b,c,d])]
    m={'mid':'M01','members':rows,'specific':True,'kind':'其他','question':'q','sentence':'s','predicts':'p','distinguishing':'d'}
    assert not net.qualify(m,tmp_path) and net.qualify({**m,'members':rows+[dict(rows[-1],key=e)]},tmp_path)
    st.write_json(net.net_path(tmp_path),{'mechanisms':[m],'pool_pids':{}})
    v=net.net_view(tmp_path);assert v['growing'][0]['n_sources']==2
    v=net2.net2_view(tmp_path);assert v['questions'][0]['qualification_works']==2 and v['questions'][0]['status']=='candidate'
    assert len(v['articles'])==4 and v['counts']['articles']==2


def test_tracking_parameters_not_the_story_id(tmp_path):
    base = tmp_path/'imports'/'podcast';base.mkdir(parents=True)
    for n, tail in enumerate(['id=1&utm_source=a','id=1&utm_source=b','id=2&utm_source=a']):
        (base/f'p{n}.json').write_text(json.dumps({'id':f'p{n}','kind':'episode',
            'source':{'system':'PublisherRSS','url':'https://example.test/episodes?'+tail,'record_id':str(n)}}))
    assert len(identities(tmp_path,['PublisherRSS:p0','PublisherRSS:p1','PublisherRSS:p2']))==2


def test_new_rejected_not_silence_and_no_debit_if_incomplete(tmp_path):
    seeded_net(tmp_path);three_new_cards(tmp_path)
    net.attach(tmp_path,call=FakeNet([0,1],unfit={'P008'}))
    p=net.load(tmp_path)['pool_pids'];assert p['P008']['tries']==1 and p['P007'].get('tries',0)==0 and p['P005'].get('tries',0)==0
    before=net.net_path(tmp_path).read_bytes()
    net.attach(tmp_path,call=FakeNet([],fail='attach'),pool_only=True)
    assert before==net.net_path(tmp_path).read_bytes()

def test_offered_but_unmentioned_rotates_without_burning(tmp_path):
    seeded_net(tmp_path); f=FakeNet([])
    for _ in range(3): net.attach(tmp_path,call=f,pool_only=True,pool_limit=1)
    p=net.load(tmp_path)['pool_pids']
    assert {p[k]['last_offer_seq'] for k in ('P004','P005','P006')}=={1,2,3}
    assert not any(p[k].get('tries') for k in ('P004','P005','P006'))


def record(added=(),blocked=(),status='DONE'):
    return {'offered_pool':['P1','P2','P3','P4','P5','P6'],'new_points':{},'result':{'status':status,'added':[{'pid':p} for p in added],
      'rejected':[{'mid':'M1','pid':p,'why':'用户拿掉过这条连接'} for p in blocked]},'proposals':{'M1':[{'pid':p} for p in ['P1','P2','P3','P4']]},
      'check':{'members':[{'mid':'M1','pid':p,'support':'作者解释','fits':False} for p in ['P1','P2','P3','P5']]}}

def test_rejection_requires_explicit_evidence_not_pool_or_missing_verdict():
    r=record(added=['P2'],blocked=['P3'])
    assert declined(r)=={'P1'}  # P4 missing verdict, P5 hallucinated, P6 silence
    assert declined({**r,'check':'cap'})==set()
    assert declined(record(status='FAILED'))==set()
    pool={p:{'tries':3} for p in ['P1','P2','P3','P4','P5','P6','P9']}
    pool['P4']['retired']=True;pool['P5']['member']=True
    c,u=reconstruct(pool,[r,r,r]);assert set(c)=={'P3','P6'} and c['P6']['to']==0 and u['P9']==3
    assert 'P1' not in c  # three actual declines

def test_edge_only_veto_survives_projection_and_does_not_remove_other_question():
    e={'pid':'P001','key':'s','domain':'D'}; p={'P001':{'key':'s'}}
    raw={'pool_pids':p,'mechanisms':[
        {'mid':'M01','members':[e,{**e,'removed_by_user':True}]},
        {'mid':'M02','members':[e]}]}
    live=net.current_membership(raw)
    assert live['pool_pids']['P001']['blocked']==['M01'] and 'blocked' not in p['P001']
    again=net.current_membership(live)
    assert not again['mechanisms'][0]['members'] and again['mechanisms'][1]['members']==[e]
