// Source ladder (?pi_layout=ladder). 4394 reading trio, 2026-11-14: one vertical spine instead of a free graph. The
// questions the source answers sit above it, the source on it, the questions it opens below, each with the library
// items that also speak to it and its next level indented under it, so every line runs one way and can be followed.
// Each question names the Deep Dive section and Frameworks method that answer it; the panel on the right carries the
// excerpt, the hand-off to that tab, the quote and the four interest reactions. "往下拆一层" is the only control that
// calls the model, on the reader's click.
import React,{useEffect,useRef,useState} from 'react';
import {REACTIONS,reactionOf,nextReaction,withReaction,findNode,pathOf,linkOf,questionEcho,quoteLabel} from './ladder.js';

const LABEL={interesting:'有意思',deepen:'值得深入',later:'可以看看',pass:'跳过'};
const KIND={up:'它在回答的问题',down:'它打开的问题',child:'再往下一层',center:'从这里出发'};

// "9 Artificial Struggle" -> 第 9 章 / 第 9 章《Artificial Struggle》; an unnumbered chapter keeps its own name.
const chapterOf=(t,long)=>{const [n,...rest]=t.split(' ');return /^\d+$/.test(n)?`第 ${n} 章`+(long?`《${rest.join(' ')}》`:''):`《${t.replace(/:.*$/,'')}》`};

function Mark({value}){return value?<span className={'lt-mark lt-mark-'+value}>{LABEL[value]}</span>:null}

// One question on the spine: the text is the button; what answers it (Deep Dive, Frameworks, library) is the meta line.
function Question({n,type,num,ladder,state,selected,path,onPick,children,extra}){
 const link=linkOf(ladder,n.id),mine=reactionOf(state.reactions,ladder.slug,n.id),kids=ladder.children?.[n.id]||[];
 const meta=[link&&(link.chapter?chapterOf(link.item_title):'读透')+' · '+link.deep.heading,link?.alternative&&'两种解释',link?.method&&'方法 · '+link.method.name,
  type!=='up'&&(n.related?.length?`库里 ${n.related.length} 条`:'库里暂无'),kids.length&&`下一层 ${kids.length}`].filter(Boolean);
 return <li className={'lt-item lt-'+type+(selected===n.id?' is-selected':'')+(path.has(n.id)?' is-path':'')+(mine==='pass'?' is-passed':'')} id={'lt-'+ladder.slug+'-'+n.id}>
  <span className="lt-stem" aria-hidden="true"/>
  <button type="button" className="lt-q" aria-pressed={selected===n.id} onClick={()=>onPick(n.id)}>
   {num&&<span className="lt-num">{num}</span>}<span className="lt-text">{n.text}</span><Mark value={mine}/>
  </button>
  {meta.length>0&&<div className="lt-meta">{meta.map((m,i)=><span key={i}>{m}</span>)}</div>}
  {extra}
  {mine!=='pass'&&children}
 </li>;
}

function Related({items,ladder,state,selected,path,onPick}){
 if(!items.length)return null;
 return <ul className="lt-rows lt-related" aria-label="库里也在讲">{items.map(r=>{const mine=reactionOf(state.reactions,ladder.slug,r.id);
  return <li key={r.id} className={'lt-item lt-rel'+(selected===r.id?' is-selected':'')+(path.has(r.id)?' is-path':'')+(mine==='pass'?' is-passed':'')} id={'lt-'+ladder.slug+'-'+r.id}>
   <span className="lt-stem" aria-hidden="true"/>
   <button type="button" className="lt-q" aria-pressed={selected===r.id} onClick={()=>onPick(r.id)}>
    <span className={'lt-rel-tag lt-rel-'+r.relation}>{r.relation}</span><span className="lt-text">{r.title}</span><span className="lt-kind">{r.kind}</span><Mark value={mine}/>
   </button></li>})}</ul>;
}

function Quote({q,ladder}){
 if(!q)return null;
 return <details className="lg-quote"><summary>{quoteLabel(ladder.quote_kind)}</summary><blockquote>{q.quote}</blockquote></details>;
}

