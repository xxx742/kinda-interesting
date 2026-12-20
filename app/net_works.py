"""Identity for *counting* independent works; never replace the reader's capture/chapter key with this ID."""
from functools import lru_cache
import json
from pathlib import Path
import re
from urllib.parse import parse_qs, parse_qsl, urlencode, urlsplit, urlunsplit


def safe_name(name):
    return not any(x in name.casefold() for x in ('auth', 'credential'))


@lru_cache(maxsize=24)
def _files(folder, directory_signature):
    out = {}
    for p in folder.iterdir():
        if p.suffix != '.json' or not safe_name(p.name) or p.is_symlink(): continue
        out.setdefault(p.stem.split('--', 1)[0], []).append(p)
    return out


@lru_cache(maxsize=2500)
def _identity(p, signature, key):
    try: doc = json.loads(p.read_bytes())
    except (OSError, ValueError): return None
    if not isinstance(doc, dict): return None
    source = doc.get('source') or {}
    if source.get('system', '') + ':' + str(doc.get('id', '')) != key: return None
    book = doc.get('book') or {}
    if doc.get('kind') == 'book':
        value = book.get('work_id') or book.get('edition_sha256')
        value = ('book-work:' + value) if value else None
    else:
        record = source.get('record_id')
        try: url = urlsplit(source.get('url') or '')
        except (ValueError,TypeError): url = urlsplit('')
        q = parse_qs(url.query)
        if url.hostname == 'mp.weixin.qq.com' and all(q.get(k) for k in ('__biz','mid','idx')):
            value = 'wechat:' + ':'.join(q[k][0] for k in ('__biz','mid','idx'))
        elif key.startswith('WeChatRSS:') and record and record.startswith('wechat:'):
            value = record
        elif url.scheme in ('http','https') and url.netloc and url.path.strip('/'):
            # Strip only explicit campaign parameters. Other query values can identify different stories.
            query = urlencode([(k,v) for k,v in parse_qsl(url.query,keep_blank_values=True)
                               if not k.lower().startswith('utm_') and k.lower() not in ('fbclid','gclid')])
            value = 'url:' + urlunsplit((url.scheme.lower(), url.netloc.lower(), url.path, query, ''))
        elif record: value = source['system'] + ':record:' + record
        else: value = key
    return source.get('captured_at') or '', value


def work_key(root, key):
    if not key: return None
    if root is None: return key
    system, sep, iid = key.partition(':')
    if not sep or not re.fullmatch(r'[\w.-]+', iid) or not safe_name(iid): return key if system != 'book' else None
    subs = {'WeChatRSS':('wechat',),'ArticleRSS':('rss',),'book':('book',),'PublisherRSS':('podcast',),'Xiaoyuzhou':('podcast',)}.get(system, ('wechat','rss','podcast','book'))
    newest = None
    for sub in subs:
        folder = Path(root) / 'imports' / sub
        if folder.is_symlink() or folder.parent.is_symlink(): continue
        try: d = folder.stat()
        except OSError: continue
        for p in _files(folder,(d.st_ino,d.st_mtime_ns)).get(iid, ()):
            if p.is_symlink(): continue
            try: s = p.stat()
            except OSError: continue
            found = _identity(p,(s.st_ino,s.st_mtime_ns,s.st_size),key)
            if found and (not newest or found[0] > newest[0]): newest = found
    if newest and newest[1]: return newest[1]
    # An unidentified book chapter cannot establish an independent work.
    return None if system == 'book' else key


def identities(root, keys):
    return {w for k in set(keys) if (w := work_key(root, k))}
