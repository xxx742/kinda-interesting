"""Raw feed snapshots are kept only for the last few Updates (12-11 (user): last 3; they had grown to 1 GB).
Runs are the workspace/refresh folders named by their UTC start (YYYYMMDDTHHMMSS...); an acquisition folder whose own
timestamp is not older than the Nth newest run's start is kept. WeChat exception: channel logos are read from any
*.sanitized.xml, so every account also keeps its newest snapshot. Never raises into the caller."""
import re,shutil
from pathlib import Path

STAMP=re.compile(r'^\d{4}-?\d{2}-?\d{2}T\d{6}')
DIRS=('publisher/acquisitions','wechat/acquisitions','rss/acquisitions')

def _norm(name):return name.replace('-','')[:15]

def prune(root,keep_updates=3):
    out={'removed':0,'kept':0,'bytes':0}
    try:
        root=Path(root)
        runs=sorted((p.name[:15] for p in (root/'workspace/refresh').iterdir() if p.is_dir() and not p.is_symlink() and p.name[:1].isdigit()),reverse=True) if (root/'workspace/refresh').is_dir() else []
        if keep_updates<1 or len(runs)<keep_updates:return out
        cut=runs[keep_updates-1];logos=set()
        for rel in DIRS:
            base=root/rel
            if not base.is_dir():continue
            folders=sorted((p for p in base.iterdir() if p.is_dir() and not p.is_symlink() and STAMP.match(p.name)),key=lambda p:_norm(p.name),reverse=True)
            for p in folders:
                keep=_norm(p.name)>=cut
                if rel.startswith('wechat'):
                    try:xml={x.name for x in p.glob('*.sanitized.xml')}
                    except OSError:xml=set()
                    if xml-logos:keep=True
                    if keep:logos|=xml
                if keep:out['kept']+=1;continue
                try:size=sum(f.stat().st_size for f in p.rglob('*') if f.is_file() and not f.is_symlink())
                except OSError:size=0
                try:shutil.rmtree(p);out['removed']+=1;out['bytes']+=size
                except OSError:out['kept']+=1
    except Exception as ex:out['error']=type(ex).__name__
    return out
