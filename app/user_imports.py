"""Hand-imported items count as new on the day they are imported (12-07 r4, user decision).

The import files themselves stay immutable (their names carry a revision hash). The day an item was imported by the user is kept
in a small ledger beside them, and attached to the item's source as `imported_at` when imports are read. The publication window
and the screening / Focus candidate pool then use max(published_at, imported_at). No pin and no label: the item goes through the
ordinary pipeline. Nothing here calls a model or transcribes."""
import datetime,json,uuid
from pathlib import Path
LEDGER='workspace/user-imports.json'

def path(root):return Path(root)/LEDGER

def load(root):
    p=path(root)
    if p.is_symlink() or not p.is_file():return {}
    try:v=json.loads(p.read_text())
    except (OSError,ValueError):return {}
    return v if isinstance(v,dict) else {}

def record(root,key,now=None):
    """Remember that the user imported `key`. The first import stays; an already stored value is never changed."""
    ledger=load(root)
    if key in ledger:return ledger[key]
    at=(now or datetime.datetime.now(datetime.timezone.utc)).astimezone(datetime.timezone.utc)
    ledger[key]={'imported_at':at.isoformat(),'day':at.astimezone().date().isoformat()}
    p=path(root);p.parent.mkdir(parents=True,exist_ok=True)
    if p.is_symlink():raise ValueError('Import ledger symlink refused')
    tmp=p.with_suffix('.'+uuid.uuid4().hex+'.tmp');tmp.write_text(json.dumps(ledger,ensure_ascii=False,indent=2,sort_keys=True));tmp.replace(p)
    return ledger[key]

def attach(item,ledger):
    """Expose the stored import time on the item's source (read time only; the stored import file is not touched)."""
    row=ledger.get(item.get('_key'))
    if row and row.get('imported_at'):item['source']={**item['source'],'imported_at':row['imported_at']}
    return item
