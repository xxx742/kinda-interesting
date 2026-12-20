"""Synthetic transport/mapping attacks. No audio, credentials or model calls."""
import copy,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from test_transcript_evidence import fixture
import podcast_deep_request as pdr
import source_locations as sl
from candidate_provider import request_body
class PodcastRequestTest(unittest.TestCase):
 def setUp(self):
  self.item=fixture();self.item['transcript']['version']='TEST_ONLY';self.m=pdr.mapping(self.item)
 def test_roundtrip_all_text_and_times(self):
  response={'evidence':[{'span_id':a} for a in self.m['entries']]}
  out=sl.resolve(pdr.expand(response,self.m,self.item),self.item);sl.validate_locations(out,self.item)
  self.assertEqual('\n'.join(x['quote'] for x in out['evidence']),self.item['content']['text'])
  self.assertEqual([(x['start_ms'],x['end_ms']) for x in self.m['entries'].values()],[(0,30000),(30000,60000)])
 def test_reject_map_tampering_and_unknown_alias(self):
  for field in ('version','source_revision','source_id','content_sha256','audio_sha256','raw_asr_sha256','transcript_version','mapping_sha256'):
   with self.subTest(field=field):
    bad=copy.deepcopy(self.m);bad[field]='WRONG'
    with self.assertRaises(ValueError):pdr.expand({'span_id':'S1'},bad,self.item)
  bad=copy.deepcopy(self.m);bad['entries']['S1']['segment_id']='s2'
  with self.assertRaises(ValueError):pdr.expand({'span_id':'S1'},bad,self.item)
  for ref in ({'span_id':'S3'},{'span_id':'S1','quote':'forged'}):
   with self.assertRaises(ValueError):pdr.expand(ref,self.m,self.item)
 def test_wrong_source_rejected_even_if_map_self_hash_updated(self):
  other=copy.deepcopy(self.item);other['source']['record_id']='OTHER'
  with self.assertRaises(ValueError):pdr.expand({'span_id':'S1'},self.m,other)
 def test_compact_preserves_every_codepoint(self):
  prompt='guidance\n'+json.dumps({'title':'TEST_ONLY','full_text':self.item['content']['text'],'source_spans':[],'transcript_context':{'boundary':'unreviewed'}},ensure_ascii=False)+'\nmethod unchanged'
  out=pdr.compact(prompt,self.item,self.m);payload,_=json.JSONDecoder().raw_decode(out.split('\n',1)[1]);self.assertEqual('\n'.join(r[3] for r in payload['source_rows']),self.item['content']['text']);self.assertTrue(out.endswith('method unchanged'))
 def test_output_cap_does_not_change_article_default(self):
  cfg={'provider':'deepseek','model':'deepseek-flash','effort':'high'}
  self.assertEqual(request_body('TEST_ONLY',{},cfg)['max_tokens'],32768)
  self.assertEqual(request_body('TEST_ONLY',{},dict(cfg,max_output_tokens=16000))['max_tokens'],16000)
  with self.assertRaises(ValueError):request_body('TEST_ONLY',{},dict(cfg,max_output_tokens=16001))
 def test_pilot_reservation_consumed_exactly_once_and_request_bound(self):
  cfg={'provider':'deepseek','model':'deepseek-flash','effort':'high','max_output_tokens':16000};body=request_body('TEST_ONLY',{},cfg)
  m={**self.m,'source_id':'8fa0b58e-8359-4609-8e84-30c9a632df50','source_revision':'20423a91131d6b125d5f6fe367d9f4bb2abd36bc9dff9830cd72c7ff71e01464'}
  with tempfile.TemporaryDirectory() as tmp:
   f=Path(tmp)/'candidate/user-clicks';f.mkdir(parents=True);(f/'e255-one-call.approval').write_text(json.dumps({'request_sha256':pdr.sha(body),'mapping_sha256':m['mapping_sha256'],'max_calls':1,'max_preflight_usd':.20}))
   wrong=copy.deepcopy(body);wrong['messages'][-1]['content']='altered'
   with self.assertRaises(ValueError):pdr.reserve_e255(tmp,wrong,m,'TEST_ONLY')
   self.assertFalse((f/'e255-one-call.reservation').exists())
   pdr.reserve_e255(tmp,body,m,'TEST_ONLY')
   with self.assertRaises(FileExistsError):pdr.reserve_e255(tmp,body,m,'TEST_ONLY')
 def test_budget_context_and_parameter_gates(self):
  cfg={'provider':'deepseek','model':'deepseek-flash','effort':'high','max_output_tokens':16000};body=request_body('x'*1000000,{},cfg)
  with self.assertRaises(ValueError):pdr.budget(body)
  body=request_body('TEST_ONLY',{},dict(cfg,model='other'))
  with self.assertRaises(ValueError):pdr.budget(body)
