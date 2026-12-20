"""Bounded, read-only real-content audit runner. No model calls or knowledge writes.

A manifest freezes source/Quick versions and operator evidence judgements. Automatic
checks validate bindings/quotes, never certify semantic truth or external facts.
"""
from paths import DATA_ROOT
import argparse,json,re,hashlib
from pathlib import Path
from collections import Counter
import editorial as ed

def source_identity(item):
    text=item['content']['text'];intro=text[:900]
    original=re.search(r'本文来自微信公众号[：:]\s*([^，,\n]+)',intro)
    first=re.search(r'本文首发于[^\n]*?[“"]([^”"]+)[”"]',intro)
    author=re.search(r'作者\s*[：:｜|]\s*([^，,\n]+)',intro)
    footer=re.search(r'(?m)^作者\s*[:：]\s*([^\n]+)',text[-240:])
    if author and footer and author.start()==max(0,len(text)-240)+footer.start():author=None
    return {'original_publisher':(original or first)[1].strip() if original or first else None,
            'author':author[1].strip() if author else None,'reposting_publisher':item['source']['name'],
            'acquisition_platform':item['source']['system'],
            'evidence':(original or first or author)[0] if original or first or author else None,
            'footer_author':footer[1].strip() if footer else None,
            'attribution_conflict':bool(author and footer and author[1].strip()!=footer[1].strip())}

def bounded(root,relative):
    p=(root/relative).resolve()
    if not p.is_relative_to(root.resolve()) or (root/relative).is_symlink():raise ValueError('Manifest path escapes private root')
    return p

def check_sample(root,row):
    item=json.loads(bounded(root,row['source_path']).read_text());q=json.loads(bounded(root,row['quick_path']).read_text());errors=[]
    checks={'source_revision':ed.digest(item)==row['source_revision'],'body_hash':hashlib.sha256(item['content']['text'].encode()).hexdigest()==row['content_sha256'],'record_id':item['source']['record_id']==row['record_id'],'title':item['title']==row['title'],'quick_version':ed.digest(q)==row['quick_version'],'quick_binding':ed.quick_error(item,q) is None,'source_identity':source_identity(item)==row['source_identity']}
    for ref in row['inspection_evidence']:
        e=next((e for e in item['evidence'] if e['id']==ref['id'] and e['kind']=='text'),None)
        if not e or ref['quote'] not in item['content']['text'][e['locator']['start']:e['locator']['end']]:errors.append('Inspection quote mismatch')
    for record in row['editorial']:
        batch=json.loads(bounded(root,record['batch_path']).read_text())
        pick=next((p for p in batch['picks'] if ed.digest(p)==record['pick_sha256']),None)
        if ed.digest(batch)!=record['batch_sha256'] or not pick:errors.append('Editorial historical version mismatch')
    for ref in row.get('deep_records',[]):
        a=json.loads(bounded(root,ref['path']).read_text())
        if ed.digest(a)!=ref['sha256'] or a.get('source_id')!=item['source']['record_id'] or a.get('content_sha256')!=item['content']['sha256']:errors.append('Deep binding mismatch')
        if a.get('schema_version')=='argument-v1':
            ids={e['id'] for e in item['evidence']}
            for step in a.get('steps',[]):
                if step.get('support_status') not in ('SOURCE-SUPPORTED','AI-INFERRED','UNVERIFIED') or not set(step.get('evidence_ids',[]))<=ids or step.get('support_status')=='SOURCE-SUPPORTED' and not step.get('evidence_ids'):errors.append('Legacy Deep evidence/label mismatch')
        if a.get('schema_version')=='argument-v2':
            try:
                from argument_contract import validate
                validate(a,item)
            except (KeyError,ValueError,TypeError) as e:errors.append('Deep atomic validation: '+str(e))
    return {'sample':row['sample'],'checks':checks,'errors':errors,'status':'PASS' if all(checks.values()) and not errors else 'FAIL'}

def evaluate(root,manifest):
    rows=manifest['samples'];checks=[check_sample(root,r) for r in rows]
    return {'schema_version':'content-quality-check-v1','samples':len(rows),'technical_pass':sum(r['status']=='PASS' for r in checks),'technical_fail':sum(r['status']=='FAIL' for r in checks),'quick_classifications':dict(Counter(r['quick_review']['classification'] for r in rows)),'editorial_classifications':dict(Counter(e['classification'] for r in rows for e in r['editorial'])),'attribution_conflicts':sum(r['source_identity']['attribution_conflict'] for r in rows),'unread_image_samples':sum(bool(r['media']) for r in rows),'checks':checks,'scope':'Binding/exact-quote checks only. Semantic judgements are direct-source operator annotations, not model self-scoring.'}

if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--data-root',type=Path,default=DATA_ROOT);ap.add_argument('--manifest',required=True,type=Path);args=ap.parse_args()
    result=evaluate(args.data_root,json.loads(args.manifest.read_text()));print(json.dumps(result,ensure_ascii=False,indent=2));raise SystemExit(bool(result['technical_fail']))
