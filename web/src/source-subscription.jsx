import React, { useId, useRef, useState } from 'react';
import { parseOpml, subscriptionAddress } from './source-opml.js';

export default function SourceSubscription({ csrf, sources, onSaved }) {
  const inputId = useId();
  const [value, setValue] = useState('');
  const [result, setResult] = useState(null);
  const [notice, setNotice] = useState('');
  const [error, setError] = useState('');
  const [pending, setPending] = useState(() => new Set());
  const inFlight = useRef(new Set());
  const [showImport, setShowImport] = useState(false);
  const [rows, setRows] = useState([]);
  const [summary, setSummary] = useState(null);
  const [added, setAdded] = useState([]);
  const [importError, setImportError] = useState('');
  const current = useRef('');
  const fileVersion = useRef(0);
  const active = new Set([...sources.filter(row => !row.removed).map(row => row.url), ...added].map(subscriptionAddress));
  const isLink = /^\w+:\/\/|^[^\s]+\.[a-z]{2,}(?:\/|$)/i.test(value.trim());
  const errorId = inputId + '-error';

  function setChecking(key, checking) {
    if (checking) inFlight.current.add(key);
    else inFlight.current.delete(key);
    setPending(new Set(inFlight.current));
  }

  async function send(payload) {
    const response = await fetch('/api/source-subscription', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Workspace-CSRF': csrf },
      body: JSON.stringify(payload),
    });
    const output = await response.json();
    if (!response.ok) throw Error(output.error || '暂时无法检查，请稍后再试。');
    return output;
  }

  async function check(key, payload) {
    if (inFlight.current.has(key)) return;
    const original = current.current;
    setChecking(key, true);
    setError('');
    setNotice('');
    try {
      const output = await send(payload);
      if (output.status === 'SAVED') {
        setAdded(previous => [...previous, output.source.url]);
        onSaved();
        setNotice('已订阅 ' + output.source.name);
        if (original === current.current && key === 'input') {
          setResult(null);
          setValue('');
          current.current = '';
        }
      } else if (original === current.current) {
        setResult(output);
        if (output.status === 'APPLE_AVAILABLE' || !output.candidates.length) setError(output.message);
      }
    } catch (e) {
      if (original === current.current) setError(e.message);
    } finally {
      setChecking(key, false);
    }
  }

  async function readFile(file) {
    const version = ++fileVersion.current;
    setRows([]);
    setSummary(null);
    setImportError('');
    if (!file) return;
    if (file.size > 1024 * 1024) {
      setImportError('文件超过 1 MB，请分成几份导入。');
      return;
    }
    try {
      const parsed = parseOpml(await file.text(), active);
      if (version === fileVersion.current) setRows(parsed);
    } catch (e) {
      if (version === fileVersion.current) setImportError(e.message);
    }
  }

  async function importRows() {
    if (inFlight.current.has('import')) return;
    const selected = rows.filter(row => row.selected && !active.has(subscriptionAddress(row.url)));
    if (!selected.length) return;
    setChecking('import', true);
    setImportError('');
    const failures = [];
    const successes = [];
    setSummary({ checking: 1, total: selected.length });
    for (const [index, row] of selected.entries()) {
      setSummary({ checking: index + 1, total: selected.length });
      try {
        if (row.issue) throw Error(row.issue);
        const output = await send({ mode: 'feed', value: row.url, name: row.name });
        if (output.status !== 'SAVED') {
          if (output.status === 'APPLE_AVAILABLE') {
            failures.push({ name: row.name || row.url, message: output.message, candidate: output.candidates[0] });
            continue;
          }
          throw Error(output.message);
        }
        successes.push(output.source.url);
        setAdded(previous => [...previous, output.source.url]);
      } catch (e) {
        failures.push({ name: row.name || row.url, message: e.message });
      }
    }
    setSummary({ successes: successes.length, failures });
    setChecking('import', false);
    if (successes.length) onSaved();
  }

  function candidate(row, directory = false) {
    const key = (directory ? 'apple-' : 'feed-') + row.url;
    const subscribed = active.has(subscriptionAddress(row.url));
    return <li key={key} className="source-subscription-candidate">
      {row.cover && <img src={row.cover} alt="" width="40" height="40" loading="lazy" referrerPolicy="no-referrer"/>}
      <div>
        <strong>{row.name}</strong>
        <small>{directory ? '这条途径只能获取节目简介。' : row.artist || (!row.apple_collection_id ? row.url : '')}</small>
      </div>
      <button type="button" className="pi-btn"
        disabled={!csrf || pending.has(key) || subscribed}
        onClick={() => check(key, { mode: directory ? 'apple' : 'feed', value: row.url,
                                    name: row.name, apple_collection_id: row.apple_collection_id })}>
        {subscribed ? '已订阅' : pending.has(key) ? '正在检查…' : directory ? '改经 Apple 播客目录订阅' : '订阅'}
      </button>
    </li>;
  }

  return <div className="source-subscription">
    <form onSubmit={e => {
      e.preventDefault();
      const query = value.trim();
      if (query) {
        setResult(null);
        check('input', { mode: isLink ? 'inspect' : 'search',
                         value: isLink && !/^\w+:\/\//.test(query) ? 'https://' + query : query });
      }
    }}>
      <label htmlFor={inputId}>节目名或链接</label>
      <small id={inputId + '-hint'}>可填播客节目名、节目主页、网站或博客链接、RSS 地址。</small>
      <div className="source-subscription-input">
        <input id={inputId} placeholder="例如：商业就是这样" maxLength={2048}
          aria-describedby={inputId + '-hint' + (error ? ' ' + errorId : '')}
          aria-invalid={Boolean(error)} value={value}
          onChange={e => {
            current.current = e.target.value;
            setValue(e.target.value);
            setResult(null);
            setError('');
            setNotice('');
          }}/>
        <button type="submit" className="pi-btn pi-btn-primary" disabled={!csrf || !value.trim() || pending.has('input')}>
          {pending.has('input') ? '正在检查…' : isLink ? '检查链接' : '搜索播客'}
        </button>
        <button type="button" className="pi-btn pi-btn-soft" aria-expanded={showImport} onClick={() => setShowImport(open => !open)}>导入 OPML · 其他播客 App 导出的订阅清单</button>
      </div>
      {error && <p id={errorId} className="source-subscription-error" role="alert">{error}</p>}
      {notice && <p className="source-subscription-success" role="status">{notice}</p>}
    </form>
    {result?.candidates.length > 0 && <>
      {result.status !== 'APPLE_AVAILABLE' && result.message.startsWith('请') && <p className="source-subscription-hint">{result.message}</p>}
      <ul className="source-subscription-list">{result.candidates.map(row => candidate(row, result.status === 'APPLE_AVAILABLE'))}</ul>
    </>}
    {showImport && <div className="source-subscription-import">
      <div>
        <label>OPML（其他播客应用导出的订阅清单）
          <input type="file" accept=".opml,.xml" disabled={pending.has('import')} onChange={e => readFile(e.target.files[0])}/>
        </label>
        {importError && <p className="source-subscription-error" role="alert">{importError}</p>}
        {rows.length > 0 && <>
          <ul className="source-subscription-list">{rows.map((row, i) => {
            const subscribed = row.existing || active.has(subscriptionAddress(row.url));
            const status = subscribed ? '已订阅' : row.duplicate ? '重复条目' : row.issue || '未订阅';
            return <li key={i}>
              <label className="source-subscription-choice">
                <input type="checkbox" checked={!subscribed && row.selected}
                  disabled={subscribed || row.duplicate || pending.has('import')}
                  onChange={e => setRows(previous => previous.map((r, index) => index === i ? { ...r, selected: e.target.checked } : r))}/>
                <span><strong>{row.name || row.url || '未命名来源'}</strong><small>{row.url} · {status}</small></span>
              </label>
            </li>;
          })}</ul>
          <button type="button" className="pi-btn pi-btn-primary"
            disabled={!csrf || pending.has('import') || !rows.some(row => row.selected && !active.has(subscriptionAddress(row.url)))}
            onClick={importRows}>{pending.has('import') ? '正在检查…' : '导入选中'}</button>
        </>}
        {summary && <p role="status" className="source-subscription-hint">{summary.checking ?
          `正在检查第 ${summary.checking} / ${summary.total} 条` :
          `成功 ${summary.successes} 条、失败 ${summary.failures.length} 条`}</p>}
        {summary?.failures?.length > 0 && <ul className="source-subscription-list source-subscription-error">
          {summary.failures.map((failure, i) => <li key={i}>
            {failure.name}：{failure.message}
            {failure.candidate && <ul className="source-subscription-list">{candidate(failure.candidate, true)}</ul>}
          </li>)}
        </ul>}
      </div>
    </div>}
  </div>;
}
