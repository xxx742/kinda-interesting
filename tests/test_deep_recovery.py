"""Synthetic unit outputs test the actual runtime gate; never recommendation evidence."""
import copy, hashlib, json, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
import insight_runtime as rt
from argument_contract import validate, reanchor_exact_quotes, correct_reviewed_quotes

class DeepRecoveryTest(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name);self.override=patch.object(rt,'DATA',self.root);self.override.start()
  frozen=self.root/'insight-thinking-pilot/20261016-v2/personal-insight-thinking';(frozen/'references').mkdir(parents=True);(frozen/'SKILL.md').write_text('SYNTHETIC_TEST');(frozen/'references/REASONING_METHODS.md').write_text('TEST')
  receipt=self.root/'overnight/20261017/model.json';receipt.parent.mkdir(parents=True);receipt.write_text('{"smoke_passed":true}')
  text='第一层是事实。第二层是日志。成本原文写作蹦本。'
  self.item={'kind':'article','source':{'record_id':'TEST_ONLY','name':'Synthetic'},'content':{'text':text,'sha256':rt.digest(text)},'evidence':[{'id':'p1','kind':'text','locator':{'start':0,'end':len(text)}}]};self.config={'model':'TEST_ONLY','effort':'medium'}
  atom={'text':'来源提出分层。','support_status':'SOURCE-SUPPORTED','evidence':[{'id':'p1','quote':'第一层是事实。'}]}
  inference={'text':'可测试的机制假设。','support_status':'AI-INFERRED','evidence':[]}
  f={k:'' for k in ['name','decision_question','novelty_delta','boundary']};f.update(status='NONE',dimensions=[],relations=[],signals=[],choices={k:'' for k in ['a','b','choose_a_when','choose_b_when']},different_domain={k:'' for k in ['domain','application_hypothesis','causal_mapping','breaks_when']})
  self.valid={'text':'测试判断','boundary':'合成测试','adequacy':'INSUFFICIENT','core_question':'测试','source_thesis':'来源自述','source_thesis_parts':[atom],'observations':[],'key_assumptions':[inference],'steps':[],'competing_explanations':[],'reversal_conditions':[],'transferable_framework':f}
  self.bad=copy.deepcopy(self.valid);self.bad['source_thesis_parts'][0]['evidence'][0]['quote']='第一层是事实……第二层是日志'
 def tearDown(self):self.override.stop();self.tmp.cleanup()
 def test_invalid_quote_failure_reused_without_extra_calls(self):
  with patch.object(rt,'invoke',return_value=self.bad) as invoke:
   a=rt.deep_insight(self.item,self.config);b=rt.deep_insight(self.item,self.config)
  self.assertEqual(a,b);self.assertEqual(invoke.call_count,1);self.assertTrue(a['retry_available']);self.assertEqual(list((self.root/'insight-results').glob('deep-*')),[])
 def test_explicit_retry_validates_and_preserves_raw_output(self):
  raw=copy.deepcopy(self.bad)
  with patch.object(rt,'invoke',side_effect=[self.bad,self.valid]) as invoke:
   rt.deep_insight(self.item,self.config);result=rt.deep_insight(self.item,self.config,retry=True);cached=rt.deep_insight(self.item,self.config,retry=True)
  self.assertEqual(result['status'],'SUCCESS');self.assertEqual(result,cached);self.assertEqual(invoke.call_count,2);self.assertIn('不修正错字',invoke.call_args.args[0]);self.assertEqual(raw,self.bad);validate(result,self.item)
 def test_two_attempt_budget_survives_reload(self):
  with patch.object(rt,'invoke',return_value=self.bad) as invoke:
   rt.deep_insight(self.item,self.config)
   for _ in range(4):last=rt.deep_insight(self.item,self.config,retry=True)
  self.assertEqual(invoke.call_count,2);self.assertFalse(last['retry_available']);self.assertEqual(len(list((self.root/'insight-failures').rglob('attempt-*.json'))),2)
 def test_prior_valid_version_remains_after_failure(self):
  folder=self.root/'insight-results';folder.mkdir();prior={'status':'SUCCESS','source_id':'TEST_ONLY','content_sha256':self.item['content']['sha256'],'text':'既有有效分析'};(folder/'deep-older.json').write_text(json.dumps(prior))
  with patch.object(rt,'invoke',return_value=self.bad):rt.deep_insight(self.item,self.config)
  self.assertEqual(rt.available_analyses(self.item)[0]['text'],'既有有效分析');self.assertEqual(json.loads((folder/'deep-older.json').read_text()),prior)
 def test_no_typo_whitespace_or_ellipsis_normalization(self):
  for quote in ['成本原文写作成本。','第一层 是事实。','第一层是事实……第二层是日志']:
   bad=copy.deepcopy(self.valid);bad['source_thesis_parts'][0]['evidence'][0]['quote']=quote
   fixed,_=reanchor_exact_quotes(bad,self.item)
   with self.assertRaisesRegex(ValueError,'quote mismatch'):validate(fixed,self.item)
 def test_hash_mismatch_stops_before_model(self):
  self.item['content']['text']+='改动'
  with patch.object(rt,'invoke') as invoke,self.assertRaisesRegex(ValueError,'hash mismatch'):rt.deep_insight(self.item,self.config)
  invoke.assert_not_called()
 def test_explicit_exact_correction_preserves_claim_label_and_original(self):
  patch={'source_sha256':self.item['content']['sha256'],'path':['source_thesis_parts',0,'evidence',0],'original':copy.deepcopy(self.bad['source_thesis_parts'][0]['evidence'][0]),'replacement':'第一层是事实。'}
  before=copy.deepcopy(self.bad);fixed,records=correct_reviewed_quotes(self.bad,self.item,[patch]);validate(fixed,self.item)
  self.assertEqual(before,self.bad);self.assertEqual(fixed['source_thesis_parts'][0]['text'],before['source_thesis_parts'][0]['text']);self.assertEqual(fixed['source_thesis_parts'][0]['support_status'],before['source_thesis_parts'][0]['support_status']);self.assertEqual(len(records),1)
 def test_correction_rejects_wrong_source_or_nonverbatim_quote(self):
  patch={'source_sha256':self.item['content']['sha256'],'path':['source_thesis_parts',0,'evidence',0],'original':copy.deepcopy(self.bad['source_thesis_parts'][0]['evidence'][0]),'replacement':'改写而非原文'}
  with self.assertRaisesRegex(ValueError,'exact bound'):correct_reviewed_quotes(self.bad,self.item,[patch])
  patch['source_sha256']='wrong'
  with self.assertRaisesRegex(ValueError,'identity mismatch'):correct_reviewed_quotes(self.bad,self.item,[patch])
 def test_correction_never_calls_model_without_raw_run(self):
  with patch.object(rt,'invoke') as invoke,self.assertRaisesRegex(ValueError,'recorded raw run'):rt.deep_insight(self.item,self.config,corrections=[{}])
  invoke.assert_not_called()
 def test_runtime_failure_has_bounded_retry(self):
  with patch.object(rt,'invoke',side_effect=RuntimeError('private diagnostic path')):result=rt.deep_insight(self.item,self.config)
  self.assertEqual(result['status'],'FAILED');self.assertNotIn('private',result['text']);self.assertTrue(result['retry_available'])
if __name__=='__main__':unittest.main()
