"""D3 Tier 1 model evaluation (approved 2026-11-05): Luna 5.6, Luna 6 and Sol 6.1 on Screening, Quick, Deep v2 and
Connections, through the same functions the 4393 workflow uses.

Bounds (refuses otherwise):
- runs only on a cloned data root (`--root` must not be a checkout's own `private-data`) and with EVAL_APPROVED=tier1;
- at most 13 new Codex calls; an existing successful record for the same input and model is reused, never re-sent;
- no retries beyond the pipeline's own unsent-request rule; no DeepSeek.
`--dry-run` lists the calls without sending any. Results: <root>/eval/tier1-<stamp>/summary.json.
"""
import argparse, datetime as dt, glob, json, os, sys, time
from pathlib import Path

MODELS = ('luna56', 'luna', 'sol61')
LATEPOST = 'WeChatRSS:wechat-23dd27e38f75-2247539678-1'
PROLOGUE = 'book:book-a32e4e4239ab84e1b7b2248f7b8dfeeb7c835158259603ea'
NOV05_JOB = '20261105T123236181256-53002a'
CALL_LIMIT = 13


def now(): return dt.datetime.now(dt.timezone.utc).isoformat()


def receipt(run):
    p = Path(run) / 'execution.json'
    return json.loads(p.read_text()) if p.exists() else {}


def cell(stage, model, started, run=None, **extra):
    r = receipt(run) if run else {}
    u = r.get('usage') or {}
    return {'stage': stage, 'model': model, 'run': str(run) if run else None, 'status': r.get('status', extra.pop('status', None)),
            'error_class': r.get('error_class'), 'latency_s': round(time.monotonic() - started, 1) if started else None,
            'input_tokens': u.get('input_tokens'), 'output_tokens': u.get('output_tokens'), 'reasoning_tokens': u.get('reasoning_output_tokens'), **extra}


def screening_inputs(root, items):
    """Six items Luna 6 screened successfully on Nov 5 (articles first), so all three models see identical inputs."""
    job = json.loads(Path(sorted(glob.glob(str(Path(root) / 'workspace/refresh' / NOV05_JOB / '2*.json')))[-1]).read_text())
    done = [t for t in job['tasks'] if t['status'] == 'DONE' and not t.get('reused')]
    by = {i['_key']: i for i in items}
    chosen = sorted((t for t in done if t['item'] in by), key=lambda t: (t['kind'] != 'article', t['item']))[:6]
    return [by[t['item']] for t in chosen]


