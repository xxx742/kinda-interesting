import React,{useMemo,useState,useEffect} from 'react';
import {Canvas,Box} from './relation-graph.jsx';
import {InspectorDivider} from './workspace-shell.jsx';
import {toast} from './toast.jsx';
import {mechanismLayout,mechanismNeighbourhood} from './mechanism-layout.js';
import './mechanism-graph.css';
import {humanModelName,humanContract,humanMessage} from './plain-codes.js';

// Question → mechanism → source graph (plan: docs/nov08/CONNECTIONS_MIGRATION_PLAN.md) inside the existing Connections
// view: same toolbar, canvas (pan / zoom / fit / reset), divider and inspector; only the graph content and the inspector
// text differ. One graph, two centres: an article in its Reader, a question in My Insights. Reading never calls a model;
// "寻找机制连接" is the one explicit call; Accept / Ignore / Reset only record the user's decision.

const REL={INSTANCE:'同一机制的实例',EXTENDS:'扩展',CHALLENGES:'挑战',ANALOGY_ONLY:'只是类比'};
const REL_SHORT={INSTANCE:'实例',EXTENDS:'扩展',CHALLENGES:'挑战',ANALOGY_ONLY:'类比'};
const STATUS={PROPOSED:'AI 提议 · 未接受',ACCEPTED:'你保存的关系',IGNORED:'已忽略'};
const REVIEW={new_useful:'有用',known:'已知',farfetched:'牵强'};
const ORIGIN={USER_ACTION:'你点击生成',IMPORT_C2_V3:'研究导入（旧版提示词）',IMPORT_V5_CHECK:'v5 实验导入',IMPORT_V5_USER_NOT_FIT:'v5 实验 · 你判为不该连'};
const ISSUE={EVIDENCE_EXTENDED_TO_QUOTE:'引文在相邻段，证据已扩展到那一段',EVIDENCE_NOT_CONTIGUOUS:'模型标注的证据段落不连续',QUOTE_OUTSIDE_EVIDENCE:'引文不在模型标注的段落内，引文所在段落一并显示',TITLE_TOO_LONG:'标题超过 22 字',TERM_CIYUAN:'生成文字里出现了“词元”'};
// As in the existing graph: at most two questions above; the rest, like extra sources, are listed in the Inspector.
const TOP_MAX=2,BOTTOM_MAX=6;
const when=t=>t?new Date(t).toLocaleString('zh-CN',{year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit'}):'';

// ---------- graph data ----------
export function graphIndex(g){
 const linksBy={item:{},mech:{}};
 for(const l of g?.links||[]){(linksBy.item[l.item]??=[]).push(l);(linksBy.mech[l.node_id]??=[]).push(l)}
 const qOf={};for(const q of Object.values(g?.questions||{}))for(const m of q.mechanisms)(qOf[m]??=[]).push(q.id);
 const sourcesOf=m=>{const mm=g.mechanisms[m];return [...new Set([mm?.source_item,...(linksBy.mech[m]||[]).filter(l=>l.status!=='IGNORED').map(l=>l.item)].filter(Boolean))]};
 return {linksBy,qOf,sourcesOf};
}
const linked=(ix,m)=>(ix.linksBy.mech[m]||[]).some(l=>l.status!=='IGNORED');
export function questionRows(g){
 if(!g)return [];
 const ix=graphIndex(g);
 return Object.values(g.questions).map(q=>{const ms=q.mechanisms.filter(m=>linked(ix,m));return {...q,shared:ms.length,sources:new Set(ms.flatMap(ix.sourcesOf)).size}})
  .sort((a,b)=>(b.origin!=='RESEARCH_FOCUS')-(a.origin!=='RESEARCH_FOCUS')||b.shared-a.shared);
}
const srcTitle=s=>s?(s.book?`${s.book} · ${s.title}`:s.title):'来源';
const srcKind=s=>!s?'':s.kind==='book'?'书 · 原书原文':s.kind==='episode'?'播客 · 机器转录':'文章';
const linkCls=l=>l.status==='ACCEPTED'?'rel USER_SAVED':l.status==='IGNORED'||l.experiment_review?.value==='farfetched'?'ai mg-weak':'ai';

// The graph for one centre, in the shape mechanismLayout expects.
function context(g,ix,center,opt){
 // The whole book (11-10, I-1 A): a summary of what its chapters already hold — the mechanisms their chapter analyses
 // put forward that other sources reach, the links the chapters found themselves, their questions and those other
 // sources. Nothing is read or generated for it; each mechanism says which chapter it comes from.
 if(center.kind==='book'){
  const keys=center.chapters.map(c=>c.item),home=m=>g.mechanisms[m].source_item;
  const all=Object.keys(g.mechanisms).filter(m=>keys.includes(home(m)));
  const mine=keys.flatMap(k=>(ix.linksBy.item[k]||[]).filter(l=>l.status!=='IGNORED'&&!all.includes(l.node_id)));
  const shared=all.filter(m=>linked(ix,m)),homed=opt.single?all:shared,mechs=[...new Set([...homed,...mine.map(l=>l.node_id)])];
  const qAll=[...new Set(mechs.flatMap(m=>ix.qOf[m]||[]))];
  const qs=opt.second?qAll.map(q=>[q,mechs.filter(m=>(ix.qOf[m]||[]).includes(q)).length]).sort((a,b)=>b[1]-a[1]).slice(0,TOP_MAX).map(x=>x[0]):[];
  const othersAll=[...new Set(mechs.flatMap(ix.sourcesOf))].filter(x=>!keys.includes(x));
  const others=opt.second?othersAll.map(x=>[x,mechs.filter(m=>ix.sourcesOf(m).includes(x)).length]).sort((a,b)=>b[1]-a[1]).slice(0,BOTTOM_MAX).map(x=>x[0]):[];
  const chapter=k=>(g.sources[k]?.title||'').replace(/^(\d+)\s.*$/,'第 $1 章').replace(/^Prologue.*$/,'序章');
  const edges=[...homed.map(m=>({id:'h:'+m,a:center.id,b:'m:'+m,cls:'evl',pill:chapter(home(m))})),
   ...mine.map(l=>({id:'l:'+l.id,a:center.id,b:'m:'+l.node_id,cls:linkCls(l),pill:REL_SHORT[l.relation]})),
   ...mechs.flatMap(m=>(ix.qOf[m]||[]).filter(q=>qs.includes(q)).map(q=>({id:'u:'+m+':'+q,a:'m:'+m,b:'q:'+q,cls:'ai'}))),
   ...mechs.flatMap(m=>ix.sourcesOf(m).filter(x=>others.includes(x)).map(x=>{const l=(ix.linksBy.mech[m]||[]).find(y=>y.item===x&&y.status!=='IGNORED');return {id:'d:'+m+':'+x,a:'m:'+m,b:'s:'+x,cls:l?linkCls(l):'evl',link:l?.id}}))];
  return {anchor:{id:center.id,title:center.title,sub:'书 · 全书 · 图的中心'},
   sides:mechs.map(m=>({id:'m:'+m,title:g.mechanisms[m].title,sub:`${keys.includes(home(m))?chapter(home(m)):'其他来源'} · ${g.mechanisms[m].type_label}`})),
   top:qs.map(q=>({id:'q:'+q,title:g.questions[q].text,sub:'AI 提议的问题'})),bottom:others.map(x=>({id:'s:'+x,title:srcTitle(g.sources[x]),sub:srcKind(g.sources[x])})),
   edges,sideHeading:'各章的机制',topHeading:'这些机制挂着的问题',bottomHeading:'也连到这些机制的来源',hiddenTop:opt.second?qAll.length-qs.length:0,hiddenBottom:opt.second?othersAll.length-others.length:0,
   count:mechs.length,hidden:all.length-shared.length,total:all.length,shared:shared.length,own:mine.length,
   perChapter:center.chapters.map(c=>({...c,total:all.filter(m=>home(m)===c.item).length,shared:shared.filter(m=>home(m)===c.item).length,own:(ix.linksBy.item[c.item]||[]).filter(l=>l.status!=='IGNORED').length}))};
 }
 // A book chapter is the origin of mechanisms (from its chapter analysis), not a source that was linked to them: the
 // centre shows the ones other sources reach (all of them on request), their questions and those other sources (11-09).
 if(center.kind==='chapter'){
  const key=center.item._key,all=Object.keys(g.mechanisms).filter(m=>g.mechanisms[m].source_item===key);
  // Its own links (since 11-10 a chapter can look for links too) join the mechanisms it originated.
  const mine=(ix.linksBy.item[key]||[]).filter(l=>(opt.ignored||l.status!=='IGNORED')&&!all.includes(l.node_id));
  const shared=all.filter(m=>linked(ix,m)),homed=opt.single?all:shared,mechs=[...homed,...mine.map(l=>l.node_id)];
  const qAll=[...new Set(mechs.flatMap(m=>ix.qOf[m]||[]))];
  const qs=opt.second?qAll.map(q=>[q,mechs.filter(m=>(ix.qOf[m]||[]).includes(q)).length]).sort((a,b)=>b[1]-a[1]).slice(0,TOP_MAX).map(x=>x[0]):[];
  const othersAll=[...new Set(mechs.flatMap(ix.sourcesOf))].filter(x=>x!==key);
  const others=opt.second?othersAll.map(x=>[x,mechs.filter(m=>ix.sourcesOf(m).includes(x)).length]).sort((a,b)=>b[1]-a[1]).slice(0,BOTTOM_MAX).map(x=>x[0]):[];
  const edges=[...homed.map(m=>({id:'h:'+m,a:'s:'+key,b:'m:'+m,cls:'evl'})),...mine.map(l=>({id:'l:'+l.id,a:'s:'+key,b:'m:'+l.node_id,cls:linkCls(l),pill:REL_SHORT[l.relation]})),
   ...mechs.flatMap(m=>(ix.qOf[m]||[]).filter(q=>qs.includes(q)).map(q=>({id:'u:'+m+':'+q,a:'m:'+m,b:'q:'+q,cls:'ai'}))),
   ...mechs.flatMap(m=>ix.sourcesOf(m).filter(x=>others.includes(x)).map(x=>{const l=(ix.linksBy.mech[m]||[]).find(y=>y.item===x&&y.status!=='IGNORED');return {id:'d:'+m+':'+x,a:'m:'+m,b:'s:'+x,cls:l?linkCls(l):'evl',link:l?.id}}))];
  return {anchor:{id:'s:'+key,title:center.title,sub:'书 · 本章 · 图的中心'},
   sides:[...homed.map(m=>({id:'m:'+m,title:g.mechanisms[m].title,sub:`${g.mechanisms[m].type_label} · 本章提出${ix.sourcesOf(m).length>1?' · 共享':''}`})),
    ...mine.map(l=>({id:'m:'+l.node_id,title:g.mechanisms[l.node_id].title,sub:`${g.mechanisms[l.node_id].type_label} · ${l.status==='ACCEPTED'?'已保存':l.status==='IGNORED'?'已忽略':'AI 提议'}`}))],
   top:qs.map(q=>({id:'q:'+q,title:g.questions[q].text,sub:'AI 提议的问题'})),bottom:others.map(x=>({id:'s:'+x,title:srcTitle(g.sources[x]),sub:srcKind(g.sources[x])})),
   edges,sideHeading:'本章的机制',topHeading:'这些机制挂着的问题',bottomHeading:'也连到这些机制的来源',hiddenTop:opt.second?qAll.length-qs.length:0,hiddenBottom:opt.second?othersAll.length-others.length:0,count:mechs.length,hidden:all.length-shared.length,total:all.length,shared:shared.length,own:mine.length};
 }
 if(center.kind==='article'){
  const item=center.item,mine=(ix.linksBy.item[item._key]||[]).filter(l=>opt.ignored||l.status!=='IGNORED');
  const mechs=mine.map(l=>l.node_id),qAll=[...new Set(mechs.flatMap(m=>ix.qOf[m]||[]))];
  const qs=opt.second?qAll.map(q=>[q,mechs.filter(m=>(ix.qOf[m]||[]).includes(q)).length]).sort((a,b)=>b[1]-a[1]).slice(0,TOP_MAX).map(x=>x[0]):[];
  const othersAll=[...new Set(mechs.flatMap(ix.sourcesOf))].filter(s=>s!==item._key);
  const others=opt.second?othersAll.map(s=>[s,mechs.filter(m=>ix.sourcesOf(m).includes(s)).length]).sort((a,b)=>b[1]-a[1]).slice(0,BOTTOM_MAX).map(x=>x[0]):[];
  const edges=[...mine.map(l=>({id:'l:'+l.id,a:'s:'+item._key,b:'m:'+l.node_id,cls:linkCls(l),pill:REL_SHORT[l.relation]})),
   ...mechs.flatMap(m=>(ix.qOf[m]||[]).filter(q=>qs.includes(q)).map(q=>({id:'u:'+m+':'+q,a:'m:'+m,b:'q:'+q,cls:'ai'}))),
   ...mechs.flatMap(m=>ix.sourcesOf(m).filter(s=>others.includes(s)).map(s=>{const l=(ix.linksBy.mech[m]||[]).find(x=>x.item===s&&x.status!=='IGNORED');return {id:'d:'+m+':'+s,a:'m:'+m,b:'s:'+s,cls:l?linkCls(l):'evl',link:l?.id}}))];
  return {anchor:{id:'s:'+item._key,title:center.title,sub:(item.kind==='episode'?'播客':'文章')+' · 图的中心'},
   sides:mine.map(l=>({id:'m:'+l.node_id,title:g.mechanisms[l.node_id].title,sub:`${g.mechanisms[l.node_id].type_label} · ${l.status==='ACCEPTED'?'已保存':l.status==='IGNORED'?'已忽略':'AI 提议'}`})),
   top:qs.map(q=>({id:'q:'+q,title:g.questions[q].text,sub:'AI 提议的问题'})),bottom:others.map(s=>({id:'s:'+s,title:srcTitle(g.sources[s]),sub:srcKind(g.sources[s])})),
   edges,sideHeading:'这篇连到的机制',topHeading:'这些机制挂着的问题',bottomHeading:'也支撑这些机制的来源',hiddenTop:opt.second?qAll.length-qs.length:0,hiddenBottom:opt.second?othersAll.length-others.length:0,count:mine.length};
 }
 const q=g.questions[center.id],ms=q.mechanisms.filter(m=>opt.single||linked(ix,m));
 const rel=opt.second?Object.values(g.questions).filter(x=>x.id!==q.id).map(x=>[x.id,x.mechanisms.filter(m=>ms.includes(m)).length]).filter(x=>x[1]>0).sort((a,b)=>b[1]-a[1]).slice(0,TOP_MAX):[];
 const srcAll=[...new Set(ms.flatMap(ix.sourcesOf))],srcs=srcAll.map(s=>[s,ms.filter(m=>ix.sourcesOf(m).includes(s)).length]).sort((a,b)=>b[1]-a[1]).slice(0,BOTTOM_MAX).map(x=>x[0]);
 const edges=[...ms.map(m=>({id:'qm:'+m,a:'q:'+q.id,b:'m:'+m,cls:'ai',pill:ix.sourcesOf(m).length+' 个来源'})),
  ...rel.map(([k])=>({id:'qq:'+k,a:'q:'+k,b:'q:'+q.id,cls:'cand is-context'})),
  ...ms.flatMap(m=>ix.sourcesOf(m).filter(s=>srcs.includes(s)).map(s=>{const l=(ix.linksBy.mech[m]||[]).find(x=>x.item===s&&x.status!=='IGNORED');return {id:'d:'+m+':'+s,a:'m:'+m,b:'s:'+s,cls:l?linkCls(l):'evl',link:l?.id}}))];
 return {anchor:{id:'q:'+q.id,title:q.text,sub:q.origin==='RESEARCH_FOCUS'?'研究关注 · AI 推断':'由连接归纳 · AI 提议'},
  sides:ms.map(m=>({id:'m:'+m,title:g.mechanisms[m].title,sub:`${g.mechanisms[m].type_label}${ix.sourcesOf(m).length>1?' · 共享':''}`})),
  top:rel.map(([k,n])=>({id:'q:'+k,title:g.questions[k].text,sub:`共用 ${n} 个机制`})),bottom:srcs.map(s=>({id:'s:'+s,title:srcTitle(g.sources[s]),sub:srcKind(g.sources[s])})),
  edges,sideHeading:'支撑它的机制',topHeading:'相近问题（共用机制）',bottomHeading:'来源（文章 · 播客 · 书）',hidden:q.mechanisms.length-q.mechanisms.filter(m=>linked(ix,m)).length,hiddenBottom:srcAll.length-srcs.length,count:ms.length};
}

function AnchorBox({id,p,keep,selected,onPick}){
 const x=p.x-p.w/2,y=p.y-p.h/2;
 return <g className={'rg-box anchor kind-SAVED'+(selected===id?' is-selected':'')+(keep&&!keep.has(id)?' is-dim':'')} tabIndex="0" role="button" aria-label={p.lines.join('')} onClick={()=>onPick(id)} onKeyDown={e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();onPick(id)}}}>
  <rect x={x} y={y} width={p.w} height={p.h} rx="10"/>
  {p.lines.map((l,i)=><text key={i} x={p.x} y={y+28+i*19} textAnchor="middle" className="rg-anchor-title">{l}</text>)}
  <text x={p.x} y={y+p.h-12} textAnchor="middle" className="rg-sub">{p.sub}</text>
 </g>;
}
function Edge({e,keep,selected,onPick}){
 return <g className={'rg-edge '+e.cls+(selected===e.id?' is-selected':'')+(keep&&!keep.has(e.id)?' is-dim':'')} onClick={()=>onPick(e.id)}>
  <path className="rg-hit" d={e.d}/><path className="rg-line" d={e.d}/>
  {e.pill&&<g className={'rg-pill'+(e.cls.includes('USER_SAVED')?' is-saved':'')}><rect x={e.pill.x-e.pill.w/2} y={e.pill.y-e.pill.h/2} width={e.pill.w} height={e.pill.h} rx="12"/><text x={e.pill.x} y={e.pill.y+4} textAnchor="middle" className="rg-pill-text">{e.pill.text}</text></g>}
 </g>;
}

