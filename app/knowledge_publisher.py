"""TEST_ONLY one-way publisher. No production destination is supported by this RC.

A destination owns exactly one explicitly selected dependency bundle. New analysis
versions are separate identities unless a future reviewed lineage contract is added.
The Store's WAL is authoritative only for publication, never for knowledge records.
"""
from paths import DATA_ROOT
import argparse
import copy
import fcntl
import hashlib
import html
import json
import os
from pathlib import Path
import re
import unicodedata
from urllib.parse import urlsplit,quote
from knowledge_export import render

VERSION = 'personal-insight-publisher-v1'
MARKER = 'TEST_ONLY — Disposable Personal Insight v0.7 pilot\n'
HEX = re.compile(r'^[0-9a-f]{64}$')


class PublicationError(ValueError):
    pass


def sha(value):
    return hashlib.sha256(value if isinstance(value, bytes) else value.encode()).hexdigest()


def encoded(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False)


def objhash(obj):
    return sha(encoded(obj))


def guard(path):
    path = Path(path).absolute()
    if '..' in path.parts or any(p.is_symlink() for p in (path, *path.parents)):
        raise PublicationError('Traversal or symlink denied: ' + str(path))
    return path


def child(root, relative):
    p = Path(relative)
    if p.is_absolute() or '..' in p.parts or not p.parts or '\\' in str(p):
        raise PublicationError('Unsafe relative path')
    result = guard(Path(root) / p)
    if not result.is_relative_to(guard(root)):
        raise PublicationError('Outside boundary')
    return result


def read_json(path):
    try:
        return json.loads(guard(path).read_text())
    except (OSError, ValueError) as exc:
        raise PublicationError('Missing or invalid dependency: ' + str(path)) from exc


def literal(value):
    """Untrusted text is literal Markdown: no Obsidian links/embeds, HTML or URL.

    Entity escaping preserves readable prose, including brackets, but deliberately
    removes source-authored active Markdown. Only our known links remain active.
    """
    s = str(value or '')
    for _ in range(4):
        decoded = html.unescape(s)
        if decoded == s:
            break
        s = decoded
    s = s.replace('\x00', '')
    return ''.join(f'&#{ord(c)};' if c in '[]!<>()`*#\\:|{}' else c for c in s)


def yaml(meta):
    return '---\n' + '\n'.join(k + ': ' + json.dumps(v, ensure_ascii=False) for k, v in meta.items()) + '\n---\n\n'


def property_text(value):
    """Keep readable identifiers while preventing property-created graph links."""
    if value is None:return None
    return re.sub(r'[\[\]<>`]',lambda m:f'&#{ord(m[0])};',str(value))


def original_link(value):
    try:
        u=urlsplit(value)
        if u.scheme not in ('https','http') or not u.hostname or u.username or u.password or any(ord(c)<32 for c in value):return ''
        return '[原始来源 ↗]('+quote(value,safe=':/?=&%+#@,;~-._')+')\n\n'
    except (ValueError,TypeError):return ''


def safe_render(row, framework_only=False):
    # Reuse the established renderer, retain its headings/table structure, neutralize
    # every active construct in the body. Only metadata below is authoritative.
    raw = render(row, framework_only=framework_only)
    body = raw.split('\n---\n', 1)[1]
    lines = []
    for line in body.splitlines():
        if line.startswith('| ') and line.endswith(' |'):
            # Renderer-owned delimiters remain a table. Source cell pipes were
            # escaped by md_table; none can create a link or an extra column.
            cells = re.split(r'(?<!\\)\|', line)[1:-1]
            lines.append('| ' + ' | '.join(literal(c.strip()) for c in cells) + ' |')
            continue
        match = re.match(r'^(#{1,6} |\| |\> |\d+\. |- )', line)
        prefix = match.group(0) if match else ''
        lines.append(prefix + literal(line[len(prefix):]))
    return '\n'.join(lines).strip() + '\n'


