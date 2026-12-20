"""One-time import of the 11-07/08 research outputs into the mechanism graph (4393 only; no model calls).

Writes under <data-root>/mechanism-links/: RUN rows for the six research materials (labelled with the experiment and
prompt that produced them), the C3 plain-language node signatures, and the C2 questions induced from connections.
Everything stays AI_PROPOSED; the C2 review verdicts are kept as the user's experiment review, not as decisions.
usage: python mechanism_import.py [--data-root private-data] [--port 4393] MATERIAL=FILE:ORIGIN ...
"""
from paths import DATA_ROOT
import argparse
import json
import urllib.request
from pathlib import Path

import mechanism_graph as mg

C2_ITEMS = {'M1': 'PublisherRSS:publisher-e18a54525f42806f5199800c', 'M2': 'WeChatRSS:wechat-f746ae5b5ba2-2650999431-1',
            'M3': 'WeChatRSS:wechat-23dd27e38f75-2247539722-1', 'N1': 'WeChatRSS:wechat-f746ae5b5ba2-2650999271-1',
            'N2': 'PublisherRSS:publisher-618145e1d5f7317e405535a8', 'N3': 'WeChatRSS:wechat-e15a72a6b173-2656217193-1'}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--data-root', default=str(DATA_ROOT))
    ap.add_argument('--port', type=int, default=4393)
    ap.add_argument('runs', nargs='+', help='CODE=path/to/output.json:ORIGIN:PROMPT_VERSION')
    a = ap.parse_args()
    root, qa = Path(a.data_root), Path(a.data_root) / 'qa'
    state = json.load(urllib.request.urlopen(f'http://127.0.0.1:{a.port}/api/state', timeout=300))
    items = {i['_key']: i for i in state['items']}
    review = json.loads((qa / 'c2-experiment/step5/C2_REVIEW_RESULTS.json').read_text())['answers']
    out_dir = root / mg.FOLDER / mg.IMPORTS
    out_dir.mkdir(parents=True, exist_ok=True)

    sigs = {}
    for f in sorted((qa / 'c3-experiment/stageA').glob('nodesig_*.json')):
        d = json.loads(f.read_text())
        for it in (d.get('output') or d)['items']:
            s = it['signature']
            if s.get('has_signature'):
                sigs[it['id']] = {k: s[k] for k in ('title', 'abstract_mechanism', 'question_ids')}
    (out_dir / 'signatures.json').write_text(json.dumps({'origin': 'C3 实验 · 2026-11-07 · Luna 6 · AI 提议的白话签名', 'signatures': sigs}, ensure_ascii=False, indent=1))

    u1 = json.loads((qa / 'c2-experiment/step3/U1.json').read_text())['output']['questions']
    c2 = {}
    for code in C2_ITEMS:
        d = json.loads((qa / f'c2-experiment/step2/arm1_{code}.json').read_text())
        for n, c in enumerate(d['output']['connections'], 1):
            c2[f'{code}-C{n}'] = (C2_ITEMS[code], c['node_id'])
    qs = [{'id': f'CQ{n}', 'text': q['question'], 'evidence': q['evidence_needed'], 'origin': 'C2 · 由机制连接向上归纳',
           'supports': [c2[i] for i in q['supporting_connection_ids'] if i in c2]} for n, q in enumerate(u1, 1)]
    (out_dir / 'questions.json').write_text(json.dumps({'origin': 'C2 实验 · 2026-11-07 · Luna 6 · AI 提议', 'questions': qs}, ensure_ascii=False, indent=1))

    for spec in a.runs:
        code, rest = spec.split('=', 1)
        path, origin, version = rest.split(':')
        d = json.loads(Path(path).read_text())
        item = items[C2_ITEMS[code]]
        assert item['_revision'] == d.get('source_revision', item['_revision']), code + ' source changed since the experiment'
        out = d['output']
        if 'material_fit' not in out:  # C2 v3 had no fit judgment and a short mechanism_name instead of a sentence title
            out = {'material_fit': {'fit': bool(out['connections']), 'reason': '（C2 实验版本没有单独的适用性判断）'},
                   'connections': [{**c, 'title': c['mechanism_name']} for c in out['connections']], 'empty_reason': out['empty_reason']}
        P, _ = mg.paragraphs(item)
        fit, links, dropped = mg.validate(out, P)
        if origin == 'IMPORT_C2_V3':
            ids = [f'{code}-C{n}' for n, _ in enumerate(d['output']['connections'], 1)]
            for l in links:
                n = int(l['link_id'][1:]) - 1
                l['experiment_review'] = {'value': review.get('conn:' + ids[n]), 'note': review.get('note:conn:' + ids[n]), 'at': 'C2 评审 · 2026-11-07'}
        if origin in ('IMPORT_V5_CHECK', 'IMPORT_V5_USER_NOT_FIT'):
            v5 = json.loads((qa / 'v4-check/review/V5_REVIEW_RESULTS.json').read_text())['answers']
            for l in links:
                l['experiment_review'] = {'value': v5.get(f'conn:{code}-{l["link_id"]}'), 'note': v5.get(f'note:conn:{code}-{l["link_id"]}'), 'at': 'v5 评审 · 2026-11-08'}
        if origin == 'IMPORT_V5_USER_NOT_FIT':  # the user's own v5 review: this material should not be linked
            verdicts = [l['experiment_review']['value'] for l in links]
            fit = {'fit': False, 'reason': f'v5 评审中你判为“不该连”（模型给出 {len(links)} 条：' + '、'.join(f"{ {'new_useful': '有用', 'known': '已知', 'farfetched': '牵强'}.get(v, v)} {verdicts.count(v)} 条" for v in sorted(set(verdicts))) + '）。', 'stage': 'user_review'}
            dropped = [{'node_id': l['node_id'], 'why': 'USER_REVIEW_NOT_FIT', 'title': l['title']} for l in links]
            links = []
        mg.append(root, {'kind': 'RUN', 'version': mg.VERSION, 'run_id': mg.sha([code, origin, path])[:16], 'item': C2_ITEMS[code],
                         'source_revision': item['_revision'], 'at': mg.now(), 'origin': origin, 'prompt_version': version,
                         'model': {'label': 'Luna 6', 'model': 'gpt-6-luna'}, 'fit': fit, 'links': links, 'dropped': dropped,
                         'empty_reason': out.get('empty_reason', ''), 'experiment_file': str(Path(path).resolve().relative_to(root.resolve())), 'knowledge_state': 'AI_PROPOSED'})
        print(code, origin, 'fit' if fit.get('fit') else 'not fit', len(links), 'links', len(dropped), 'dropped')


if __name__ == '__main__':
    main()
