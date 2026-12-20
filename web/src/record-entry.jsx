// R1c: the methods of a production record on the Frameworks tab. The record itself is started from the Deep Dive form
// (main.jsx); clicking is the only thing that calls a model, opening or switching never does.
import React from 'react';
import {solutionName,BASIS} from './record-entry.js';
// R1h (2026-11-17): a v3.2 record carries 思考路径 — the author's thinking moves. Same system as Deep Dive (deep-notes.jsx):
// each move is one grid row, the move on the left like a numbered section, its margin note (the question it serves, the quote,
// the limit, the Deep Dive sections) on the right. v3.1 records (howto) and v3 records (methods) are not shown here.
function RecordMoves({record,onMap,onDeepSection}){
 const moves=record.moves,N=moves.length,pos=id=>record.sections.findIndex(s=>s.id===id)+1;
 return <section className="deep-notes record-moves" aria-label="本篇阅读记录里的思考路径">
  <header className="deep-notes-head"><small className="deep-notes-kicker" title="思考路径是作者在这篇里实际做出的思考动作，按论证展开的顺序排列；与读透出自同一次阅读，是 AI 解读，未经你确认。">思考路径 · 阅读记录 v3.2 · AI 解读</small>
   <h2 className="deep-notes-thesis">作者的思考路径</h2></header>
  {moves.map((m,i)=>{const q=m.qid&&record.questions?.[m.qid]?.text,secs=m.sections.filter(id=>pos(id)>0);
   return <div className="deep-notes-body record-move-row" key={i} data-move-q={m.qid||undefined}>
   <div className="deep-notes-text reader-document"><section className="deep-notes-section" data-reading-section={m.move}>
    <h3><span className="deep-notes-num">{i+1} / {N} · {m.type}</span>{m.move}</h3><p>{m.how}</p><p><small className="record-move-label">看清了什么</small>{m.reveals}</p></section></div>
   <aside className="deep-notes-col" aria-label="这一步用在哪里">{(q||m.quote||m.limit||(onDeepSection&&secs.length>0))&&<article className="src-note deep-note record-move-note">
    {q&&<><small className="src-note-kind">用在这个问题上</small><h4 className="src-note-q">{onMap?<button type="button" onClick={()=>onMap(m.qid)} title="在问题地图中打开这个问题">{q}</button>:q}</h4></>}
    {m.quote&&<div className="deep-note-answer"><blockquote>{m.quote.quote}</blockquote></div>}
    {m.limit&&<p className="src-note-why">局限：{m.limit}</p>}
    {onDeepSection&&secs.map(id=><button key={id} type="button" className="lg-link deep-note-map" onClick={()=>onDeepSection(id)}>读透第 {pos(id)} 节 →</button>)}
   </article>}</aside></div>})}
 </section>;
}


// R1j (2026-11-21): a v3.3 record carries 解法卡 — the solutions the author gives, each reusable in a class of the reader's own decisions.
// Same two-column system as Deep Dive: the card on the left; on the right why it holds (one sentence, with links back to the map
// question and the Deep Dive sections that argue it), the author's words and the author's own warning. No page explanations, no
// "how this card differs" — the reader sees that themself (2026-11-20 reading of the paper prototype).
function RecordSolutions({record,onMap,onDeepSection}){
 const cards=record.solutions,N=cards.length,pos=id=>record.sections.findIndex(s=>s.id===id)+1;
 const head=<header className="deep-notes-head"><small className="deep-notes-kicker" title="解法卡只收作者在这篇里明确提出的解法，与读透出自同一次阅读；原文逐字照录，其余是 AI 解读。">AI 解读</small></header>;
 // B (2026-11-27): a record may carry solutions_note (e.g. cards withheld pending self-revision) with an empty list.
 if(!N)return null;
 return <section className="deep-notes record-solutions" aria-label="作者给出的解法">{head}
  {cards.map((c,i)=>{const q=c.qid&&record.questions?.[c.qid]?.text,secs=c.sections.filter(id=>pos(id)>0);
   return <div className="deep-notes-body record-solution-row" key={i} data-solution={i}>
   <div className="deep-notes-text reader-document"><section className="deep-notes-section" data-reading-section={solutionName(c)}>
    <h3><span className="deep-notes-num">{i+1} / {N}</span>{c.solution}</h3><p>{c.gist}</p>
    <div className="solution-box">
     <small className="record-move-label">什么时候拿出来</small><p>{c.when}</p>
     {c.check?.q&&<><small className="record-move-label">先判断</small><p className="solution-check-q">{c.check.q}</p>
      <dl className="solution-branch"><dt>是</dt><dd>{c.check.yes}</dd><dt>否</dt><dd>{c.check.no}</dd></dl>
      <p className="solution-basis">{BASIS[c.check.basis]||BASIS.ai}</p></>}
    </div>
    <small className="record-move-label">自问</small><ol className="solution-ask">{c.ask.map((a,k)=><li key={k}>{a}</li>)}</ol>
    {c.overturns&&<><small className="record-move-label">它推翻了什么</small><p>{c.overturns}</p></>}
    {c.examples?.length>0&&<><small className="record-move-label">作者的例子</small><ul className="solution-examples">{c.examples.map((x,k)=><li key={k}>{x}</li>)}</ul></>}
   </section></div>
   <aside className="deep-notes-col" aria-label="为什么成立"><article className="src-note deep-note record-move-note">
    <small className="src-note-kind">为什么成立</small>
    {q&&<h4 className="src-note-q">{onMap?<button type="button" onClick={()=>onMap(c.qid)} title="在问题地图中打开这个问题">{q}</button>:q}</h4>}
    <p className="src-note-why">{c.why}</p>
    {q&&onMap&&<button type="button" className="lg-link deep-note-map" onClick={()=>onMap(c.qid)}>诊断见问题地图 →</button>}
    {onDeepSection&&secs.map(id=><button key={id} type="button" className="lg-link deep-note-map" onClick={()=>onDeepSection(id)}>论证见读透第 {pos(id)} 节 →</button>)}
    <small className="src-note-kind solution-note-label">原文</small>
    {c.quotes.map((x,k)=><div className="deep-note-answer" key={k}><blockquote>{x.quote}</blockquote></div>)}
    {c.warned&&<><small className="src-note-kind solution-note-label">作者的提醒</small><p className="src-note-why">{c.warned}</p></>}
   </article></aside></div>})}
 </section>;
}

export function RecordMethods({record,onMap=null,onDeepSection=null}){
 if(record?.production&&Array.isArray(record.solutions))return <RecordSolutions record={record} onMap={onMap} onDeepSection={onDeepSection}/>;
 if(record?.production&&record.moves?.length)return <RecordMoves record={record} onMap={onMap} onDeepSection={onDeepSection}/>;
 if(!record?.production||!record.methods?.length)return null;
 return <section className="record-methods" aria-label="本篇阅读记录里的方法">
  <h3>本篇阅读记录里的方法</h3><small className="document-kicker">AI 解读</small>
  {record.methods.map((m,i)=><article key={i}><h4>{m.title}</h4><p>{m.statement}</p></article>)}
 </section>;
}
