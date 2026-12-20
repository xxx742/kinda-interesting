"""Resumable bounded Quick Insight runner over existing imports; no acquisition/deep run."""
import argparse,datetime,json
from pathlib import Path
from insight_runtime import DATA,quick_batch,record_path
from insight_view import model_config

def run(batch_size=4,limit=None):
 execution_stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%S%f')
 config=model_config();receipt=json.loads((DATA/'overnight/20261017/model.json').read_text())
 if not receipt.get('smoke_passed'):raise SystemExit('Real model smoke required before batch')
 items=[json.loads(p.read_text()) for kind in ['wechat','rss','podcast'] for p in sorted((DATA/'imports'/kind).glob('*.json'))]
 items=[i for i in items if i['source']['system'] in ['WeChatRSS','ArticleRSS','PublisherRSS']]
 items=list({(i['source']['record_id'],i['content']['sha256']):i for i in items}.values())
 pending=[i for i in items if not record_path(i,config).exists()];pending=pending[:limit] if limit else pending
 summary={'total':len(items),'reused':len(items)-sum(not record_path(i,config).exists() for i in items),'attempted':len(pending),'success':0,'failed':0,'batches':[]}
 for offset in range(0,len(pending),batch_size):
  rows=pending[offset:offset+batch_size];stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%S%f');folder=DATA/'model-runs'/('quick-'+stamp)
  entry={'run':str(folder),'ids':[i['source']['record_id'] for i in rows]}
  try:
   quick_batch(rows,config,folder);entry['status']='SUCCESS'
  except Exception as e:
   entry.update(status='FAILED',error=str(e))
   failure=DATA/'insight-results'/'failures';failure.mkdir(parents=True,exist_ok=True)
   for i in rows:
    if not record_path(i,config).exists():
     (failure/(record_path(i,config).stem+'-'+stamp+'.json')).write_text(json.dumps({'status':'FAILED','record_id':i['source']['record_id'],'content_sha256':i['content']['sha256'],'requested':config,'run':str(folder),'error':str(e),'generated_at':stamp},ensure_ascii=False,indent=2))
  entry['saved_count']=sum(record_path(i,config).exists() for i in rows);entry['unsaved_count']=len(rows)-entry['saved_count'];summary['success']+=entry['saved_count'];summary['failed']+=entry['unsaved_count']
  summary['batches'].append(entry);(DATA/'overnight/20261017/batch-progress.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2));print(json.dumps(entry,ensure_ascii=False),flush=True)
 receipt_path=DATA/'overnight/20261017'/('batch-'+execution_stamp+'.json')
 with receipt_path.open('x') as f:json.dump(summary,f,ensure_ascii=False,indent=2)
 return summary
if __name__=='__main__':
 a=argparse.ArgumentParser();a.add_argument('--batch-size',type=int,default=4);a.add_argument('--limit',type=int);args=a.parse_args()
 if not 1<=args.batch_size<=4:a.error('batch-size must be 1..4')
 print(json.dumps(run(args.batch_size,args.limit),ensure_ascii=False,indent=2))
