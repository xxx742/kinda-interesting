// Question atlas demo (?pi_layout=ladder, 2026-11-15): the spatial map of one source (the questions it answers above,
// the source, the questions it opens below), one hop further under the selected question (other sources that answer
// it, broader or narrower questions), and one more under a selected source (the questions it answers, marked where the
// two sources meet). The panel carries this source's own answer to the selected question, written in the same reading
// that found the question, so the map and "这篇的回答" (AtlasAnswers, on the Deep Dive tab) are one record.
import React,{useEffect,useLayoutEffect,useMemo,useRef,useState} from 'react';
import {quotesInOriginal} from './annotate.js';
import {REACTIONS,reactionOf,nextReaction,withReaction,qidOf,nodeOf,connections,hops,layout,quoteLabel} from './atlas.js';
import {movesCount,solutionsFor,solutionName} from './record-entry.js';
import {InspectorDivider} from './workspace-shell.jsx';
import {mapLink} from './question-panorama.js';

const LABEL={interesting:'有意思',deepen:'值得深入',later:'可以看看',pass:'跳过'};

function Quote({q,ladder}){
 if(!q)return null;
 return <details className="lg-quote"><summary>{quoteLabel(ladder.quote_kind)}</summary><blockquote>{q.quote}</blockquote></details>;
}

function Box({b,atlas,graph,ladder,sel,reactions,loops,onPick}){
 const n=b.node,qid=n.qid,q=qid&&atlas.questions[qid],mine=qid&&reactionOf(reactions,qid);
 const selected=[sel.q,sel.o,sel.h].includes(b.id),onPath=b.id==='C'?sel.q!=='C':false;
 const links=['up','down'].includes(b.type)?connections(atlas,graph,ladder,qid).length:0;
 const kicker={up:'它在回答'+(q?.origin==='LIBRARY'?' · 库里已有的问题':''),center:ladder.kind_label+' · 从这里出发',down:n.kind,
  other:n.kind+(n.hasMap?' · 有问题地图':''),rel:n.relation+' · 《'+n.source+'》',hop:n.loop?'汇合 · 也是这一篇在回答的问题':'它在回答'}[b.type];
 return <button type="button" className={'lg-box lg-'+b.type+(selected?' is-selected':'')+(onPath?' is-path':'')+(loops.has(b.id)?' is-loop':'')+(n.loop?' is-loop':'')+(mine==='pass'?' is-passed':'')}
  data-node={b.id} style={{left:b.x,top:b.y,width:b.w,height:b.h}} aria-pressed={selected} onClick={()=>onPick(b)}>
  <small>{kicker}</small>
  <span className="lg-text">{b.type==='center'?ladder.title:b.type==='other'?n.title:q?.text||n.text}</span>
  {/* R1: say only what is there — a count when the question reaches other sources, otherwise nothing. */}
  {['up','down'].includes(b.type)&&(links||mine)&&<small className="lg-foot">{links?`另有 ${links} 处相连`:''}{links&&mine?' · ':''}{mine?LABEL[mine]:''}</small>}
  {['rel','hop'].includes(b.type)&&mine&&<small className="lg-foot">{LABEL[mine]}</small>}
 </button>;
}

function Reactions({qid,reactions,onReact}){
 const mine=reactionOf(reactions,qid);
 return <div className="lg-reactions" role="group" aria-label="你的兴趣">{REACTIONS.map(([v,l])=><button type="button" key={v} aria-pressed={mine===v} onClick={()=>onReact(qid,v)}>{l}</button>)}</div>;
}

