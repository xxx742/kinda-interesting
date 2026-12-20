"""有点意思 Y0: passive view log. Append-only JSONL under private-data/youdianyisi/.

No model call, no workspace state revision, no event whitelist. Only records that something was opened,
never what the user concluded. Writes from agents/tests carry agent_test=true so they never count as use."""
import json, os, time, threading
from pathlib import Path

SURFACES = ('today', 'card', 'questions', 'question', 'deep_open', 'deep_run', 'reader_tab', 'library', 'mine', 'settings')
MAX_BODY = 2048
MAX_FIELD = 300
_LOCK = threading.Lock()
# Rows written before this instant mix agent operations with the user's own (the agent flag was unreliable until the 12-11 R6 step 0);
# behaviour learning must read with since=CLEAN_SINCE so none of them counts. Placeholder: the exact instant is set when R6 step 0 is committed.
CLEAN_SINCE = '2026-12-11T09:20:00Z'  # 12-11 10:20 Paris: from here on every agent/browser check carries agent_test (test mode); behaviour learning reads only rows at or after this


def path(root):
    return Path(root) / 'youdianyisi' / 'view-log.jsonl'


def _field(value, name):
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError(f'{name} must be a string')
    if len(value) > MAX_FIELD:
        raise ValueError(f'{name} too long')
    return value


def record(root, payload, agent_test=False, now=None):
    """Validate and append one entry; return the stored entry. Raises ValueError on invalid input."""
    if not isinstance(payload, dict):
        raise ValueError('Malformed view entry')
    if len(json.dumps(payload, ensure_ascii=False).encode()) > MAX_BODY:
        raise ValueError('View entry too large')
    extra = set(payload) - {'surface', 'item', 'detail'}
    if extra:
        raise ValueError('Unknown view field')
    surface = payload.get('surface')
    if surface not in SURFACES:
        raise ValueError('Unknown surface')
    entry = {'at': now or time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), 'surface': surface}
    item, detail = _field(payload.get('item'), 'item'), _field(payload.get('detail'), 'detail')
    if item is not None:
        entry['item'] = item
    if detail is not None:
        entry['detail'] = detail
    entry['agent_test'] = bool(agent_test)
    p = path(root)
    line = json.dumps(entry, ensure_ascii=False, separators=(',', ':')) + '\n'
    with _LOCK:
        p.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(p, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
        try:
            os.write(fd, line.encode())
        finally:
            os.close(fd)
    return entry


def read_behaviour(root, since=None):
    """The only reader for behaviour metrics: skips agent_test rows and rows whose origin is unknown
    (agent_test_unknown, set by the 12-07 retro-tag where automation could not be separated from use).
    since: an ISO instant (same `YYYY-MM-DDTHH:MM:SSZ` shape as `at`); rows older than it are dropped as well.
    Behaviour learning must pass since=CLEAN_SINCE."""
    p = path(root)
    if not p.exists():
        return []
    return list(behaviour_rows(p.read_text(encoding='utf-8').splitlines(), since=since))


def behaviour_rows(lines, since=None):
    """Shared origin and cutoff filter for behaviour consumers."""
    for line in lines:
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if not isinstance(row, dict) or row.get('agent_test') or row.get('agent_test_unknown'):
            continue
        if since is not None and not (isinstance(row.get('at'), str) and row['at'] >= since):
            continue
        yield row
