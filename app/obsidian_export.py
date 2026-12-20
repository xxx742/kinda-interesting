"""One-way, zero-token Obsidian vault exporter for 有点意思 (Package F).

Reads stored net data (`youdianyisi_net2.net2_view`), favorites
(`source_favorites.load`), retractions (`source_retraction.keys`), and stored
source metadata / AI 速览 without ever calling a model, touching the network,
or including full article/transcript text.
"""
from paths import REPO_ROOT
from datetime import datetime
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import tempfile
import unicodedata

import obsidian_reading as rd
import reading_publication as pub
import source_favorites
import source_retraction
import youdianyisi_net2 as net2

APP_NAME = '有点意思'
MARKER_KEY = 'generated_by'
MARKER_VALUE = 'youdianyisi-obsidian-export'
REMOVED_DIR = '_已移除'
MANAGED_SUBFOLDERS = ('问题', '来源', '点')
STATUS_ZH = {'core': '核心', 'established': '成立', 'candidate': '候选'}
STATE_AI = 'AI 解读'
STATE_DUTOU = '读透回答'
STATE_ORIGINAL = '原文'
STATE_CONFIRMED = '用户确认'

_FRONTMATTER_RE = re.compile(r'^---\n(.*?)\n---\n', re.DOTALL)
_POINT_REF_RE = re.compile(r'(?<![A-Za-z0-9_])P[0-9]+(?![A-Za-z0-9_])')
_BAD_FILENAME_CHARS = str.maketrans('/\\:*?"<>|#^[]', '／＼：＊？＂＜＞｜＃＾［］')


def paris_day(value):
    """Convert a date or datetime to its local calendar day."""
    try:
        dt = datetime.fromisoformat(str(value).replace('Z', '+00:00'))
    except (TypeError, ValueError):
        return str(value)
    return (dt.astimezone() if dt.tzinfo else dt).date().isoformat()


class ExportError(ValueError):
    """Raised when an export path or state fails safety validation."""


def knowledge_state(*, kind='point', origin=None, user_confirmed=False, state=None):
    """Map stored provenance to an explicit Chinese knowledge state without upgrading."""
    if user_confirmed is True or state in ('USER_CONFIRMED', STATE_CONFIRMED):
        return STATE_CONFIRMED
    if origin == net2.RECORD_ORIGIN or kind == 'answer' or state in ('READING_RECORD', STATE_DUTOU):
        return STATE_DUTOU
    if kind == 'source' or state in ('SOURCE_SNAPSHOT', STATE_ORIGINAL):
        return STATE_ORIGINAL
    return STATE_AI


def _is_relative_to(path: Path, parent: Path) -> bool:
    try:
        path.relative_to(parent)
        return True
    except ValueError:
        return False


def validate_destination(root, raw_path, *, agent_test=False, refresh_active=False):
    """Validate destination path against safety guards and return resolved Path."""
    if refresh_active:
        raise ExportError('正在更新资料，请等待完成后再导出。')
    if not isinstance(raw_path, str) or not raw_path.strip():
        raise ExportError('请先填写导出文件夹路径。')
    expanded = Path(os.path.expanduser(raw_path.strip()))
    if agent_test:
        candidate = expanded if expanded.is_absolute() else (REPO_ROOT / expanded)
        dest = candidate.resolve(strict=False)
        data_root = Path(root).resolve(strict=False)
        repo_root = REPO_ROOT.resolve(strict=False)
        if not _is_relative_to(dest, repo_root) or dest == repo_root:
            raise ExportError('测试模式仅可导出到当前工作树内的子目录。')
        if _is_relative_to(dest, data_root):
            raise ExportError('不能导出到应用数据目录内。')
        return dest

    if not expanded.is_absolute():
        raise ExportError('请填写完整的绝对路径（例如 ~/Documents/Obsidian/有点意思）。')
    dest = expanded.resolve(strict=False)
    data_root = Path(root).resolve(strict=False)
    repo_root = REPO_ROOT.resolve(strict=False)
    home = Path.home().resolve(strict=False)
    if dest == Path('/') or dest == home:
        raise ExportError('请选择具体的目标文件夹，不能直接导出到根目录或主目录。')
    if _is_relative_to(dest, data_root):
        raise ExportError('不能导出到应用数据目录内。')
    if _is_relative_to(dest, repo_root):
        raise ExportError('不能导出到代码仓库目录内。')
    return dest