function OwnAnswer({n,ladder,onAnswers,onLocate,onDeep,onMoves,onSolution}){
 if(!n)return null;const deep=onDeep?.(n.qid),a=n.answer,moves=onMoves?movesCount(ladder,n.qid):0,sols=onSolution?solutionsFor(ladder,n.qid):[];
 return <section className="lt-answer"><small className="lg-kicker">这篇怎么回答 · 与问题出自同一次阅读</small>
  <p>{a.text}</p>
  {a.alternative&&<p className="lg-muted"><b>另一种解释：</b>{a.alternative}</p>}
  {a.reversal&&<p className="lg-muted"><b>什么会推翻它：</b>{a.reversal}</p>}
  <Quote q={a.quote} ladder={ladder}/>
  {/* R1: back to the words in the original, marked beside their question. A book's quotes are AI chapter analyses, so none. */}
  {onLocate&&a.quote&&quotesInOriginal(ladder)&&<button type="button" className="lg-link" onClick={()=>onLocate(n.qid)}>在原文中定位 →</button>}
  {/* R1b: to the Deep Dive section this answer rests on — only when the reading record carries the same question. */}
  {deep&&<button type="button" className="lg-link" onClick={deep}>在读透读依据的那一节 →</button>}
  {/* R1h (2026-11-17): the 思考路径 moves this record ties to the question, on Frameworks; shown only when it holds some. */}
  {moves>0&&<button type="button" className="lg-link" onClick={()=>onMoves(n.qid)}>思考路径 {moves} 条 →</button>}
  {/* R1j (2026-11-21): the 解法卡 that rest on this question's diagnosis, by name; nothing when the author gave none for it. */}
  {sols.map(c=><button key={c.index} type="button" className="lg-link lt-solution" onClick={()=>onSolution(c.index)}>作者的解法：{solutionName(c)} →</button>)}
  {/* R1k (2026-11-21): with a Deep Dive note for this question the note is the full answer, so a second link to the same place is left out. */}
  {!deep&&<button type="button" className="lg-link" onClick={()=>onAnswers(n.qid)}>在「这篇的回答」中读 →</button>}</section>;
}

function OtherAnswers({list,onOpenSource}){
 const others=list.filter(c=>c.type==='other'),rels=list.filter(c=>c.type==='rel');
 if(!list.length)return <p className="lg-muted lt-answer">库里暂时没有其他来源在回答这个问题。</p>;
 return <>
  {others.length>0&&<section className="lt-answer"><small className="lg-kicker">其他来源怎么回答</small>
   {others.map(o=><div key={o.id} className="atlas-other"><b>《{o.title}》</b><span className="lg-muted"> · {o.kind}</span>
    {o.answer?<p>{o.answer}</p>:<p className="lg-muted">它在资料库的机制图里连着这个问题，还没有按问题写出的回答。</p>}
    <button type="button" className="lg-link" onClick={()=>onOpenSource(o.key)}>以它为中心 →</button></div>)}</section>}
  {rels.length>0&&<section className="lt-answer"><small className="lg-kicker">相连的问题</small>
   {rels.map(r=><p key={r.id}><b>{r.relation}：</b>{r.text}<span className="lg-muted">（《{r.source}》）· {r.why}</span></p>)}</section>}
 </>;
}

function PanoramaLink({atlas,qid,onPanorama}){
 // S1: a question that is standing (or a member of one) opens its panorama; reading it only reads.
 const t=onPanorama&&mapLink(atlas,qid);
 return t?<button type="button" className="lg-link lg-panorama" onClick={()=>onPanorama(qid)}>{t}</button>:null;
}

