"""Freshness of derived API state without rebuilding it. Memory only; no persistent state.

A build records every file it opens and every directory it lists. The freshness tag is a
stat hash of exactly those paths (plus each listed directory's entries), so any change the
next build could observe changes the tag. Clock-driven windows expire the entry separately.
"""
import contextvars, hashlib, json, os, sys, threading, time
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone

from storage.library import DATABASE

_reads = contextvars.ContextVar('state_freshness_reads', default=None)


def _audit(event, args):
    # An audit hook must never raise: its exception surfaces in the audited call. shutil.rmtree lists directories by
    # file descriptor (an int), which made the first PDF chapter validation in a recorded build fail and quarantined
    # every PDF chapter in the Library view (11-09). Descriptors are not paths, so they are not recorded.
    reads = _reads.get()
    if reads is None: return
    target = args[0] if args else None
    if event == 'open' and isinstance(target, (str, bytes, os.PathLike)): reads[0].add(os.path.realpath(os.fsdecode(target)))
    elif event in ('os.scandir', 'os.listdir') and (target is None or isinstance(target, (str, bytes, os.PathLike))): reads[1].add(os.path.realpath(os.fsdecode(target if target is not None else '.')))


sys.addaudithook(_audit)


@contextmanager
def recording():
    reads = (set(), set()); token = _reads.set(reads)
    try: yield reads
    finally: _reads.reset(token)


def fingerprint(root, files, dirs):
    """Hash of identities under root; also the newest ctime seen, to detect writes during a build."""
    root = os.path.realpath(root); h = hashlib.sha256(); newest = 0
    def add(label, path):
        nonlocal newest
        try: st = os.stat(path, follow_symlinks=False)
        except FileNotFoundError: h.update(f'{label}\0{path}\0missing\n'.encode()); return
        newest = max(newest, st.st_ctime_ns)
        h.update(f'{label}\0{path}\0{st.st_ino}\0{st.st_size}\0{st.st_mtime_ns}\0{st.st_ctime_ns}\n'.encode())
    # The validated database identity is already in the Library cache key.
    # SQLite's shared-memory file changes even when a read leaves all data intact.
    mirror_files = {os.path.join(root, DATABASE + suffix)
                    for suffix in ('', '-journal', '-wal', '-shm', '.lock', '.stale')}
    inside = lambda p: (p == root or p.startswith(root + os.sep)) and p not in mirror_files
    for d in sorted(p for p in dirs if inside(p)):
        add('dir', d)
        try: names = sorted(e.name for e in os.scandir(d))
        except (FileNotFoundError, NotADirectoryError): continue
        for name in names:
            path = os.path.join(d, name)
            if path not in mirror_files: add('entry', path)
    for f in sorted(p for p in files if inside(p)): add('file', f)
    return h.hexdigest(), newest


def valid_until(instants, window, now):
    """First moment a rolling publication window or the local calendar date can change eligibility."""
    tomorrow = (now.astimezone() + timedelta(days=1)).date()
    limit = datetime(tomorrow.year, tomorrow.month, tomorrow.day).astimezone().astimezone(timezone.utc)
    for t in instants:
        if t is None: continue
        for edge in (t, t + window):
            if now < edge < limit: limit = edge
    return limit


class Cache:
    """One derived response kept while its recorded inputs, memory key and clock window hold."""
    def __init__(self): self.lock = threading.Lock(); self.entry = None

    def get(self, root, memory_key, now):
        with self.lock: entry = self.entry
        if not entry or entry['memory_key'] != memory_key or now >= entry['valid_until']: return None
        tag, _ = fingerprint(root, *entry['reads'])
        return entry if tag == entry['tag'] else None

    def build(self, root, memory_key, make, expires):
        """make() -> (value, instants). Cached only when no input changed after the build began."""
        started = time.time_ns()
        with recording() as reads: value, instants = make()
        tag, newest = fingerprint(root, *reads)
        body = json.dumps(value, ensure_ascii=False).encode()
        # The ETag names the exact bytes, so a rebuild that yields the same body still answers 304.
        etag = '"' + hashlib.sha256(body).hexdigest()[:32] + '"'
        entry = {'memory_key': memory_key, 'reads': reads, 'tag': tag, 'body': body, 'etag': etag,
                 'valid_until': expires(instants)}
        if newest < started:
            with self.lock: self.entry = entry
        return entry
