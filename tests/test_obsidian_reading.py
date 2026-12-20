"""Synthetic, disposable records; never user knowledge."""
import copy,json,re
import pytest
from pathlib import Path
import knowledge_publisher as kp
import obsidian_reading as reading

def make_store(root,count=2):
    data=root/'private-data';ids=[]
    for n in range(count):
        raw=f'TEST_ONLY observation {n}.\n\nSecond observation {n}.'
        split=raw.index('\n\n')
        source={'schema_version':'1.0','id':f'synthetic-{n}','kind':'article','title':f'TEST_ONLY Source {n}','source':{'system':'Synthetic','name':'TEST_ONLY','record_id':f'test-{n}','url':'https://example.org','published_at':None},'content':{'text':raw,'sha256':kp.sha(raw)},'evidence':[{'id':'p0','kind':'text','content_sha256':kp.sha(raw),'locator':{'start':0,'end':split}},{'id':'p1','kind':'text','content_sha256':kp.sha(raw),'locator':{'start':split+2,'end':len(raw)}}],'processing':{'is_fixture':True},'candidates':[]}
        f={'status':'PROPOSED','name':f'TEST_ONLY Framework {n}','decision_question':f'Decision question {n}?','novelty_delta':'Unverified decision abstraction.','dimensions':[{'name':'Risk','diagnostic_question':'How much risk?','why_choice_changes':'Higher risk needs review.'}],'relations':[{'from_dimension':'Risk','to_dimension':'Control','mechanism':'Risk requires control.','assumptions':'Control works.'}],'choices':{'a':'Self service','b':'Central control','choose_a_when':'Low risk','choose_b_when':'High risk'},'signals':[{'observe':'Failure count','supports':'Control','refutes':'No failures'}],'boundary':'Conditional fixture only.'}
        atom={'text':'Direct source observation.','support_status':'SOURCE-SUPPORTED','evidence':[{'id':'p0','quote':raw[:split]}]}
        a={'analysis_id':kp.sha('TEST_ONLY analysis '+str(n)),'schema_version':'argument-v2','source_id':f'test-{n}','content_sha256':kp.sha(raw),'text':f'Unique analysis central claim {n}.','core_question':'Analysis question?','observations':[atom],'steps':[{'parts':[atom,{'text':'AI inference only.','support_status':'AI-INFERRED','evidence':[]}]}],'key_assumptions':[{'text':'Assumption.','support_status':'UNVERIFIED','evidence':[]}],'competing_explanations':[{'parts':[{'text':'Rival explanation.'}],'different_prediction':'A different prediction.','evidence_needed':'Operating data.','judgment':'Unknown.'}],'reversal_conditions':[{'text':'Withdraw when evidence contradicts.'}],'transferable_framework':f,'boundary':'Fixture only.'}
        fid=kp.objhash([a['analysis_id'],f]);saved={'schema_version':'saved-analysis-v1','status':'SAVED','user_confirmed':False,'saved_at':'2026-10-18','item':f'Synthetic:synthetic-{n}','source_revision':kp.objhash(source),'source_snapshot':source,'analysis':a,'analysis_sha256':kp.objhash(a)}
        fw={'schema_version':'saved-framework-v1','framework_id':fid,'parent_analysis_id':a['analysis_id'],'parent_analysis':a,'framework':f,'framework_sha256':kp.objhash(f),'source_snapshot':source,'item':saved['item'],'status':'SAVED','user_confirmed':False,'saved_at':'2026-10-18'}
        for rel,value in [(f'imports/wechat/synthetic-{n}--original.json',source),(f"workspace/saved-analyses/{a['analysis_id']}.json",saved),(f'workspace/saved-frameworks/{fid}.json',fw)]:
            p=data/rel;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(value))
        ids.append(fid)
    return data,sorted(ids)

@pytest.fixture
def records(tmp_path):
    data,ids=make_store(tmp_path);return kp.verify_bundle(data,ids[0])

