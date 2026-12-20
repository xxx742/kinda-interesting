// R1 U-2 (2026-11-16): the original is never changed. A one-line hint says how many questions the source's atlas record
// holds; "显示问题旁注" turns the page into two columns — the original on the left, and on the right each
// question level with the words it was drawn from, with why it was drawn there. Quotes are marked through the CSS
// Custom Highlight API, so the original's DOM is never touched; collapsing removes both the marks and the column.
import React,{useState,useEffect,useLayoutEffect,useRef,useMemo} from 'react';
import {locateSpans,stackNotes,noteQuestions,quotesInOriginal} from './annotate.js';

const SKIP='button,small,summary,details:not([open]),audio,.transcript-meta,.original-segments,.media-boundary,.reader-limit,.podcast-info,.src-notes-col';
const HL='atlas-quote',HL_ACTIVE='atlas-quote-active';
const canHighlight=()=>typeof CSS!=='undefined'&&!!CSS.highlights&&typeof Highlight!=='undefined';

function textNodes(root){
 const out=[],walk=document.createTreeWalker(root,NodeFilter.SHOW_TEXT,{acceptNode:n=>n.parentElement?.closest(SKIP)||!n.data.trim()?NodeFilter.FILTER_REJECT:NodeFilter.FILTER_ACCEPT});
 let n;while((n=walk.nextNode()))out.push(n);return out;
}

// R1d: no bar above the original. The toggle is a rail at the right of the original, in the column the notes use: collapsed it is
// a narrow sticky item ("问题旁注 N ▸" and the map link); expanded, the sticky header of the notes column holds the collapse,
// the stepper and the map link. A page that cannot carry the notes (a podcast's publisher notes without quotes, a book chapter)
// shows only the links: the map, and a pointer to the page that can.
export function NotesHint({onOpenMap,pointer=null}){
 return <div className="src-notes-links" role="region" aria-label="问题旁注">
  {pointer&&<button type="button" className="lg-link" onClick={pointer}>问题旁注在「完整转录」里 →</button>}
  <button type="button" className="lg-link src-notes-map" onClick={()=>onOpenMap(null)}>去问题地图 →</button>
 </div>;
}