def main():
    a = argparse.ArgumentParser(); a.add_argument('--root', required=True); a.add_argument('--dry-run', action='store_true')
    # A resumed run sends only the named cells (stage:model), e.g. cells whose first attempt never reached a model.
    a.add_argument('--only', default=''); a.add_argument('--limit', type=int, default=CALL_LIMIT); args = a.parse_args()
    only = {tuple(x.split(':')) for x in args.only.split(',') if x}
    want = lambda stage, model: not only or (stage, model) in only or (stage, '*') in only
    root = Path(args.root).resolve()
    if root.name == 'private-data' or not (root / 'workspace').is_dir(): sys.exit('Refused: --root must be a cloned eval data root')
    if not args.dry_run and os.environ.get('EVAL_APPROVED') != 'tier1': sys.exit('Refused: EVAL_APPROVED=tier1 is required for live calls')
    os.environ['PERSONAL_INSIGHT_GPT_ONLY'] = '1'
    from server import Store
    from insight_view import add_context
    import insight_runtime as ir, model_routes as mr, candidate_clicks as clicks
    # Same item path as the server's /api/deep (imports + context), so source revisions match the workflow.
    store = Store(root); items, _, _ = store.imports(); items = add_context(items, root)
    by = {i['_key']: i for i in items}
    out = root / 'eval' / ('tier1-' + dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%S')); out.mkdir(parents=True)
    plan, cells, sent = [], [], [0]

    def stage_cfg(model, stage):
        c = mr.config(model, stage); return {**c, 'analysis_strategy': c['method'], 'user_click': True}

    def budget():
        if sent[0] >= args.limit: raise RuntimeError('Tier 1 call limit reached; nothing more is sent')
        sent[0] += 1

    # Screening: 6 identical items, 2 batches of 3 per model; Luna 6 reuses its Nov 5 records.
    screen = screening_inputs(root, items)
    for model in MODELS:
        cfg = stage_cfg(model, 'screening')
        if not want('screening', model): continue
        for n in (0, 3):
            batch = screen[n:n + 3]
            cached = all(ir.record_path(i, cfg, root).exists() for i in batch)
            plan.append({'stage': 'screening', 'model': model, 'items': [i['_key'] for i in batch], 'reuse': cached})
            if args.dry_run: continue
            if cached:
                recs = [json.loads(ir.record_path(i, cfg, root).read_text()) for i in batch]
                ex = recs[0].get('execution') or {}
                cells.append({'stage': 'screening', 'model': model, 'reused': True, 'status': 'SUCCESS', 'items': [i['_key'] for i in batch],
                              'input_tokens': (ex.get('usage') or {}).get('input_tokens'), 'output_tokens': (ex.get('usage') or {}).get('output_tokens'),
                              'latency_s': None, 'records': [str(ir.record_path(i, cfg, root).name) for i in batch]})
                continue
            budget(); run = root / 'model-runs' / f'eval-screen-{model}-{n}-{int(time.time())}'; t = time.monotonic()
            try: ir.quick_batch(batch, cfg, run, data=root); err = None
            except Exception as ex: err = str(ex)[:300]
            cells.append(cell('screening', model, t, run, items=[i['_key'] for i in batch], error=err,
                              records=[ir.record_path(i, cfg, root).name for i in batch if ir.record_path(i, cfg, root).exists()]))

    # Quick (Reader Quick v4): LatePost, one call per model.
    for model in MODELS:
        if not want('quick', model): continue
        cfg = stage_cfg(model, 'quick'); item = by[LATEPOST]
        plan.append({'stage': 'quick', 'model': model, 'items': [LATEPOST], 'reuse': ir.record_path(item, cfg, root).exists()})
        if args.dry_run: continue
        budget(); run = root / 'model-runs' / f'eval-quick-{model}-{int(time.time())}'; t = time.monotonic()
        try: ir.quick_batch([item], cfg, run, data=root); err = None
        except Exception as ex: err = str(ex)[:300]
        path = ir.record_path(item, cfg, root)
        cells.append(cell('quick', model, t, run, error=err, record=path.name if path.exists() else None))

    # Deep v2 (shared-intelligence-v2): LatePost per model; the existing Sol Prologue run is reported, not re-sent.
    for model in MODELS:
        if not want('deep', model): continue
        plan.append({'stage': 'deep', 'model': model, 'items': [LATEPOST], 'reuse': False})
        if args.dry_run: continue
        budget(); t = time.monotonic()
        body = {'contract': 'shared-intelligence-v2', 'provider_choice': model, 'thinking_objective': 'open_discovery', 'decision_context': {}}
        try:
            job = clicks.start(root, by[LATEPOST], body); ident = job.get('id') or job.get('identity')
            while True:
                v = clicks.read(root, ident)
                if v['status'] not in ('RUNNING', 'QUEUED'): break
                time.sleep(5)
            run = Path(root) / 'model-runs' / clicks.run_name(v.get('result', {})) if clicks.run_name(v.get('result', {})) else None
            cells.append(cell('deep', model, t, run, job=ident, job_status=v['status'], message=v.get('message'),
                              record=(v.get('result') or {}).get('path') or (v.get('result') or {}).get('record')))
        except Exception as ex:
            cells.append(cell('deep', model, t, None, status='REFUSED', error=str(ex)[:300]))

    # Connections: the same three leads of the Prologue's method, one bounded comparison per model.
    if not args.dry_run and any(want('connections', m) for m in MODELS):
        found = store.connections(PROLOGUE, 'FIND', {})
    lead_ids = None
    for model in MODELS:
        if not want('connections', model): continue
        plan.append({'stage': 'connections', 'model': model, 'items': [PROLOGUE], 'reuse': False})
        if args.dry_run: continue
        settings = root / 'workspace/settings.json'; s = json.loads(settings.read_text()); s['connections_model'] = model; settings.write_text(json.dumps(s, ensure_ascii=False, indent=2))
        store._semantic_capability = None
        import connection_discovery as cd
        leads = cd.latest_leads(cd.runs(root, PROLOGUE)) or {}
        lead_ids = lead_ids or [c['id'] for c in leads.get('candidates', [])][:3]
        budget(); t = time.monotonic()
        try:
            r = store.connections(PROLOGUE, 'SEMANTIC', {'candidates': lead_ids})
            run = (r.get('outcome') or {}).get('receipt') or (r.get('semantic') and None)
            latest = cd.runs(root, PROLOGUE)[-1] if cd.runs(root, PROLOGUE) else {}
            rec = latest.get('receipt'); rdir = root / 'connection-semantic' / rec if rec else None
            cells.append(cell('connections', model, t, rdir, leads=lead_ids, results=len(latest.get('results') or []), missing=len(latest.get('missing_pairs') or [])))
        except Exception as ex:
            cells.append(cell('connections', model, t, None, status='FAILED', error=str(ex)[:300]))

    summary = {'started': now(), 'root': str(root), 'dry_run': args.dry_run, 'calls_sent': sent[0], 'limit': args.limit, 'only': sorted(only), 'plan': plan, 'cells': cells}
    (out / 'summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=1))
    print(json.dumps({k: v for k, v in summary.items() if k != 'plan'} if not args.dry_run else summary, ensure_ascii=False, indent=1))
    store.close()


if __name__ == '__main__':
    main()
