import hashlib,json,tempfile,unittest,sys
from pathlib import Path
from content_search import search
from wechat_media import safe_image_url,parse_file,normalized,Parser
from knowledge_export import clean,unnumber,atom_lines,md_table
class SearchTest(unittest.TestCase):
 def item(self):
  text='企业出海需要选择渠道和客户，产品定位决定市场进入顺序。';h=hashlib.sha256(text.encode()).hexdigest()
  return {'_key':'x','kind':'article','title':'fixture','source':{'name':'TEST','published_at':'2026-10-17T01:00:00+08:00'},'content':{'text':text,'sha256':h},'evidence':[{'id':'p0','kind':'text','locator':{'start':0,'end':len(text)}}],'_quick':{'reason':'SmallRig unit only'},'_analyses':[]}
 def test_related_has_literal_anchor_and_distinct_labels(self):
  i=self.item();r=search({'items':[i]},'GTM',{'related':'1'});self.assertEqual(r[0]['hits'][0]['match_type'],'Related Concept Match');self.assertIn(r[0]['hits'][0]['matched_term'],i['content']['text']);self.assertNotIn('GTM',i['content']['text'])
 def test_exact_metadata_empty_and_filters(self):
  i=self.item();self.assertEqual(search({'items':[i]},'SmallRig')[0]['hits'][0]['match_type'],'Exact / Text Match');self.assertEqual(search({'items':[i]},'TEST')[0]['hits'][0]['match_type'],'Metadata Match');self.assertEqual(search({'items':[i]},'no-such-content-zz'),[]);self.assertEqual(search({'items':[i]},'GTM',{'source':'other'}),[])
 def test_no_blind_term_expansion(self):
  i=self.item();i['content']['text']='出海';i['evidence'][0]['locator']['end']=2;self.assertEqual(search({'items':[i]},'GTM',{'related':'1'}),[])
 def test_reject_false_substring_and_promotional_footer(self):
  i=self.item()
  for t in ['创造出海量的新资本，市场中的企业更有价值。','全球榜单面向出海品牌和企业开放申报，欢迎点击提交您的产品。']:
   i['content']['text']=t;i['evidence'][0]['locator']['end']=len(t);self.assertEqual(search({'items':[i]},'GTM',{'related':'1'}),[])
 def test_direct_default_and_scopes(self):
  i=self.item();self.assertEqual(search({'items':[i]},'GTM'),[])
  self.assertEqual(search({'items':[i]},'SmallRig',{'scope':'sources'}),[])
  self.assertEqual(search({'items':[i]},'SmallRig',{'scope':'insights'}),[])
 def test_saved_and_old_deep_dive_text_is_not_searched(self):
  # 12-07 r5: saved analyses and old Deep Dive analyses are no longer indexed; only the source's own text is.
  i=self.item();j=self.item();j['_key']='j';j['content']['text']='different';j['evidence']=[]
  s={'item':'j','source_snapshot':j,'analysis':{'analysis_id':'a','boundary':'产品定位','text':'different'}}
  r=search({'items':[i,j],'saved_analyses':[s]},'产品定位');self.assertEqual([x['item_key'] for x in r],['x'])
  j['_analyses']=[{'analysis_id':'abc4155d5ce0000','text':'老分析正文 产品定位','status':'SUCCESS'}]
  self.assertEqual([x['item_key'] for x in search({'items':[i,j]},'产品定位')],['x'])
  self.assertEqual(search({'items':[j]},'4155d5ce'),[]);self.assertEqual(search({'items':[j]},'155'),[])
 def test_digit_queries_match_whole_tokens_only(self):
  def doc(key,title,text):
   d=self.item();d['_key']=key;d['title']=title;d['content']['text']=text;d['evidence']=[{'id':'p0','kind':'text','locator':{'start':0,'end':len(text)}}];d['_quick']={};return d
  a=doc('a','155. 一个标题','正文没有数字');b=doc('b','别的','电话 1554518178 请联系');c=doc('c','别的','哈希 4155d5ce0f 与 a155b');d=doc('d','别的','共 155 人，也有155人和（155）')
  r=search({'items':[a,b,c,d]},'155');keys={x['item_key'] for x in r}
  self.assertEqual(keys,{'a','d'});self.assertEqual({h['matched_term'] for x in r for h in x['hits']},{'155'})
  self.assertEqual(search({'items':[b]},'1554518178')[0]['item_key'],'b')
  e=doc('e','别的','中文词 产品定位 与 A100 芯片');self.assertEqual(search({'items':[e]},'产品定位')[0]['item_key'],'e')
  self.assertEqual(search({'items':[e]},'A100')[0]['item_key'],'e');self.assertEqual(search({'items':[e]},'A10'),[])
  f=doc('f','别的','品牌 SmallRig 相机');self.assertEqual(search({'items':[f]},'Small')[0]['item_key'],'f')  # a plain word still matches inside a word
class MediaTest(unittest.TestCase):
 def test_safe_url_and_wrapped_url_no_secret(self):
  self.assertIsNone(safe_image_url('javascript:alert(1)'));self.assertIsNone(safe_image_url('https://127.0.0.1/private'));self.assertIsNone(safe_image_url('https://wechatrss.waytomaster.com/api/image?url=http://127.0.0.1/'))
  u=safe_image_url('https://wechatrss.waytomaster.com/api/image?url=https%3A%2F%2Fmmbiz.qpic.cn%2Fa.jpg&token=secret');self.assertNotIn('secret',u)
 def test_lazy_images_script_ignored_exact_position(self):
  raw='<p>First</p><img src="javascript:bad" data-src="https://mmbiz.qpic.cn/a.jpg"><script>evil()</script><p>Second</p>';p=Parser();p.feed(raw);text=normalized(''.join(p.out))
  with tempfile.TemporaryDirectory() as d:
   f=Path(d)/'s.html';f.write_text(raw);images=parse_file(str(f),hashlib.sha256(text.encode()).hexdigest());self.assertEqual(len(images),1);self.assertTrue(images[0]['position_verified']);self.assertNotIn('evil',text)
class ExportTextTest(unittest.TestCase):
 def test_unique_evidence_link_and_readable_tables(self):
  a={'support_status':'AI-INFERRED','text':'Claim','evidence':[{'id':'p1','quote':'x'},{'id':'p1','quote':'x'}]};linked=set()
  first=atom_lines(a,linked);second=atom_lines(a,linked)
  self.assertEqual(first.count('](#evidence-p1)'),1);self.assertNotIn('](#evidence-p1)',second);self.assertIn('原文 p1',second)
  table='\n'.join(md_table(['维度','问题'],[('a|b','x\ny')]))
  self.assertIn(r'a\|b',table);self.assertIn('x<br>y',table)

 def test_entities_and_single_numbering(self):self.assertEqual(clean('A &gt; B &amp; C'),'A > B & C');self.assertEqual(unnumber('1. first'),'first');self.assertEqual(clean('<script>unsafe</script>'),r'\<script>unsafe\</script>')
if __name__=='__main__':unittest.main()
