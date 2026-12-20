"""Synthetic grouping/selection/cache guards; real acceptance is recorded separately."""
import copy,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from podcast_reading import paragraph_view,validate_paragraphs,comparison_inputs,selected_coverage
from podcast_quick import request,generate,cache_path
from test_transcript_evidence import fixture

class PodcastReadingTest(unittest.TestCase):
 def item(self):
  i=fixture();i.update(title='SYNTHETIC');
  for e in i['evidence']:e['id']='text-'+e['id']
  i['audio']['duration_ms']=60000;i['description_source']={'content':{'text':'时间轴\n00:30 第二章\n猜你想看'}};return i
 def test_reversible_idempotent_without_word_or_punctuation_edits(self):
  i=self.item();before=copy.deepcopy(i);view=paragraph_view(i);proof=validate_paragraphs(i,view);self.assertEqual(proof['segments'],2);self.assertEqual(view,paragraph_view(i));self.assertEqual(i,before)
 def test_same_coverage_comparison_and_bounded_request(self):
  i=self.item();a,b=comparison_inputs(i);self.assertEqual(len(a['segments']),sum(len(p['evidence']) for p in b['paragraphs']));prompt,schema,plan,key=request(i,{'model':'TEST_ONLY'});self.assertEqual(plan['chapter_count'],2);self.assertLess(plan['conservative_input_token_upper_bound'],24000)
 def test_missing_transcript_never_calls_model(self):
  i=self.item();i.pop('transcript')
  with patch('podcast_quick.invoke') as call,self.assertRaises(ValueError):request(i,{})
  call.assert_not_called()
 def test_cache_and_failure_reservation_prevent_duplicate_calls(self):
  i=self.item();c={'model':'TEST_ONLY','effort':'medium'}
  with tempfile.TemporaryDirectory() as d:
   response={'record_id':i['source']['record_id'],'content_sha256':i['content']['sha256'],'quick_insight':'Synthetic','central_question':'Synthetic?','reason':'Synthetic','priority':'UNKNOWN','boundary':'Synthetic only','evidence':[{'id':'text-s1','quote':'第一层是事实。'},{'id':'text-s2','quote':'第二层是日志。'}]}
   with patch('podcast_quick.invoke',return_value=response) as call:
    first=generate(i,c,d,Path(d)/'run');self.assertEqual(first,generate(i,c,d,Path(d)/'again'));self.assertEqual(call.call_count,1)
  with tempfile.TemporaryDirectory() as d:
   with patch('podcast_quick.invoke',side_effect=RuntimeError('failure')) as call:
    with self.assertRaises(RuntimeError):generate(i,c,d,Path(d)/'run')
    with self.assertRaises(FileExistsError):generate(i,c,d,Path(d)/'again')
    self.assertEqual(call.call_count,1)
 def test_quick_does_not_accept_unselected_or_inexact_quote(self):
  i=self.item()
  with tempfile.TemporaryDirectory() as d:
   response={'record_id':i['source']['record_id'],'content_sha256':i['content']['sha256'],'evidence':[{'id':'text-s1','quote':'changed'},{'id':'text-s2','quote':'第二层是日志。'}]}
   with patch('podcast_quick.invoke',return_value=response),self.assertRaisesRegex(ValueError,'quote mismatch'):generate(i,{},d,Path(d)/'run')
   self.assertFalse(cache_path(i,{},d).exists())

if __name__=='__main__':unittest.main()