def test_reading_objects_are_distinct(records):
    f,a,s=records;paths={'Framework':'Library/Framework.md','Analysis':'Library/Analysis.md','Source':'Library/Source.md'}
    fw=reading.framework(f,paths,'_system/audit/f.json');an=reading.analysis(a,paths,'_system/audit/a.json')
    assert a['analysis']['text'] not in fw
    assert f['framework']['choices']['a'] not in an
    assert '## 决策维度' in fw and '| Risk |' in fw
    assert '**A · Self service**' in fw
    assert '## AI 推断与关键假设' in an and 'Rival explanation.' in an
    assert 'Withdraw when evidence contradicts.' in an
    assert an.count('#^pi-evidence-')<=6
    assert f['framework_id'] not in fw and a['analysis']['analysis_id'] not in an

def test_source_appears_exactly_once_with_anchors(records):
    s=records[2];body=reading.source(s,'audit.json').split('## 原始正文\n\n')[1].split('\n\n\n> [!info]')[0]
    for e in s['evidence']:
        loc=e['locator'];assert body.count(reading.text(s['content']['text'][loc['start']:loc['end']]))==1
        assert '^pi-evidence-'+e['id'] in body
    assert 'SHA256' not in body

def test_untrusted_syntax_cannot_create_edges_or_html(records):
    malicious='[[fake]] ![[embed]] [x](javascript:alert(1)) <script>x</script> **raw** ^pi-evidence-p0'
    safe=reading.text(malicious)
    assert '[[' not in safe and '<script' not in safe and 'javascript:' not in safe
    assert '**raw**' not in safe

def test_view_original_keeps_a_safe_complete_destination():
    url = 'https://example.org/a(b)?id=0123456789abcdef&v=%20#location'
    assert reading.view_original(url) == '[查看原文](https://example.org/a%28b%29?id=0123456789abcdef&v=%20#location)'
    assert reading.view_original('javascript:alert(1)') == ''
    assert reading.view_original('https://user:password@example.org') == ''

def test_overlap_is_refused(records):
    s=copy.deepcopy(records[2]);s['evidence'][1]['locator']['start']=0
    with pytest.raises(ValueError,match='Overlapping'):reading.source(s,'audit.json')

def test_framework_boundaries_signals_preserved(records):
    f=records[0];body=reading.framework(f,{'Analysis':'A.md','Source':'S.md'},'audit.json')
    assert f['framework']['boundary'] in body
    assert 'No failures' in body and 'Unverified decision abstraction.' in body


def test_source_thesis_and_step_assumptions_are_not_lost(records):
    f,a,s=copy.deepcopy(records);a['analysis']['source_thesis']='An attributed source claim.';a['analysis']['steps'][0]['assumptions']=[{'text':'Step-specific critical assumption.'}]
    body=reading.analysis(a,{'Framework':'F.md','Source':'S.md'},'audit.json')
    assert 'An attributed source claim.' in body and 'Step-specific critical assumption.' in body


def test_properties_unicode_and_untrusted_wikilinks():
    title='[数字生命卡兹克] Unicode: [[Fake]]'
    front=reading.meta('source',title)
    value=json.loads(re.search(r'^title: (.+)$',front,re.M)[1])
    assert value=='[数字生命卡兹克] Unicode: ［［Fake］］'
    assert '&#' not in front and '\\[' not in front
    assert '[[' not in front

def test_source_inline_anchors_roundtrip(records):
    s=records[2];body=reading.source(s,'audit.json').split('## 原始正文\n\n')[1].split('\n\n\n> [!info]')[0]
    assert not re.search(r'(?m)^\^pi-evidence-',body)
    restored=re.sub(r' \^pi-evidence-[A-Za-z0-9-]+\n\n','',body)
    assert restored==reading.text(s['content']['text'])


def test_reading_identity_entities_and_safe_punctuation(records):
    f,a,s=records
    assert reading.text('增长 37% [观察]')==r'增长 37% \[观察\]'
    assert reading.text('37&#37; &#91;观察&#93;')==r'37% \[观察\]'
    hostile=reading.text('&#60;script&#62; [[X]] javascript:alert(1)')
    assert '<script' not in hostile and '[[' not in hostile and 'javascript:' not in hostile
    body=reading.analysis(a,{'Framework':'F.md','Source':'S.md'},'audit.json')
    assert '# '+reading.text(s['title']) in body and '## 为什么提出这个框架？' in body
    assert '**来源：**' in body and '**平台：**' in body and '**状态：**' in body