function Panel({atlas,graph,ladder,sel,reactions,onReact,onPanorama,onAnswers,onOpenSource,onPick,onLocate,onDeep,onMoves,onSolution}){
 const q=qidOf(sel.q),focus=sel.h||sel.o||sel.q;
 if(focus==='C')return <aside className="lg-panel" aria-label="选中的内容">
  <small className="lg-kicker">{ladder.kind_label} · 从这里出发</small><h3>{ladder.title}</h3>
  <section className="lt-answer"><small className="lg-kicker">核心判断</small><h4>{ladder.thesis.title}</h4><p>{ladder.thesis.text}</p>
   <button type="button" className="lg-link" onClick={()=>onAnswers(null)}>在「这篇的回答」中逐题读 →</button></section>
  <p className="lg-muted">上面是它在回答的 {ladder.up.length} 个问题，下面是它打开的 {ladder.down.length} 个问题。点一个问题：右边是这篇的回答，图里往下是库里谁也在回答。</p>
 </aside>;
 if(focus.startsWith('U:')||focus.startsWith('D:')){const n=nodeOf(ladder,q),x=atlas.questions[q];
  return <aside className="lg-panel" aria-label="选中的内容">
   <small className="lg-kicker">{focus.startsWith('U:')?'它在回答的问题'+(x.origin==='LIBRARY'?' · 库里已有':''):'它打开的问题 · '+n.kind}</small>
   <h3>{x.text}</h3><p className="lg-muted">{n.why}</p>
   <PanoramaLink atlas={atlas} qid={q} onPanorama={onPanorama}/>
   <Reactions qid={q} reactions={reactions} onReact={onReact}/>
   <OwnAnswer n={n} ladder={ladder} onAnswers={onAnswers} onLocate={onLocate} onDeep={onDeep} onMoves={onMoves} onSolution={onSolution}/>
   <OtherAnswers list={connections(atlas,graph,ladder,q)} onOpenSource={onOpenSource}/>
  </aside>}
 if(focus.startsWith('O:')){const o=connections(atlas,graph,ladder,q).find(c=>c.id===focus);if(!o)return null;
  return <aside className="lg-panel" aria-label="选中的内容">
   <small className="lg-kicker">{o.kind} · 也在回答这个问题</small><h3>{o.title}</h3>
   <p className="lg-muted">问题：{atlas.questions[q].text}</p>
   {o.answer?<section className="lt-answer"><small className="lg-kicker">它怎么回答</small><p>{o.answer}</p></section>:<p className="lg-muted">它在资料库的机制图里连着这个问题，还没有按问题写出的回答。</p>}
   <p className="lg-muted">{o.hasMap?'图里紧挨着它的那一行，是它在回答的问题；标“汇合”的，也是这一篇在回答的问题。':'这篇还没有问题地图（不在这次的 5 篇里）。'}</p>
   <button type="button" className="lg-open" onClick={()=>onOpenSource(o.key)}>以它为中心打开</button>
  </aside>}
 const hq=qidOf(focus),x=atlas.questions[hq];if(!x)return null;
 const r=focus.startsWith('R:')?connections(atlas,graph,ladder,q).find(c=>c.id===focus):null,o=sel.o?.startsWith('O:')?atlas.ladders[sel.o.slice(2)]:null;
 const loop=focus.startsWith('H:')&&ladder.up.some(u=>u.qid===hq);
 return <aside className="lg-panel" aria-label="选中的内容">
  <small className="lg-kicker">{r?r.relation+' · 来自《'+r.source+'》':'《'+(o?.title||'')+'》在回答的问题'}</small><h3>{x.text}</h3>
  {r&&<p className="lg-muted">{r.why}</p>}
  {loop&&<p className="atlas-loop">这也是《{ladder.title}》在回答的问题：两篇在这里汇合。<button type="button" className="lg-link" onClick={()=>onPick({id:'U:'+hq})}>回到它 →</button></p>}
  <PanoramaLink atlas={atlas} qid={hq} onPanorama={onPanorama}/>
  <Reactions qid={hq} reactions={reactions} onReact={onReact}/>
  <section className="lt-answer"><small className="lg-kicker">各来源怎么回答</small>
   {x.sources.map(s=><div key={s.key} className="atlas-other"><b>《{s.title}》</b><p>{s.answer}</p>{s.key!==ladder.key&&<button type="button" className="lg-link" onClick={()=>onOpenSource(s.key)}>以它为中心 →</button>}</div>)}</section>
 </aside>;
}

