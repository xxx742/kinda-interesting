"""Append-only human relationship reviews in the isolated RC2 control domain."""
import json
import re
import fcntl
from pathlib import Path
import knowledge_publisher as kp

TYPES={'complements','challenges','refines','applies_to'}
STATES={'Candidate','Reviewed','Rejected'}

def base(data):return kp.child(data,'release-v07-rc2/20261018')

def validate(row,bundles):
    if row.get('schema_version')!='framework-relation-v1' or not re.fullmatch(r'[a-z][a-z0-9-]{1,60}',row.get('id','')):raise kp.PublicationError('Invalid relationship identity/schema')
    if row.get('type') not in TYPES or row.get('status') not in STATES:raise kp.PublicationError('Invalid relationship type/status')
    endpoints=[]
    for side in ('from','to'):
        e=row.get(side,{})
        fid=e.get('version_id')
        if fid not in bundles or e.get('node_id')!='framework-'+fid:raise kp.PublicationError('Endpoint version changed; relationship requires review')
        endpoints.append(fid)
    if endpoints[0]==endpoints[1]:raise kp.PublicationError('Self relationship refused')
    for field in ('rationale','applicability','counterexample'):
        if not isinstance(row.get(field),str) or not row[field].strip():raise kp.PublicationError('Missing relationship '+field)
    if type(row.get('review_revision')) is not int or row['review_revision']<0:raise kp.PublicationError('Invalid review revision')
    if row['status']=='Reviewed' and (not isinstance(row.get('reviewer'),str) or not row['reviewer'].strip() or not row.get('review_note') or row['review_revision']==0):raise kp.PublicationError('Reviewed requires explicit human review')
    evidence=row.get('evidence');covered=set()
    if not isinstance(evidence,list) or not evidence:raise kp.PublicationError('Missing relationship evidence')
    for ref in evidence:
        fid=ref.get('framework_version')
        if fid not in endpoints:raise kp.PublicationError('Evidence not bound to relationship endpoint')
        source=bundles[fid][2];e=next((e for e in source['evidence'] if e['id']==ref.get('evidence_id') and e['kind']=='text'),None)
        if not e or not isinstance(ref.get('quote'),str) or not ref['quote'].strip():raise kp.PublicationError('Missing evidence anchor/quote')
        loc=e['locator']
        if ref['quote'] not in source['content']['text'][loc['start']:loc['end']]:raise kp.PublicationError('Relationship evidence quote mismatch')
        covered.add(fid)
    if covered!=set(endpoints):raise kp.PublicationError('Both endpoints require evidence')
    return row

def load(data,ids,bundles):
    result=[]
    for rid in ids:
        if not re.fullmatch(r'[a-z][a-z0-9-]{1,60}',rid):raise kp.PublicationError('Unsafe relation ID')
        folder=kp.child(base(data),'control/relations/'+rid);files=sorted(folder.glob('*.json'))
        if not files:raise kp.PublicationError('Missing relationship history')
        previous=None
        for index,path in enumerate(files):
            if path.name!=f'{index:06}.json':raise kp.PublicationError('Relationship history gap')
            row=kp.read_json(path)
            if row.get('review_revision')!=index or row.get('previous_sha256')!=(kp.objhash(previous) if previous else None) or row.get('id')!=rid:raise kp.PublicationError('Relationship history inconsistent')
            if previous:
                for field in ('id','schema_version','from','to','type','rationale','evidence','applicability','counterexample'):
                    if row[field]!=previous[field]:raise kp.PublicationError('Review cannot silently rebind a relationship')
            validate(row,bundles);previous=row
        result.append(previous)
    return result

def review(data,selection,rid,status,reviewer,expected,note):
    if status not in STATES or not isinstance(reviewer,str) or not reviewer.strip() or not note.strip():raise kp.PublicationError('Explicit decision, reviewer and review note required')
    config=kp.read_json(kp.child(base(data),'control/selection.json'))
    if config['framework_ids']!=sorted(selection) or rid not in config['relation_ids']:raise kp.PublicationError('Review selection mismatch')
    bundles={fid:kp.verify_bundle(data,fid) for fid in selection}
    folder=kp.child(base(data),'control/relations/'+rid)
    with kp.child(folder,'review.lock').open('a+') as lock:
        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError as exc:raise kp.PublicationError('Review busy') from exc
        current=load(data,[rid],bundles)[0]
        if current['review_revision']!=expected:raise kp.PublicationError('Review revision changed; inspect queue again')
        row={**current,'status':status,'reviewer':reviewer.strip(),'review_note':note.strip(),'review_revision':expected+1,'previous_sha256':kp.objhash(current)}
        validate(row,bundles)
        kp.exclusive_note(kp.child(folder,f'{expected+1:06}.json'),kp.encoded(row)+'\n')
        return {'id':rid,'status':status,'review_revision':row['review_revision'],'vault_writes':0,'next':'Preview then publish the same RC2 Vault; knowledge confirmations are unchanged.'}
