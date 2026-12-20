"""Connection evidence keeps its context and the comparison uses the model in Settings. All content is SYNTHETIC."""
import json,os,tempfile,threading,unittest,http.client,sys
from pathlib import Path
from unittest.mock import patch
import codex_backend as cb
import connection_semantic as cs
import framework_knowledge as fk
import reader_settings as rs

LINES=['很多效率工具','给公司带来的收益','都远远高于','员工得到的休息。','这一段继续解释原因','并且给出一个例子。','第三段讲另一件事情','到这里结束。']
def episode():
 text='\n'.join(LINES);evidence=[];segments=[];at=0
 for n,line in enumerate(LINES):
  sid=f'seg-{n:05d}';segments.append({'id':sid,'text':line,'start_ms':n*2000,'end_ms':n*2000+1500})
  evidence.append({'id':'text-'+sid,'kind':'text','locator':{'start':at,'end':at+len(line),'segment_id':sid,'start_ms':n*2000,'end_ms':n*2000+1500}});at+=len(line)+1
 return {'kind':'episode','content':{'text':text,'sha256':'TEST_'+str(hash(text))},'evidence':evidence,'transcript':{'segments':segments},'title':'TEST_ONLY','podcast':{}}
def node(src):return {'id':'n','name':'TEST_ONLY','source_revision':'r','_source':src,'_framework':{},'item':'TEST:a'}

class Context(unittest.TestCase):
 def test_fragment_quote_shows_its_passage_without_inventing_text(self):
  s=episode();t=s['content']['text'];q='都远远高于';start=t.index(q)
  c=fk.evidence_context({'start':start,'end':start+len(q),'quote':q},s)
  self.assertEqual(c['text'][c['quote_start']:c['quote_end']],q)
  self.assertIn('很多效率工具',c['text']);self.assertIn(c['text'],t);self.assertEqual(c['start_ms'],0)
  for piece in (c['before'],c['after']):self.assertIn(piece,t)
 def test_unrecoverable_quote_is_marked_as_a_fragment(self):
  s=episode();c=fk.evidence_context({'start':99999,'end':100000,'quote':'x'},s)
  self.assertTrue(c['fragment']);self.assertEqual(c['text'],'x')
 def test_comparison_receives_whole_passages_not_transcript_lines(self):
  s=episode();rows=cs.paragraphs(node(s),['效率'])
  self.assertGreater(max(len(r['text']) for r in rows),len(LINES[0])*2);self.assertTrue(all(r['text'] in s['content']['text'] for r in rows))
 def test_quote_across_lines_grounds_to_the_exact_source_span(self):
  s=episode();n=node(s);p=cs.paragraphs(n,['效率'])[0];nodes={'n':n}
  pair={'a':'n','b':'n','paragraphs':{'A':[p],'B':[]}}
  with patch('connection_semantic.evidence_error',wraps=fk.evidence_error):
   e=cs.ground({'side':'A','paragraph_id':p['id'],'quote':'很多效率工具给公司带来的收益','why':'TEST'},pair,nodes,'support')
  self.assertIsNotNone(e);self.assertIn('\n',e['quote']);self.assertEqual(s['content']['text'][e['start']:e['end']],e['quote'])
  self.assertIsNone(cs.ground({'side':'A','paragraph_id':p['id'],'quote':'原文没有这句话','why':'TEST'},pair,nodes,'support'))
 def test_article_quote_still_cannot_leave_its_paragraph(self):
  s=episode();s['kind']='article';nodes={'n':{**node(s)}}
  t=s['content']['text'];e={'node_id':'n','paragraph_id':'text-seg-00000','start':0,'end':10,'quote':t[:10],'source_revision':'r','content_sha256':s['content']['sha256']}
  self.assertEqual(fk.evidence_error(e,nodes),'证据段落不匹配');s['kind']='episode';self.assertIsNone(fk.evidence_error(e,nodes))

