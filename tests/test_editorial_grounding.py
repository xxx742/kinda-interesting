"""TEST_ONLY synthetic identity/evidence regressions; semantic review is explicit."""
import copy,json
from pathlib import Path
from unittest.mock import patch
import pytest
import editorial as ed
from daily_brief import build

@pytest.fixture
def pair():
 result=[]
 for n,text in enumerate(['TEST_ONLY A: client support costs can make a large contract unprofitable.','TEST_ONLY B: Agent reliability requires capability tests and user trials.']):
  h=ed.hashlib.sha256(text.encode()).hexdigest();ev={'id':'p0','kind':'text','content_sha256':h,'locator':{'start':0,'end':len(text)}}
  i={'id':str(n),'_key':'TEST_ONLY:'+str(n),'_revision':'rev-'+str(n),'title':'TEST_ONLY '+str(n),'kind':'article','source':{'record_id':str(n),'system':'TEST_ONLY','name':'TEST_ONLY','published_at':'2026-10-19T06:00:00+00:00'},'content':{'text':text,'sha256':h},'evidence':[ev]}
  i['_quick']={'status':'SUCCESS','record_id':str(n),'content_sha256':h,'quick_insight':text,'evidence':[ev]};result.append(i)
 return result

def pick(row,mode='SOURCE-GROUNDED'):
 return {**{k:row[k] for k in (*ed.BINDING,'record_id')},'reason':row['quick'],'source_basis':row['evidence'][0]['quote'],'source_evidence':row['evidence'],'grounding':mode,'inference_bridge':'Original contract costs map to Agent service costs; profitability requires costing support, conditional on comparable service obligations.' if mode!='SOURCE-GROUNDED' else '', 'media_basis':'TEXT_ONLY','boundary':'TEST_ONLY source claims, external facts unverified.','theme':'TEST_ONLY','comparison':'TEST_ONLY comparison only.'}

def batch(items):
 rows=ed.payload(items)
 return {'schema_version':ed.VERSION,'input_key':ed.input_key(rows),'inputs':rows,'status':'CANDIDATE','generated_at':'2026-10-19T07:00:00+00:00','picks':[pick(r) for r in rows]}

def audit(root,b,items):
 rows={r['item_key']:r for r in ed.payload(items)}
 a={'schema_version':'editorial-grounding-audit-v1','batch_sha256':ed.digest(b),'picks':[]}
 for p in b['picks']:
  a['picks'].append({**{k:rows[p['item_key']][k] for k in ed.BINDING},'pick_sha256':ed.digest(p),'classification':p['grounding'],'review_method':'direct-source-evidence','reviewer':'TEST_ONLY manual fixture','rationale':'TEST_ONLY exact source evidence and reasoning independently checked in fixture.'})
 target=ed.assessment_path(root,b);target.parent.mkdir(parents=True,exist_ok=True);target.write_text(json.dumps(a));return target

def test_missing_semantic_review_never_promoted(pair,tmp_path):
 b=batch(pair);out=ed.effective(b,pair,tmp_path)
 assert not out['picks'] and all(x['status']=='NEEDS_REVIEW' for x in out['grounding_issues'])

def test_swap_whole_recommendations_rejected(pair):
 rows=ed.payload(pair)
 with pytest.raises(ValueError,match='version mismatch'):ed.validate_pick(pick(rows[1]),rows[0])
 p=pick(rows[0]);p['source_evidence']=rows[1]['evidence']
 with pytest.raises(ValueError,match='quote mismatch'):ed.validate_pick(p,rows[0])

def test_swap_reason_only_invalidates_prior_review(pair,tmp_path):
 b=batch(pair);audit(tmp_path,b,pair);b['picks'][0]['reason'],b['picks'][1]['reason']=b['picks'][1]['reason'],b['picks'][0]['reason']
 assert not ed.effective(b,pair,tmp_path)['picks']

@pytest.mark.parametrize('field',['source_revision','content_sha256','quick_version','item_key'])
def test_mismatched_versions_do_not_pass(pair,field):
 row=ed.payload(pair)[0];p=pick(row);p[field]='WRONG'
 with pytest.raises(ValueError,match='version mismatch'):ed.validate_pick(p,row)

def test_quick_wrong_source_and_locator_are_refused(pair):
 i=pair[0];i['_quick']=pair[1]['_quick'];assert ed.payload([i])==[]
 i=pair[1];i['_quick']=copy.deepcopy(i['_quick']);i['_quick']['evidence'][0]['locator']['end']=1
 assert ed.payload([i])==[]