def verify_bundle(data, fid):
    if not HEX.fullmatch(fid):
        raise PublicationError('Full framework ID required')
    data = guard(data)
    f = read_json(child(data, 'workspace/saved-frameworks/' + fid + '.json'))
    aid = f.get('parent_analysis_id', '')
    if not HEX.fullmatch(aid):
        raise PublicationError('Invalid parent ID')
    a = read_json(child(data, 'workspace/saved-analyses/' + aid + '.json'))
    if f.get('schema_version') != 'saved-framework-v1' or a.get('schema_version') != 'saved-analysis-v1':
        raise PublicationError('Unknown saved-record schema')
    for row in (f, a):
        if row.get('status') != 'SAVED' or row.get('user_confirmed') is not False:
            raise PublicationError('Expected Saved, explicitly unconfirmed record')
    analysis = a['analysis']
    if (a.get('analysis_sha256') != objhash(analysis) or analysis.get('analysis_id') != aid
            or f.get('framework_id') != fid or f.get('parent_analysis') != analysis
            or f.get('framework_sha256') != objhash(f['framework'])
            or fid != objhash([aid, f['framework']])
            or analysis.get('transferable_framework') != f['framework']
            or f.get('source_snapshot') != a.get('source_snapshot') or f.get('item') != a.get('item')):
        raise PublicationError('Framework/parent/hash binding mismatch')
    source = a['source_snapshot']
    if source.get('schema_version') != '1.0':
        raise PublicationError('Unknown source schema')
    if not re.fullmatch(r'[A-Za-z0-9_-]+', source['id']) or not re.fullmatch(r'[A-Za-z][A-Za-z0-9_-]*', source['source']['system']):
        raise PublicationError('Unsafe source identity')
    if (sha(source['content']['text']) != source['content']['sha256']
            or analysis.get('content_sha256') != source['content']['sha256']
            or analysis.get('source_id') != source['source']['record_id']
            or a['item'] != source['source']['system'] + ':' + source['id']):
        raise PublicationError('Source identity/content mismatch')
    original = None
    for folder in ('wechat', 'rss', 'podcast'):
        for path in child(data, 'imports/' + folder).glob(source['id'] + '*.json'):
            candidate = read_json(path)
            if objhash(candidate) == a['source_revision']:
                original = candidate
                break
    if original is None:
        raise PublicationError('Original source revision missing')
    # Store.view_items adds an empty candidates list when the optional field is absent.
    normalized = copy.deepcopy(original)
    normalized.setdefault('candidates', [])
    if normalized != source:
        raise PublicationError('Saved snapshot differs from original import')
    ids = set()
    for e in source['evidence']:
        eid = e['id']
        if not re.fullmatch(r'[A-Za-z0-9_-]+', eid) or eid in ids:
            raise PublicationError('Unsafe or duplicate evidence ID')
        ids.add(eid)
        if e['kind'] == 'text':
            loc = e['locator']; start, end = loc.get('start'), loc.get('end')
            if (type(start) is not int or type(end) is not int or not 0 <= start < end <= len(source['content']['text'])
                    or e['content_sha256'] != source['content']['sha256']):
                raise PublicationError('Evidence anchor/hash mismatch')
    def inspect(value):
        if isinstance(value, dict):
            if set(value) == {'id', 'quote'}:
                matches = [e for e in source['evidence'] if e['id'] == value['id'] and e['kind'] == 'text']
                if not matches or not isinstance(value['quote'],str) or not value['quote'].strip() or value['quote'] not in source['content']['text'][matches[0]['locator']['start']:matches[0]['locator']['end']]:
                    raise PublicationError('Analysis evidence quote mismatch')
            if any(x not in ids for x in value.get('evidence_ids', [])):
                raise PublicationError('Missing evidence dependency')
            for item in value.values():
                inspect(item)
        elif isinstance(value, list):
            for item in value:
                inspect(item)
    inspect(analysis)
    return f, a, source


def slug(title):
    s = unicodedata.normalize('NFC', str(title))
    s = re.sub(r'[^\w\u4e00-\u9fff-]+', '-', s, flags=re.UNICODE).strip('-')[:24]
    return s or 'Untitled'