// What the source itself says about the selected question, from the stored Deep Dive analysis, with the way there.
function Answer({link,onDeep,onFramework}){
 if(!link)return null;
 return <>
  <section className="lt-answer"><small className="lg-kicker">{link.chapter?`${chapterOf(link.item_title,true)}怎么回答`:'这篇怎么回答'} · 读透</small>
   <h4>{link.deep.heading}</h4><p>{link.deep.text}</p>
   <button type="button" className="lg-link" onClick={()=>onDeep(link)}>在读透中读这一节 →</button></section>
  {link.alternative&&<section className="lt-answer lt-alt"><small className="lg-kicker">另一种解释 · 读透</small><h4>{link.alternative.heading}</h4><p>{link.alternative.text}</p>
   {link.alternative.distinguishing&&<p className="lg-muted"><b>如何区分：</b>{link.alternative.distinguishing}</p>}</section>}
  {link.method&&<section className="lt-answer lt-method"><small className="lg-kicker">可以带走的方法</small><h4>{link.method.name}</h4><p>{link.method.use}</p>
   <button type="button" className="lg-link" onClick={()=>onFramework(link)}>在方法中查看这个方法 →</button></section>}
 </>;
}

function Panel({ladder,node,state,graph,expanding,note,onReact,onExpand,onOpenSource,onPick,onDeep,onFramework}){
 const reactions=state.reactions,budget=state.budget,left=budget?Math.max(0,budget.max_input-budget.input_tokens):0;
 if(!node||node.type==='center')return <aside className="lg-panel" aria-label="选中的内容">
  <small className="lg-kicker">{ladder.kind_label} · 从这里出发</small><h3>{ladder.title}</h3>
  {ladder.thesis?<section className="lt-answer"><small className="lg-kicker">核心判断 · 读透</small><h4>{ladder.thesis.title}</h4><p>{ladder.thesis.text}</p>
   <button type="button" className="lg-link" onClick={()=>onDeep({item:ladder.thesis.item,analysis_id:ladder.thesis.analysis_id})}>读完整的读透 →</button></section>
   :<p>下面每个问题都来自书中某一章的分析；选中一个问题，可以直接读那一章怎么回答。</p>}
  <p className="lg-muted">它在回答 {ladder.up.length} 个问题，打开了 {ladder.down.length} 个问题。点任意一个问题，看这篇怎么回答、库里谁也在讲。</p>
 </aside>;
 const mine=reactionOf(reactions,ladder.slug,node.id),kids=ladder.children?.[node.id]||[];
 const echo=node.type==='up'&&node.ref?questionEcho(graph,state.ladders,node.ref,ladder.key,ladder.title):[];
 return <aside className="lg-panel" aria-label="选中的内容">
  <small className="lg-kicker">{node.type==='related'?node.kind+' · 库里也在讲':KIND[node.type]}</small>
  <h3>{node.type==='related'?node.title:node.text}</h3>
  {node.type==='related'?<p><b>{node.relation}</b> · {node.why}</p>:<p className="lg-muted">{node.why}</p>}
  {node.type==='related'&&<p className="lg-muted">对应的问题：<button type="button" className="lg-link" onClick={()=>onPick(node.owner.id)}>{node.owner.text}</button></p>}
  <div className="lg-reactions" role="group" aria-label="你的兴趣">{REACTIONS.map(([v,l])=><button type="button" key={v} aria-pressed={mine===v} onClick={()=>onReact(node.id,v)}>{l}</button>)}</div>
  {node.type==='related'&&<button type="button" className="lg-open" onClick={()=>onOpenSource(node.key)}>在 Reader 打开</button>}
  {node.type==='down'&&(kids.length?<p className="lg-muted">下一层已经拆好，在图里这个问题下面。</p>
   :expanding===node.id?<p className="lg-progress" role="status">正在往下拆一层，约需 1 分钟…</p>
   :mine==='deepen'?<div className="lg-expand"><button type="button" onClick={()=>onExpand(node.id)} disabled={!!expanding}>往下拆一层</button><small>调用一次模型；这次 demo 还剩约 {Math.round(left/1000)}k 输入 Token。</small></div>
   :null)}
  {note&&<p className="lg-note" role="alert">{note}</p>}
  {node.type==='child'&&<p className="lg-muted">来自：<button type="button" className="lg-link" onClick={()=>onPick(node.parent.id)}>{node.parent.text}</button></p>}
  <Answer link={linkOf(ladder,node.id)} onDeep={onDeep} onFramework={onFramework}/>
  {echo.length>0&&<div className="lg-echo"><small className="lg-kicker">库里也在回答这个问题</small>{echo.map(s=><button type="button" key={s.key} className="lg-link" onClick={()=>onOpenSource(s.key)}>{s.title}<span>{s.kind}</span></button>)}</div>}
  {node.type!=='related'&&<Quote q={node.quote} ladder={ladder}/>}
 </aside>;
}