def _yaml_frontmatter(props: dict) -> str:
    lines = ['---']
    for k, v in props.items():
        if v is None or v == '':
            continue
        if isinstance(v, bool):
            lines.append(f'{k}: {"true" if v else "false"}')
        else:
            lines.append(f'{k}: {json.dumps(rd.plain(v) if isinstance(v, str) else v, ensure_ascii=False)}')
    lines.append('---')
    return '\n'.join(lines) + '\n\n'


def _parse_frontmatter(text: str) -> dict:
    m = _FRONTMATTER_RE.match(text or '')
    if not m:
        return {}
    props = {}
    for line in m.group(1).splitlines():
        if ':' not in line:
            continue
        k, _, raw = line.partition(':')
        k = k.strip()
        raw = raw.strip()
        if raw == 'true':
            props[k] = True
        elif raw == 'false':
            props[k] = False
        elif (raw.startswith('"') and raw.endswith('"')) or (raw.startswith('[') and raw.endswith(']')):
            try:
                props[k] = json.loads(raw)
            except ValueError:
                props[k] = raw.strip('"')
        else:
            props[k] = raw
    return props


def is_generated_file(path: Path) -> bool:
    """Return True iff `path` is a Markdown file whose YAML frontmatter carries our marker."""
    if not path.is_file() or path.suffix.lower() != '.md':
        return False
    try:
        head = path.read_text(encoding='utf-8')[:4096]
    except (OSError, UnicodeDecodeError):
        return False
    props = _parse_frontmatter(head)
    return props.get(MARKER_KEY) == MARKER_VALUE


def _normalize_for_diff(content: str) -> str:
    """Strip volatile `exported_at` line when checking if a generated file actually changed."""
    return re.sub(r'^exported_at: .*\n', '', content, count=1, flags=re.MULTILINE)


def _unique_rel_path(folder: str, base_title: str, identity: str, used: set) -> str:
    stem = pub.natural_name(base_title)
    rel = f'{folder}/{stem}.md'
    key = unicodedata.normalize('NFC', rel).casefold()
    if key not in used:
        used.add(key)
        return rel
    suffix = sha256(identity.encode('utf-8')).hexdigest()[:6]
    n = 1
    while True:
        tag = suffix if n == 1 else f'{suffix}-{n}'
        cand = f'{folder}/{stem} — {tag}.md'
        ckey = unicodedata.normalize('NFC', cand).casefold()
        if ckey not in used:
            used.add(ckey)
            return cand
        n += 1


def _question_path(title: str, used: set) -> str:
    stem = unicodedata.normalize('NFC', title).translate(_BAD_FILENAME_CHARS)
    stem = re.sub(r'[\x00-\x1f\x7f]', ' ', stem).strip(' .') or '（问题未记录）'
    n = 1
    while True:
        suffix = '' if n == 1 else f' — {n}'
        limit = 80 - len(suffix)
        byte_limit = 255 - len((suffix + '.md').encode('utf-8'))
        clipped = stem
        if len(stem) > limit or len(stem.encode('utf-8')) > byte_limit:
            clipped = stem[:limit - 1]
            while len((clipped + '…').encode('utf-8')) > byte_limit:
                clipped = clipped[:-1]
            clipped = clipped.rstrip() + '…'
        rel = f'问题/{clipped}{suffix}.md'
        key = unicodedata.normalize('NFC', rel).casefold()
        if key not in used:
            used.add(key)
            return rel
        n += 1


def _render_condition(value, point_links):
    parts = []
    end = 0
    for match in _POINT_REF_RE.finditer(value):
        parts.extend((rd.text(value[end:match.start()]), point_links.get(match[0], '')))
        end = match.end()
    parts.append(rd.text(value[end:]))
    return ''.join(parts).strip()