def plan(data, destination, fid=None, projection=None):
    if projection=='reading-v2':
        from reading_publication import build_plan
        return build_plan(data,destination,fid)
    data, destination = guard(data), guard(destination)
    allowed = child(data, 'release-v07/20261018')
    if destination == allowed or not destination.is_relative_to(allowed):
        raise PublicationError('Only a new TEST_ONLY subtree under release-v07/20261018 is allowed')
    f, a, source = verify_bundle(data, fid)
    aid, revision = a['analysis']['analysis_id'], a['source_revision']
    logicals = {'Source': 'source-' + sha(a['item']), 'Analysis': 'analysis-' + aid, 'Framework': 'framework-' + fid}
    versions = {'Source': revision, 'Analysis': aid, 'Framework': fid}
    titles = {'Source': source['title'], 'Analysis': source['title'], 'Framework': f['framework']['name']}
    # Full IDs avoid truncation collisions; paths and links never depend on a later title change.
    paths = {kind: 'Library/' + kind + ' — ' + slug(titles[kind]) + ' — ' + logicals[kind] + '--v' + versions[kind] + '.md' for kind in logicals}
    def link(kind):
        return '[[' + paths[kind][:-3] + '|' + kind + ' · ' + literal(titles[kind]) + ']]'
    files = {'TEST_ONLY.txt': MARKER}
    for kind in logicals:
        meta = dict(publisher_version=VERSION, title=literal(titles[kind]), note_id=logicals[kind], node_type=kind.lower(),
                    version_id=versions[kind], item_key=a['item'], source_revision=revision,
                    content_sha256=source['content']['sha256'], owner='source-author' if kind == 'Source' else 'AI-generated',
                    status='SOURCE_SNAPSHOT' if kind == 'Source' else 'SAVED', user_confirmed=False,
                    review_status='UNREVIEWED', relation_kind='provenance', relation_review_status='VERIFIED',
                    parent_analysis_id=aid if kind == 'Framework' else None, relation_policy='verified-provenance-only',
                    test_only=True)
        meta.update(source_id=property_text(source['source']['record_id']),source_name=property_text(source['source']['name']),
                    published_at=property_text(source['source'].get('published_at')),saved_at=property_text(a.get('saved_at')))
        for field in ('model','effort','prompt_version','skill_version','skill_sha256','methods_sha256','schema_version'):
            meta['analysis_'+field]=property_text(a['analysis'].get(field))
        transcript=source.get('transcript') or {}
        if transcript:
            meta.update(transcript_version=property_text(transcript.get('version')),transcript_coverage=property_text(transcript.get('coverage')),
                        asr_verification='UNREVIEWED',audio_sha256=property_text(transcript.get('audio_sha256')))
            for field in ('raw_asr_sha256','model_sha256','tool_version'):
                meta['asr_'+field]=property_text((transcript.get('provenance') or {}).get(field))
        body = '# ' + literal(titles[kind]) + '\n\nTEST_ONLY · ' + ('来源快照' if kind == 'Source' else 'AI 候选 · SAVED · 未确认') + '\n\n'
        body += 'Logical ID: `' + logicals[kind] + '`\n\nImmutable version: `' + versions[kind] + '`\n\n'
        if kind != 'Source':
            parent = 'Analysis' if kind == 'Framework' else 'Source'
            body += '## Provenance\n\n' + link(parent) + '\n\n'
            body += 'Relation: derived_from · VERIFIED provenance binding. 仅核验存储的父子关系与来源 hash；不证明观点、语义支持或因果关系。\n\n'
            body += safe_render(f if kind == 'Framework' else a, kind == 'Framework')
            body += '\n## Evidence anchors\n\n'
            for e in source['evidence']:
                if e['kind'] == 'text':
                    body += '- [[' + paths['Source'][:-3] + '#^pi-evidence-' + e['id'] + '|来源证据 ' + e['id'] + ']]\n'
        else:
            body += original_link(source['source'].get('url'))+'## Source metadata\n\n' + literal(encoded(source['source'])) + '\n\n## Original text\n\n' + literal(source['content']['text']) + '\n\n'
            for e in source['evidence']:
                if e['kind'] == 'text':
                    loc = e['locator']
                    timing='\n\nASR 未听校 · segment '+literal(loc['segment_id'])+' · '+str(loc.get('start_ms'))+'–'+str(loc.get('end_ms'))+' ms' if loc.get('segment_id') else ''
                    body += '## evidence-' + e['id'] + '\n\n字符 ' + str(loc['start']) + '–' + str(loc['end']) + ' · SHA256 `' + source['content']['sha256'] + '`'+timing+'\n\n' + literal(source['content']['text'][loc['start']:loc['end']]) + '\n^pi-evidence-' + e['id'] + '\n\n'
        files[paths[kind]] = yaml(meta) + body
    files['Home.md'] = '# Personal Insight · TEST_ONLY Pilot\n\n[[Library|Library · 已发布资料]] · [[My Notes/Start Here|My Notes · 我的想法]]\n\n1. 打开 ' + link('Framework') + '。\n2. 点击 Provenance 的 Analysis，再进入 Source。\n3. 在右侧 Backlinks 返回；打开 Local Graph，深度设为 2。\n4. 在 My Notes 新建自己的笔记，并用 Wikilink 引用资料。\n\n保存不是确认，图谱边只代表可核验的来源依赖。此 Vault 可丢弃，正式发布尚未批准。\n'
    files['Library.md'] = '# Library\n\n' + '\n'.join('- ' + link(k) for k in ('Framework', 'Analysis', 'Source')) + '\n\n只读派生副本；不要直接修改生成笔记。个人判断请写入 My Notes。\n'
    initial_note = '# My Notes\n\n此目录属于你。Publisher 不覆盖、删除或认领你的笔记。\n\n可新建笔记，键入双中括号链接到 Library 中的资料；这不自动成为已确认知识。\n'
    binding = sha(str(destination))
    return dict(schema_version=VERSION, destination=str(destination), destination_id=binding, framework_id=fid,
                logical_ids=logicals, versions=versions, dependencies=paths, files=files,
                initial_user_note={'My Notes/Start Here.md': initial_note},
                scope='one explicitly selected immutable dependency bundle; no production publishing')