// ---------- inspector (existing inspector classes) ----------
const Row=({title,meta,onClick})=><button className="rg-row" onClick={onClick}><span className="rg-row-title">{title}</span>{meta&&<small className="rg-meta">{meta}</small>}</button>;
const Diagnostics=({rows=[]})=>rows.filter(Boolean).length?<details className="technical-diagnostics"><summary>来源与运行记录</summary>{rows.filter(Boolean).map((t,i)=><p key={i}>{t}</p>)}</details>:null;
function Passage({c,quote,asr}){
 const flat=s=>String(s||'').replace(/\s+/g,''),q=flat(quote),t=c.text;let body=t;
 if(c.quote){const keep=[];for(let i=0;i<t.length;i++)if(!/\s/.test(t[i]))keep.push(i);const k=flat(t).indexOf(q);if(k>=0){const a=keep[k],b=keep[k+q.length-1]+1;body=<>{t.slice(0,a)}<mark>{t.slice(a,b)}</mark>{t.slice(b)}</>}else body=<mark>{t}</mark>}
 const ms=c.start_ms;
 return <blockquote className="relation-quote"><p>{body}</p><small>{ms!=null?`${Math.floor(ms/60000)}:${String(Math.floor(ms/1000)%60).padStart(2,'0')}`:'原文段落'}{asr?' · 机器转录，未逐字听校':''}{c.cited===false?' · 引文所在段落（不在模型标注的证据内）':''}</small></blockquote>;
}
function LinkDetail({g,ix,l,busy,onReview,show,onOpenSource}){
 const m=g.mechanisms[l.node_id],s=g.sources[l.item],qs=ix.qOf[l.node_id]||[],others=ix.sourcesOf(l.node_id).filter(x=>x!==l.item);
 return <>
  <small className="rg-meta">来源 → 机制 · {REL[l.relation]}</small>
  <h3 className="rg-pane-title">{m.title}</h3>
  <div className="inspector-chips"><span className={'chip '+(l.status==='ACCEPTED'?'ok':'ai')}>{STATUS[l.status]}</span><span className="chip">{m.type_label}</span>{l.experiment_review?.value&&<span className="chip">{l.experiment_review.at}：{REVIEW[l.experiment_review.value]||l.experiment_review.value}</span>}</div>
  {m.abstract&&<p className="rg-body">{m.abstract}</p>}
  <p className="rg-meta">原框架：{m.original_title}{m.chapter_title?` · ${m.book} · ${m.chapter_title}`:''}</p>
  <div className="relation-synthesis"><section className="agree"><h4>在这篇里 · {srcTitle(s)}</h4><p>{l.material_instance}</p></section>{l.difference&&<section className="differ"><h4>与机制的差异</h4><p>{l.difference}</p></section>}<section className="open"><h4>它打开的问题</h4><p>{l.question_raised}</p></section></div>
  <h5>原文证据</h5>{(l.context||[]).map(c=><Passage key={c.id} c={c} quote={l.quote} asr={s?.kind==='episode'}/>)}
  {(l.issues||[]).length>0&&<p className="rg-meta">机械核对：{l.issues.map(i=>ISSUE[i]||i).join('；')}</p>}
  {l.experiment_review?.note&&<p className="rg-meta">你的评审备注：{l.experiment_review.note}</p>}
  <div className="inspector-actions">
   {l.status!=='ACCEPTED'&&<button className="rg-primary" disabled={busy} onClick={()=>onReview(l,'ACCEPT')}>接受为关系</button>}
   {l.status!=='IGNORED'&&<button disabled={busy} onClick={()=>onReview(l,'IGNORE')}>忽略</button>}
   {l.status!=='PROPOSED'&&<button disabled={busy} onClick={()=>onReview(l,'RESET')}>撤销决定</button>}
   {onOpenSource&&<button onClick={()=>onOpenSource(l.item)}>打开来源 ↗</button>}
  </div>
  <p className="rg-meta">接受只把它存为你保存的关系，不等于你确认了这个判断；可以随时撤销。标题与机制说明是 AI 措辞。</p>
  {others.length>0&&<><h4 className="rg-section">这个机制的其他来源 {others.length}</h4><div className="rg-rows">{others.map(x=><Row key={x} title={srcTitle(g.sources[x])} meta={srcKind(g.sources[x])} onClick={()=>show('s:'+x)}/>)}</div></>}
  {qs.length>0&&<><h4 className="rg-section">挂在的问题 {qs.length}</h4><div className="rg-rows">{qs.map(q=><Row key={q} title={g.questions[q].text} meta="AI 提议" onClick={()=>show('q:'+q)}/>)}</div></>}
  <Diagnostics rows={[l.origin&&('关系来源：'+humanMessage(l.origin)),l.prompt_version&&('分析方式：'+humanContract(l.prompt_version)),l.issues?.length?('机械核对：'+l.issues.map(i=>ISSUE[i]||humanMessage(i)).join('；')):null]}/>
 </>;
}
function MechDetail({g,ix,id,show,centre}){
 const m=g.mechanisms[id],ls=ix.linksBy.mech[id]||[],qs=ix.qOf[id]||[],home=m.source_item&&g.sources[m.source_item];
 return <>
  <small className="rg-meta">机制 · {m.type_label}{ix.sourcesOf(id).length>1?' · 共享机制':' · 单一来源'}</small><h3 className="rg-pane-title">{m.title}</h3>
  <div className="inspector-chips">{m.plain_title&&<span className="chip ai">白话标题 · AI 提议</span>}{m.saved&&<span className="chip ok">已收藏</span>}</div>
  {m.abstract&&<p className="rg-body">{m.abstract}</p>}<p className="rg-meta">原框架：{m.original_title}{m.chapter_title?` · ${m.book} · ${m.chapter_title}`:''}</p>
  <h4 className="rg-section">来源 {ix.sourcesOf(id).length}</h4><div className="rg-rows">
   {home&&<Row title={srcTitle(home)} meta={srcKind(home)+' · 机制的原始来源'} onClick={()=>show('s:'+m.source_item)}/>}
   {ls.map(l=><Row key={l.id} title={srcTitle(g.sources[l.item])} meta={`${REL[l.relation]} · ${STATUS[l.status]}${l.experiment_review?.value?' · 评审：'+(REVIEW[l.experiment_review.value]||''):''}`} onClick={()=>show('L:'+l.id)}/>)}</div>
  <h4 className="rg-section">挂在的问题 {qs.length}</h4>{qs.length?<div className="rg-rows">{qs.map(q=><Row key={q} title={g.questions[q].text} meta={q===centre?'图的中心':'AI 提议'} onClick={()=>show('q:'+q)}/>)}</div>:<p className="rg-meta">尚未挂到问题。</p>}
 </>;
}
function QuestionDetail({g,ix,id,show,centre,onOpenQuestion}){
 const q=g.questions[id],ms=q.mechanisms.filter(m=>linked(ix,m)),rest=q.mechanisms.length-ms.length;
 return <>
  <small className="rg-meta">{q.origin==='RESEARCH_FOCUS'?'研究关注 · AI 推断，未确认':'由连接归纳 · AI 提议的研究问题'}{centre?' · 图的中心':''}</small><h3 className="rg-pane-title">{q.text}</h3>
  <div className="inspector-chips"><span className="chip prop">探索性组织假设，不代表你的观点</span></div>
  {q.evidence&&<div className="relation-synthesis"><section className="open"><h4>回答它需要的证据</h4><p>{q.evidence}</p></section></div>}
  <h4 className="rg-section">有多个来源支撑的机制 {ms.length}</h4>{ms.length?<div className="rg-rows">{ms.map(m=><Row key={m} title={g.mechanisms[m].title} meta={`${ix.sourcesOf(m).length} 个来源 · ${g.mechanisms[m].type_label}`} onClick={()=>show('m:'+m)}/>)}</div>:<p className="rg-meta">还没有。</p>}
  {rest>0&&<p className="rg-meta">另有 {rest} 个只有单一来源的机制被标到这个问题。</p>}
  {!centre&&onOpenQuestion&&<div className="inspector-actions"><button onClick={()=>onOpenQuestion(id)}>以这个问题为中心 ↗</button></div>}
 </>;
}
function SourceDetail({g,ix,id,show,onOpenSource,centre}){
 const s=g.sources[id],ms=Object.keys(g.mechanisms).filter(m=>ix.sourcesOf(m).includes(id));
 return <>
  <small className="rg-meta">来源 · {srcKind(s)}{centre?' · 图的中心':''}</small><h3 className="rg-pane-title">{srcTitle(s)}</h3>
  {s?.source_name&&<div className="inspector-chips"><span className="chip">{s.source_name}</span></div>}
  <h4 className="rg-section">它支撑的机制 {ms.length}</h4><div className="rg-rows">{ms.map(m=><Row key={m} title={g.mechanisms[m].title} meta={g.mechanisms[m].type_label} onClick={()=>show('m:'+m)}/>)}</div>
  {onOpenSource&&!centre&&<div className="inspector-actions"><button onClick={()=>onOpenSource(id)}>{s?.kind==='book'?'打开本章 ↗':'打开它的关联 ↗'}</button></div>}
 </>;
}