def _load_source_meta(root: Path, keys: set) -> dict:
    """Read the same archived source metadata and stored AI quick for all export callers."""
    out = {}
    if not keys:
        return out
    imports_dir = root / 'imports'
    latest_by_key = {}
    for sub in ('wechat', 'rss', 'podcast', 'book'):
        d = imports_dir / sub
        if not d.is_dir():
            continue
        for p in sorted(d.glob('*.json')):
            try:
                doc = json.loads(p.read_text(encoding='utf-8'))
            except (OSError, ValueError):
                continue
            if not isinstance(doc, dict):
                continue
            sys_ = (doc.get('source') or {}).get('system')
            iid = doc.get('id')
            if not sys_ or not iid:
                continue
            key = f'{sys_}:{iid}'
            if key not in keys:
                continue
            cap = (doc.get('source') or {}).get('captured_at') or ''
            prev = latest_by_key.get(key)
            if prev is None or cap > ((prev.get('source') or {}).get('captured_at') or ''):
                latest_by_key[key] = doc

    # Read stored quick insights from insight-results/ if present
    quicks = {}
    ir_dir = root / 'insight-results'
    if ir_dir.is_dir():
        for p in sorted(ir_dir.glob('*.json')):
            try:
                rec = json.loads(p.read_text(encoding='utf-8'))
            except (OSError, ValueError):
                continue
            if not isinstance(rec, dict):
                continue
            ik = rec.get('item_key')
            if ik in keys and rec.get('status') == 'SUCCESS' and rec.get('quick_insight'):
                prev = quicks.get(ik)
                if prev is None or (rec.get('generated_at') or '') > (prev.get('generated_at') or ''):
                    quicks[ik] = rec

    for key in keys:
        doc = latest_by_key.get(key) or {}
        src = doc.get('source') or {}
        qrec = quicks.get(key) or {}
        quick = (qrec.get('quick_insight') or '').strip() if qrec else ''
        if not quick and doc.get('retention_quick'):
            quick = str(doc.get('retention_quick')).strip()
        out[key] = {
            'title': doc.get('title') or '',
            'publisher': src.get('name') or '',
            'published_at': src.get('published_at') or '',
            'url': src.get('url') or '',
            'quick': quick,
        }
    return out


