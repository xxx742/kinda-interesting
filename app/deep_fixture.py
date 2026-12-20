"""DETERMINISTIC TEST FIXTURE for the shared-intelligence-v2 Deep Dive, not a model.

Opt-in per request, and only where the server runs with PERSONAL_INSIGHT_DEEP_FIXTURE=1 (the 4393 prototype). It lets the
real path after the model call run without a call: validation, record, Reader, method review, Framework save and
Connections. Every text field is either labelled fixture copy or a verbatim span of the source; it is never analysis.
Records go to their own file name, so a later real run with the same inputs can never be served a fixture result.
"""
import datetime, json

LABEL = '【测试夹具，不是模型】'
PROVIDER = 'fixture'


def config(revision):
    return {'provider': PROVIDER, 'model': 'test-fixture', 'effort': 'none', 'analysis_strategy': 'shared-intelligence-v2',
            'method': 'shared-intelligence-v2', 'guidance_revision': revision, 'user_click': True}


def wire(prepared, item, task):
    rows = prepared['source_payload']['source_rows']
    long = [r for r in rows if len(r['quote']) >= 80] or rows
    picked = long[:3]
    ids = [r['span_id'] for r in picked]
    w = {
        'title': LABEL + item['title'],
        'text': LABEL + '这条结果由确定性夹具生成，只用于检验“开始 Deep Dive → 审阅方法 → 保存 Framework → Connections”的流程。下列文字是原文片段或夹具说明，不是分析。',
        'sections': [{'heading': LABEL + '原文片段（未经解释）', 'paragraphs': [{'id': 'a1', 'text': '夹具摘录：' + picked[0]['quote'].strip()}]}],
        'alternatives': [{'heading': LABEL + '无竞争解释', 'text': '夹具不提出竞争解释。', 'distinguishing_evidence': ''}],
        'understanding_gains': LABEL + '无（夹具不产生理解）',
        'anchors': [{'paragraph_ids': ['a1'], 'label': '夹具引用的原文片段', 'evidence': [{'span_id': ids[0]}]}],
        'methods': [{
            'id': 'm1', 'name': LABEL + '章节方法候选', 'question': LABEL + '本章想解释什么？（由真实模型回答）', 'origin_type': 'AI_ADAPTED',
            'use': '仅用于流程测试', 'limits': '不是分析结果，不得用于研究判断', 'adaptation': '无',
            'evidence': [{'span_id': i} for i in ids[:2]], 'framework_type': 'EXPLANATORY',
            'dimensions': [{'id': 'd1', 'name': '夹具维度一', 'meaning': '占位，对应原文片段 ' + ids[0]},
                           {'id': 'd2', 'name': '夹具维度二', 'meaning': '占位，对应原文片段 ' + ids[-1]}],
            'relations': [{'from_dimension': 'd1', 'to_dimension': 'd2', 'mechanism': '夹具关系，没有机制含义。'}],
            'branches': [{'condition': '夹具条件', 'outcome': '夹具结果'}],
            'observations': {'supports': ['夹具'], 'weakens': ['夹具']}}],
        'private_method_disposition': [{'candidate': '夹具候选', 'decision': 'RETAIN', 'retained_ids': ['m1'], 'reason': '流程测试'}],
        'boundary': LABEL + '不是模型输出；只验证流程，不证明任何来源主张。',
        'reversal_conditions': [],
    }
    if task.get('objective') != 'open_discovery':
        w['answer'] = {'verdict': LABEL + '不回答问题', 'reasoning': '夹具不作推理。', 'source_coverage': 'INSUFFICIENT',
                       'confidence': 'UNDETERMINED', 'what_would_change': '真实模型分析', 'evidence': []}
    return w


def execution(run):
    now = datetime.datetime.now(datetime.timezone.utc).isoformat()
    receipt = {'requested': {'provider': PROVIDER}, 'status': 'FIXTURE', 'started_at': now, 'finished_at': now, 'model_called': False,
               'usage': None, 'note': LABEL}
    (run / 'execution.json').write_text(json.dumps(receipt, ensure_ascii=False, indent=2))
    return receipt