def file_hash(path):
    return sha(guard(path).read_bytes())


def inventory(destination):
    found = {}; normalized = {}
    if not destination.exists():
        return found
    for path in destination.rglob('*'):
        guard(path)
        rel = path.relative_to(destination).as_posix()
        key = unicodedata.normalize('NFC', rel).casefold()
        if key in normalized and normalized[key] != rel:
            raise PublicationError('Unicode/case collision')
        normalized[key] = rel
        if path.is_file():
            found[rel] = file_hash(path)
    return found


def state_for(data, p):
    state = child(data, 'workspace/publications/' + p['destination_id'])
    manifest = child(state, 'manifest.json')
    found = inventory(Path(p['destination']))
    expected = {k: sha(v) for k, v in p['files'].items()}
    expected_names = {unicodedata.normalize('NFC', k).casefold(): k for k in expected}
    for rel in found:
        key = unicodedata.normalize('NFC', rel).casefold()
        if key in expected_names and expected_names[key] != rel:
            raise PublicationError('Unicode/case collision with generated target')
    pending_manifest = manifest.with_suffix('.json.pending')
    # Initial WAL rename may have been interrupted: accept only an exact current plan.
    m = read_json(manifest) if manifest.exists() else (read_json(pending_manifest) if pending_manifest.exists() else None)
    if m:
        if (m.get('schema_version') != VERSION or m.get('destination') != p['destination'] or m.get('destination_id') != p['destination_id']
                or m.get('framework_id') != p['framework_id'] or m.get('expected') != expected
                or m.get('plan_sha256') != objhash(p) or m.get('status') not in ('PREPARED', 'COMMITTED')):
            raise PublicationError('Manifest inconsistent with exact selected scope')
    elif found or (state.exists() and any(state.iterdir())):
        raise PublicationError('Missing manifest; existing files cannot be claimed')
    if m:
        # A PREPARED transaction does not authorize replacing unknown metadata.
        allowed_metadata={'manifest.json','manifest.json.pending','receipt.json','receipt.json.pending'}
        if any(x.name not in allowed_metadata or not x.is_file() for x in state.iterdir()):
            raise PublicationError('Unknown publication metadata')
        receipt_expected=dict(destination=p['destination'], framework_id=p['framework_id'], files=expected, plan_sha256=objhash(p), status='COMMITTED')
        for name in ('receipt.json','receipt.json.pending'):
            candidate=state/name
            if candidate.exists() and read_json(candidate)!=receipt_expected:
                raise PublicationError('Publication receipt inconsistent')
        if pending_manifest.exists():
            pending=read_json(pending_manifest)
            if pending not in (dict(m,status='PREPARED'),dict(m,status='COMMITTED')):
                raise PublicationError('Pending manifest inconsistent')
    for rel, digest in found.items():
        if rel.startswith('My Notes/') or rel.startswith('.obsidian/'):
            # User files/config may exist only after this destination is known.
            if not m:
                raise PublicationError('Unknown destination')
            continue
        if rel.endswith('.publisher-pending') and m and m['status'] == 'PREPARED':
            base = rel[:-len('.publisher-pending')]
            if base in expected and digest == expected[base]:
                continue
        if rel not in expected:
            raise PublicationError('Unknown file; refusing to adopt: ' + rel)
        if digest != expected[rel]:
            raise PublicationError('Manual edit conflict: ' + rel)
    if m and m['status'] == 'COMMITTED':
        if any(rel not in found for rel in expected):
            raise PublicationError('Committed generated file deleted/moved')
        receipt = read_json(child(state, 'receipt.json'))
        if receipt != dict(destination=p['destination'], framework_id=p['framework_id'], files=expected, plan_sha256=objhash(p), status='COMMITTED'):
            raise PublicationError('Committed receipt inconsistent')
    return state, m, found, expected


