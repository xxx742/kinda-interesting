"""Synthetic RSS regression fixtures, not user-accepted content."""
import copy
import unittest
from article_reading import recover, project

BODY='第一段描述实际问题。\n\n第二段提供具体观察和条件。\n\n第三段说明局限，尚无定论。'
class ReadingTests(unittest.TestCase):
 def test_case_a_body_only_in_title(self):
  r=recover(BODY,'','AGI Hunt')
  self.assertTrue(r['body_recovered_from_title']);self.assertEqual(r['paragraphs'],BODY.split('\n\n'));self.assertEqual(r['title_kind'],'SOURCE_EXCERPT');self.assertEqual(r['original_title'],BODY)
 def test_case_b_normalized_duplicate(self):
  body=BODY*3
  r=recover('[AGI Hunt] '+body.replace('\n',' '),body,'AGI Hunt')
  self.assertEqual(r['title_kind'],'SOURCE_EXCERPT');self.assertEqual('\n\n'.join(r['paragraphs']),body)
 def test_normal_agi_and_unrelated_long_headline(self):
  for name,title in [('AGI Hunt','正常的短标题'),('Other','完整的正常长标题，'*40)]:
   r=recover(title,BODY,name);self.assertEqual(r['title_kind'],'SOURCE_TITLE');self.assertEqual(r['display_title'],title)
 def test_short_article_is_not_promoted_to_bad_title(self):
  self.assertEqual(recover('短消息','这是完整的短消息。','AGI Hunt')['title_kind'],'SOURCE_TITLE')
 def test_no_trustworthy_body_no_invention(self):
  r=recover('未获取正文的消息','','AGI Hunt');self.assertFalse(r['body_available']);self.assertFalse(r['body_recovered_from_title'])
 def test_escaped_and_truncated_links(self):
  r=recover('消息','正文 &lt;a href=&quot;https://example.test/article&quot;&gt;来源&lt;/a&gt;。\n\n链接<a href="https://mp.weixin.qq.com/s?__biz=broken','AGI Hunt')
  self.assertEqual(r['links'],['https://example.test/article']);self.assertNotIn('<a',''.join(r['paragraphs']));self.assertIn('来源',''.join(r['paragraphs']))
 def test_normalized_blocks_keep_canonical_evidence_anchor(self):
  text='第一段 &lt;a href="https://example.test/full"&gt;来源&lt;/a&gt;。'
  i={'kind':'article','title':'正常标题','content':{'text':text},'source':{'system':'WeChatRSS','name':'AGI Hunt'},'evidence':[{'id':'p0001','kind':'text','locator':{'start':0,'end':len(text)}}]}
  project(i);self.assertEqual(i['_article_reading']['blocks'][0]['id'],'p0001');self.assertEqual(i['_article_reading']['blocks'][0]['text'],'第一段 来源。');self.assertEqual(i['content']['text'],text)
 def test_projection_immutable(self):
  i={'kind':'article','title':BODY*5,'content':{'text':BODY*5,'sha256':'unchanged'},'source':{'system':'WeChatRSS','name':'AGI Hunt'},'evidence':[{'id':'p0'}]};before=copy.deepcopy(i);project(i)
  self.assertEqual({k:v for k,v in i.items() if not k.startswith('_')},before)
