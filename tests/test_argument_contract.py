import copy,unittest
from unittest.mock import patch
from argument_contract import validate,reanchor_exact_quotes,has_reliable_transcript
from insight_runtime import deep_insight,analysis_descriptor
class ArgumentTest(unittest.TestCase):
 def setUp(self):
  self.item={'kind':'article','source':{'record_id':'test'},'content':{'text':'First source.\n\nSecond source.','sha256':'unit'},'evidence':[{'id':'p1','kind':'text','locator':{'start':0,'end':13}},{'id':'p2','kind':'text','locator':{'start':15,'end':29}}]}
  atom={'text':'Source says first.','support_status':'SOURCE-SUPPORTED','evidence':[{'id':'p1','quote':'First source.'}]};inference={'text':'Possible mechanism.','support_status':'AI-INFERRED','evidence':[]}
  self.r={'text':'unit','boundary':'unit only','adequacy':'SUFFICIENT','core_question':'q','source_thesis':'t','source_thesis_parts':[atom],'observations':[atom],'key_assumptions':[inference],'steps':[{'id':f'step{n}','parts':[copy.deepcopy(inference)],'assumptions':[],'depends_on':[] if n==1 else [f'step{n-1}']} for n in range(1,4)],'competing_explanations':[{'parts':[inference],'different_prediction':'different','evidence_needed':'future','judgment':'undecided'}],'reversal_conditions':[inference],'transferable_framework':{'status':'NONE'}}
 def test_atomic_source_vs_inference(self):validate(self.r,self.item)
 def test_cyclic_future_dependency_rejected(self):
  self.r['steps'][0]['depends_on']=['step2']
  with self.assertRaises(ValueError):validate(self.r,self.item)
 def test_source_needs_verbatim_evidence(self):
  self.r['observations'][0]['evidence'][0]['quote']='fabricated'
  with self.assertRaises(ValueError):validate(self.r,self.item)
 def test_unique_reference_repair_preserves_claim_and_raw(self):
  self.r['observations'][0]['evidence'][0]['id']='p2';fixed,repairs=reanchor_exact_quotes(self.r,self.item);self.assertTrue(repairs);validate(fixed,self.item);self.assertEqual(self.r['observations'][0]['evidence'][0]['id'],'p2');self.assertEqual(fixed['observations'][0]['text'],self.r['observations'][0]['text'])
 def test_adjacent_asr_quote_splits_only_exact_words(self):
  item=copy.deepcopy(self.item);item['transcript']={'segments':[]}
  quote='First source.Second source.'
  raw={'parts':[{'text':'Unchanged claim','support_status':'SOURCE-SUPPORTED','evidence':[{'id':'p1','quote':quote}]}]}
  fixed,repairs=reanchor_exact_quotes(raw,item)
  self.assertEqual(fixed['parts'][0]['evidence'],[{'id':'p1','quote':'First source.'},{'id':'p2','quote':'Second source.'}]);self.assertEqual(len(repairs),1)
  self.assertEqual(raw['parts'][0]['evidence'][0]['quote'],quote)
  raw['parts'][0]['evidence'][0]['quote']='First source.Changed source.'
  fixed,repairs=reanchor_exact_quotes(raw,item);self.assertFalse(repairs)
 def test_insufficient_abstains(self):self.r.update(adequacy='INSUFFICIENT',steps=[]);validate(self.r,self.item)
 def test_generic_framework_rejected(self):
  self.r['transferable_framework']={'status':'PROPOSED','dimensions':[]}
  with self.assertRaises(ValueError):validate(self.r,self.item)
 def test_podcast_gate_zero_calls_and_legacy_scope(self):
  p={'kind':'episode','source':{'url':'https://example.com','record_id':'unit'},'content':{'sha256':'test'},'transcript':{'segments':[{'text':'tiny'}]},'audio':{'path':'unit'}};self.assertFalse(has_reliable_transcript(p))
  with patch('insight_runtime.invoke') as invoke:self.assertEqual(deep_insight(p,{'model':'UNIT','effort':'medium'},True)['status'],'TRANSCRIPT_REQUIRED');invoke.assert_not_called()
  self.assertEqual(analysis_descriptor(p,{'text':'unit'})['mode'],'DESCRIPTION_EXPLORATION')
if __name__=='__main__':unittest.main()
