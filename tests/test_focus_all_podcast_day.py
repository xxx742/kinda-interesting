"""Rule B (user decision 2026-12-18): a pool made only of description-only podcasts lifts the transcribe-first cap
to target_max; one article or transcribed item in the pool keeps the normal cap. Synthetic data, no model call."""
import datetime,json
import focus_brief as fb
import research_focus
from paths import FIXTURES_ROOT

RF={**research_focus.validate(json.loads((FIXTURES_ROOT/'rf-synthetic.json').read_text())),'_sha256':'test'}

def fact(title,source,coverage='DESCRIPTION_ONLY'):
    f={'item_key':'TEST:'+title,'title':title,'source_name':source,'kind':'episode' if coverage=='DESCRIPTION_ONLY' else 'article','coverage':coverage,'limitations':[]}
    if coverage!='DESCRIPTION_ONLY':f['text_chars']=5000
    return f

def a(card,quality):
    return {'card':card,'quality':quality,'learn':'TEST_ONLY','focus_links':[],'new_lead':'','suggested_role':'TRANSCRIBE_FIRST',
            'deep_ready':'AFTER_TRANSCRIPT','deep_ready_reason':'TEST_ONLY','limitation_note':'TEST_ONLY'}

PODS={f'C{i:02d}':fact(f'节目{i}',src) for i,src in enumerate(['甲','甲','甲','甲','乙','乙','乙','丙','丙','丙'],1)}
MODEL={'generic_ranking':['C01','C02','C03','C04','C05','C06','C07','C08'],'rescue_requests':[],'risks':'',
       'assessments':[a(c,4 if c<'C06' else 3) for c in ['C01','C02','C03','C04','C05','C06','C07','C08']]+[a('C09',2)]}

def picks(sel):return [r['card'] for r in sel['top']+sel['additional']]

def test_all_description_only_pool_fills_the_target_within_source_and_quality_rules():
    sel=fb.select(MODEL,PODS,RF);fb.check(sel,RF)
    assert sel['count']==7 and sel['shortfall']==''  # 甲 capped at 3 (C04 refused), C09 below quality
    assert 'C04' not in picks(sel) and 'C09' not in picks(sel)
    assert sel['transcribe_cap']==RF['rules']['target_max']
    assert all(r['role']=='TRANSCRIBE_FIRST' and r['deep_ready']=='AFTER_TRANSCRIPT' for r in sel['additional']) and sel['top']==[]
    assert any(x['action']=='TRANSCRIBE_CAP_RELAXED' for x in sel['log'])

def test_one_article_in_the_pool_keeps_the_one_place_cap():
    facts={**PODS,'C10':fact('一篇文章','丁','RSS_TEXT_SAVED')}
    sel=fb.select(MODEL,facts,RF);fb.check(sel,RF)
    assert sum(r['facts']['coverage']=='DESCRIPTION_ONLY' for r in sel['top']+sel['additional'])==RF['rules']['transcribe_first_max']
    assert sel['transcribe_cap']==RF['rules']['transcribe_first_max']
    assert not any(x['action']=='TRANSCRIBE_CAP_RELAXED' for x in sel['log'])

def test_check_rejects_a_relaxed_cap_on_a_mixed_selection():
    facts={**PODS,'C10':fact('一篇文章','丁','RSS_TEXT_SAVED')}
    m={**MODEL,'generic_ranking':['C10',*MODEL['generic_ranking']],'assessments':[*MODEL['assessments'],{**a('C10',4),'suggested_role':'PRIORITY','deep_ready':'YES'}]}
    sel=fb.select(m,facts,RF);sel['transcribe_cap']=RF['rules']['target_max']
    try:fb.check(sel,RF)
    except AssertionError:return
    raise AssertionError('a mixed selection may not claim the relaxed cap')

def test_prompt_asks_for_every_ranked_podcast_only_on_an_all_podcast_day():
    rows=lambda cov:[{'card':'C01','FACTS':{'title':'t','source_name':'s','kind':'episode','published_at':'2026-12-18','coverage':cov,'limitations':[]},'AI_SCREENING':'','EXCERPT':''}]
    now=datetime.datetime(2026,12,18,tzinfo=datetime.timezone.utc)
    assert '本次候选全部是仅有简介的播客' in fb.prompt(rows('DESCRIPTION_ONLY'),RF,now)
    mixed=fb.prompt(rows('DESCRIPTION_ONLY')+[{**rows('RSS_TEXT_SAVED')[0],'card':'C02'}],RF,now)
    assert '本次候选全部是仅有简介的播客' not in mixed and '最值得的 1–2 条' in mixed