def test_quick_stale_revision_is_refused(pair):
 pair[0]['_quick']['source_revision']='stale';assert ed.payload([pair[0]])==[]

def test_fact_not_in_source_with_valid_quote_is_never_auto_approved(pair,tmp_path):
 b=batch(pair);b['picks'][0]['reason']='TEST_ONLY fabricated: profits doubled after a signed exclusive contract.'
 assert not ed.effective(b,pair,tmp_path)['picks'] # Exact quotation alone cannot prove a claim.

def test_image_claim_cannot_use_unread_image(pair):
 row=ed.payload(pair)[0];p=pick(row);p['media_basis']='IMAGE_INTERPRETED'
 with pytest.raises(ValueError,match='image'):ed.validate_pick(p,row)

def test_explicit_business_to_agent_transfer_is_allowed_without_keyword_ban(pair,tmp_path):
 b=batch(pair);b['picks'][0]=pick(b['inputs'][0],'EXPLICIT CROSS-DOMAIN INFERENCE');b['picks'][0]['reason']='AI inference: Agent businesses also need to cost continuing customer support.'
 audit(tmp_path,b,pair);out=ed.effective(b,pair,tmp_path)
 assert len(out['picks'])==2 and 'Agent' in out['picks'][0]['reason']
 b['picks'][0]['inference_bridge']=''
 with pytest.raises(ValueError,match='bridge'):ed.validate_pick(b['picks'][0],b['inputs'][0])

def test_stale_audit_and_current_daily_binding(pair,tmp_path):
 b=batch(pair);audit(tmp_path,b,pair);out=ed.effective(b,pair,tmp_path)
 from datetime import datetime,timezone
 now=datetime(2026,10,19,8,tzinfo=timezone.utc)
 assert len(build(pair,out,now=now)['picks'])==2
 pair[0]['_revision']='metadata-revised'
 assert len(ed.effective(b,pair,tmp_path)['picks'])==1
 assert len(build(pair,out,now=now)['picks'])==1

def test_legacy_wrong_item_audit_hides_reason_without_mutation(pair,tmp_path):
 b=batch(pair);b['schema_version']='editorial-v1.3-policy-caps';old=copy.deepcopy(b);p=b['picks'][0];a={'schema_version':'editorial-grounding-audit-v1','batch_sha256':ed.digest(b),'picks':[{'pick_sha256':ed.digest(p),'classification':'WRONG-ITEM'}]}
 target=ed.assessment_path(tmp_path,b);target.parent.mkdir(parents=True);target.write_text(json.dumps(a))
 out=ed.effective(b,pair,tmp_path);assert not out['picks'];assert out['grounding_issues'][0]['status']=='INVALID';assert b==old

def test_generation_requires_binding_and_preserves_cached_history(pair,tmp_path):
 rows=ed.payload(pair);output={'picks':[pick(rows[0])],'batch_judgment':'TEST_ONLY','why_not_latest_only':'TEST_ONLY'}
 with patch('editorial.invoke',return_value=output):b=ed.generate(pair,{'model':'TEST_ONLY','effort':'medium'},tmp_path)
 p=next((tmp_path/'editorial/batches').glob('*.json'));before=p.read_bytes()
 with patch('editorial.invoke',side_effect=AssertionError('No model for cache')):assert ed.generate(pair,{'model':'TEST_ONLY','effort':'medium'},tmp_path)==b
 assert p.read_bytes()==before
 b['inputs'][0]['quick_version']='stale';p.write_text(json.dumps(b))
 with pytest.raises(ValueError,match='cache binding'):ed.generate(pair,{'model':'TEST_ONLY','effort':'medium'},tmp_path)


def test_image_assertion_under_text_only_still_needs_semantic_review(pair,tmp_path):
 b=batch(pair);b['picks'][0]['reason']='TEST_ONLY the unread chart proves market share rose to 75%.'
 assert not ed.effective(b,pair,tmp_path)['picks']


def test_ambiguous_record_id_across_namespaces_is_refused_before_model(pair,tmp_path):
 pair[1]['source']['record_id']=pair[0]['source']['record_id'];pair[1]['_quick']['record_id']=pair[0]['source']['record_id']
 with patch('editorial.invoke',side_effect=AssertionError('Must reject before model')):
  with pytest.raises(ValueError,match='unambiguous'):ed.generate(pair,{'model':'TEST_ONLY','effort':'medium'},tmp_path)


def test_malformed_quick_is_rejected_without_page_failure(pair):
 pair[0]['_quick']['evidence']=['not an evidence object']
 assert ed.payload([pair[0]])==[]