// ---------- the view ----------
// highlight (?pi_layout=questions-v2): mechanisms the question's distinctions correspond to, drawn with an accent edge.
export function MechanismGraphView({graph:g,center,csrf,onChanged,onOpenSource,onOpenQuestion,onChapter,onBook,highlight=null}){
 const key=center.kind+':'+(['question','book'].includes(center.kind)?center.id:center.item._key);
 const[selected,setSelected]=useState(null),[pane,setPane]=useState('view'),[second,setSecond]=useState(true),[ignored,setIgnored]=useState(false),[single,setSingle]=useState(false);
 const[busy,setBusy]=useState(''),[error,setError]=useState('');
 useEffect(()=>{setSelected(null);setPane('view');setError('')},[key]);
 const ix=useMemo(()=>graphIndex(g),[g]);
 const ctx=useMemo(()=>context(g,ix,center,{second,ignored,single}),[g,ix,key,center.title,second,ignored,single]);
 const layout=useMemo(()=>mechanismLayout(ctx),[ctx]);
 const keep=mechanismNeighbourhood(layout.edges,selected);
 const pick=id=>{setPane('view');setSelected(s=>s===id?null:id)};
 const show=id=>{setPane('view');setSelected(id)};
 async function post(path,body,done){setBusy(path);setError('');try{const r=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json','X-Workspace-CSRF':csrf},body:JSON.stringify(body)});const d=await r.json();if(!r.ok||d.error)throw Error(d.error||r.statusText);onChanged(d.graph);done?.(d.outcome)}catch(e){setError(e.message)}finally{setBusy('')}}
 const review=(l,decision)=>post('/api/mechanism-links/review',{item:l.item,run_id:l.run_id,link_id:l.link_id,decision},()=>toast(decision==='ACCEPT'?'已保存为关系':decision==='IGNORE'?'已记录为忽略':'已撤销决定'));
 // Articles, episodes and book chapters can look for links (linkable); a question only gathers them.
 const linkable=['article','chapter'].includes(center.kind),self=center.kind==='chapter'?'这一章':'这篇';
 const item=center.item,run=linkable&&g.runs[item._key],articleId=item&&'s:'+item._key;
 const generate=()=>post('/api/mechanism-links/generate',{item:item._key},o=>{toast(o.fit?`找到 ${o.links} 条机制连接（AI 提议）`:'判断为不适合做机制连接，没有继续查找');setSelected(null)});
 const linkById=id=>g.links.find(l=>l.id===id);
 const detail=l=><LinkDetail g={g} ix={ix} l={l} busy={!!busy} onReview={review} show={show} onOpenSource={onOpenSource}/>;
 // the 查看 panel
 let view;const sel=selected,centreId=ctx.anchor.id;
 if(!sel||sel===centreId){
  if(center.kind==='article'){const mine=ix.linksBy.item[item._key]||[];view=<>
   <small className="rg-meta">图的中心 · {item.kind==='episode'?'播客':'文章'}</small><h3 className="rg-pane-title">{center.title}</h3>
   <p className="rg-meta">点击图中的节点或连线，在这里查看说明与原文证据。点击只高亮，不会重排。</p>
   {run?.fit&&!run.fit.fit&&<div className="relation-synthesis"><section className="open"><h4>这篇不做机制连接</h4><p>{run.fit.reason}</p></section></div>}
   <h4 className="rg-section">连到的机制 {mine.length}</h4>{mine.length?<div className="rg-rows">{mine.map(l=><Row key={l.id} title={g.mechanisms[l.node_id].title} meta={`${REL[l.relation]} · ${STATUS[l.status]}${l.experiment_review?.value?' · 评审：'+(REVIEW[l.experiment_review.value]||''):''}`} onClick={()=>show('l:'+l.id)}/>)}</div>:<p className="rg-meta">还没有机制连接，可以在“发现关联”中寻找。</p>}
   {ctx.top.length>0&&<><h4 className="rg-section">这些机制挂着的问题 · AI 提议</h4><div className="rg-rows">{ctx.top.map(t=><Row key={t.id} title={t.title} onClick={()=>show(t.id)}/>)}</div></>}
   {(()=>{const qs=[...new Set(mine.flatMap(l=>ix.qOf[l.node_id]||[]))].filter(q=>!ctx.top.some(t=>t.id==='q:'+q));return qs.length>0&&<><h4 className="rg-section">图中未画出的问题 {qs.length}</h4><div className="rg-rows">{qs.map(q=><Row key={q} title={g.questions[q].text} meta="AI 提议" onClick={()=>show('q:'+q)}/>)}</div></>})()}
   {(()=>{const ss=[...new Set(mine.flatMap(l=>ix.sourcesOf(l.node_id)))].filter(s=>s!==item._key&&!ctx.bottom.some(b=>b.id==='s:'+s));return ss.length>0&&<><h4 className="rg-section">图中未画出的来源 {ss.length}</h4><div className="rg-rows">{ss.map(s=><Row key={s} title={srcTitle(g.sources[s])} meta={srcKind(g.sources[s])} onClick={()=>show('s:'+s)}/>)}</div></>})()}
  </>}
  else if(center.kind==='chapter')view=<SourceDetail g={g} ix={ix} id={item._key} show={show} centre/>;
  else if(center.kind==='book')view=<>
   <small className="rg-meta">图的中心 · 全书</small><h3 className="rg-pane-title">{center.title}</h3>
   <p className="rg-meta">全书的连接汇总自各章：各章的章节分析提出的机制，被哪些其他来源连到。点一章，以那一章为中心查看。</p>
   <h4 className="rg-section">各章 {ctx.perChapter.length}</h4><div className="rg-rows">{ctx.perChapter.map(c=><Row key={c.item} title={c.title} meta={c.total?`机制 ${c.total} · 被其他来源连到 ${c.shared}${c.own?` · 本章连到 ${c.own}`:''}`:'还没有机制'} onClick={()=>onChapter?.(c.item)}/>)}</div>
  </>;
  else view=<QuestionDetail g={g} ix={ix} id={center.id} show={show} centre/>;
 }
 else if(sel.startsWith('l:')||sel.startsWith('L:')){const l=linkById(sel.slice(2));view=l?detail(l):null}
 else if(sel.startsWith('d:')){const e=layout.edges.find(e=>e.id===sel),l=e?.link&&linkById(e.link);view=l?detail(l):<MechDetail g={g} ix={ix} id={e.a.slice(2)} show={show} centre={center.id}/>}
 else if(sel.startsWith('m:')){const l=linkable&&(ix.linksBy.item[item._key]||[]).find(x=>x.node_id===sel.slice(2));view=l?detail(l):<MechDetail g={g} ix={ix} id={sel.slice(2)} show={show} centre={center.id}/>}
 else if(sel.startsWith('qm:')||sel.startsWith('h:'))view=<MechDetail g={g} ix={ix} id={sel.slice(sel.indexOf(':')+1)} show={show} centre={center.id}/>;
 else if(sel.startsWith('q:'))view=<QuestionDetail g={g} ix={ix} id={sel.slice(2)} show={show} onOpenQuestion={onOpenQuestion}/>;
 else if(sel.startsWith('u:')||sel.startsWith('qq:'))view=<QuestionDetail g={g} ix={ix} id={sel.split(':').at(-1)} show={show} onOpenQuestion={onOpenQuestion}/>;
 else if(sel.startsWith('s:'))view=<SourceDetail g={g} ix={ix} id={sel.slice(2)} show={show} onOpenSource={onOpenSource} centre={sel===articleId}/>;
 // The generation record is metadata (how, which model, when), folded under discovery rather than a pane of its own (11-09).
 const record=center.kind==='book'?null:<details className="rg-record"><summary>生成记录</summary>{linkable?(run?<>
  <p className="rg-body">当前版本 · {ORIGIN[run.origin]||humanMessage(run.origin)}</p>
  <p className="rg-body">{[when(run.at),run.prompt_version&&humanContract(run.prompt_version),run.model&&humanModelName(run.model),run.stale&&'原文已更新，结果可能过时'].filter(Boolean).join(' · ')||'—'}</p>
  {run.fit&&<p className="rg-meta">适合度：{run.fit.fit?'适合':'不适合'} · {humanMessage(run.fit.reason)}</p>}
  <p className="rg-meta">每次生成与每个接受、忽略、撤销都追加记录，不覆盖。</p></>:<p className="rg-meta">尚无记录。</p>)
  :<><p className="rg-body">问题来源 · {g.questions[center.id].origin==='RESEARCH_FOCUS'?'研究关注（AI 推断）':humanMessage(g.questions[center.id].origin)}</p><p className="rg-meta">机制的白话标题：{g.signature_origin?humanMessage(g.signature_origin):'无'}</p></>}</details>;
 const discover=center.kind==='book'?<>
  <small className="rg-meta">全书 · 汇总，不另行查找</small><h3 className="rg-pane-title">全书的连接来自各章</h3>
  <p className="rg-body">整本书不单独做一次查找：连接建立在已有的章节分析（读透）之上，汇总到这里，不再回到全书原文重新分析。</p>
  <p className="rg-meta">要看某一章的连接，在“查看”里点那一章。</p>
 </>:linkable?<>
  <small className="rg-meta">寻找机制连接 · 点了才跑</small><h3 className="rg-pane-title">{self}是哪些已有机制的新来源？</h3>
  <p className="rg-body">分两步：先只读{self}，判断它的主体是否有能迁移到别的领域的因果论证（约 1–3 万 Token）；适合时，再读全文和整个知识库目录（书的章节分析、你收藏的读透），找出共享的机制（约 9 万 Token，20–40 秒）。工程或技术细节为主的内容会停在第一步。{center.kind==='chapter'?'同一本书的其他章节不会作为候选。':''}</p>
  <p className="rg-meta">使用设置里配置的模型。结果是 AI 提议；接受后才成为你保存的关系。重新寻找会生成新的一版，旧版与决定都保留在下方的生成记录里。</p>
  <div className="inspector-actions"><button className="rg-primary" disabled={!!busy} onClick={generate}>{busy.endsWith('generate')?'正在寻找…':run?'重新寻找机制连接…':'寻找机制连接…'}</button></div>
  {error&&<p role="alert" className="rg-error">{error}</p>}
  <h4 className="rg-section">文字线索（旧方法）</h4><p className="rg-meta">按词语重合找候选的旧方法已经降级：11-07 的实验表明它找不到机制层的关联。</p>
  {record}
 </>:<>
  <small className="rg-meta">寻找更上层的问题 · 下一轮</small><h3 className="rg-pane-title">还有能同时解释这些机制的问题吗？</h3>
  <p className="rg-body">把这个问题与相近问题下的机制放在一起看，判断是否存在更上层的问题。下一轮实现；本轮只显示已有的问题。</p>
  <p className="rg-meta">问题下的机制来自两处：由连接归纳出的问题所支撑的机制，以及给知识节点做的问题标注。都是 AI 提议。</p>
  {record}
 </>;
 const empty=!ctx.sides.length;
 const tools=<div className="relation-graph-toolbar">
  <span className="rg-context">中心：<b>{center.kind==='question'?'这个问题':center.title}</b> · {center.kind==='book'?'全书 · 各章的机制被哪些来源连到，挂着哪些问题':center.kind==='chapter'?'书的章节 · 本章提出的机制被哪些来源连到，挂着哪些问题':center.kind==='article'?(item.kind==='episode'?'播客':'文章')+' · 本篇支撑了哪些机制，这些机制挂着哪些问题':'问题 · 跨来源：哪些机制和来源在回答它'}</span>
  {!empty&&<span className="rg-controls">
   <span>机制 {ctx.count}{center.kind==='question'?` · 来源 ${ctx.bottom.length}`:''}</span>
   <label><input type="checkbox" checked={second} onChange={e=>setSecond(e.target.checked)}/> {center.kind==='question'?'相近问题':'问题与其他来源'}</label>
   {linkable&&(ix.linksBy.item[item._key]||[]).some(l=>l.status==='IGNORED')&&<label><input type="checkbox" checked={ignored} onChange={e=>setIgnored(e.target.checked)}/> 已忽略的连接</label>}
   {['chapter','book'].includes(center.kind)&&ctx.hidden>0&&<label><input type="checkbox" checked={single} onChange={e=>setSingle(e.target.checked)}/> 没有被连到的机制（{ctx.hidden}）</label>}
   {center.kind==='question'&&ctx.hidden>0&&<label><input type="checkbox" checked={single} onChange={e=>setSingle(e.target.checked)}/> 单一来源机制（{ctx.hidden}）</label>}
  </span>}
 </div>;
 const strip=center.kind==='book'?<div className="rg-discovery"><span>全书 {center.chapters.length} 章的分析共提出 <b>{ctx.total}</b> 个机制，其中 <b>{ctx.shared}</b> 个被其他来源连到{ctx.own?<>；各章连到 <b>{ctx.own}</b> 个其他来源的机制</>:''} · 连接是 AI 提议，接受后才成为你保存的关系</span></div>
 :center.kind==='chapter'?<div className="rg-discovery" aria-live="polite">
  {onBook&&<button className="text-button" onClick={onBook}>← 全书</button>}
  {run?.fit&&!run.fit.fit?<span><b>这一章不做机制连接：</b>{run.fit.reason}</span>:<span>本章提出 <b>{ctx.total}</b> 个机制，其中 <b>{ctx.shared}</b> 个被其他来源连到{ctx.own?<>；本章连到 <b>{ctx.own}</b> 个其他来源的机制</>:''} · 连接是 AI 提议，接受后才成为你保存的关系</span>}
  <button className="text-button" onClick={()=>setPane('discover')}>{run?'重新寻找 →':'寻找机制连接 →'}</button>
  {error&&<span role="alert" className="rg-error">{error}</span>}
 </div>:center.kind==='article'?<div className="rg-discovery" aria-live="polite">
  {run?.fit&&!run.fit.fit?<span><b>这篇不做机制连接：</b>{run.fit.reason}</span>:ctx.count?<span>这篇连到 <b>{ctx.count}</b> 个机制，其中 <b>{(ix.linksBy.item[item._key]||[]).filter(l=>ix.sourcesOf(l.node_id).length>2).length}</b> 个还被别的来源支撑 · AI 提议，接受后才成为你保存的关系</span>:<span>还没有机制连接</span>}
  {(ctx.hiddenTop>0||ctx.hiddenBottom>0)&&<span>图中未画出：{ctx.hiddenTop>0?`问题 ${ctx.hiddenTop}`:''}{ctx.hiddenTop>0&&ctx.hiddenBottom>0?' · ':''}{ctx.hiddenBottom>0?`来源 ${ctx.hiddenBottom}`:''}（在“查看”中列出）</span>}
  <button className="text-button" onClick={()=>setPane('discover')}>{run?'重新寻找 →':'寻找机制连接 →'}</button>
  {error&&<span role="alert" className="rg-error">{error}</span>}
 </div>:<div className="rg-discovery"><span>{ctx.count} 个机制支撑这个问题{ctx.hidden>0&&!single?`；另有 ${ctx.hidden} 个只有单一来源的机制未画出`:''}{ctx.hiddenBottom>0?`；${ctx.hiddenBottom} 个来源未画出，可在机制详情中查看`:''} · 问题与挂接都是 AI 提议</span></div>;
 const panes=[['view','查看'],['discover','发现关联']];
 if(empty&&center.kind==='question')return <section className="relation-graph-view">{tools}{strip}<div className="relation-graph-empty"><h3>还没有被多个来源支撑的机制挂在这个问题下</h3><p>{ctx.hidden>0?`另有 ${ctx.hidden} 个单一来源机制，可以在上方勾选显示。`:'等文章的机制连接积累起来，这里会出现。'}</p></div></section>;
 return <section className="relation-graph-view mg-view" aria-label="局部知识图谱">
  {tools}{strip}
  <div className="relation-graph-body">
   <div className="relation-graph-canvas">
    {empty&&center.kind==='book'?<div className="relation-graph-empty mg-empty"><h3>这本书的机制还没有被其他来源连到</h3><p>{ctx.total?`各章共提出 ${ctx.total} 个机制；勾选上方“没有被连到的机制”可以查看。`:'各章还没有章节分析，所以还没有机制。'}</p></div>:empty&&center.kind==='chapter'?<div className="relation-graph-empty mg-empty"><h3>{ctx.total?'本章的机制还没有被其他来源连到':'本章还没有机制连接'}</h3><p>{ctx.total?`本章提出 ${ctx.total} 个机制；勾选上方“没有被连到的机制”可以查看。`:''}也可以在右侧“发现关联”中寻找这一章是哪些已有机制的新来源；不找也完全正常。</p></div>:empty?<div className="relation-graph-empty mg-empty"><h3>{run?.fit&&!run.fit.fit?'这篇不做机制连接':'还没有机制连接'}</h3><p>{run?.fit&&!run.fit.fit?run.fit.reason+' 不连比硬连好。':'在右侧“发现关联”中寻找这篇是哪些已有机制的新来源；不找也完全正常。'}</p></div>:
    <Canvas layout={layout} resetKey={key+'|'+second+'|'+ignored+'|'+single}>
     {layout.labels.map((l,i)=><text key={i} x={l.x} y={l.y} textAnchor="middle" className="rg-heading">{l.text}</text>)}
     {layout.edges.map(e=><Edge key={e.id} e={e} keep={keep} selected={selected} onPick={pick}/>)}
     {ctx.top.map(t=><Box key={t.id} id={t.id} p={layout.P[t.id]} cls={'question'+(center.kind==='question'?' mg-ctx':'')} lines={layout.P[t.id].lines} sub={t.sub} keep={keep} selected={selected} onPick={pick}/>)}
     {ctx.sides.map(s=>{const m=g.mechanisms[s.id.slice(2)];return <Box key={s.id} id={s.id} p={layout.P[s.id]} cls={'node kind-'+(m.saved?'SAVED':'CHAPTER')+(highlight?.has(m.id)?' mg-matched':'')} lines={layout.P[s.id].lines} sub={s.sub} keep={keep} selected={selected} onPick={pick}/>})}
     {ctx.bottom.map(b=><Box key={b.id} id={b.id} p={layout.P[b.id]} cls="evidence role-support" lines={layout.P[b.id].lines} sub={b.sub} keep={keep} selected={selected} onPick={pick}/>)}
     <AnchorBox id={ctx.anchor.id} p={layout.P[ctx.anchor.id]} keep={keep} selected={selected} onPick={pick}/>
    </Canvas>}
    <p className="relation-graph-legend"><span><i className="l-saved"/>你保存的</span><span><i className="l-ai"/>AI 提议 · 未接受</span><span><i className="l-evl"/>机制的原始来源</span><span><i className="l-cand"/>相近问题</span></p>
   </div>
   <InspectorDivider/>
   <aside className="relation-inspector" aria-live="polite"><div className="relation-inspector-frame">
    {panes.length>1&&<div className="rg-panes" role="tablist" aria-label="关联面板">{panes.map(([k,t])=><button key={k} role="tab" aria-selected={pane===k} className={pane===k?'is-active':''} onClick={()=>setPane(k)}>{t}</button>)}</div>}
    <div className="relation-inspector-scroll">{pane==='discover'?discover:view}</div>
   </div></aside>
  </div>
 </section>;
}