export function AtlasView({atlas,ladder,graph,csrf,onAtlas,onPanorama,onOpenSource,onError,onAnswers,onLocate,onDeep,onMoves,onSolution,focus,onFocusDone}){
 const [sel,setSel]=useState({q:'C',o:null,h:null}),[width,setWidth]=useState(640),[height,setHeight]=useState(null);
 const ref=useRef(null),frame=useRef(null),scroller=useRef(null);
 useEffect(()=>{const el=ref.current;if(!el)return;const ro=new ResizeObserver(([e])=>setWidth(Math.round(e.contentRect.width)));ro.observe(el);return ()=>ro.disconnect()},[]);
 // Like the mechanism graph before it, the map is a fixed workbench: it fills the window below the Reader header, and
 // the map and the panel each scroll on their own.
 useLayoutEffect(()=>{const el=frame.current;if(!el)return;const fit=()=>{const page=el.closest('.reading-scroll');if(page)page.scrollTop=0;setHeight(Math.max(420,Math.floor(window.innerHeight-el.getBoundingClientRect().top-16)))};
  fit();window.addEventListener('resize',fit);return ()=>window.removeEventListener('resize',fit)},[]);
 const centre=id=>requestAnimationFrame(()=>{const box=ref.current?.querySelector(`[data-node="${CSS.escape(id)}"]`),s=scroller.current;if(box&&s)s.scrollTo({top:Math.max(0,box.offsetTop-(s.clientHeight-box.offsetHeight)/2),behavior:'smooth'})});
 useEffect(()=>{if(!focus)return;setSel({q:focus.node,o:null,h:null});onFocusDone?.();centre(focus.node)},[focus?.n]);
 const plan=useMemo(()=>layout(atlas,graph,ladder,sel,width),[atlas,graph,ladder,sel,width]);
 // Rows open above an upper question, so the chosen box moves: bring it back to the middle of the map.
 useEffect(()=>{if(sel.q!=='C')centre(sel.q)},[sel.q]);
 function pick(b){const id=b.id;
  if(id==='C'||id.startsWith('U:')||id.startsWith('D:'))setSel({q:id,o:null,h:null});
  else if(id.startsWith('O:')||id.startsWith('R:'))setSel(s=>({...s,o:id,h:null}));
  else setSel(s=>({...s,h:id}))}
 async function react(qid,choice){const value=nextReaction(atlas.reactions,qid,choice),before=atlas.reactions;onAtlas(v=>({...v,reactions:withReaction(before,qid,value)}));
  try{const r=await fetch('/api/atlas-reaction',{method:'POST',headers:{'Content-Type':'application/json','X-Workspace-CSRF':csrf},body:JSON.stringify({node:qid,value,from:ladder.slug})});const out=await r.json();if(!r.ok||out.error)throw Error(out.error||r.statusText);onAtlas(v=>({...v,reactions:out.reactions}))}
  catch(e){onAtlas(v=>({...v,reactions:before}));onError(e.message)}}
 return <section className="lg lt atlas-map" aria-label="问题地图" ref={frame} style={height?{height}:undefined}>
  <div className="lg-main"><div className="lg-bar"><div className="lt-legend"><span>上：它在回答的问题</span><span>中：这一篇</span><span>下：它打开的问题</span><span>再往下：库里谁也在回答</span></div>
   {/* R1b: 收起资料列表 duplicated the reader's 专注阅读 (same wider map), as in the relation graph. */}</div>
  <div className="atlas-stage" ref={scroller}><div className="lg-canvas" ref={ref} style={{height:plan.height}}>
   <svg className="lg-lines" width={width} height={plan.height} aria-hidden="true">
    {plan.lines.map(l=><path key={l.id} className={(l.on?'is-on ':'')+(l.kind?'lg-l-'+l.kind:'')} d={l.d}/>)}
   </svg>
   {plan.boxes.map(b=><Box key={b.id} b={b} atlas={atlas} graph={graph} ladder={ladder} sel={sel} reactions={atlas.reactions} loops={plan.loops} onPick={pick}/>)}
   {plan.empty&&<div className="lg-empty" style={{top:plan.empty.y}}>库里暂时没有其他来源在回答这个问题。</div>}
  </div></div></div>
  <InspectorDivider/>
  <Panel key={[sel.q,sel.o,sel.h].join('/')} atlas={atlas} graph={graph} ladder={ladder} sel={sel} reactions={atlas.reactions} onReact={react} onPanorama={onPanorama} onAnswers={onAnswers} onOpenSource={onOpenSource} onPick={pick} onLocate={onLocate} onDeep={onDeep} onMoves={onMoves} onSolution={onSolution}/>
 </section>;
}

// "这篇的回答": the same record read as a document, question by question, on the Deep Dive tab.
export function AtlasAnswers({atlas,ladder,onMap,onOpenSource}){
 const item=(n,role)=>{const q=atlas.questions[n.qid],a=n.answer,others=q.sources.filter(s=>s.key!==ladder.key);
  return <article key={n.qid} id={'atlas-answer-'+n.qid} className="atlas-answer">
   <small className="lg-kicker">{role==='up'?'它在回答的问题'+(q.origin==='LIBRARY'?' · 库里已有':''):n.kind}</small>
   <h3>{q.text}</h3>
   <p>{a.text}</p>
   {a.quote&&<blockquote><small>{quoteLabel(ladder.quote_kind)}</small>{a.quote.quote}</blockquote>}
   {a.alternative&&<p><b>另一种解释：</b>{a.alternative}</p>}
   {a.reversal&&<p><b>什么会推翻它：</b>{a.reversal}</p>}
   <p className="atlas-answer-links"><button type="button" className="lg-link" onClick={()=>onMap((role==='up'?'U:':'D:')+n.qid)}>在问题地图中查看 →</button>
    {others.map(s=><button type="button" key={s.key} className="lg-link" onClick={()=>onOpenSource(s.key)}>《{s.title}》也在回答</button>)}</p>
  </article>};
 return <section className="atlas-answers reader-document" aria-label="这篇的回答">
  <header data-reading-section="这篇的回答"><small className="lg-kicker">这篇的回答 · 按问题</small><h2>{ladder.thesis.title}</h2><p>{ladder.thesis.text}</p>
   <p className="trio-note">问题和回答出自同一次阅读（AI 解读），与「问题地图」页签是同一份记录。</p></header>
  <h2 className="atlas-group" data-reading-section="· 它在回答的问题">它在回答的问题</h2>{ladder.up.map(n=>item(n,'up'))}
  <h2 className="atlas-group" data-reading-section="· 它打开的问题">它打开的问题</h2>{ladder.down.map(n=>item(n,'down'))}
 </section>;
}