def build_export_files(root, *, exported_at=None):
    """Build {rel_path: markdown_text} for the net + favorites, skipping retracted sources."""
    root = Path(root)
    stamp = paris_day(exported_at) if exported_at is not None else datetime.now().astimezone().date().isoformat()
    view = net2.net2_view(root)
    retracted = set(source_retraction.keys(root))
    favorites = {k: v for k, v in source_favorites.load(root).items() if k not in retracted}

    questions = view.get('questions') or []
    articles = {a['key']: a for a in (view.get('articles') or []) if a.get('key') and a['key'] not in retracted}
    materials = [m for m in (view.get('materials') or []) if m.get('article') not in retracted]

    source_keys = sorted(set(articles) | set(favorites))
    meta_by_key = _load_source_meta(root, set(source_keys))
    source_titles = {
        key: (meta_by_key[key]['title'] or articles.get(key, {}).get('title')
              or favorites.get(key, {}).get('title') or '（标题未记录）')
        for key in source_keys
    }

    # Group points by pid so each point gets one file and links to every attached question
    points_by_pid = {}
    dutou_by_key = {}
    dutou_by_mid = {}
    for m in materials:
        if m.get('kind') == 'point':
            pid = m['id']
            entry = points_by_pid.setdefault(pid, {
                'pid': pid,
                'article': m.get('article'),
                'title': m.get('title'),
                'text': m.get('text') or '',
                'condition': m.get('condition') or '',
                'quote': m.get('quote') or '',
                'paragraph_id': m.get('paragraph_id'),
                'domain': m.get('domain') or '',
                'role': m.get('role') or '',
                'grade': m.get('grade') or '',
                'origin': m.get('origin'),
                'user_confirmed': bool(m.get('user_confirmed')),
                'mids': [],
            })
            if m.get('mid') and m['mid'] not in entry['mids']:
                entry['mids'].append(m['mid'])
        elif m.get('kind') == 'answer' and m.get('origin') == net2.RECORD_ORIGIN:
            dutou_by_key.setdefault(m.get('article'), []).append(m)
            dutou_by_mid.setdefault(m.get('mid'), []).append(m)

    used_paths = set()
    q_titles = {
        q['mid']: ' '.join((q.get('question') or q.get('name') or '（问题未记录）').splitlines()).strip()
        for q in questions
    }
    q_paths = {mid: _question_path(title, used_paths) for mid, title in q_titles.items()}
    q_links = {mid: rd.link(q_paths[mid], title) for mid, title in q_titles.items()}
    s_paths = {key: _unique_rel_path('来源', source_titles[key], key, used_paths) for key in source_keys}
    s_links = {key: rd.link(s_paths[key], source_titles[key]) for key in source_keys}

    p_titles = {}
    p_paths = {}
    p_links = {}
    for pid in sorted(points_by_pid):
        short = (points_by_pid[pid]['text'].strip() or '（点未记录）').splitlines()[0]
        p_titles[pid] = short[:40]
        p_paths[pid] = _unique_rel_path('点', p_titles[pid], pid, used_paths)
        p_links[pid] = rd.link(p_paths[pid], short[:48])

    files = {}

    # 1. Questions (问题/)
    for q in questions:
        mid = q['mid']
        rel = q_paths[mid]
        q_name = q.get('name') or ''
        status_label = STATUS_ZH.get(q.get('status'), q.get('status') or '')
        theme_parts = [x for x in (q.get('kind'), q.get('type')) if x]
        theme = ' · '.join(dict.fromkeys(theme_parts))
        q_state = knowledge_state(kind='question', user_confirmed=bool(q.get('user_confirmed')))
        props = {
            'kind': '问题',
            'state': q_state,
            'status': status_label,
            'theme': theme,
            'aliases': [rd.plain(q_name)] if q_name else None,
            'exported_at': stamp,
            'app': APP_NAME,
            MARKER_KEY: MARKER_VALUE,
        }
        lines = [
            _yaml_frontmatter(props).rstrip('\n'),
            f'# {rd.text(q_titles[mid])}',
        ]
        if q_name:
            lines.append(f'短名：{rd.text(q_name)}')
        lines.append(f'**状态：** {rd.text(status_label)}' + (f'  \n**主题：** {rd.text(theme)}' if theme else ''))
        if q.get('sentence'):
            lines.append(f'## 核心机制\n\n{rd.text(q["sentence"])}')
        if q.get('predicts'):
            lines.append(f'## 预期表现\n\n{rd.text(q["predicts"])}')
        if q.get('distinguishing'):
            lines.append(f'## 区分条件\n\n{rd.text(q["distinguishing"])}')

        attached_pts = [pt for pt in points_by_pid.values() if mid in pt['mids']]
        if attached_pts:
            pt_lines = ['## 挂接的点']
            for pt in attached_pts:
                source_link = s_links.get(pt['article'])
                src_suffix = f'（{source_link}）' if source_link else ''
                pt_lines.append(f'- {p_links[pt["pid"]]}{src_suffix}')
            lines.append('\n'.join(pt_lines))

        q_dutou = dutou_by_mid.get(mid) or []
        if q_dutou:
            dt_lines = ['## 读透回答']
            for ans in q_dutou:
                src_link = s_links.get(ans['article']) or rd.text(ans.get('title') or '')
                dt_lines.append(f'- [{STATE_DUTOU}] {src_link}：{rd.text(ans.get("text"))}')
            lines.append('\n'.join(dt_lines))

        files[rel] = '\n\n'.join(lines) + '\n'

    # 2. Sources (来源/) — never include full text
    for key in source_keys:
        rel = s_paths[key]
        info = meta_by_key.get(key) or {}
        art = articles.get(key) or {}
        title = source_titles[key]
        publisher = info.get('publisher') or art.get('publisher') or ''
        published_at = info.get('published_at') or ''
        original_link = rd.view_original(info.get('url'))
        quick = info.get('quick') or ''
        is_fav = key in favorites

        props = {
            'kind': '来源',
            'state': knowledge_state(kind='source'),
            'favorite': True if is_fav else None,
            'exported_at': stamp,
            'app': APP_NAME,
            MARKER_KEY: MARKER_VALUE,
        }
        meta_rows = []
        if publisher:
            meta_rows.append(f'**来源：** {rd.text(publisher)}')
        if published_at:
            meta_rows.append(f'**日期：** {rd.text(paris_day(published_at))}')
        if original_link:
            meta_rows.append(f'**原文链接：** {original_link}')
        if is_fav:
            meta_rows.append('#收藏')

        lines = [
            _yaml_frontmatter(props).rstrip('\n'),
            f'# {rd.text(title)}',
        ]
        if meta_rows:
            lines.append('  \n'.join(meta_rows))
        if quick:
            lines.append(f'## AI 速览（{STATE_AI}）\n\n{rd.text(quick)}')

        mids = art.get('mids') or []
        if mids:
            q_lines = ['## 关联问题']
            for mid in mids:
                if mid in q_links:
                    q_lines.append(f'- {q_links[mid]}')
            if len(q_lines) > 1:
                lines.append('\n'.join(q_lines))

        src_pts = [pt for pt in points_by_pid.values() if pt.get('article') == key]
        if src_pts:
            pt_lines = ['## 关联的点']
            for pt in src_pts:
                pt_lines.append(f'- {p_links[pt["pid"]]}')
            lines.append('\n'.join(pt_lines))

        src_dutou = dutou_by_key.get(key) or []
        if src_dutou:
            dt_lines = ['## 读透回答']
            for ans in src_dutou:
                q_link = q_links.get(ans['mid']) or rd.text(ans.get('question') or '')
                dt_lines.append(f'- [{STATE_DUTOU}] {q_link}：{rd.text(ans.get("text"))}')
            lines.append('\n'.join(dt_lines))

        files[rel] = '\n\n'.join(lines) + '\n'

    # 3. Points (点/)
    for pid in sorted(points_by_pid):
        pt = points_by_pid[pid]
        rel = p_paths[pid]
        art_key = pt.get('article')
        pt_state = knowledge_state(kind='point', origin=pt.get('origin'), user_confirmed=pt.get('user_confirmed'))

        props = {
            'kind': '点',
            'state': pt_state,
            'exported_at': stamp,
            'app': APP_NAME,
            MARKER_KEY: MARKER_VALUE,
        }
        lines = [
            _yaml_frontmatter(props).rstrip('\n'),
            f'# {rd.text(p_titles[pid])}',
            rd.text(pt['text']),
        ]
        condition = _render_condition(pt['condition'], p_links)
        if condition:
            lines.append(f'**成立条件：** {condition}')
        quote = pt['quote']
        if quote:
            excerpt = quote[:60] + ('…' if len(quote) > 60 else '')
            lines.append('> ' + rd.text(excerpt).replace('\n', '\n> '))

        links_sec = ['## 关联']
        if art_key in s_links:
            links_sec.append(f'- **来源：** {s_links[art_key]}')
        for mid in pt['mids']:
            if mid in q_links:
                links_sec.append(f'- **问题：** {q_links[mid]}')
        lines.append('\n'.join(links_sec))

        files[rel] = '\n\n'.join(lines) + '\n'

    return files


