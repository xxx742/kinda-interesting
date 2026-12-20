import React from 'react';
import {relationshipGroups,relationSentence} from './framework-links.js';
import {humanStatus,humanMessage} from './plain-codes.js';
const roles={CENTRAL:'中心解释',COMPONENT:'组件机制',DEEPENING:'独立深化',PARALLEL:'并行问题',INDEPENDENT:'独立候选',RESEARCH_NOTE:'待修订研究笔记'};
const levels={RECOMMENDED:'推荐',EXPLORATORY:'探索',NOT_RECOMMENDED:'未推荐'};
const sectionId=id=>'related-'+id.replace(/[^a-zA-Z0-9_-]/g,'-');
// A toggle: the related frameworks stay out of the page until asked for.
export function FrameworkLinkEntry({data,id,open=false,onToggle}){
 const g=relationshipGroups(data,id),assessment=data?.assessments?.find(a=>a.framework.id===id);
 if(!assessment&&!g.recommended.length&&!g.exploratory.length&&!g.unavailable.length)return null;
 const count=g.recommended.length+g.exploratory.length;
 return <button className="framework-link-entry" aria-expanded={open} onClick={onToggle}>关联框架{count?` · ${count}`:''}</button>;
}
// What the reader needs before following a link: exact target, its kind and status, and where it lives.
function targetLine(node,current,describe){
 if(!node)return '目标版本不可用';
 const kind=node.kind==='BOOK_CHAPTER'?'书籍章节':node.saved_framework_id?'已收藏框架':node.method_id?'来源方法':'框架';
 const state=node.state==='SAVED'?(node.user_confirmed?'已保存 · 你已确认':'已保存'):'AI 研究候选 · 未保存';
 return [describe?.(node)||'',kind,node.item&&node.item===current?.item?'与本框架同一来源':'',state].filter(Boolean).join(' · ');
}
function RelationItem({row:r,node,nodes,onOpen,onEvidence,describe,english=false}){
 const target=nodes.find(n=>n.id===r.targetId),q=r.quality?.binding_valid?r.quality:null;
 return <article className="related-framework-item" data-relation-id={r.id} data-disposition={r.disposition}>
  <small>{r.label} · {english?({RECOMMENDED:'Reading candidate',EXPLORATORY:'Exploratory',NOT_RECOMMENDED:'Not recommended'}[r.disposition]):levels[r.disposition]+' · AI 推断关系'}</small>
  <h4><button className="framework-target" disabled={!r.binding_valid||!target} onClick={()=>onOpen(target,{from:node,sentence:relationSentence(r,target.name,node?.name)})}>{target?.name||'目标框架不可用'} →</button></h4>
  {!english&&<p className="relation-target">{targetLine(target,node,describe)}</p>}
  {!english&&target&&<p className="relation-sentence">{relationSentence(r,target.name)}</p>}
  {r.demonstration&&<p className="evidence-boundary">{english?'Offline selected passages and AI reconstruction · Review pending · Not adopted':'离线选段、AI 重构示范 · 独立审阅待定 · 未采用'} · {humanStatus(r.semantic_status)}</p>}
  {r.binding_valid?<><p>{!english&&<b>为何提出（离线 AI 比较）：</b>}{q?.summary||r.reason}</p>{q?.gain&&<p className="comparison-gain"><b>解释增量：</b>{q.gain}</p>}<p className="evidence-boundary"><b>比较边界：</b>{q?.limits||r.limits}</p><details><summary>{english?'Comparison, conditions and limits':'展开比较、边界与依据'}</summary>{q?<><p>{q.gain}</p><p>{q.shared_mechanism}</p><p>{q.differences}</p><p>{q.application}</p><p className="evidence-boundary">{q.limits}</p></>:<><p>{r.limits}</p>{r.quality&&!r.quality.binding_valid&&<p>旧关系评价版本不匹配，暂按探索保留。</p>}</>}
   <details className="relation-evidence"><summary>{english?'Evidence and versions':'核对引文与版本'}</summary>{r.demonstration&&<><p>方向：{r.direction_rationale}</p><p>适用：{r.conditions}</p><p>来源：{humanMessage(r.provenance)}</p></>}<p>原关系标注：{r.epistemic_status==='SOURCE_ESTABLISHED'?'来源建立':'AI 推断'}；质量评价来自离线 AI 比较。引文可定位，不证明外部事实或同一因果律。</p>{r.evidence.map((e,i)=>{const n=nodes.find(n=>n.id===e.node_id);return <blockquote key={i}><small>{n?.name||'原文'}</small><p>{e.quote}</p><button onClick={()=>onEvidence(n,e)}>{english?'Open source passage':'定位这段来源'}</button></blockquote>})}<small>{r.relation_version?'已记录版本信息':'版本未记录'}{q?' · 已附质量评价':' · 尚无有效质量评价'}</small></details>
  </details></>:<p role="status">{r.issues.map(humanMessage).join('；')} · 保留旧记录，跳转已停用。</p>}
 </article>;
}
export default function FrameworkLinks({data,id,onOpen,onEvidence,describe}){
 const english=id.startsWith('chapter:');
 const nodes=data?.nodes||[],node=nodes.find(n=>n.id===id),assessment=data?.assessments?.find(a=>a.framework.id===id),g=relationshipGroups(data,id);
 if(!node||!assessment&&!Object.values(g).some(a=>a.length))return null;
 const parallel=assessment?.role==='CENTRAL'?(data.assessments||[]).filter(a=>a.role==='PARALLEL'&&a.binding_valid&&nodes.find(n=>n.id===a.framework.id)?.item===node.item):[];
 const render=rows=>rows.map(r=><RelationItem key={r.id} row={r} node={node} english={english} nodes={nodes} onOpen={onOpen} onEvidence={onEvidence} describe={describe}/>);
 return <section id={sectionId(id)} className="framework-connections" aria-label={'关联框架 · '+node.name}>
  <h3>{english?'Related frameworks':'关联框架'}</h3><p className="related-context">{english?'Reading value from offline AI comparison; links are not user confirmed.':'推荐表示阅读价值，来自离线 AI 比较。'}</p>
  {render(g.recommended)}
  {g.exploratory.length>0&&<details className="exploratory-relations"><summary>{english?'Exploratory links':'探索关联'} · {g.exploratory.length}</summary>{render(g.exploratory)}</details>}
  {g.notRecommended.length>0&&<details className="not-recommended-relations"><summary>{english?'Not recommended':'未推荐关联'} · {g.notRecommended.length}</summary>{render(g.notRecommended)}</details>}
  {g.unavailable.length>0&&<details className="unavailable-relations"><summary>{english?'Unavailable previous links':'暂不可用的旧关联'} · {g.unavailable.length}</summary>{render(g.unavailable)}</details>}
  {assessment&&<details className="framework-selection"><summary>{english?'Reasoning assessment':'框架定位'} · {roles[assessment.role]||assessment.role}</summary>{assessment.binding_valid?<><p>{assessment.value}</p><p>{assessment.overlap}</p><p>{assessment.limits}</p><p>{assessment.transfer}</p></>:<p>版本不匹配，旧评价待复核。</p>}{parallel.map(a=>{const target=nodes.find(n=>n.id===a.framework.id);return <p key={target.id}>另一个并行问题：<button onClick={()=>onOpen(target)}>{target.name}</button>。保留独立用途，没有父子或因果边。</p>})}</details>}
 </section>;
}
