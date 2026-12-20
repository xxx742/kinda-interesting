"""Selection-cap tests use synthetic model output; no recommendation quality claim."""
import copy,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import editorial
class EditorialPolicyTests(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name).resolve();self.config={'model':'mock','effort':'medium'}
  self.items=[{'source':{'record_id':str(i),'name':'same' if i<3 else 'other','published_at':None},'content':{'sha256':'hash','text':''},'title':'Synthetic','kind':'article'} for i in range(4)]
  for item in self.items:
   item['content']['text']='Synthetic fixture observation.';item['evidence']=[{'id':'p0','kind':'text','content_sha256':'hash','locator':{'start':0,'end':30}}]
   item['_quick']={'status':'SUCCESS','record_id':item['source']['record_id'],'content_sha256':'hash','evidence':item['evidence'],'quick_insight':'Synthetic fixture observation.'}
  self.output={'picks':[{'record_id':str(i),'theme':str(i),'reason':'synthetic','comparison':'synthetic','boundary':'synthetic'} for i in range(4)],'batch_judgment':'synthetic','why_not_latest_only':'synthetic'}
  for pick,row in zip(self.output['picks'],editorial.payload(self.items)):
   pick.update({k:row[k] for k in editorial.BINDING})
   pick.update(grounding='SOURCE-GROUNDED',source_basis='Synthetic fixture observation.',source_evidence=[{'id':'p0','quote':'Synthetic fixture'}],inference_bridge='',media_basis='TEXT_ONLY')
 def tearDown(self):self.temp.cleanup()
 def test_source_caps_preserve_raw_rank_without_backfill(self):
  before=copy.deepcopy(self.output)
  with patch('editorial.invoke',return_value=self.output):record=editorial.generate(self.items,self.config,data=self.root)
  self.assertEqual([p['record_id'] for p in record['picks']],['0','1','3']);self.assertEqual(record['original_model_picks'],before['picks']);self.assertEqual(self.output,before)
  self.assertEqual(record['policy_exclusions'][0]['reason'],'source_limit')
 def test_theme_cap_and_history_immutable(self):
  self.output['picks'][0]['theme']=self.output['picks'][1]['theme']=self.output['picks'][3]['theme']='same'
  with patch('editorial.invoke',return_value=self.output):
   editorial.generate(self.items,self.config,data=self.root);old=next((self.root/'editorial/batches').glob('*.json'));before=old.read_bytes()
   record=editorial.generate(self.items,self.config,data=self.root,force=True)
  self.assertEqual(len(record['picks']),2);self.assertEqual(old.read_bytes(),before)
 def test_unknown_identity_still_rejected(self):
  self.output['picks'][0]['record_id']='unknown'
  with patch('editorial.invoke',return_value=self.output),self.assertRaises(ValueError):editorial.generate(self.items,self.config,data=self.root)
  self.assertEqual(list((self.root/'editorial/batches').glob('*.json')),[])
 def test_duplicate_identity_still_rejected(self):
  self.output['picks'][1]['record_id']='0'
  with patch('editorial.invoke',return_value=self.output),self.assertRaises(ValueError):editorial.generate(self.items,self.config,data=self.root)
if __name__=='__main__':unittest.main()
