"""Synthetic offline acceptance: no provider, model, audio or canonical writes."""
import datetime as dt,json,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch,Mock
import podcast_policy as policy
import publisher_sync as rss
import reader_settings as settings
NOW=dt.datetime(2026,10,22,10,tzinfo=dt.timezone.utc)

def xml():
    rows=[]
    for guid,date in [('boundary','Fri, 02 Oct 2026 00:00:00 +0200'),('today','Thu, 22 Oct 2026 07:00:00 +0200'),('old','Thu, 01 Oct 2026 23:59:59 +0200'),('missing',''),('naive','Thu, 22 Oct 2026 07:00:00'),('future','Fri, 23 Oct 2026 00:00:00 +0200')]:
        rows.append(f'<item><guid>{guid}</guid><link>https://example.com/{guid}</link><title>如何理解成本 {guid}</title><description>Shownotes: synthetic mechanism</description><pubDate>{date}</pubDate><enclosure url="https://example.com/{guid}.mp3"/></item>')
    return ('<rss><channel><title>Synthetic show</title>'+''.join(rows)+'</channel></rss>').encode()

class Intake(unittest.TestCase):
    def test_paris_inclusive_dates_dst_and_no_retrieval_fallback(self):
        self.assertEqual(tuple(map(str,policy.window(NOW))),('2026-10-02','2026-10-22'))
        for value,state in [('2026-10-01T22:00:00Z','ACTIVE'),('2026-10-01T21:59:59Z','ARCHIVE'),('2026-10-22T21:59:59Z','ACTIVE'),('2026-10-22T22:00:00Z','FUTURE'),(None,'DATE_REQUIRED'),('2026-10-22','DATE_REQUIRED'),('garbage','DATE_REQUIRED')]:self.assertEqual(policy.eligibility(value,NOW),state)
        self.assertEqual(policy.eligibility('2026-10-05T22:00:00Z',dt.datetime(2026,10,26,12,tzinfo=dt.timezone.utc)),'ACTIVE')
    def test_subscription_refresh_filters_before_import_dedup_and_revision(self):
        with tempfile.TemporaryDirectory() as tmp,patch.object(rss,'fetch_feed',return_value=xml()) as fetch,patch('podcast_policy.window',return_value=policy.window(NOW)):
            root=Path(tmp);feeds=[('Synthetic show','https://example.com/rss')]
            first=rss.capture(root=root,feeds=feeds)[0]
            self.assertEqual(first['created'],2);self.assertEqual(first['excluded'],{'ARCHIVE':1,'DATE_REQUIRED':2,'FUTURE':1})
            files=list((root/'imports/podcast').glob('*.json'));before={p.name:p.read_bytes() for p in files};self.assertEqual(len(files),2)
            second=rss.capture(root=root,feeds=feeds)[0];self.assertEqual(second['created'],0);self.assertEqual(second['unchanged'],2)
            self.assertEqual(before,{p.name:p.read_bytes() for p in files});self.assertEqual(first['model_calls'],0);self.assertEqual(first['media_fetches'],0)
            self.assertFalse((root/'podcast-work').exists());self.assertFalse((root/'model-runs').exists())
            fetch.return_value=xml().replace(b'Shownotes:',b'Updated shownotes:')
            third=rss.capture(root=root,feeds=feeds)[0];self.assertEqual(third['created'],2)
            self.assertEqual(len({json.loads(p.read_text())['id'] for p in (root/'imports/podcast').glob('*.json')}),2)
            renamed=rss.capture(root=root,feeds=[('Renamed label',feeds[0][1])])[0]
            self.assertEqual(len({json.loads(p.read_text())['id'] for p in (root/'imports/podcast').glob('*.json')}),2)
    def test_settings_edit_disable_and_no_duplicate_subscription(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);row={'kind':'podcast','name':'Synthetic','url':'https://example.com/feed'}
            settings.save(root,row);saved=next(r for r in settings.sources(root) if r['url']==row['url'])
            settings.save(root,{**saved,'name':'Edited','enabled':False});now=next(r for r in settings.sources(root) if r['id']==saved['id']);self.assertEqual(now['name'],'Edited');self.assertFalse(now['enabled'])
            settings.save(root,{**now,'enabled':True});self.assertTrue(next(r for r in settings.sources(root) if r['id']==saved['id'])['enabled'])
    def test_no_unsafe_urls_or_episode_subscriptions(self):
        for url in ['http://example.com/rss','https://127.0.0.1/rss','https://10.0.0.1/rss','https://[::1]/rss','https://localhost/rss','https://foo.local/rss','https://user:secret@example.com/rss','https://example.com:444/rss','file:///tmp/rss','https://example.com/episode/123','https://example.com/rss?token=secret']:
            with self.subTest(url=url),self.assertRaises(ValueError):settings.safe_url(url)
    def test_unchanged_old_quick_never_invokes(self):
        from insight_runtime import quick_batch
        old={'kind':'episode','source':{'published_at':'2020-01-01T00:00:00Z'}}
        with tempfile.TemporaryDirectory() as tmp,patch('insight_runtime.invoke') as invoke:
            quick_batch([old],{'model':'synthetic','effort':'medium'},Path(tmp)/'run',data=Path(tmp));invoke.assert_not_called()
    def test_model_auth_no_codex_credentials(self):
        import candidate_provider
        with patch.object(Path,'read_text',side_effect=AssertionError('must never read account token')):
            with self.assertRaises(ValueError):candidate_provider.credentials({'provider':'codex-account'})
        with tempfile.TemporaryDirectory() as tmp,patch.dict('os.environ',{'DEEPSEEK_API_KEY':''}):
            models=settings.models(tmp);self.assertEqual(models[0]['state'],'setup-needed');self.assertTrue(all(not m['generation'] for m in models))
            with self.assertRaises(ValueError):settings.save(tmp,{'action':'model','default_model':'luna'})
        with tempfile.TemporaryDirectory() as tmp,patch.dict('os.environ',{'DEEPSEEK_API_KEY':'SYNTHETIC_KEY'}):
            public=settings.view(tmp);self.assertEqual(public['models'][0]['state'],'generate-ready');self.assertNotIn('SYNTHETIC_KEY',json.dumps(public))
    def test_wechat_missing_and_rejected_authorization(self):
        row={'kind':'wechat','name':'Synthetic','url':'http://127.0.0.1:8001/api/rss/ABC=='}
        with tempfile.TemporaryDirectory() as tmp,patch('reader_settings.credential',return_value=None):self.assertEqual(settings.validate(tmp,row)['status'],'AUTH_REQUIRED')
        with tempfile.TemporaryDirectory() as tmp,patch('reader_settings.credential',return_value='SYNTHETIC'),patch('wechatrss_sync.fetch_source',return_value=(None,{'http_status':401})):
            self.assertEqual(settings.validate(tmp,row)['status'],'AUTH_REQUIRED')
    def test_wechat_only_uses_the_configured_origin(self):
        row={'kind':'wechat','name':'Synthetic','url':'http://127.0.0.1:8001/api/rss/ABC=='}
        with patch.dict('os.environ',{'WECHATRSS_ORIGIN':'http://127.0.0.1:8001'}):
            self.assertEqual(settings.normalize(row)['account_id'],'ABC==')
            for invalid in ('http://127.0.0.1:8002/api/rss/ABC==', row['url']+'?token=forbidden', 'https://other.invalid/api/rss/ABC=='):
                with self.assertRaises(ValueError):settings.normalize({**row,'url':invalid})
        with patch.dict('os.environ',{'WECHATRSS_ORIGIN':'https://feeds.example.org'}):
            self.assertEqual(settings.normalize({**row,'url':'https://feeds.example.org/api/rss/ABC=='})['account_id'],'ABC==')
    def test_native_wechat_feed_preserves_publisher_identity_without_api_token(self):
        row={'kind':'wechat','name':'Synthetic','url':'http://127.0.0.1:8001/feed/MP_WXS_123.xml'}
        raw=b'<rss><channel><title>Synthetic</title><item><link>https://mp.weixin.qq.com/s?__biz=MTIz&amp;mid=1&amp;idx=1</link><description>Example text</description></item></channel></rss>'
        with tempfile.TemporaryDirectory() as tmp,patch.dict('os.environ',{'WECHATRSS_ORIGIN':'http://127.0.0.1:8001'}),patch('reader_settings.credential',side_effect=AssertionError('native feed needs no token')),patch('wechatrss_sync.fetch_source',return_value=(raw,{'http_status':200})) as fetch:
            self.assertEqual(settings.normalize(row)['account_id'],'MTIz')
            self.assertEqual(settings.validate(tmp,row)['status'],'VALID')
            fetch.assert_called_once_with('/feed/MP_WXS_123.xml',None,origin='http://127.0.0.1:8001')
    def test_manual_old_episode_metadata_only_supported_adapter(self):
        import podcast_processing as pp
        eid='0'*24;url='https://www.xiaoyuzhoufm.com/episode/'+eid
        with tempfile.TemporaryDirectory() as tmp,patch.object(pp,'fetch_episode',return_value=({'title':'Synthetic old','pubDate':'2020-01-01T00:00:00Z','description':'Synthetic old notes'},eid,url)),patch.object(pp,'download_audio') as audio,patch.object(pp,'transcribe') as asr:
            result=settings.manual_episode(Path(tmp),url);self.assertEqual(result['status'],'IMPORTED');audio.assert_not_called();asr.assert_not_called()
            item=json.loads((Path(tmp)/result['file']).read_text());self.assertEqual(policy.eligibility(item['source']['published_at'],NOW),'ARCHIVE')
    def test_manual_episode_has_description_paragraph_evidence(self):
        import podcast_processing as pp
        from transcript_evidence import description_evidence
        eid='1'*24;url='https://www.xiaoyuzhoufm.com/episode/'+eid;notes='第一段简介\n\n第二段简介'
        with tempfile.TemporaryDirectory() as tmp,patch.object(pp,'fetch_episode',return_value=({'title':'Synthetic','pubDate':'2026-11-10T00:00:00Z','description':notes},eid,url)):
            result=settings.manual_episode(Path(tmp),url);item=json.loads((Path(tmp)/result['file']).read_text())
        text=item['content']['text'];self.assertEqual(item['evidence'],description_evidence(text));self.assertEqual(len(item['evidence']),2)
        self.assertTrue(all(e['kind']=='text' and e['content_sha256']==item['content']['sha256'] for e in item['evidence']))
        self.assertEqual([text[e['locator']['start']:e['locator']['end']] for e in item['evidence']],text.split('\n\n'))
    def test_manual_episode_keeps_https_cover_only(self):
        import podcast_processing as pp
        from podcast_reading import artwork
        eid='2'*24;url='https://www.xiaoyuzhoufm.com/episode/'+eid
        def run(show,episode_image=None):
            ep={'title':'Synthetic','pubDate':'2026-11-10T00:00:00Z','description':'n','podcast':{'pid':'a'*24,'title':'S',**show}}
            if episode_image:ep['image']=episode_image
            with tempfile.TemporaryDirectory() as tmp,patch.object(pp,'fetch_episode',return_value=(ep,eid,url)):
                return json.loads((Path(tmp)/settings.manual_episode(Path(tmp),url)['file']).read_text())
        item=run({'image':{'picUrl':'https://image.xyzcdn.net/a.jpg'}});self.assertEqual(item['podcast']['cover_url'],'https://image.xyzcdn.net/a.jpg');self.assertEqual(artwork(item,'/nonexistent'),'https://image.xyzcdn.net/a.jpg')
        self.assertEqual(run({},{'picUrl':'https://image.xyzcdn.net/e.jpg'})['podcast']['cover_url'],'https://image.xyzcdn.net/e.jpg')
        for bad in ('http://image.xyzcdn.net/a.jpg','https://u:p@image.xyzcdn.net/a.jpg','javascript:1'):self.assertNotIn('cover_url',run({'image':{'picUrl':bad}})['podcast'])
        self.assertIsNone(artwork({**item,'podcast':{k:v for k,v in item['podcast'].items() if k!='podcast_id'}},'/nonexistent'))
    def test_refresh_episode_cover_republishes_with_transcript_kept(self):
        eid='3'*24;base={'id':'xiaoyuzhou-'+eid,'kind':'episode','source':{'system':'Xiaoyuzhou','captured_at':'2026-11-16T10:00:00Z'},'podcast':{'podcast_id':'a'*24,'audio_url':'https://a/x.m4a'},'description_source':{'k':1}}
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp)/'imports/podcast';d.mkdir(parents=True)
            (d/f'xiaoyuzhou-{eid}--aaaa.json').write_text(json.dumps({**base,'transcript':{'segments':[1]},'access':{'status':'full'},'audio':{'sha256':'h'}}))
            (d/f'xiaoyuzhou-{eid}--bbbb.json').write_text(json.dumps({**base,'source':{**base['source'],'captured_at':'2026-11-16T09:00:00Z'}}))
            with patch('podcast_derivative.publish_revision',side_effect=lambda item,root:item) as pub:
                item=settings.refresh_episode_cover(tmp,'Xiaoyuzhou:'+eid,'https://image.xyzcdn.net/c.jpg')
            self.assertEqual((item['podcast']['cover_url'],item['transcript'],item['description_source']),('https://image.xyzcdn.net/c.jpg',{'segments':[1]},{'k':1}))
            self.assertGreater(item['source']['captured_at'],'2026-11-16T10:00:00Z');self.assertNotIn('_revision',item)
            for bad in ('http://a/c.jpg','https://u:p@a/c.jpg'):
                with self.assertRaises(ValueError):settings.refresh_episode_cover(tmp,'Xiaoyuzhou:'+eid,bad)
    def test_editorial_archives_no_duration_score_or_forced_picks(self):
        from lean_editorial import assess,picks
        base={'_key':'synthetic','kind':'episode','title':'如何理解成本','source':{'published_at':'2026-10-20T00:00:00Z','name':'Synthetic'},'content':{'text':'Synthetic description'},'podcast':{'duration':'00:01:00'}}
        a=assess(base,NOW);b=assess({**base,'podcast':{'duration':'10:00:00'}},NOW);self.assertEqual(a['editorial_priority'],b['editorial_priority']);self.assertEqual(a['stage'],'METADATA_ONLY');self.assertEqual(a['reading_depth'],'TRANSCRIBE_FIRST')
        old={**base,'source':{**base['source'],'published_at':'2020-01-01T00:00:00Z'}};self.assertFalse(assess(old,NOW)['recommend']);self.assertEqual(picks([old],NOW),[])
        self.assertFalse(assess({**base,'title':'本周闲聊'},NOW)['recommend'])

