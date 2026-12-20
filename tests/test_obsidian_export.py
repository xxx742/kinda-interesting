"""Unit and integration tests for one-way Obsidian export (Package F)."""
import json
from pathlib import Path
import re
import pytest

import obsidian_export as oe


def _write_json(path: Path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')


def _build_fixture(root: Path):
    """Create a minimal synthetic/public data root with net, favorites, retraction, quick, and full text."""
    _write_json(root / 'imports/wechat/art1--r1.json', {
        'id': 'art1',
        'kind': 'article',
        'title': '测试文章：激励与信号',
        'source': {
            'system': 'WeChatRSS',
            'name': '测试公众号',
            'published_at': '2026-12-01T08:00:00Z',
            'captured_at': '2026-12-01T09:00:00Z',
            'url': 'https://example.test/art1',
        },
        'content': {'text': 'SECRET_FULL_TEXT_ARTICLE_ONE_DO_NOT_EXPORT'},
    })
    _write_json(root / 'imports/podcast/ep2--r1.json', {
        'id': 'ep2',
        'kind': 'episode',
        'title': '收藏的播客单集',
        'source': {
            'system': 'Xiaoyuzhou',
            'name': '测试播客',
            'published_at': '2026-12-02T10:00:00Z',
            'captured_at': '2026-12-02T11:00:00Z',
            'url': 'https://example.test/ep2',
        },
        'content': {'text': 'SECRET_FULL_TEXT_PODCAST_TWO_DO_NOT_EXPORT'},
    })
    _write_json(root / 'imports/wechat/art3--r1.json', {
        'id': 'art3',
        'kind': 'article',
        'title': '被退回的文章',
        'source': {
            'system': 'WeChatRSS',
            'name': '测试公众号',
            'published_at': '2026-12-03T08:00:00Z',
            'captured_at': '2026-12-03T09:00:00Z',
            'url': 'https://example.test/art3',
        },
        'content': {'text': 'SECRET_FULL_TEXT_RETRACTED_THREE'},
    })

    # AI 速览 for art1
    _write_json(root / 'insight-results/q1.json', {
        'item_key': 'WeChatRSS:art1',
        'status': 'SUCCESS',
        'generated_at': '2026-12-01T09:30:00Z',
        'quick_insight': '这是文章一的 AI 速览摘要。',
    })

    # Net with 2 questions, 1 point attached to both questions (multi-question link), and 1 retracted source
    _write_json(root / 'youdianyisi/net.json', {
        'version': 1,
        'updated_at': '2026-12-10T10:00:00Z',
        'mechanisms': [
            {
                'mid': 'M01',
                'question': '为什么人们会为了维持关系而继续投入？',
                'sentence': '当关系本身成为回报，低金钱收益也会维持投入。',
                'type': '人与关系',
                'kind': '人与激励',
                'qualified': True,
                'members': [
                    {
                        'pid': 'P001',
                        'key': 'WeChatRSS:art1',
                        'title': '测试文章：激励与信号',
                        'text': '信号成本越高，关系承诺越可信',
                        'condition': '退出成本存在时，结合P003判断；另见P002和P999。',
                        'quote': '人们用昂贵信号证明在意。' * 8,
                        'origin': 'GENERATED',
                    },
                    {
                        'pid': 'P002',
                        'key': 'WeChatRSS:art3',
                        'title': '被退回的文章',
                        'text': '退回文章的点不应该导出',
                        'origin': 'GENERATED',
                    },
                    {
                        'pid': 'P003',
                        'key': 'WeChatRSS:art1',
                        'title': '测试文章：激励与信号',
                        'text': '退出成本取决于替代选择',
                    },
                ],
            },
            {
                'mid': 'M02',
                'question': '评价标准何时会被内化为自我要求？',
                'sentence': '外部指标长期稳定时会变成内部规范。',
                'type': '认知与判断',
                'kind': '人与激励',
                'qualified': False,
                'members': [
                    {
                        'pid': 'P001',
                        'key': 'WeChatRSS:art1',
                        'title': '测试文章：激励与信号',
                        'text': '信号成本越高，关系承诺越可信',
                        'origin': 'GENERATED',
                    },
                ],
            },
        ],
        'pool_pids': {},
        'source_retractions': {
            'WeChatRSS:art3': {'at': '2026-12-11T00:00:00Z', 'pids': ['P002']},
        },
    })
    _write_json(root / 'youdianyisi/short_names.json', {
        'M01': '维持关系的投入',
        'M02': '评价内化',
    })

    # Reading record (读透回答) attached to M01
    _write_json(root / 'reading-records/rec1.json', {
        'key': 'WeChatRSS:art1',
        'title': '测试文章：激励与信号',
        'up': [
            {
                'qid': 'M01',
                'text': '为什么人们会为了维持关系而继续投入？',
                'answer': {'text': '读透认为关系维持依赖持续的双向反馈。'},
            }
        ],
    })

    # Favorites: ep2 (not in net, should be exported) and art3 (retracted, should be skipped)
    _write_json(root / 'workspace/favorites.json', {
        'version': 1,
        'items': {
            'Xiaoyuzhou:ep2': {
                'item': 'Xiaoyuzhou:ep2',
                'kind': 'episode',
                'title': '收藏的播客单集',
                'at': '2026-12-11T10:00:00+00:00',
                'agent_test': False,
            },
            'WeChatRSS:art3': {
                'item': 'WeChatRSS:art3',
                'kind': 'article',
                'title': '被退回的文章',
                'at': '2026-12-11T10:00:00+00:00',
                'agent_test': False,
            },
        },
    })


def test_export_links_states_favorites_retraction_and_no_full_text(tmp_path):
    root = tmp_path / 'data'
    vault = tmp_path / 'vault'
    _build_fixture(root)

    res = oe.export(root, str(vault))
    assert res['created'] == 6  # 2 questions, 2 sources, 2 unique points
    assert res['updated'] == 0
    assert res['removed'] == 0

    exported_md = {p.relative_to(vault).as_posix(): p.read_text(encoding='utf-8') for p in vault.rglob('*.md')}
    assert len(exported_md) == 6

    # Retracted source and its point must not be exported
    all_text = '\n'.join(exported_md.values())
    assert '被退回的文章' not in all_text
    assert '退回文章的点不应该导出' not in all_text

    # No full text in any exported file
    assert 'SECRET_FULL_TEXT' not in all_text

    # Every wiki link [[target|alias]] must resolve to an exported file
    stems = {rel[:-3] for rel in exported_md}
    links_found = 0
    for rel, body in exported_md.items():
        for target in re.findall(r'\[\[([^|\]]+)(?:\|[^\]]+)?\]\]', body):
            links_found += 1
            assert target in stems, f'Broken link {target} in {rel}'
    assert links_found >= 6

    # Point links to its source and BOTH questions M01 and M02
    point = exported_md['点/信号成本越高，关系承诺越可信.md']
    assert '来源/测试文章：激励与信号' in point
    assert '[[问题/为什么人们会为了维持关系而继续投入？|为什么人们会为了维持关系而继续投入？]]' in point
    assert '[[问题/评价标准何时会被内化为自我要求？|评价标准何时会被内化为自我要求？]]' in point
    assert '结合[[点/退出成本取决于替代选择|退出成本取决于替代选择]]判断' in point
    assert not re.search(r'P00[23]|P999', point)
    assert f'> {("人们用昂贵信号证明在意。" * 8)[:60]}…' in point

    # YAML properties & knowledge states
    for rel, body in exported_md.items():
        assert 'app: "有点意思"' in body
        assert re.search(r'^exported_at: "\d{4}-\d{2}-\d{2}"$', body, re.M)
        if rel.startswith('来源/'):
            assert 'state: "原文"' in body
        else:
            assert 'state: "AI 解读"' in body
        assert '用户确认' not in body  # never upgraded

    # Favorite marking + #收藏
    fav_body = exported_md['来源/收藏的播客单集.md']
    assert 'favorite: true' in fav_body
    assert '#收藏' in fav_body

    # Non-favorite source has AI 速览 and 读透回答 clearly marked
    art1_body = exported_md['来源/测试文章：激励与信号.md']
    assert 'favorite: true' not in art1_body
    assert '这是文章一的 AI 速览摘要' in art1_body
    assert '[读透回答]' in art1_body
    assert art1_body.count('https://example.test/art1') == 1
    assert '[查看原文](https://example.test/art1)' in art1_body
    question = exported_md['问题/为什么人们会为了维持关系而继续投入？.md']
    assert '# 为什么人们会为了维持关系而继续投入？' in question
    assert '短名：维持关系的投入' in question
    assert oe._parse_frontmatter(question)['aliases'] == ['维持关系的投入']


def test_question_filename_normalization_and_collisions(tmp_path):
    root = tmp_path / 'data'
    _build_fixture(root)
    net_path = root / 'youdianyisi/net.json'
    net = json.loads(net_path.read_text())
    title = '/\\:*?"<>|#^[]' + '很长的问题' * 18
    for mechanism in net['mechanisms']:
        mechanism['question'] = title
    _write_json(net_path, net)

    files = oe.build_export_files(root, exported_at='2026-12-01T23:30:00Z')
    names = [Path(rel).stem for rel in files if rel.startswith('问题/')]
    assert len(names) == len(set(names)) == 2
    assert all(len(name) == 80 and '？' in name and not set(name) & set('/\\:*?"<>|#^[]') for name in names)
    assert names[0].endswith('…')
    assert names[1].endswith('… — 2')
    assert all('# ' + oe.rd.text(title) in files[f'问题/{name}.md'] for name in names)
    assert all(oe._parse_frontmatter(body)['exported_at'] == '2026-12-02' for body in files.values())


def test_legacy_question_path_is_moved_on_next_export(tmp_path):
    root = tmp_path / 'data'
    vault = tmp_path / 'vault'
    _build_fixture(root)
    old = vault / '问题/维持关系的投入.md'
    old.parent.mkdir(parents=True)
    body = '---\ngenerated_by: "youdianyisi-obsidian-export"\n---\n\n# 维持关系的投入\n'
    old.write_text(body)

    result = oe.export(root, str(vault))
    assert result['removed'] == 1
    assert not old.exists()
    assert (vault / '_已移除/问题/维持关系的投入.md').read_text() == body
    assert (vault / '问题/为什么人们会为了维持关系而继续投入？.md').is_file()


def test_knowledge_state_mapping_never_upgrades():
    assert oe.knowledge_state(kind='point', origin='GENERATED') == 'AI 解读'
    assert oe.knowledge_state(kind='answer', origin='READING_RECORD') == '读透回答'
    assert oe.knowledge_state(kind='source') == '原文'
    assert oe.knowledge_state(kind='point', origin='GENERATED', user_confirmed=True) == '用户确认'


def test_reexport_preserves_user_files_and_moves_removed_items(tmp_path):
    root = tmp_path / 'data'
    vault = tmp_path / 'vault'
    _build_fixture(root)

    oe.export(root, str(vault))

    # User creates a personal note inside 问题/ and another in root
    user_q = vault / '问题/我的个人笔记.md'
    user_q.write_text('# 我的个人笔记\n\n绝对不能被删除或覆盖。\n', encoding='utf-8')
    user_root = vault / '日记.md'
    user_root.write_text('个人日记\n', encoding='utf-8')

    # Re-export without changes: preview shows untouched, user files remain untouched
    prev = oe.preview(root, str(vault))
    assert prev['create'] == 0
    assert prev['update'] == 0
    assert prev['remove'] == 0
    assert prev['untouched'] >= 5

    # Now remove M02 from net.json and re-export -> M02 moves to _已移除/
    net_path = root / 'youdianyisi/net.json'
    net_doc = json.loads(net_path.read_text(encoding='utf-8'))
    net_doc['mechanisms'] = [m for m in net_doc['mechanisms'] if m['mid'] != 'M02']
    _write_json(net_path, net_doc)

    res2 = oe.export(root, str(vault))
    assert res2['removed'] == 1
    assert not (vault / '问题/评价标准何时会被内化为自我要求？.md').exists()
    assert (vault / '_已移除/问题/评价标准何时会被内化为自我要求？.md').is_file()
    assert user_q.read_text(encoding='utf-8') == '# 我的个人笔记\n\n绝对不能被删除或覆盖。\n'
    assert user_root.read_text(encoding='utf-8') == '个人日记\n'


def test_safety_guards_refuse_data_repo_and_active_update(tmp_path):
    root = tmp_path / 'data'
    _build_fixture(root)

    # Inside data folder
    with pytest.raises(oe.ExportError):
        oe.validate_destination(root, str(root / 'obsidian-out'))

    # Inside repo
    with pytest.raises(oe.ExportError):
        oe.validate_destination(root, str(oe.REPO_ROOT / 'docs/f-obsidian/test-out'))

    # While Update is running
    with pytest.raises(oe.ExportError):
        oe.validate_destination(root, str(tmp_path / 'vault'), refresh_active=True)

    # Agent-test mode refuses outside worktree, allows inside worktree (outside data root)
    with pytest.raises(oe.ExportError):
        oe.validate_destination(root, str(tmp_path / 'vault'), agent_test=True)

    ok_dest = oe.validate_destination(root, 'docs/f-obsidian/test-agent-vault', agent_test=True)
    assert ok_dest == (oe.REPO_ROOT / 'docs/f-obsidian/test-agent-vault').resolve()


def test_no_prompt_builder_imports_obsidian_export():
    for py_file in oe.REPO_ROOT.glob('*.py'):
        if py_file.name in ('obsidian_export.py', 'test_obsidian_export.py'):
            continue
        text = py_file.read_text(encoding='utf-8', errors='ignore')
        assert not re.search(r'(?:^|\s)(?:import|from)\s+obsidian_export\b', text, re.MULTILINE), f'{py_file.name} should not import obsidian_export'
