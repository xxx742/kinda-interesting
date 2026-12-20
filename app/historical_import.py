"""Register selected historical Deep analyses from another local data root as unreviewed versions.

Never calls a model, never rebinds a record to a different source revision, never overwrites, and never saves
into My Insights. Records are copied byte-for-byte so their analysis identity and provenance stay unchanged."""
from paths import DATA_ROOT
import argparse,datetime,hashlib,json,os,re
from pathlib import Path
import deep_reader_v2,shared_intelligence,shared_intelligence_v2,source_locations as sl
from insight_runtime import analysis_descriptor,historical_imports
CONTRACTS={'deep-reader-v2':deep_reader_v2,'shared-intelligence-v1':shared_intelligence,'shared-intelligence-v2':shared_intelligence_v2}
LEDGER='workspace/historical-imports.jsonl';LEDGER_VERSION='historical-import-v1'
def sha(b):return hashlib.sha256(b).hexdigest()
def ledger(root):return dict(historical_imports(root))
def sources(root):
    found={}
    for p in sorted((Path(root)/'imports').glob('*/*.json')):
        if p.is_symlink():continue
        try:v=json.loads(p.read_text())
        except (ValueError,OSError):continue
        if isinstance(v,dict) and isinstance(v.get('source'),dict):found.setdefault(v['source'].get('record_id'),[]).append(v)
    return found
def check(source_root,target_root,name,catalog=None):
    """Return a planned row; raises ValueError with the reason a record cannot be imported."""
    if not re.fullmatch(r'deep-[a-z0-9-]+\.json',name):raise ValueError('Not a Deep analysis file name')
    path=Path(source_root)/'insight-results'/name
    if path.is_symlink() or not path.is_file():raise ValueError('Source record missing or a symlink')
    raw=path.read_bytes();record=json.loads(raw)
    if record.get('status')!='SUCCESS' or record.get('user_confirmed') is not False:raise ValueError('Only successful, unconfirmed analyses can be registered')
    contract=CONTRACTS.get(record.get('method_version'))
    if not contract:raise ValueError('Unsupported contract '+str(record.get('method_version')))
    candidates=(catalog if catalog is not None else sources(target_root)).get(record.get('source_id'),[])
    item=next((v for v in candidates if v['content'].get('sha256')==record.get('content_sha256') and sl.revision(v)==record.get('source_revision')),None)
    if item is None:raise ValueError('Target has no source with the same content and revision; not rebinding')
    contract.validate_record(record,item)
    analysis_id=analysis_descriptor(item,record)['analysis_id']
    target=Path(target_root)/'insight-results'/name
    if target.is_symlink():raise ValueError('Target is a symlink')
    state='ALREADY_PRESENT' if target.exists() and target.read_bytes()==raw else 'CONFLICT' if target.exists() else 'READY'
    if state=='CONFLICT':raise ValueError('A different record with this name already exists in the target')
    return {'file':name,'sha256':sha(raw),'analysis_id':analysis_id,'source_id':record['source_id'],'source_title':item.get('title'),'source_revision':record['source_revision'],'contract':record['method_version'],'guidance_revision':record.get('guidance_revision'),'model':record.get('model'),'effort':record.get('effort'),'generated_at':record.get('generated_at'),'mode':record.get('mode'),'state':state,'_raw':raw}
def apply(source_root,target_root,names,classification,actor):
    catalog=sources(target_root);known=ledger(target_root);rows=[check(source_root,target_root,n,catalog) for n in names]
    out=[]
    for r in rows:
        raw=r.pop('_raw')
        if r['state']=='READY':
            target=Path(target_root)/'insight-results'/r['file']
            with open(target,'xb') as f:f.write(raw);f.flush();os.fsync(f.fileno())
        if r['analysis_id'] not in known:
            entry={'schema_version':LEDGER_VERSION,**{k:v for k,v in r.items() if k!='state'},'from_data_root':str(Path(source_root).resolve()),'classification':classification,'actor':actor,'imported_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'user_reviewed':False,'saved_to_my_insights':False,'model_called':False}
            ledger_path=Path(target_root)/LEDGER;ledger_path.parent.mkdir(parents=True,exist_ok=True)
            with open(ledger_path,'a') as f:f.write(json.dumps(entry,ensure_ascii=False,sort_keys=True)+'\n');f.flush();os.fsync(f.fileno())
        out.append(r)
    return out
if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--from',dest='source',required=True);ap.add_argument('--to',default=str(DATA_ROOT));ap.add_argument('names',nargs='+');ap.add_argument('--apply',action='store_true');ap.add_argument('--actor',default='Claude agent · user-authorized historical import');ap.add_argument('--classification',choices=['HISTORICAL_UNREVIEWED','SUPERSEDED_CONTRACT_VERSION'],default='HISTORICAL_UNREVIEWED')
    a=ap.parse_args()
    if a.apply:rows=apply(a.source,a.to,a.names,a.classification,a.actor)
    else:
        rows=[];catalog=sources(a.to)
        for n in a.names:
            try:r=check(a.source,a.to,n,catalog);r.pop('_raw');rows.append(r)
            except (ValueError,KeyError) as ex:rows.append({'file':n,'state':'REFUSED','reason':str(ex)})
    print(json.dumps(rows,ensure_ascii=False,indent=1))
