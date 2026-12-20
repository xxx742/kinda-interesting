import React from 'react';
import {humanStatus,humanUsage,humanMessage} from './plain-codes.js';
const time=ms=>`${String(Math.floor(ms/60000)).padStart(2,'0')}:${String(Math.floor(ms/1000%60)).padStart(2,'0')}`;
export function Sources({anchors=[],item}){
 const evidence=new Map(item.evidence.map(e=>[e.id,e.locator]));
 return <details className="step-evidence editorial-sources"><summary>核对来源（{anchors.length} 处）</summary>{anchors.map((a,i)=>{
  const groups=[];
  for(const ref of a.evidence||[]){const group=groups.at(-1),last=group?.at(-1);if(group&&ref.source_locator?.start===last.source_locator?.end+1)group.push(ref);else groups.push([ref])}
  return <div key={i}><strong>{a.label}</strong>{groups.map((refs,j)=>{const start=evidence.get(refs[0].id),end=evidence.get(refs.at(-1).id);return <blockquote key={j}>{Number.isFinite(start?.start_ms)&&<small>{time(start.start_ms)}–{time(end?.end_ms??start.end_ms)} · 机器转录待核对</small>}<p>{refs.map(r=>r.quote||'').join('\n')}</p>{start?.segment_id&&<button className="evidence-link" onClick={()=>window.dispatchEvent(new CustomEvent('transcript-navigate',{detail:{segmentId:start.segment_id}}))}>定位转录片段 →</button>}</blockquote>})}</div>
 })}</details>;
}
export default function EditorialDeep({analysis:a,item,methodsOnly=false}){
 const failed=a.status!=='SUCCESS',engineeringValid=a.status==='SUCCESS'||a.status==='READ_ONLY_NOT_ADOPTED',anchors=engineeringValid?a.anchors||[]:[];
 const notes=a.editorial_review?.paragraph_notes||{};
 const methodNotes=a.editorial_review?.method_notes||{};
 const evidence=id=>anchors.filter(n=>a.experiment_version==='e227-editorial-transfer-v1'?n.paragraph_ids.at(-1)===id:n.paragraph_ids.includes(id));
 return <article className="reader-document editorial-deep" aria-label="编辑分析候选">
 <small className="reader-context">{failed?(engineeringValid?'只读 · 未采用 · 编辑验收未通过':'只读 · 未采用 · 结构校验失败原稿'):'AI 编辑分析候选 · 未采用 · 用户产品验收待定'}</small>
 {failed&&<p role="alert">{engineeringValid?'工程校验通过；人工编辑审阅发现下列问题，全文只读保留，不可保存或确认。':'结构或来源校验未通过；完整正文保留供审阅，不可保存或确认。'}</p>}
 {!methodsOnly&&<><h2 className="research-title">{a.title}</h2><p className="central-claim">{a.text}</p>{notes.lead&&<aside role="note"><strong>本地审阅注 · 非模型原稿</strong><p>{notes.lead}</p></aside>}{evidence('lead').length>0&&<Sources anchors={evidence('lead')} item={item}/>}{Array.isArray(a.sections)&&a.sections.filter(s=>s&&typeof s==='object').map((s,i)=><section key={i}><h3>{s.heading}</h3>{Array.isArray(s.paragraphs)&&s.paragraphs.filter(p=>p&&typeof p==='object').map((p,j)=><React.Fragment key={p.id||j}><p id={'editorial-'+p.id}>{p.text}</p>{notes[p.id]&&<aside role="note"><strong>本地审阅注 · 非模型原稿</strong><p>{notes[p.id]}</p></aside>}{evidence(p.id).length>0&&<Sources anchors={evidence(p.id)} item={item}/>}</React.Fragment>)}</section>)}</>}
 {(methodsOnly||(!a.experiment_version&&a.methods?.length>0))&&<section><h3>可复用的框架与方法候选</h3>{!a.methods?.length&&<p>本篇没有另提方法候选。</p>}{Array.isArray(a.methods)&&a.methods.filter(m=>m&&typeof m==='object').map((m,i)=><section key={i}><h4>{m.name}</h4>{methodNotes[m.id]&&<aside role="note"><strong>本地审阅注 · 非模型原稿</strong><p>{methodNotes[m.id]}</p></aside>}<small>{m.framework_type==='EXPLANATORY'?'解释性框架 · ':m.framework_type==='OPERATIONAL'?'操作性方法 · ':''}{({SOURCE_DERIVED:'来源关系整理',AI_ADAPTED:'AI 适配 · 待验证',AI_PROPOSED:'AI 提议 · 待验证'})[m.origin_type]}</small><p>{m.use}</p>{m.mechanism&&<p><b>核心机制：</b>{m.mechanism}</p>}{m.applicability&&<p><b>适用情境：</b>{m.applicability}</p>}<p><b>局限：</b>{m.limits}</p><p><b>AI 添加：</b>{m.adaptation}</p>{engineeringValid&&<Sources anchors={[{label:'方法依据',evidence:m.evidence}]} item={item}/>}</section>)}</section>}
 <p className="reader-context">阅读边界：{humanMessage(a.boundary)}</p>
 <details className="technical-record"><summary>技术记录</summary>{a.acceptance_layers&&<p>校验：结构 {humanStatus(a.acceptance_layers.structural)} · 证据 {humanStatus(a.acceptance_layers.evidence)} · 语义 {humanStatus(a.acceptance_layers.semantic)}</p>}{a.private_disposition&&<p>处理状态：{humanStatus(a.private_disposition)}</p>}{a.diagnostic?.message&&<p>诊断：{humanMessage(a.diagnostic.message)}</p>}{humanUsage(a.execution?.usage)&&<p>用量：{humanUsage(a.execution.usage)}</p>}</details>
 {failed&&<details><summary>未采用说明</summary><p>{humanMessage(a.diagnostic?.message)||'原始输出未通过结构校验，已在后台存档保留。'}</p></details>}
 </article>;
}
