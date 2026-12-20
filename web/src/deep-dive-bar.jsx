import React,{useState,useRef} from 'react';
import {retentionState,versionLabel,preferredVersion,UNSAVEABLE,isGeminiChoice,modelName} from './deep-workflow.js';
import {StatusTag} from './viz.jsx';

// Primary Deep Dive bar: which version is open, whether it is kept, and Save. Choosing a version reads a stored record only.
export function DeepDiveBar({deep,versions,savedRow,busy,onSave,onRestore,onSelect,children}){
 const r=retentionState(deep,savedRow);
 const saveable=!savedRow&&!UNSAVEABLE.includes(deep.status);
 return <section className="deep-dive-bar" aria-label="读透版本与保存">
  <div className="deep-dive-current">
   <small>正在阅读的分析</small>
   {versions.length>1?<select aria-label="读透版本" value={deep.analysis_id} onChange={e=>onSelect(versions.find(a=>a.analysis_id===e.target.value))}>{versions.map((a,i)=><option key={a.analysis_id} value={a.analysis_id}>{versionLabel(a)} · {(a.generated_at||'').slice(0,10)||'日期未记录'} · v{i+1}</option>)}</select>:<b>{versionLabel(deep)} · {(deep.generated_at||'').slice(0,10)||'日期未记录'}</b>}
   <span className={'retention is-'+r.state.toLowerCase()}>{r.label}</span>
   {savedRow?._test_artifact&&<span className="retention is-historical">测试写入 · 非你的保存</span>}
  </div>
  <div className="deep-dive-actions">
   {saveable&&<button className="deep-primary" disabled={busy} onClick={onSave}>保存读透</button>}
   {savedRow?._archived&&<button disabled={busy} onClick={onRestore}>恢复保存</button>}
   {UNSAVEABLE.includes(deep.status)&&<small>未通过校验，只读</small>}
  </div>
  {children}
 </section>;
}

// The one compact panel for starting a 读透, with or without earlier analyses. Stored versions open from here without a model call.
// Frame ③ / ⑤: kicker + heading (+ lead) are chosen by the caller from what is actually known about the source.
export function DeepPanel({episode,versions=[],onSelect,kicker=null,heading=null,lead=null,children}){
 const latest=versions.length?preferredVersion(versions):null;
 const what=episode==='book'?'这一章':episode?'这期节目':'这篇文章';
 return <section className="deep-start-panel dv-start" aria-label="开始读透">
  {kicker&&<small className="dv-kicker">{kicker}</small>}
  <h3>{heading||'读透'+what}</h3>
  {lead&&<p className="dv-lead">{lead}</p>}
  {latest&&<p className="deep-existing"><button onClick={()=>onSelect(latest)}>打开已有分析</button><small>{versionLabel(latest)} · {(latest.generated_at||'').slice(0,10)||'日期未记录'}{versions.length>1?` · 共 ${versions.length} 个版本`:''}</small></p>}
  {children}
 </section>;
}

// One click sends one request. The question is optional; the contract does not change with it or with the model.
export function DeepRunForm({question,onQuestion,background,onBackground,suggestions,rfQuestionId,onSuggestion,busy,running,onStart,ready,model,access,onSettings,onFixture=null,contract=null,onContract=null,apiLabel='',waitText='',error='',costLine='',note=''}){
 const state=access?.[model]?.state,blocked=['ACCESS_DENIED','UNAVAILABLE'].includes(state);
 const selectedModel=model==='api'&&apiLabel?apiLabel:modelName(model);
 // The model call is the paid boundary: one explicit confirmation names the model and the cost route before anything is sent.
 const[confirming,setConfirming]=useState(false),field=useRef(null);
 return <div className="deep-run-form">
  <div className="dv-qf"><label className="ql" htmlFor="dv-question">研究问题</label>
   <input id="dv-question" ref={field} className="deep-question-input" aria-label="Research question" value={question} onChange={e=>onQuestion(e.target.value)} placeholder="可选，不填也可以"/>
   {rfQuestionId&&question.trim()&&<StatusTag>研究关注 · AI 推断</StatusTag>}
   {question.trim()&&<span className="dv-qa"><button type="button" className="vz-link" onClick={()=>onQuestion('')}>清空</button> / <button type="button" className="vz-link" onClick={()=>field.current?.focus()}>改写</button></span>}</div>
  {suggestions.length>0&&<div className="rf-suggestions"><small>研究关注建议问题（AI 推断）</small>{suggestions.map(q=><button key={q.id} className={rfQuestionId===q.id&&question===q.text?'is-selected':''} onClick={()=>onSuggestion(q)}>{q.text}</button>)}</div>}
  {question.trim()&&<details className="deep-background"><summary>添加相关背景（可选）</summary><textarea aria-label="Decision background" value={background} onChange={e=>onBackground(e.target.value)} placeholder="与问题有关的背景或约束"/></details>}
  <div className="deep-run-row">
   <button className="deep-primary" disabled={busy||running||!ready||blocked} onClick={()=>setConfirming(true)}>{running?'正在读透…':'开始读透'}</button>
  </div>
  {costLine&&<p className="dv-cost">{costLine}</p>}
  {note&&<p className="dv-note">{note}</p>}
  {running&&waitText&&<p className="record-entry-note" role="status">{waitText}</p>}
  {error&&<p className="record-entry-note" role="alert">{error}</p>}
  {/* Contract and model live here: the default is one click; Deep v2 stays reachable on purpose. */}
  <details className="deep-advanced"><summary>高级设置</summary>
   {contract&&<label className="deep-contract">契约 <select aria-label="读透契约" value={contract} onChange={e=>onContract(e.target.value)}><option value="record">阅读记录（论证、问题与解法卡一次生成；解法卡另做一次自我修订）</option><option value="deep">Deep v2（共享研究结构，单独生成）</option></select></label>}
   <small className="deep-run-model">模型：{selectedModel} · <button className="link-button" onClick={onSettings}>在 Settings 更改</button></small>
  </details>
  {confirming&&!running&&<div className="deep-call-boundary" role="dialog" aria-label="确认调用模型"><p>将用 <b>{selectedModel}</b> 发起一次{contract==='record'?'阅读记录':'分析'}请求（{isGeminiChoice(model)?'本机 Antigravity，使用 Google AI Pro 额度':model==='deepseek'?'DeepSeek API，按 Token 计费':model==='api'?'按服务商计费':'本机 Codex，使用 Codex 额度'}）。结果先作为 AI 候选供你审阅，不会自动保存或确认。</p><div className="deep-run-row"><button className="deep-primary" onClick={()=>{setConfirming(false);onStart()}}>确认调用模型</button><button onClick={()=>setConfirming(false)}>取消</button></div></div>}
  {onFixture&&<div className="deep-fixture-row"><button disabled={busy||running} onClick={onFixture}>用测试夹具走完流程（不调用模型）</button><small>只用于 4393 原型：结果标为【测试夹具，不是模型】，文字取自原文片段，不是分析。</small></div>}
  {blocked&&<small className="deep-run-blocked" role="alert">{access?.[model]?.message}</small>}
 </div>;
}