export default function SourceNotes({atlas,ladder,open,onToggle,onOpenMap,focus,note='',shown=false,children}){
 const textRef=useRef(null),colRef=useRef(null),noteRefs=useRef({});
 const [found,setFound]=useState({rows:[],missing:[]}),[active,setActive]=useState(-1);
 const questions=useMemo(()=>noteQuestions(atlas,ladder,shown).filter(q=>!shown||q.quote),[atlas,ladder,shown]);
 const annotate=open&&(shown||quotesInOriginal(ladder));
 const ranges=useRef({});

 // Find each quote in the rendered original, mark it, and record how far down the text it starts.
 useLayoutEffect(()=>{
  if(!annotate||!textRef.current)return;
  let frame=0;const root=textRef.current;
  // A quote may sit in a folded part of the original (a podcast's full shownotes): open that fold so the note can sit beside it.
  const squash=t=>(t||'').replace(/\s/g,'');
  for(const d of root.querySelectorAll('details:not([open])'))if(questions.some(q=>q.quote&&squash(d.textContent).includes(squash(q.quote))))d.open=true;
  const measure=()=>{
   const nodes=textNodes(root),texts=nodes.map(n=>n.data),base=root.getBoundingClientRect().top,rows=[],missing=[],all=[];ranges.current={};
   for(const q of questions){
    const spans=q.quote&&locateSpans(texts,q.quote);
    if(!spans){missing.push(q);continue}
    const rs=spans.map(([i,from,to])=>{const r=document.createRange();r.setStart(nodes[i],from);r.setEnd(nodes[i],to);return r});
    ranges.current[q.qid]=rs;all.push(...rs);
    rows.push({...q,top:rs[0].getBoundingClientRect().top-base});
   }
   rows.sort((a,b)=>a.top-b.top);
   if(canHighlight())CSS.highlights.set(HL,new Highlight(...all));
   setFound(prev=>JSON.stringify(prev.rows.map(r=>[r.qid,Math.round(r.top)]))===JSON.stringify(rows.map(r=>[r.qid,Math.round(r.top)]))&&prev.missing.length===missing.length?prev:{rows,missing});
  };
  const later=()=>{cancelAnimationFrame(frame);frame=requestAnimationFrame(measure)};
  measure();
  const mo=new MutationObserver(later);mo.observe(root,{childList:true,subtree:true,characterData:true});
  const ro=new ResizeObserver(later);ro.observe(root);
  return ()=>{cancelAnimationFrame(frame);mo.disconnect();ro.disconnect();if(canHighlight()){CSS.highlights.delete(HL);CSS.highlights.delete(HL_ACTIVE)}ranges.current={}};
 },[annotate,questions]);

 // Place each note level with its quote, pushing a note down only as far as the one above needs.
 useLayoutEffect(()=>{
  if(!annotate||!colRef.current)return;
  const placed=stackNotes(found.rows.map(r=>({qid:r.qid,top:r.top,height:noteRefs.current[r.qid]?.offsetHeight||0})));
  let bottom=0;
  for(const p of placed){const el=noteRefs.current[p.qid];if(el){el.style.top=p.top+'px';bottom=p.top+p.height}}
  const miss=colRef.current.querySelector('.src-notes-missing');
  if(miss){miss.style.top=(placed.length?bottom+24:0)+'px';bottom+=24+miss.offsetHeight}
  colRef.current.style.minHeight=bottom+'px';
 },[annotate,found]);

 useEffect(()=>{setActive(-1)},[open,ladder?.key]);
 useEffect(()=>{
  if(!canHighlight())return;
  const q=found.rows[active];
  if(q&&ranges.current[q.qid])CSS.highlights.set(HL_ACTIVE,new Highlight(...ranges.current[q.qid]));else CSS.highlights.delete(HL_ACTIVE);
 },[active,found]);

 // Arriving from the map's "在原文中定位": select that question's note once it has been placed.
 const focused=useRef(null);
 useEffect(()=>{if(!annotate||!focus||focused.current===focus.n)return;const i=found.rows.findIndex(r=>r.qid===focus.qid);if(i<0)return;focused.current=focus.n;setActive(i);
  requestAnimationFrame(()=>noteRefs.current[focus.qid]?.scrollIntoView({block:'center'}))},[annotate,focus,found]);
 function go(d){const n=found.rows.length;if(!n)return;const next=active<0?(d>0?0:n-1):(active+d+n)%n;setActive(next);
  noteRefs.current[found.rows[next].qid]?.scrollIntoView({block:'center',behavior:'smooth'})}

 const total=(ladder.up?.length||0)+(ladder.down?.length||0);
 const step=annotate?{total:found.rows.length,at:active,go}:null;
 return <div className={'src-notes'+(annotate?' is-open':'')}>
  {note&&<small className="src-notes-note">{note}</small>}
  <div className="src-notes-body">
   <div className="src-notes-text" ref={textRef}>{children}</div>
   {!annotate&&<nav className="src-notes-rail" aria-label="问题旁注"><div className="src-notes-rail-in">
    {(shown||quotesInOriginal(ladder))&&<button type="button" className="src-notes-toggle" aria-expanded="false" onClick={()=>onToggle(true)}>问题旁注 {total} ▸</button>}
    <button type="button" className="lg-link src-notes-map" onClick={()=>onOpenMap(null)}>去问题地图 →</button>
   </div></nav>}
   {annotate&&<aside className="src-notes-col" aria-label="从这一段得出的问题">
    {/* U1: label and stepper stay at the top of the column while the page scrolls; the notes below sit in their own field, so their offsets still start level with the text. */}
    <div className="src-notes-bar"><span className="src-notes-row"><small className="src-notes-head">从这一段得出的问题 · AI 解读</small><button type="button" className="lg-link src-notes-map" onClick={()=>onOpenMap(null)}>去问题地图 →</button></span><span className="src-notes-row src-notes-ctrl"><button type="button" className="src-notes-toggle" aria-expanded="true" onClick={()=>onToggle(false)}>收起 ◂</button>{step&&step.total>0&&<span className="src-notes-step"><button type="button" onClick={()=>step.go(-1)} aria-label="上一处">↑ 上一处</button><button type="button" onClick={()=>step.go(1)} aria-label="下一处">下一处 ↓</button><small>{step.at>=0?step.at+1:'–'} / {step.total}</small></span>}</span></div>
    <div className="src-notes-field" ref={colRef}>
    {found.rows.map((r,i)=><article key={r.qid} ref={el=>{noteRefs.current[r.qid]=el}} className={'src-note'+(i===active?' is-active':'')} data-q={r.qid} onMouseEnter={()=>setActive(i)}>
     <small className="src-note-kind">{r.kind}</small>
     <h4 className="src-note-q"><button type="button" onClick={()=>onOpenMap(r)}>{r.text}</button></h4>
     {r.why&&<p className="src-note-why"><span>为什么从这里得出：</span>{r.why}</p>}
    </article>)}
    {found.missing.length>0&&<div className="src-notes-missing"><small>没有在这里的文字中找到所依据原话的问题</small>{found.missing.map(r=><p key={r.qid}><button type="button" className="lg-link" onClick={()=>onOpenMap(r)}>{r.text}</button></p>)}</div>}
    </div>
   </aside>}
  </div>
 </div>;
}
