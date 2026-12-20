import copy, hashlib, http.client, json, tempfile, threading, unittest
from pathlib import Path
from server import Store,make_server,Conflict,safe_path,validate_item

class WorkspaceTest(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name);self.folder=self.root/'imports/wechat';self.folder.mkdir(parents=True)
  text='标题😀<script>alert(1)</script>正文';h=hashlib.sha256(text.encode()).hexdigest()
  self.item={'schema_version':'1.0','id':'example','kind':'article','title':'<img src=x onerror=alert(1)>','source':{'system':'wechat','name':'Synthetic fixture','url':'javascript:alert(1)','published_at':None,'captured_at':'2026-10-15T00:00:00Z','record_id':'x'},'access':{'status':'full','reason':'Test only'},'content':{'text':text,'sha256':h},'evidence':[{'id':'e1','kind':'text','content_sha256':h,'locator':{'start':0,'end':3}}],'recommendation':{'priority':'READ','reasons':[],'evidence_ids':['e1'],'method':'fixture test'},'processing':{'status':'complete','limitations':['Test only'],'is_fixture':True},'candidates':[{'id':'c1','text':'Machine claim','evidence_ids':['e1'],'counterarguments':[],'limitations':[]}]}
  self.write();self.store=Store(self.root)
 def tearDown(self):self.store.close();self.tmp.cleanup()
 def write(self,name='1.json',item=None): (self.folder/name).write_text(json.dumps(item or self.item))
 def event(self,action,version=None,**kw):return self.store.mutate({'version':len(self.store.events) if version is None else version,'item':'wechat:example','source_revision':self.store.snapshot()['items'][0]['_revision'],'candidate':'c1','action':action,'text':'My own judgment' if action=='revise' else '',**kw})
 def test_transcript_raw_asr_identity_is_rechecked_in_data_boundary(self):
  # SYNTHETIC: exercises on-disk derivative integrity, not speech quality.
  from transcript_evidence import coverage_report
  raw=self.root/'raw.json';raw.write_text(json.dumps({'transcription':[{'offsets':{'from':0,'to':1000},'text':'SYNTHETIC ASR'}]}))
  audio=self.root/'synthetic.mp3';audio.write_bytes(b'synthetic test media')
  audio_sha=hashlib.sha256(audio.read_bytes()).hexdigest()
  item=copy.deepcopy(self.item);text='SYNTHETIC ASR';content_sha=hashlib.sha256(text.encode()).hexdigest()
  segment={'id':'seg-00001','start_ms':0,'end_ms':1000,'text':text}
  item.update(kind='episode',content={'text':text,'sha256':content_sha},audio={'path':'synthetic.mp3','sha256':audio_sha,'duration_ms':1000},candidates=[])
  item['evidence']=[{'id':'e1','kind':'text','content_sha256':content_sha,'locator':{'start':0,'end':len(text),'segment_id':'seg-00001','start_ms':0,'end_ms':1000}}]
  item['transcript']={'version':'synthetic-test','coverage':'FULL_ASR_UNREVIEWED','audio_sha256':audio_sha,'text_sha256':content_sha,'segments':[segment],'quality_report':coverage_report([segment],1000),'provenance':{'raw_asr_path':'raw.json','raw_asr_sha256':hashlib.sha256(raw.read_bytes()).hexdigest(),'audio_sha256':audio_sha,'model_sha256':'a'*64,'tool_version':'synthetic','processed_at':'2026-10-17T00:00:00Z','processing_seconds':1,'model_name':'synthetic'}}
  validate_item(item,self.root)
  raw.write_bytes(b'{"synthetic":"tampered"}')
  with self.assertRaisesRegex(ValueError,'Raw ASR SHA mismatch'):validate_item(item,self.root)
  raw.unlink()
  with self.assertRaisesRegex(ValueError,'Raw ASR missing'):validate_item(item,self.root)
  item['transcript']['provenance']['raw_asr_path']='../outside.json'
  with self.assertRaisesRegex(ValueError,'Unsafe path'):validate_item(item,self.root)
  item['transcript']['provenance']['raw_asr_path']='raw.json'
  with raw.open('wb') as f:f.truncate(100*1024*1024+1)
  with self.assertRaisesRegex(ValueError,'exceeds 100 MiB'):validate_item(item,self.root)
 def test_interest_feedback_persists_without_changing_reading_or_confirmation(self):
  self.event('feedback',candidate=None,text='read')
  self.event('feedback',candidate=None,text='interested')
  self.store.close();self.store=Store(self.root)
  self.assertEqual(self.store.snapshot()['daily_brief']['interest']['wechat:example'],'interested')
  self.assertEqual([e['text'] for e in self.store.events if e['text'] in ('unread','reading','read','saved')],['read'])
  self.assertFalse(any(e['action']=='confirm' for e in self.store.events))
  self.event('feedback',candidate=None,text='not_interested')
  self.event('feedback',candidate=None,text='interest_reset')
  self.assertEqual(self.store.snapshot()['daily_brief']['interest']['wechat:example'],'interest_reset')
  next_event=self.store.log/f'{len(self.store.events)+1:010d}.json'
  self.store.close();next_event.write_text('{broken');self.store=Store(self.root)
  self.assertEqual(self.store.snapshot()['daily_brief']['interest'],{})
 def test_flow_restart_snapshot_export(self):
  self.event('challenge',text='Maybe false');self.event('revise');self.event('confirm')
  a=self.store.export({'version':3,'item':'wechat:example','candidate':'c1'}); b=self.store.export({'version':3,'item':'wechat:example','candidate':'c1'});self.assertNotEqual(a,b)
  self.assertIn('My own judgment',(self.root/a['file']).read_text());self.assertIn('Original evidence snapshot',(self.root/a['file']).read_text())
  self.store.close();self.store=Store(self.root);self.assertEqual(len(self.store.events),3)
  self.item['candidates']=[];self.item['content']['text']='new content';self.item['content']['sha256']=hashlib.sha256(b'new content').hexdigest();self.item['evidence']=[];self.item['recommendation'].update(priority='CANNOT_ASSESS',evidence_ids=[]);self.write()
  view=self.store.snapshot()['items'][0];self.assertTrue(view['candidates'][0]['_stale']);self.assertEqual(view['candidates'][0]['_review_source']['content']['text'][:3],'标题😀')
  (self.folder/'1.json').unlink();self.assertTrue(self.store.snapshot()['items'][0]['_source_unavailable']);self.event('reopen');self.assertEqual(len(self.store.events),4)
 def test_schema_evidence_duplicates(self):
  self.write('2.json');self.assertEqual(self.store.snapshot()['duplicates'],1)
  broken=copy.deepcopy(self.item);broken['evidence'][0]['locator']['end']=10000;self.write('bad.json',broken)
  broken=copy.deepcopy(self.item);del broken['title'];self.write('bad2.json',broken)
  broken=copy.deepcopy(self.item);broken['content']['sha256']='a'*64;self.write('bad3.json',broken)
  self.assertEqual(len(self.store.snapshot()['quarantine']),3)
  self.assertEqual(self.store.snapshot()['items'][0]['content']['text'][:3],'标题😀')
 def test_conflict_lock_recovery(self):
  with self.assertRaisesRegex(ValueError,'Another workspace'):Store(self.root)
  self.event('confirm',version=0)
  with self.assertRaises(Conflict):self.event('reject',version=0)
  (self.store.log/'0000000002.tmp').write_text('unfinished')
  self.store.close();self.store=Store(self.root);self.assertEqual(len(self.store.events),1);self.assertTrue(self.store.recovery)
  self.event('reopen');self.assertEqual(len(self.store.events),2)
 def test_corrupt_history_readonly_and_isolated_feedback(self):
  self.event('feedback',candidate=None,text='read')
  self.assertEqual(self.store.snapshot()['items'][0]['candidates'][0]['text'],'Machine claim')
  self.store.close();(self.root/'workspace/events/0000000002.json').write_text('{broken')
  self.store=Store(self.root);self.assertTrue(self.store.recovery)
  with self.assertRaisesRegex(ValueError,'History damaged'):self.event('confirm')
 def test_corrupt_rejection_does_not_reauthorize_export(self):
  self.event('confirm');self.event('reject');self.store.close()
  (self.root/'workspace/events/0000000002.json').write_text('{broken')
  self.store=Store(self.root)
  self.assertFalse(self.store.snapshot()['history_reliable'])
  self.assertEqual(self.store.events[-1]['action'],'confirm')
  with self.assertRaisesRegex(ValueError,'History damaged'):
   self.store.export({'version':1,'item':'wechat:example','candidate':'c1'})
  self.assertFalse((self.root/'exports').exists())
 def test_stale_review_event_uses_one_original_snapshot(self):
  original=self.event('confirm')
  self.item['title']='New source title';self.item['content']['text']='replacement evidence'
  h=hashlib.sha256(self.item['content']['text'].encode()).hexdigest();self.item['content']['sha256']=h
  self.item['evidence'][0]['content_sha256']=h;self.item['evidence'][0]['locator']={'start':0,'end':11};self.write()
  stale=self.event('challenge',text='Question against original evidence')
  self.assertNotEqual(self.store.snapshot()['items'][0]['_revision'],original['source_revision'])
  for key in ('source_revision','source_title','source_content_sha256','evidence','source_snapshot'):
   self.assertEqual(stale[key],original[key],key)
  self.assertEqual(stale['source_content_sha256'],stale['source_snapshot']['content']['sha256'])
  self.assertEqual(stale['evidence'][0]['content_sha256'],stale['source_content_sha256'])
 def test_source_revision_conflict(self):
  old=self.store.snapshot()['items'][0]['_revision'];self.item['title']='Reimported';self.write()
  with self.assertRaises(Conflict):self.event('confirm',source_revision=old)
  self.assertEqual(self.store.events,[])
 def test_parallel_stale_writers(self):
  results=[]
  def write():
   try:self.event('confirm',version=0);results.append('ok')
   except Conflict:results.append('conflict')
  a=threading.Thread(target=write);b=threading.Thread(target=write);a.start();b.start();a.join();b.join()
  self.assertEqual(sorted(results),['conflict','ok']);self.assertEqual(len(list(self.store.log.glob('*.json'))),1)
 def test_paths_audio(self):
  for path in ('../escape','/tmp/escape','audio/../../escape'):
   with self.assertRaises(ValueError):safe_path(self.root,path)
  (self.root/'link').symlink_to('/tmp')
  with self.assertRaises(ValueError):safe_path(self.root,'link/escape')
  item=copy.deepcopy(self.item);item['audio']={'path':'../audio.wav','sha256':'a'*64,'duration_ms':10}
  with self.assertRaises(ValueError):validate_item(item,self.root)
 def test_user_create_no_auto_confirmation(self):
  self.item['candidates']=[];self.write();e=self.event('create',candidate=None,text='I think this matters',evidence_ids=['e1']);self.assertEqual(e['action'],'create');self.assertEqual(self.store.snapshot()['items'][0]['candidates'][0]['text'],'I think this matters')
 def test_create_alongside_existing_review_keeps_both_histories(self):
  later=copy.deepcopy(self.item['evidence'][0]);later['id']='later';later['locator']={'start':3,'end':9}
  self.item['evidence'].append(later);self.write()
  confirmed=self.event('confirm')
  created=self.event('create',candidate=None,text='My later-passage claim',evidence_ids=['later'])
  self.assertEqual(self.store.events[0],confirmed)
  self.assertEqual(created['action'],'create');self.assertEqual(created['evidence'],[later])
  candidates=self.store.snapshot()['items'][0]['candidates']
  self.assertEqual({c['id'] for c in candidates},{'c1',created['candidate']})
  with self.assertRaisesRegex(ValueError,'Explicit current confirmation'):
   self.store.export({'version':2,'item':'wechat:example','candidate':created['candidate']})
 def test_http_csrf_static_range(self):
  self.store.close();server=make_server(self.root,0);self.store=server.store;t=threading.Thread(target=server.serve_forever,daemon=True);t.start();port=server.server_port
  def req(method,path,body=None,headers={}):
   c=http.client.HTTPConnection('127.0.0.1',port);c.request(method,path,body,headers);r=c.getresponse();data=r.read();c.close();return r.status,dict(r.headers),data
  try:
   status,h,b=req('GET','/api/state');self.assertEqual(status,200);token=json.loads(b)['csrf'];self.assertNotIn('Access-Control-Allow-Origin',h)
   payload=json.dumps({'version':0,'item':'wechat:example','candidate':'c1','source_revision':server.store.snapshot()['items'][0]['_revision'],'action':'confirm','text':''})
   self.assertEqual(req('POST','/api/event',payload,{'Origin':'http://evil.test','X-Workspace-CSRF':token})[0],403)
   self.assertEqual(req('POST','/api/event',payload,{'Origin':f'http://127.0.0.1:{port}','X-Workspace-CSRF':token})[0],200)
   self.assertEqual(req('GET','/../../server.py')[0],400)
   audio=self.root/'audio';audio.mkdir();(audio/'demo.wav').write_bytes(b'abcdefghij')
   self.item['audio']={'path':'audio/demo.wav','sha256':hashlib.sha256(b'abcdefghij').hexdigest(),'duration_ms':100};self.write()
   status,h,b=req('GET','/api/audio/wechat%3Aexample',headers={'Range':'bytes=2-5'});self.assertEqual((status,b),(206,b'cdef'));self.assertIn('Content-Range',h)
   (audio/'demo.wav').write_bytes(b'changed');self.assertEqual(req('GET','/api/audio/wechat%3Aexample')[0],400)
  finally:server.shutdown();server.server_close()
if __name__=='__main__':unittest.main(verbosity=2)