export function LadderView({ladder,state,graph,csrf,onState,onOpenSource,onError,onDeep,onFramework,focus,onFocusDone}){
 const [selected,setSelected]=useState('C'),[expanding,setExpanding]=useState(null),[note,setNote]=useState('');
 const node=findNode(ladder,selected),path=pathOf(ladder,selected);
 useEffect(()=>{if(!focus||!findNode(ladder,focus.node))return;setSelected(focus.node);onFocusDone?.();
  requestAnimationFrame(()=>document.getElementById('lt-'+ladder.slug+'-'+focus.node)?.scrollIntoView({block:'center'}))},[focus?.n]);
 function pick(id){setSelected(id);setNote('')}
 async function react(id,choice){const value=nextReaction(state.reactions,ladder.slug,id,choice),before=state.reactions;onState(v=>({...v,reactions:withReaction(before,ladder.slug,id,value)}));
  try{const r=await fetch('/api/ladder-reaction',{method:'POST',headers:{'Content-Type':'application/json','X-Workspace-CSRF':csrf},body:JSON.stringify({ladder:ladder.slug,node:id,value})});const out=await r.json();if(!r.ok||out.error)throw Error(out.error||r.statusText);onState(v=>({...v,reactions:out.reactions}))}
  catch(e){onState(v=>({...v,reactions:before}));onError(e.message)}}
 async function expand(id){setExpanding(id);setNote('');
  try{const r=await fetch('/api/ladder-expand',{method:'POST',headers:{'Content-Type':'application/json','X-Workspace-CSRF':csrf},body:JSON.stringify({ladder:ladder.slug,node:id})});const out=await r.json();if(!r.ok||out.error)throw Error(out.error||r.statusText);onState(out)}
  catch(e){setNote(e.message)}finally{setExpanding(null)}}
 const common={ladder,state,selected,path,onPick:pick};
 return <section className="lg lt" aria-label="问题阶梯图">
  <div className="lg-main">
   <div className="lg-bar"><div className="lt-legend"><span>上：它在回答的问题</span><span>中：这一篇</span><span>下：它打开的问题</span></div>
    {/* R1b: 收起资料列表 duplicated the reader's 专注阅读. */}</div>
   <div className="lt-tree">
    <ul className="lt-rows lt-rows-up" aria-label="它在回答的问题">
     {ladder.up.map(u=>{const echo=u.ref?questionEcho(graph,state.ladders,u.ref,ladder.key,ladder.title):[];
      return <Question key={u.id} n={u} type="up" {...common}
       extra={echo.length>0&&<div className="lt-echo">也在回答：{echo.slice(0,3).map(s=><button type="button" key={s.key} className="lg-link" onClick={()=>onOpenSource(s.key)}>{s.title}</button>)}{echo.length>3&&<span>等 {echo.length} 篇</span>}</div>}/>})}
    </ul>
    <div className={'lt-source'+(selected==='C'?' is-selected':'')+(selected!=='C'?' is-path':'')}>
     <span className="lt-dot" aria-hidden="true"/>
     <button type="button" className="lt-source-card" aria-pressed={selected==='C'} onClick={()=>pick('C')}>
      <small>{ladder.kind_label} · 从这里出发</small><span className="lt-source-title">{ladder.title}</span>
      {ladder.thesis&&<span className="lt-thesis">{ladder.thesis.title}</span>}</button>
    </div>
    <ol className="lt-rows lt-rows-down" aria-label="它打开的问题">
     {ladder.down.map((d,i)=><Question key={d.id} n={d} type="down" num={i+1} {...common}>
      {(ladder.children?.[d.id]||[]).length>0&&<ol className="lt-rows lt-rows-down lt-kids" aria-label="再往下一层">{ladder.children[d.id].map((c,j)=><Question key={c.id} n={c} type="child" num={`${i+1}.${j+1}`} {...common}>
       <Related items={c.related} {...common}/></Question>)}</ol>}
      <Related items={d.related} {...common}/>
     </Question>)}
    </ol>
   </div>
  </div>
  <Panel key={selected} ladder={ladder} node={node} state={state} graph={graph} expanding={expanding} note={note} onReact={react} onExpand={expand} onOpenSource={onOpenSource} onPick={pick} onDeep={onDeep} onFramework={onFramework}/>
 </section>;
}
