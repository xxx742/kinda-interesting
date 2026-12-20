// R1 U-6 (2026-11-16): Deep Dive as two columns. The argument reconstruction reads on the left at reading size, as it
// is; on the right each question sits beside the reconstruction section its answer draws on, with the answer's first
// sentence. The pairing comes from the record itself (each answer names its sections), never from text overlap.
// Only reading-record-v3 trial records carry that pairing; everything is an AI interpretation marked RESEARCH_DEMO.
import React,{useState,useLayoutEffect,useRef,useMemo} from 'react';
import {stackNotes,notesBySection} from './annotate.js';
import {solutionsBySection,solutionName} from './record-entry.js';

// A question opens its full answer in place: the trial's question ids are its own, not the map's.
// R1b: a question the map also holds (the shared upper questions) links to its place there; onMap(qid) returns that
// handler or nothing, so a question only this record holds gets no approximate link.
// R1j (2026-11-21): onSolution(i) opens card i on Frameworks. Sections that argue a 解法卡 get a note under their questions,
// and the reconstruction ends with a link to all cards; neither appears when the record holds none.
// S3 (网): netTagsFor(qid,text) -> [{mid,name}] marks each answer attached to the net with a 在网里 tag; onNet(mid) opens that question in 网.
export default function DeepNotes({trial,record,onMap=null,onSolution=null,netTagsFor=null,onNet=null}){
 const textRef=useRef(null),colRef=useRef(null),noteRefs=useRef({});
 const [active,setActive]=useState(null),[open,setOpen]=useState(null);
 const rows=useMemo(()=>notesBySection(record,trial.questions),[record,trial]);
 const sols=useMemo(()=>onSolution?solutionsBySection(record):{},[record,onSolution]);
 // Question notes and solution notes share one column, in reconstruction order; a section's solutions sit under its questions.
 const placed=useMemo(()=>{const order=new Map(record.sections.map((s,i)=>[s.id,i]));
  const sol=Object.keys(sols).filter(id=>order.has(id)).map(id=>({qid:'sol:'+id,section:id,solutions:sols[id]}));
  return [...rows.filter(r=>r.section),...sol].sort((a,b)=>order.get(a.section)-order.get(b.section)||(!!a.solutions-!!b.solutions))},[rows,sols,record]);
 const heading=id=>record.sections.find(s=>s.id===id)?.heading||id;

 useLayoutEffect(()=>{
  const root=textRef.current,col=colRef.current;if(!root||!col)return;
  const place=()=>{const base=root.getBoundingClientRect().top;
   const tops=placed.map(r=>({qid:r.qid,top:(root.querySelector(`[data-v3-section="${r.section}"]`)?.getBoundingClientRect().top??base)-base,height:noteRefs.current[r.qid]?.offsetHeight||0}));
   let bottom=0;for(const p of stackNotes(tops)){const el=noteRefs.current[p.qid];if(el){el.style.top=p.top+'px';bottom=p.top+p.height}}
   col.style.minHeight=bottom+'px'};
  place();const ro=new ResizeObserver(()=>requestAnimationFrame(place));ro.observe(root);return()=>ro.disconnect();
 },[placed,open]);

 const unplaced=rows.filter(r=>!r.section);
 return <section className="deep-notes" aria-label="论证重建与问题">
  {/* R1b: the thesis reads as the lead; how the record was made is one label line, its full sentence on hover. */}
  <header className="deep-notes-head"><small className="deep-notes-kicker" title={'论证重建、问题和回答出自同一次阅读；右边的问题贴在它的回答所依据的那一节旁边，对应关系在生成时由回答自己注明，不是按文字相似度配对。'+(record.production?'这是你点击生成的阅读记录，仍是 AI 解读。':'这是 11-16 的对照试生成，不代表已采用。')}>{record.production?`阅读记录 ${({'reading-record-v3.4':'v3.4','reading-record-v3.3':'v3.3','reading-record-v3.2':'v3.2','reading-record-v3.1':'v3.1'})[record.version]||'v3'} · AI 解读 · 旁注位置由回答注明`:'阅读记录 v3 · 对照试生成，未采用 · AI 解读 · 旁注位置由回答注明'}</small>
   <h2 className="deep-notes-thesis">{record.thesis.title}</h2><p className="deep-notes-lead">{record.thesis.text}</p></header>
  <div className="deep-notes-body">
   <div className="deep-notes-text reader-document" ref={textRef}>
    {record.sections.map(s=><section key={s.id} data-v3-section={s.id} data-reading-section={s.heading} className={'deep-notes-section'+(active&&rows.find(r=>r.qid===active)?.section===s.id?' is-active':'')}>
     <h3><span className="deep-notes-num">{record.sections.indexOf(s)+1} / {record.sections.length}</span>{s.heading}</h3>{s.paragraphs.map((p,i)=><p key={i}>{p.text}</p>)}</section>)}
    {record.boundary&&<section className="deep-notes-section" data-reading-section="边界"><h3>这篇没有证明什么</h3><p>{record.boundary}</p></section>}
    {onSolution&&record.solutions?.length>0&&<p className="deep-notes-solutions-end"><button type="button" className="lg-link" onClick={()=>onSolution(0)}>作者给出的解法 {record.solutions.length} 条 →</button></p>}
   </div>
   <aside className="deep-notes-col" ref={colRef} aria-label="这一节回应的问题">
    <small className="src-notes-head">这一节回应的问题</small>
    {placed.map(r=>r.solutions?<article key={r.qid} ref={el=>{noteRefs.current[r.qid]=el}} className="src-note deep-note deep-note-solution" data-v3-solutions={r.section}>
     <small className="src-note-kind">这一节引出的解法</small>
     {r.solutions.map(c=><button key={c.index} type="button" className="lg-link deep-note-map" onClick={()=>onSolution(c.index)}>{solutionName(c)} →</button>)}
    </article>:<article key={r.qid} ref={el=>{noteRefs.current[r.qid]=el}} className={'src-note deep-note'+(active===r.qid?' is-active':'')} data-v3-note={r.qid} data-v3-note-section={r.section} onMouseEnter={()=>setActive(r.qid)} onMouseLeave={()=>setActive(null)}>
     <small className="src-note-kind">{r.kind}{r.also.length>0&&<span title={r.also.map(heading).join('；')}>{` · 也依据另 ${r.also.length} 节`}</span>}</small>
     {onNet&&netTagsFor?.(r.qid,r.text).map(t=><button key={t.mid} type="button" className="net-tag" title="在网里打开这个问题" onClick={()=>onNet(t.mid)}>在网里 · 「{t.name}」的{t.role||'实例'}</button>)}
     <h4 className="src-note-q"><button type="button" aria-expanded={open===r.qid} onClick={()=>setOpen(open===r.qid?null:r.qid)}>{r.text}</button></h4>
     {open===r.qid?<div className="deep-note-answer"><p>{r.answer.text}</p>{r.answer.quote&&<blockquote>{r.answer.quote.quote}</blockquote>}{r.answer.alternative&&<p><b>另一种解释：</b>{r.answer.alternative}</p>}{r.answer.reversal&&<p><b>什么会推翻它：</b>{r.answer.reversal}</p>}</div>:<p className="src-note-why">{r.first}</p>}
     {onMap?.(r.qid)&&<button type="button" className="lg-link deep-note-map" onClick={onMap(r.qid)}>在问题地图中看它连到哪里 →</button>}
    </article>)}
   </aside>
  </div>
  {unplaced.length>0&&<p className="trio-note">没有注明依据哪一节的问题：{unplaced.map(r=>r.text).join('；')}</p>}
 </section>;
}
