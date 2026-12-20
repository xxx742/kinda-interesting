import React, { useState } from 'react';
import { ApiKeyGroup, ConfiguredApiModel, Heading, GroupHead } from './settings.jsx';
import { updateAllowanceNote } from './model-settings.js';
import SourceSubscription from './source-subscription.jsx';
import { EXAMPLE_PODCASTS, EXAMPLE_ARTICLES, WECHAT_RSS_NOTE, WIZARD_STEPS, QUESTION_EXAMPLE, PROFILE_EXAMPLE } from './first-run.js';

export default function FirstRunWizard({ data, settings, onReload, onDone }) {
  const [step, setStep] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  // Step 1: sources
  const [checked, setChecked] = useState(() => Object.fromEntries([...EXAMPLE_PODCASTS, ...EXAMPLE_ARTICLES].map((p) => [p.url, true])));
  // Step 3: focus
  const [questions, setQuestions] = useState(['']);
  const [profile, setProfile] = useState(settings?.research_focus?.reader_profile || '');

  const locked = busy || !data?.csrf || !settings;

  async function request(endpoint, body) {
    if (!data?.csrf || !settings) {
      setError('正在读取本地数据，请稍候再试');
      return null;
    }
    setBusy(true);
    setError('');
    try {
      const r = await fetch(endpoint, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-Workspace-CSRF': data.csrf },
        body: JSON.stringify(body),
      });
      const out = await r.json();
      if (!r.ok) throw Error(out.error || '操作失败');
      await onReload();
      return out;
    } catch (e) {
      setError(e.message);
      return null;
    } finally {
      setBusy(false);
    }
  }

  async function nextFromSources() {
    const existingUrls = new Set((settings?.sources || []).filter((s) => !s.removed).map((s) => s.url.replace(/\/+$/, '')));
    for (const p of EXAMPLE_PODCASTS) {
      if (!checked[p.url] || existingUrls.has(p.url.replace(/\/+$/, ''))) continue;
      const out = await request('/api/settings', {
        kind: 'podcast',
        name: p.name,
        url: p.url,
        podcast_id: p.podcast_id,
        enabled: true,
      });
      if (!out) return;
    }
    for (const a of EXAMPLE_ARTICLES) {
      if (!checked[a.url] || existingUrls.has(a.url.replace(/\/+$/, ''))) continue;
      const out = await request('/api/settings', {
        kind: 'rss',
        name: a.name,
        url: a.url,
        enabled: true,
      });
      if (!out) return;
    }
    setError('');
    setStep(1);
  }

  async function nextFromFocus() {
    const cleanQs = questions.map((q) => q.trim()).filter(Boolean).slice(0, 3);
    const cleanProf = profile.trim();
    if (cleanQs.length > 0 || cleanProf) {
      const out = await request('/api/research-focus', {
        action: 'wizard_focus',
        questions: cleanQs,
        reader_profile: cleanProf,
      });
      if (!out) return;
    }
    setError('');
    setStep(3);
  }

  async function finishWizard() {
    const out = await request('/api/settings', { action: 'onboarded' });
    if (out) onDone?.();
  }

  return (
    <div className="settings-page first-run-page">
      <section className="settings-panel first-run-panel" aria-label="首次使用向导">
        <Heading eyebrow="欢迎使用有点意思" title="开始前的四步准备">
          订阅想读的来源，选好模型，再写下你关心的事。设置都保存在这台电脑上。
        </Heading>

        <nav className="wizard-steps" aria-label="向导步骤">
          {WIZARD_STEPS.map(([id, label], idx) => (
            <div
              key={id}
              className={'wizard-step' + (step === idx ? ' is-current' : idx < step ? ' is-done' : '')}
              aria-current={step === idx ? 'step' : undefined}
            >
              <span className="wizard-step-num">{idx + 1}</span>
              <span className="wizard-step-label">{label}</span>
            </div>
          ))}
        </nav>

        {error && <p className="settings-notice" role="alert">{error}</p>}

        {step === 0 && (
          <>
            <div className="wizard-body">
              <section className="settings-group" aria-label="添加来源">
                <GroupHead title="添加来源" />
                <SourceSubscription csrf={data?.csrf} sources={settings?.sources || []} onSaved={onReload}/>
                <p className="wizard-note">{WECHAT_RSS_NOTE}</p>
              </section>

              <section className="settings-group" aria-label="示例播客">
                <GroupHead title="示例播客" description="保留想订阅的节目，或取消勾选后再进入下一步。" />
                {EXAMPLE_PODCASTS.map((p) => (
                  <label key={p.id} className="settings-row wizard-check-row">
                    <div className="settings-row-info">
                      <strong>{p.name}</strong>
                      <small>示例播客 · 只抓取节目简介，不自动下载音频</small>
                    </div>
                    <div className="settings-row-control">
                      <input
                        type="checkbox"
                        checked={Boolean(checked[p.url])}
                        disabled={locked}
                        onChange={(e) => setChecked((prev) => ({ ...prev, [p.url]: e.target.checked }))}
                      />
                    </div>
                  </label>
                ))}
              </section>

              <section className="settings-group" aria-label="示例文章">
                <GroupHead title="示例文章" description="保留想订阅的网站，或取消勾选后再进入下一步。" />
                {EXAMPLE_ARTICLES.map((a) => (
                  <label key={a.id} className="settings-row wizard-check-row">
                    <div className="settings-row-info">
                      <strong>{a.name}</strong>
                      <small>英文 · 经济与科技长文，抓取全文</small>
                    </div>
                    <div className="settings-row-control">
                      <input
                        type="checkbox"
                        checked={Boolean(checked[a.url])}
                        disabled={locked}
                        onChange={(e) => setChecked((prev) => ({ ...prev, [a.url]: e.target.checked }))}
                      />
                    </div>
                  </label>
                ))}
              </section>

            </div>
            <div className="wizard-actions">
              <div />
              <button type="button" className="settings-primary" disabled={locked} onClick={nextFromSources}>下一步</button>
            </div>
          </>
        )}

        {step === 1 && (
          <>
            <div className="wizard-body">
              <p className="wizard-note wizard-muted-line">{updateAllowanceNote(settings)}</p>
              <ApiKeyGroup settings={settings} locked={locked} request={request} />
              <ConfiguredApiModel settings={settings} locked={locked} request={request} />
            </div>
            <div className="wizard-actions">
              <button type="button" disabled={locked} onClick={() => { setError(''); setStep(0); }}>上一步</button>
              <div className="wizard-actions-right">
                <button type="button" disabled={locked} onClick={() => { setError(''); setStep(2); }}>跳过</button>
                <button type="button" className="settings-primary" disabled={locked} onClick={() => { setError(''); setStep(2); }}>下一步</button>
              </div>
            </div>
          </>
        )}

        {step === 2 && (
          <>
            <div className="wizard-body">
              <section className="settings-group" aria-label="你关心的问题">
                <GroupHead title="你关心的问题" description="写 1 到 3 个你最近想弄清楚的问题；也可以先跳过，以后在设置 → 关注里补充。" />
                {questions.map((q, idx) => (
                  <div key={idx} className="settings-row">
                    <div className="settings-row-info"><strong>问题 {idx + 1}</strong></div>
                    <div className="settings-row-control">
                      <input
                        maxLength={240}
                        aria-label={`关注问题 ${idx + 1}`}
                        placeholder={QUESTION_EXAMPLE}
                        value={q}
                        disabled={locked}
                        onChange={(e) => setQuestions((prev) => prev.map((v, i) => (i === idx ? e.target.value : v)))}
                      />
                    </div>
                  </div>
                ))}
                {questions.length < 3 && (
                  <div className="settings-actions">
                    <button type="button" disabled={locked} onClick={() => setQuestions((prev) => [...prev, ''])}>再加一个问题</button>
                  </div>
                )}
              </section>

              <section className="settings-group" aria-label="一句话说你关注什么">
                <GroupHead title="一句话说你关注什么" description="选推荐时会参考这句话。最多 120 字。" />
                <div className="settings-row">
                  <div className="settings-row-info">
                    <small>当前 {profile.length} / 120</small>
                  </div>
                  <div className="settings-row-control focus-profile-control">
                    <textarea
                      maxLength={120}
                      rows={3}
                      aria-label="一句话说你关注什么"
                      placeholder={PROFILE_EXAMPLE}
                      value={profile}
                      disabled={locked}
                      onChange={(e) => setProfile(e.target.value)}
                    />
                  </div>
                </div>
              </section>

            </div>
            <div className="wizard-actions">
              <button type="button" disabled={locked} onClick={() => { setError(''); setStep(1); }}>上一步</button>
              <div className="wizard-actions-right">
                <button type="button" disabled={locked} onClick={() => { setError(''); setStep(3); }}>跳过</button>
                <button type="button" className="settings-primary" disabled={locked || profile.length > 120} onClick={nextFromFocus}>下一步</button>
              </div>
            </div>
          </>
        )}

        {step === 3 && (
          <>
            <div className="wizard-body">
              <section className="settings-group" aria-label="开始使用">
                <GroupHead title="准备就绪" />
                <ul className="wizard-summary-list">
                  <li>点「更新今日」后，就能查看最新发布的内容和推荐。</li>
                  <li>生成推荐和解读时，内容会发给你选的模型服务商。</li>
                  <li>用 API Key 时，服务商按用量收费。可以在设置 → 模型里设上限。</li>
                  <li>「网」把不同文章和播客里谈到的同一个问题放在一起。</li>
                </ul>
              </section>
            </div>
            <div className="wizard-actions">
              <button type="button" disabled={locked} onClick={() => { setError(''); setStep(2); }}>上一步</button>
              <button type="button" className="settings-primary" disabled={locked} onClick={finishWizard}>完成</button>
            </div>
          </>
        )}
      </section>
    </div>
  );
}