if __name__=='__main__':unittest.main()

class AuthorizationAcceptance(unittest.TestCase):
    def test_real_adapter_catalog_check_and_rejection_are_not_generation(self):
        import urllib.error
        from unittest.mock import MagicMock
        with tempfile.TemporaryDirectory() as tmp,patch.dict('os.environ',{'DEEPSEEK_API_KEY':'SYNTHETIC_APP_KEY'}):
            response=MagicMock();response.__enter__.return_value=response;response.status=200;response.read.return_value=b'{"data":[{"id":"deepseek-flash"}]}'
            with patch('urllib.request.urlopen',return_value=response) as request:
                result=settings.verify_model(tmp,'deepseek');self.assertEqual(result['status'],'CATALOG_VISIBLE');self.assertEqual(result['generation_calls'],0);self.assertEqual(request.call_count,1)
                self.assertEqual(settings.models(tmp)[0]['state'],'generate-ready');self.assertNotIn('key_binding',json.dumps(result));self.assertNotIn('SYNTHETIC_APP_KEY',json.dumps(settings.view(tmp)))
            with patch('urllib.request.urlopen',side_effect=urllib.error.HTTPError('https://api.deepseek.com/models',401,'Unauthorized',{},None)):
                self.assertEqual(settings.verify_model(tmp,'deepseek')['status'],'AUTH_REQUIRED');self.assertEqual(settings.models(tmp)[0]['state'],'setup-needed')
    def test_actual_http_settings_boundary_and_no_gpt_generation(self):
        import http.client,threading,hashlib
        from server import make_server
        with tempfile.TemporaryDirectory() as tmp,patch.dict('os.environ',{'PERSONAL_INSIGHT_MAIN':'1'}):
            root=Path(tmp);folder=root/'imports/wechat';folder.mkdir(parents=True);h=hashlib.sha256(b'SYNTHETIC text').hexdigest()
            item={'schema_version':'1.0','id':'synthetic','kind':'article','title':'Synthetic fixture','source':{'system':'wechat','name':'Synthetic','url':'https://example.com/article','published_at':'2026-10-22T00:00:00Z','captured_at':'2026-10-22T00:00:00Z','record_id':'synthetic'},'access':{'status':'full','reason':'Synthetic test only'},'content':{'text':'SYNTHETIC text','sha256':h},'evidence':[],'recommendation':{'priority':'CANNOT_ASSESS','reasons':[],'evidence_ids':[],'method':'Synthetic'},'processing':{'status':'pending','limitations':['SYNTHETIC'],'is_fixture':True}}
            (folder/'synthetic.json').write_text(json.dumps(item));server=make_server(root,0);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start();port=server.server_port
            def request(method,path,body=None,auth=True):
                conn=http.client.HTTPConnection('127.0.0.1',port);headers={'Content-Type':'application/json'}
                if auth:headers.update(Origin=f'http://127.0.0.1:{port}',**{'X-Workspace-CSRF':server.token})
                conn.request(method,path,json.dumps(body) if body else None,headers);res=conn.getresponse();payload=json.loads(res.read());conn.close();return res.status,payload
            try:
                status,view=request('GET','/api/settings');self.assertEqual(status,200);self.assertEqual(len(view['models']),4)
                row={'kind':'podcast','name':'Synthetic local config only','url':'https://example.com/rss'}
                self.assertEqual(request('POST','/api/settings',row,False)[0],403)
                self.assertEqual(request('POST','/api/settings',row)[0],200)
                state=request('GET','/api/state')[1];i=state['items'][0]
                with patch('candidate_provider.invoke',side_effect=AssertionError('no GPT request')):
                    status,error=request('POST','/api/deep',{'item':i['_key'],'source_revision':i['_revision'],'provider_choice':'luna','thinking_objective':'open_discovery'})
                    self.assertEqual(status,400);self.assertIn('只使用 shared-intelligence-v2',error['error'])
                self.assertEqual(request('POST','/api/source-validate',{**row,'url':'https://127.0.0.1/rss'})[0],400)
            finally:server.shutdown();server.server_close();server.store.close()