class Models(unittest.TestCase):
 def setUp(self):
  self.enterContext(patch('codex_backend.deep_capability',return_value={
   'available':True,'can_invoke':True,'status':'VERIFIED','state':'VERIFIED',
   'current_inference_verified':True,'message':'测试授权'}))

 def serve(self,root):
  from server import make_server
  server=make_server(root,0);threading.Thread(target=server.serve_forever,daemon=True).start();self.addCleanup(lambda:(server.shutdown(),server.server_close(),server.store.close()));return server
 def test_settings_validate_each_purpose(self):
  with tempfile.TemporaryDirectory() as root,patch('reader_settings.lock',create=True):
   rs.save(root,{'action':'model','deep_model':'sol61','connections_model':'sol61'})
   self.assertEqual((rs.load(root)['deep_model'],rs.load(root)['connections_model']),('sol61','sol61'))
   # 4393: a stage takes any model whose route is authorized here; authorization, not a fixed list, refuses.
   import model_routes as mr
   auth={'deepseek':{'ok':False,'message':'no key'},'luna56':{'ok':True,'message':''},'luna':{'ok':True,'message':''},'sol61':{'ok':True,'message':''}}
   auth.update(hydrogen={'ok':False,'message':'无额度'},hydrogen_low={'ok':False,'message':'无额度'})
   with patch.object(mr,'authorization',return_value=auth),patch.object(mr,'evidence',return_value={}):
    rs.save(root,{'action':'model','connections_model':'luna'});self.assertEqual(rs.load(root)['connections_model'],'luna')
    with self.assertRaisesRegex(ValueError,'DeepSeek'):rs.save(root,{'action':'model','deep_model':'deepseek'})
    with self.assertRaises(ValueError):rs.save(root,{'action':'model','quick_model':'gpt-9'})
 def test_comparison_route_uses_the_setting_and_never_falls_back(self):
  with tempfile.TemporaryDirectory() as root,patch.dict(os.environ,{'PERSONAL_INSIGHT_MAIN':'1'}):
   server=self.serve(root);rs.save(root,{'action':'model','connections_model':'sol61'})
   with patch('codex_backend.deep_capability',return_value={'available':True,'status':'VERIFIED'}),patch('codex_backend.invoke',return_value={'pairs':[]}) as call:
    model,invoke=server.store.semantic_route();self.assertEqual((model['model'],model['label']),('gpt-6.2-sol','Sol 6.2'))
    invoke('P',{},{'prompt_sha256':'a'*64});cfg=call.call_args.args[2];self.assertEqual(cfg['model'],'gpt-6.2-sol');self.assertIs(cfg['user_click'],True)
   server.store._semantic_capability=None
   with patch('codex_backend.deep_capability',return_value={'available':False,'status':'ACCESS_DENIED','message':'TEST_ONLY denied'}):
    model,_=server.store.semantic_route();self.assertFalse(model['available']);self.assertEqual(model['model'],'gpt-6.2-sol');self.assertEqual(model['message'],'TEST_ONLY denied')
 def test_deep_request_takes_its_model_from_settings(self):
  from test_deep_model_selection import DeepModelTest
  f=DeepModelTest('test_http_routes_new_models_only_when_deep_v2_is_explicit');f.setUp();source={k:v for k,v in f.item.items() if not k.startswith('_')}
  with tempfile.TemporaryDirectory() as root,patch.dict(os.environ,{'PERSONAL_INSIGHT_MAIN':'1','PERSONAL_INSIGHT_DEEP_V2':'1'}):
   folder=Path(root)/'imports/wechat';folder.mkdir(parents=True);(folder/'s.json').write_text(json.dumps(source))
   server=self.serve(root);rs.save(root,{'action':'model','deep_model':'sol61'});item=server.store.imports()[0][0]
   with patch('candidate_clicks.start',return_value={'id':'S','status':'RUNNING'}) as start:
    c=http.client.HTTPConnection('127.0.0.1',server.server_port);c.request('POST','/api/deep',json.dumps({'item':item['_key'],'source_revision':item['_revision'],'contract':'shared-intelligence-v2'}),{'Origin':f'http://127.0.0.1:{server.server_port}','X-Workspace-CSRF':server.token,'Content-Type':'application/json'});r=c.getresponse();r.read();c.close()
   self.assertEqual(r.status,202);self.assertEqual(start.call_args.args[2]['provider_choice'],'sol61')
 def test_find_never_calls_a_model(self):
  import connection_discovery as cd
  self.assertEqual(cd.METHOD,'local-term-overlap-v2')
  with patch('codex_backend.invoke',side_effect=AssertionError('no model')),patch('candidate_provider.invoke',side_effect=AssertionError('no model')):
   self.assertEqual(cd.preliminary({},'TEST:a')['model_calls'],0)

if __name__=='__main__':unittest.main()