def _scan_existing(dest: Path, planned_files: dict):
    """Classify planned writes and existing vault files without modifying anything."""
    create, update, untouched, remove = [], [], [], []
    for rel, content in planned_files.items():
        target = dest / rel
        if not target.exists():
            create.append(rel)
        elif is_generated_file(target):
            try:
                old = target.read_text(encoding='utf-8')
            except (OSError, UnicodeDecodeError):
                update.append(rel)
                continue
            if _normalize_for_diff(old) == _normalize_for_diff(content):
                untouched.append(rel)
            else:
                update.append(rel)
        else:
            # User-owned file at same path: never overwrite
            untouched.append(rel)

    planned_norm = {unicodedata.normalize('NFC', rel).casefold() for rel in planned_files}
    if dest.is_dir():
        for folder in MANAGED_SUBFOLDERS:
            sub = dest / folder
            if not sub.is_dir():
                continue
            for p in sorted(sub.rglob('*.md')):
                rel = p.relative_to(dest).as_posix()
                if unicodedata.normalize('NFC', rel).casefold() in planned_norm:
                    continue
                if is_generated_file(p):
                    remove.append(rel)
                else:
                    untouched.append(rel)
    return {'create': create, 'update': update, 'untouched': untouched, 'remove': remove}


def _atomic_write_text(path: Path, content: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent, delete=False) as handle:
        temp = Path(handle.name)
        try:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
            handle.close()
            os.replace(temp, path)
        finally:
            temp.unlink(missing_ok=True)


def preview(root, raw_path, *, agent_test=False, refresh_active=False):
    """Compute dry-run counts for exporting to `raw_path`."""
    dest = validate_destination(root, raw_path, agent_test=agent_test, refresh_active=refresh_active)
    planned = build_export_files(root)
    plan = _scan_existing(dest, planned)
    return {
        'path': str(dest),
        'agent_test': bool(agent_test),
        'create': len(plan['create']),
        'update': len(plan['update']),
        'untouched': len(plan['untouched']),
        'remove': len(plan['remove']),
        'total': len(planned),
    }


def export(root, raw_path, *, agent_test=False, refresh_active=False):
    """Atomically write generated files and move stale generated files to `_已移除/`."""
    dest = validate_destination(root, raw_path, agent_test=agent_test, refresh_active=refresh_active)
    planned = build_export_files(root)
    plan = _scan_existing(dest, planned)

    dest.mkdir(parents=True, exist_ok=True)
    for rel in plan['create'] + plan['update']:
        _atomic_write_text(dest / rel, planned[rel])

    for rel in plan['remove']:
        src = dest / rel
        dst = dest / REMOVED_DIR / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        if dst.exists():
            stamp = datetime.now().astimezone().strftime('%Y%m%dT%H%M%S')
            dst = dst.with_name(f'{dst.stem} — {stamp}{dst.suffix}')
        os.replace(src, dst)

    return {
        'path': str(dest),
        'agent_test': bool(agent_test),
        'created': len(plan['create']),
        'updated': len(plan['update']),
        'untouched': len(plan['untouched']),
        'removed': len(plan['remove']),
        'total': len(planned),
    }
