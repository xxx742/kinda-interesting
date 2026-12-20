"""Offline tests only. Synthetic responses do not stand for live acquisition."""
import copy,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import wechatrss_sync as sync
class RSSSyncTests(unittest.TestCase):
 def body_echo_xml(self,title=None,footer=True,author='SYNTHETIC'):
  import html
  paragraphs=['这是方法论标题。','第一段正文，保留空格 AI 和原文顺序。','最后一段正文。']
  title=title if title is not None else '[SYNTHETIC] '+' '.join(paragraphs)+'…'
  url='https://mp.weixin.qq.com/s?__biz=abc&mid=123&idx=1'
  body='<div>'+''.join('<p>'+html.escape(p)+'</p>\n' for p in paragraphs)+'</div>'
  if footer:body+='<hr /><p>作者: SYNTHETIC</p><p><a href="'+html.escape(url,quote=True)+'">查看原文 &rarr;</a></p>'
  raw=f'<rss><channel><item><title>{html.escape(title)}</title><author>{author}</author><link>{html.escape(url)}</link><description><![CDATA[{body}]]></description></item></channel></rss>'.encode()
  return raw,paragraphs
 def test_verified_body_echo_preserves_all_remaining_paragraphs(self):
  raw,paragraphs=self.body_echo_xml();a=sync.normalize(raw,'abc')[0][0]
  self.assertIn(' '.join(paragraphs),a['title']);self.assertTrue(all(p in a['text'] for p in paragraphs))
  self.assertEqual(a['identity'],'wechat:abc:123:1');self.assertIn(paragraphs[0],a['html'])
  self.assertIn(paragraphs[0],a['text']) # no sentence silently promoted to original headline
  item=sync.item_for(a,{'id':'abc','name':'SYNTHETIC'},sync.now_iso());sync.load_reader().validate_item(item,Path('/tmp'))
  for e in item['evidence']:self.assertEqual(e['content_sha256'],sync.sha256(a['text'].encode()))
 def test_future_title_only_recovery_preserves_rss_title(self):
  import html
  body='第一段说明问题和背景。\n\n第二段记录观察和不同条件。\n\n第三段解释为什么尚无定论。'
  raw=f'<rss><channel><item><title>{html.escape(body)}</title><author>AGI Hunt</author><link>https://mp.weixin.qq.com/s?__biz=abc&amp;mid=123&amp;idx=1</link></item></channel></rss>'.encode()
  a=sync.normalize(raw,'abc')[0][0]
  self.assertEqual(a['title'],body);self.assertEqual(a['text'],body)
  self.assertTrue(a['normalization']['body_recovered_from_title'])
  self.assertEqual(a['html'],'')
 def test_legitimate_long_title_is_not_split(self):
  title='这是一个正常的很长标题，'*120+'结尾。';raw,_=self.body_echo_xml(title)
  a=sync.normalize(raw,'abc')[0][0];self.assertEqual(a['title'],title);self.assertNotIn('normalization',a)
 def test_correct_first_paragraph_title_is_not_split(self):
  raw,paragraphs=self.body_echo_xml('这是方法论标题。');a=sync.normalize(raw,'abc')[0][0]
  self.assertEqual(a['title'],paragraphs[0]);self.assertTrue(a['text'].startswith(paragraphs[0]));self.assertNotIn('normalization',a)
 def test_unverified_template_or_author_is_not_split(self):
  for kw in [{'footer':False},{'author':'OTHER'}]:
   raw,_=self.body_echo_xml(**kw);a=sync.normalize(raw,'abc')[0][0];self.assertNotIn('normalization',a)
 def test_mismatched_footer_link_is_not_split(self):
  raw,_=self.body_echo_xml();raw=raw.replace(b'href="https://mp.weixin.qq.com/s?',b'href="https://other.invalid/s?')
  self.assertNotIn('normalization',sync.normalize(raw,'abc')[0][0])
 def test_body_echo_offline_refresh_is_idempotent(self):
  raw,_=self.body_echo_xml();config={'accounts':[{'id':'abc','name':'SYNTHETIC','feed_path':'/api/rss/abc'}]}
  with tempfile.TemporaryDirectory() as tmp,patch.object(sync,'fetch_source',return_value=(raw,{'http_status':200,'mode':'SYNTHETIC_UNIT_TEST'})):
   root=Path(tmp);first=sync.run(config,root);second=sync.run(config,root,replay=first)
   self.assertEqual(first['totals']['exports_created'],1);self.assertEqual(second['totals']['exports_created'],0)
 def xml(self,text='A &amp; B',mid='123',idx='1'):
  return f'<rss><channel><title>test</title><item><title>SYNTHETIC</title><link>https://mp.weixin.qq.com/s?__biz=abc&amp;mid={mid}&amp;idx={idx}</link><pubDate>Fri, 16 Oct 2026 10:00:00 +0000</pubDate><description><![CDATA[<p>{text}</p><script>bad()</script><p>next</p>]]></description></item></channel></rss>'.encode()
 @unittest.skipUnless(sync.BASELINE.is_file() and (sync.BASELINE.parent/'aggregate.sanitized.xml').is_file(), 'historical WeChat replay fixture excluded from release')
 def test_real_t0_normalization_exact(self):
  import xml.etree.ElementTree as E
  root=E.fromstring((sync.BASELINE.parent/'aggregate.sanitized.xml').read_bytes());existing=json.loads(sync.BASELINE.read_text())
  for a,node in zip(existing,root.findall('./channel/item')):
   single=E.Element('rss');ch=E.SubElement(single,'channel');ch.append(copy.deepcopy(node))
   rows,_=sync.normalize(E.tostring(single),a['account_id']);self.assertEqual(rows[0]['identity'],a['identity']);self.assertEqual(rows[0]['text_sha256'],a['text_sha256']);self.assertEqual(rows[0]['text'],a['text'])
 def test_html_entities_and_hash_offsets(self):
  a=sync.normalize(self.xml('a😀&amp;b'), 'abc')[0][0];self.assertEqual(a['text'],'a😀&b\n\nnext')
  item=sync.item_for(a,{'id':'abc','name':'SYNTHETIC'},sync.now_iso());sync.load_reader().validate_item(item,Path('/tmp'))
  self.assertEqual(item['processing']['status'],'pending');self.assertIn('QUICK_INSIGHT_PENDING',item['processing']['limitations']);self.assertNotIn('candidates',item)
 def test_idx_identity_and_source_mismatch(self):
  a=sync.normalize(self.xml(idx='1'),'abc')[0][0];b=sync.normalize(self.xml(idx='2'),'abc')[0][0];self.assertNotEqual(a['identity'],b['identity'])
  with self.assertRaises(sync.AcquisitionError):sync.normalize(self.xml(),'other')
 def test_auth_page_not_success_empty(self):
  with self.assertRaises(sync.AcquisitionError):sync.normalize(b'<html>login</html>','abc')
  with self.assertRaises(sync.AcquisitionError):sync.normalize(b'<!DOCTYPE rss><rss><channel/></rss>','abc')
 def test_credential_selflink_redacted(self):
  result=sync.redact(b'<x href="?token=secret-token">secret-token</x>','secret-token');self.assertNotIn(b'secret-token',result)
 def test_one_failed_source_does_not_lose_other_and_replay_is_idempotent(self):
  good={'id':'abc','name':'SYNTHETIC','feed_path':'/api/rss/abc'};bad={'id':'bad','name':'SYNTHETIC_FAIL','feed_path':'/api/rss/bad'};config={'accounts':[bad,good]}
  def supplied(path,token,*,origin):return (None,{'http_status':401}) if path.endswith('bad') else (self.xml(),{'http_status':200,'mode':'SYNTHETIC_UNIT_TEST'})
  with tempfile.TemporaryDirectory() as tmp,patch.object(sync,'fetch_source',side_effect=supplied):
   root=Path(tmp);first=sync.run(config,root,'secret');self.assertEqual(first['totals']['exports_created'],1);self.assertEqual(first['totals']['failed_sources'],1)
   second=sync.run(config,root,'secret');self.assertEqual(second['totals']['exports_created'],0);self.assertEqual(second['totals']['duplicates'],1)
   self.assertEqual(len(list((root/'imports/wechat').glob('*.json'))),1)
 def test_live_aggregate_one_request_dynamic_subscription_and_idempotence(self):
  config={'accounts':[{'id':'abc','name':'SYNTHETIC','feed_path':'/api/rss/abc'}]}
  raw=self.xml().replace(b'</channel>',b'<item><title>SYNTHETIC NEW SUBSCRIPTION</title><link>https://mp.weixin.qq.com/s?__biz=newbiz&amp;mid=456&amp;idx=1</link><description>new feed content</description></item></channel>')
  with tempfile.TemporaryDirectory() as tmp,patch.object(sync,'fetch_source',return_value=(raw,{'http_status':200})) as fetch:
   root=Path(tmp);first=sync.run(config,root,'secret',aggregate=True)
   self.assertEqual(fetch.call_count,1);self.assertEqual(fetch.call_args.args[0],'/api/rss/all')
   self.assertEqual(first['mode'],'LIVE_AGGREGATE');self.assertEqual(first['totals']['exports_created'],2)
   self.assertEqual(len(first['sources']),2);self.assertEqual(config['accounts'][0]['id'],'abc')
   second=sync.run(config,root,'secret',aggregate=True);self.assertEqual(second['totals']['exports_created'],0)
 def test_aggregate_auth_failure_is_not_empty_success(self):
  config={'accounts':[{'id':'abc','name':'SYNTHETIC','feed_path':'/api/rss/abc'}]}
  with tempfile.TemporaryDirectory() as tmp,patch.object(sync,'fetch_source',return_value=(None,{'http_status':401})):
   result=sync.run(config,Path(tmp),'secret',aggregate=True)
   self.assertEqual(result['sources'][0]['status'],'AUTH_REQUIRED');self.assertEqual(result['totals']['failed_sources'],1)
 def test_summary_not_full(self):
  a=sync.normalize(self.xml('brief'),'abc')[0][0];self.assertEqual(a['access'],'partial');self.assertEqual(a['body_kind'],'SHORT_TEXT_POSSIBLE_SUMMARY')
 def test_feed_path_not_arbitrary_url(self):
  for value in ['https://other.invalid/rss','/api/rss/x?token=x','/api/rss/../all']:
   with self.assertRaises(sync.AcquisitionError):sync.safe_feed_path(value)
 def test_title_revision_same_body_is_imported_once_with_stable_id(self):
  config={'accounts':[{'id':'abc','name':'SYNTHETIC','feed_path':'/api/rss/abc'}]}
  with tempfile.TemporaryDirectory() as tmp,patch.object(sync,'fetch_source') as fetch:
   root=Path(tmp);fetch.return_value=(self.xml(),{'http_status':200});sync.run(config,root,'secret')
   before={p.name:p.read_bytes() for p in (root/'imports/wechat').glob('*.json')}
   fetch.return_value=(self.xml().replace(b'<title>SYNTHETIC</title>',b'<title>SYNTHETIC revised</title>'),{'http_status':200})
   second=sync.run(config,root,'secret');self.assertEqual(second['totals']['exports_created'],1)
   self.assertEqual(sync.run(config,root,'secret')['totals']['exports_created'],0)
   rows=[json.loads(p.read_text()) for p in (root/'imports/wechat').glob('*.json')];self.assertEqual(len(rows),2);self.assertEqual(len({i['id'] for i in rows}),1)
   for name,raw in before.items():self.assertEqual((root/'imports/wechat'/name).read_bytes(),raw)
 def test_capture_stats_footer_separated_deduped_and_middle_preserved(self):
  mid='正文中间引用：赞 99 · 原创 · 图文 · 数据采集于 2026-12-01 09:00 这一句。'
  stats1='赞 523 · 未标原创 · 图文 · 组内第 1 篇 · 数据采集于 2026-12-17 14:10'
  stats2='阅读 约 1.2万 · 赞 600 · 未标原创 · 图文 · 组内第 1 篇 · 数据采集于 2026-12-17 18:30'
  def feed(body_html):
   return f'<rss><channel><title>test</title><item><title>SYNTHETIC</title><link>https://mp.weixin.qq.com/s?__biz=abc&amp;mid=999&amp;idx=1</link><pubDate>Thu, 17 Dec 2026 10:00:00 +0000</pubDate><description><![CDATA[{body_html}]]></description></item></channel></rss>'.encode()
  raw1=feed(f'<p>{mid}</p><p>结尾段落。</p><p>{stats1}</p><p><a href="https://mp.weixin.qq.com/s?__biz=abc&amp;mid=999&amp;idx=1">查看原文 →</a></p>')
  raw2=feed(f'<p>{mid}</p><p>结尾段落。</p><p>{stats2}</p><p><a href="https://mp.weixin.qq.com/s?__biz=abc&amp;mid=999&amp;idx=1">查看原文 →</a></p>')
  raw_edited=feed(f'<p>{mid}</p><p>结尾段落！</p><p>{stats2}</p><p><a href="https://mp.weixin.qq.com/s?__biz=abc&amp;mid=999&amp;idx=1">查看原文 →</a></p>')
  a1=sync.normalize(raw1,'abc')[0][0]
  a2=sync.normalize(raw2,'abc')[0][0]
  a_edit=sync.normalize(raw_edited,'abc')[0][0]
  self.assertEqual(a1['capture_stats'],stats1)
  self.assertEqual(a2['capture_stats'],stats2)
  self.assertIn(mid,a1['text'])
  self.assertNotIn(stats1,a1['text'])
  self.assertEqual(a1['text'],f'{mid}\n\n结尾段落。\n\n查看原文 →')
  self.assertEqual(a1['text_sha256'],a2['text_sha256'])
  self.assertNotEqual(a1['text_sha256'],a_edit['text_sha256'])
  config={'accounts':[{'id':'abc','name':'SYNTHETIC','feed_path':'/api/rss/abc'}]}
  with tempfile.TemporaryDirectory() as tmp,patch.object(sync,'fetch_source') as fetch:
   root=Path(tmp)
   fetch.return_value=(raw1,{'http_status':200})
   first=sync.run(config,root,'secret')
   self.assertEqual(first['totals']['exports_created'],1)
   imported=json.loads(next((root/'imports/wechat').glob('*.json')).read_text())
   self.assertEqual(imported['source']['capture_stats'],stats1)
   fetch.return_value=(raw2,{'http_status':200})
   second=sync.run(config,root,'secret')
   self.assertEqual(second['totals']['duplicates'],1)
   self.assertEqual(second['totals']['exports_created'],0)
   self.assertEqual(len(list((root/'imports/wechat').glob('*.json'))),1)
   fetch.return_value=(raw_edited,{'http_status':200})
   third=sync.run(config,root,'secret')
   self.assertEqual(third['totals']['new_to_local'],1)
   self.assertEqual(third['totals']['exports_created'],1)
   self.assertEqual(len(list((root/'imports/wechat').glob('*.json'))),2)
if __name__=='__main__':unittest.main()