class RefusedFeed(unittest.TestCase):
    """12-06: feed.xyzfm.space answers every client with a 403 web page; that is a refusal, not a parse error."""
    PAGE=b'<!doctype html>\n<html lang="zh-CN"><head><title>403</title></head><body>403 FORBIDDEN</body></html>'
    def test_web_page_is_reported_as_refused(self):
        with tempfile.TemporaryDirectory() as d,patch.object(rss,'fetch_feed',return_value=self.PAGE):
            (Path(d)/'imports/podcast').mkdir(parents=True)
            r=rss.capture(root=d,feeds=[('面基','https://feed.example.test/x')])[0]
        self.assertEqual(r['status'],'SOURCE_REFUSED');self.assertIn('访问受限',r['error'])
    def test_dtd_in_rss_is_still_refused_as_before(self):
        with self.assertRaises(ValueError) as c:rss.parse_channel(b'<?xml version="1.0"?><!DOCTYPE rss [<!ENTITY x "y">]><rss/>')
        self.assertNotIsInstance(c.exception,rss.SourceRefused)


class AppleDirectoryFallback(unittest.TestCase):
    """12-06: a refused publisher feed is read from Apple Podcasts' public directory, matched by its own feed URL."""
    FEED='https://feed.example.test/show'
    def lookup(self,feed=FEED):
        show={'wrapperType':'track','kind':'podcast','collectionName':'面基','feedUrl':feed,'artworkUrl600':'https://is1.example.test/a.jpg'}
        ep=lambda guid,day:{'wrapperType':'podcastEpisode','episodeGuid':guid,'trackName':'第 '+guid[-1]+' 集','description':'简介：机制 '+guid,'releaseDate':f'2026-10-{day}T08:00:00Z','episodeUrl':'https://media.example.test/'+guid+'.m4a','trackTimeMillis':3725000}
        return lambda params:[show,ep('6b0000000000000000000001','21'),ep('6b0000000000000000000002','20'),ep('6b0000000000000000000003','01')]
    def run_capture(self,root,lookup):
        (root/'publisher').mkdir(parents=True,exist_ok=True)
        (root/'publisher/apple-directory.json').write_text(json.dumps({self.FEED:{'collection_id':1}}))
        with patch.object(rss,'fetch_feed',return_value=RefusedFeed.PAGE),patch.object(rss,'apple_lookup',side_effect=lookup),patch('podcast_policy.window',return_value=policy.window(NOW)):
            return rss.capture(root=root,feeds=[('面基',self.FEED)])[0]
    def test_refused_feed_reads_apple_directory_and_skips_held_episodes(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/'imports/podcast').mkdir(parents=True)
            # an episode the user already imported by its 小宇宙 link
            (root/'imports/podcast/xiaoyuzhou-held.json').write_text(json.dumps({'id':'xiaoyuzhou-6b0000000000000000000002','source':{'system':'Xiaoyuzhou','record_id':'6b0000000000000000000002','name':'面基','url':'u'},'podcast':{}}))
            r=self.run_capture(root,self.lookup())
            self.assertEqual((r['status'],r['transport'],r['created']),('SUCCESS','APPLE_PODCASTS_DIRECTORY',1))
            self.assertEqual(r['excluded']['ALREADY_IMPORTED'],1);self.assertEqual(r['excluded']['ARCHIVE'],1);self.assertEqual(r['model_calls'],0)
            item=json.loads(next(p for p in (root/'imports/podcast').glob('publisher-*.json')).read_text())
            self.assertEqual(item['podcast']['feed_url'],self.FEED)  # still the same subscription
            self.assertEqual(item['source']['url'],'https://www.xiaoyuzhoufm.com/episode/6b0000000000000000000001')
            self.assertEqual(item['podcast']['duration'],'01:02:05');self.assertIn('Apple',item['access']['reason'])
            again=self.run_capture(root,self.lookup())  # the episode we now hold is never rewritten
            self.assertEqual(again['created'],0);self.assertEqual(again['excluded']['ALREADY_IMPORTED'],2)
    def test_directory_entry_that_no_longer_matches_the_feed_fails_closed(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/'imports/podcast').mkdir(parents=True)
            r=self.run_capture(root,self.lookup(feed='https://other.example.test/feed'))
            self.assertEqual(r['status'],'FAILED');self.assertEqual(list((root/'imports/podcast').glob('*.json')),[])
    def test_refused_feed_without_directory_entry_stays_refused(self):
        with tempfile.TemporaryDirectory() as d,patch.object(rss,'fetch_feed',return_value=RefusedFeed.PAGE):
            (Path(d)/'imports/podcast').mkdir(parents=True)
            self.assertEqual(rss.capture(root=d,feeds=[('x','https://feed.example.test/none')])[0]['status'],'SOURCE_REFUSED')