def preview(data, destination, fid):
    p = plan(data, destination, fid)
    _, m, found, expected = state_for(data, p)
    return {'mode': 'PREVIEW', 'writes': 0, 'destination': p['destination'], 'framework_id': fid,
            'scope': p['scope'], 'dependencies': p['dependencies'], 'versions': p['versions'],
            'status': m['status'] if m else 'NEW', 'create': [x for x in expected if x not in found],
            'skip': [x for x in expected if x in found], 'files': expected,
            'user_owned': list(p['initial_user_note'])}


def sync_dir(path):
    fd = os.open(path, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def atomic(path, content):
    path = guard(path); temporary = path.with_suffix(path.suffix + '.pending')
    guard(temporary)
    if temporary.exists():
        if temporary.read_bytes() != content:
            raise PublicationError('Unexpected pending metadata')
    else:
        with temporary.open('xb') as f:
            f.write(content); f.flush(); os.fsync(f.fileno())
    os.replace(temporary, path); sync_dir(path.parent)


def exclusive_note(path, content):
    path = guard(path); path.parent.mkdir(parents=True, exist_ok=True)
    # Atomic link makes a complete note visible without a partial final pathname.
    temporary = path.with_suffix(path.suffix + '.publisher-pending')
    guard(temporary)
    raw = content.encode()
    if temporary.exists():
        if temporary.read_bytes() != raw:
            raise PublicationError('Unknown pending note')
    else:
        with temporary.open('xb') as f:
            f.write(raw); f.flush(); os.fsync(f.fileno())
    try:
        os.link(temporary, path)
    except FileExistsError:
        if file_hash(path) != sha(raw):
            raise PublicationError('Concurrent manual edit conflict')
    temporary.unlink(); sync_dir(path.parent)


def publish(data, destination, fid, fail_after=None):
    """fail_after is an isolated-test injection hook; not exposed by the CLI."""
    p = plan(data, destination, fid)
    # Validate before any mutation. The persistent lock is outside destination state.
    state_for(data, p)
    publications = child(data, 'workspace/publications')
    publications.mkdir(parents=True, exist_ok=True)
    lock = child(publications, p['destination_id'] + '.lock')
    with lock.open('a+') as lockfile:
        try:
            fcntl.flock(lockfile, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise PublicationError('Publisher busy') from exc
        # Source records may change between preview and lock acquisition.
        if plan(data, destination, fid) != p:
            raise PublicationError('Dependencies changed')
        state, m, found, expected = state_for(data, p)
        if m and m['status'] == 'COMMITTED':
            return {'status': 'UNCHANGED', 'created': [], 'destination': p['destination'], 'manifest': str(state / 'manifest.json')}
        state.mkdir(parents=True, exist_ok=True)
        m = dict(schema_version=VERSION, destination=p['destination'], destination_id=p['destination_id'],
                 framework_id=fid, plan_sha256=objhash(p), expected=expected, status='PREPARED')
        if not (state / 'manifest.json').exists():
            atomic(state / 'manifest.json', (encoded(m) + '\n').encode())
        if fail_after == 0:
            raise RuntimeError('TEST_ONLY simulated interruption after WAL')
        target = guard(destination); target.mkdir(parents=True, exist_ok=True)
        created = []
        # Dependencies first, navigation last. No generated file is ever overwritten.
        for rel, content in p['files'].items():
            path=child(target,rel)
            pending=path.with_suffix(path.suffix+'.publisher-pending')
            if rel in found and not pending.exists():
                continue
            exclusive_note(path, content)
            if rel not in found:created.append(rel)
            if fail_after == len(created):
                raise RuntimeError('TEST_ONLY simulated interruption after note')
        for rel, content in p['initial_user_note'].items():
            path = child(target, rel)
            pending=path.with_suffix(path.suffix+'.publisher-pending')
            if pending.exists() and path.exists():
                if pending.read_bytes()!=content.encode():
                    raise PublicationError('Unknown pending user entry')
                pending.unlink();sync_dir(path.parent)
            if not path.exists():
                exclusive_note(path, content)
        # Recheck all bytes after writing, including interference during publication.
        state_for(data, p)
        receipt = dict(destination=p['destination'], framework_id=fid, files=expected, plan_sha256=objhash(p), status='COMMITTED')
        atomic(state / 'receipt.json', (encoded(receipt) + '\n').encode())
        if fail_after == 'receipt':
            raise RuntimeError('TEST_ONLY simulated interruption before manifest commit')
        m['status'] = 'COMMITTED'
        atomic(state / 'manifest.json', (encoded(m) + '\n').encode())
        return {'status': 'COMMITTED', 'created': created, 'destination': str(target), 'manifest': str(state / 'manifest.json')}


def verify(data, destination, fid):
    """Read-only byte, ownership, navigation and evidence-block integrity check."""
    p = plan(data, destination, fid)
    state, manifest, found, expected = state_for(data, p)
    if not manifest or manifest['status'] != 'COMMITTED':
        raise PublicationError('Publication not committed')
    checked = []
    for relative in expected:
        if not relative.endswith('.md'):
            continue
        raw = child(destination, relative).read_text()
        for target in re.findall(r'\[\[([^]|]+)(?:\|[^]]*)?\]\]', raw):
            note, _, anchor = target.partition('#')
            path = child(destination, note + '.md')
            # Generated navigation may link only generated files or the explicit
            # user-owned entry, never an arbitrary target provided by source text.
            if note + '.md' not in expected and note + '.md' not in p['initial_user_note']:
                raise PublicationError('Unexpected graph edge')
            if not path.is_file():
                raise PublicationError('Broken wikilink: ' + target)
            if anchor:
                body = path.read_text()
                if anchor.startswith('^'):
                    exists = bool(re.search(r'(?m)^' + re.escape(anchor) + r'$', body))
                else:
                    exists = bool(re.search(r'(?m)^#{1,6} ' + re.escape(anchor) + r'$', body))
                if not exists:
                    raise PublicationError('Broken evidence anchor: ' + target)
            checked.append(dict(source=relative, target=target))
    return dict(status='VERIFIED', writes=0, destination=p['destination'], generated_files=len(expected),
                logical_ids=p['logical_ids'], versions=p['versions'], links=checked,
                provenance='Stored dependency binding verified; no semantic relation or user confirmation inferred',
                gui_acceptance='PENDING: static validation is not Obsidian GUI acceptance')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=('preview','publish','verify','initialize','review'))
    parser.add_argument('--data-root',type=Path,default=DATA_ROOT)
    parser.add_argument('--projection',choices=('rc1','reading-v2'),default='rc1')
    parser.add_argument('--destination',type=Path)
    parser.add_argument('--framework-id',action='append')
    parser.add_argument('--candidate-file',type=Path)
    parser.add_argument('--relation')
    parser.add_argument('--decision',choices=('Candidate','Reviewed','Rejected'))
    parser.add_argument('--reviewer',default='')
    parser.add_argument('--review-note',default='')
    parser.add_argument('--expected-review',type=int)
    args=parser.parse_args()
    try:
        approved=DATA_ROOT
        if guard(args.data_root)!=guard(approved):raise PublicationError('CLI data-root must be this project canonical Store; tests use isolated function calls')
        if args.command in ('initialize','review') or args.projection=='reading-v2':
            import reading_publication as rp
            import knowledge_relations as kr
            if args.command=='initialize':
                candidates=read_json(args.candidate_file) if args.candidate_file else []
                result=rp.initialize(args.data_root,args.framework_id or [],candidates)
            elif args.command=='review':
                c=rp.config(args.data_root)
                result=kr.review(args.data_root,c['framework_ids'],args.relation,args.decision,args.reviewer,args.expected_review,args.review_note)
            else:
                if not args.destination:raise PublicationError('--destination required')
                result={'preview':rp.preview,'publish':rp.publish,'verify':rp.verify}[args.command](args.data_root,args.destination)
        else:
            if not args.destination or not args.framework_id or len(args.framework_id)!=1:raise PublicationError('RC1 requires one full --framework-id and --destination')
            result={'preview':preview,'publish':publish,'verify':verify}[args.command](args.data_root,args.destination,args.framework_id[0])
    except (PublicationError,KeyError,TypeError,ValueError,OSError) as exc:
        parser.exit(2,'Publication refused: '+str(exc)+'\n')
    print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
