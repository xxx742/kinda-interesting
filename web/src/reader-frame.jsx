import React,{useEffect,useLayoutEffect,useRef,useState} from 'react';
import {SectionDivider} from './workspace-shell.jsx';

// These are rendered-section IDs, never canonical evidence or knowledge identities. They are unique for the page's
// life: React reuses nodes across versions, so a position-based ID could collide with one a reused node still carries.
let sectionSeq=0;
const sectionId=e=>e.id||=('reader-section-'+(++sectionSeq));
/** One shared 回到顶部 button for every Reader tab: shown after more than one screen of scrolling, smooth-scrolls the Reader's own scroller. */
function BackToTop({scroller,identity}){
 const [show,setShow]=useState(false);
 useEffect(()=>{
  const sc=scroller.current;if(!sc)return;
  setShow(false);
  let frame=0;const upd=()=>{cancelAnimationFrame(frame);frame=requestAnimationFrame(()=>setShow(sc.scrollTop>sc.clientHeight))};
  sc.addEventListener('scroll',upd,{passive:true});
  return()=>{cancelAnimationFrame(frame);sc.removeEventListener('scroll',upd)};
 },[scroller,identity]);
 if(!show)return null;
 const go=()=>{const sc=scroller.current;if(!sc)return;sc.scrollTo({top:0,behavior:'smooth'});sc.focus({preventScroll:true})};
 return <button type="button" className="rv-to-top" onClick={go} aria-label="回到顶部">↑ 回到顶部</button>;
}
export default function ReaderFrame({identity,children,aside=null,sections=true}) {
 const scroller=useRef(null),clicked=useRef(null);
 const [entries,setEntries]=useState([]),[current,setCurrent]=useState('');
 useLayoutEffect(()=>{
  const sc=scroller.current;
  if(!sc)return;
  sc.scrollTop=0;
  clicked.current=null;
  let frame,signature='',targets=[];
  function collect() {
   const declared=[...sc.querySelectorAll('[data-toc]')];
   if(declared.length){
    // A collapsed disclosure is listed only once it is open; its own summary counts as inside it.
    const visible=e=>{const box=e.tagName==='SUMMARY'?e.parentElement:e;return !box.closest('details:not([open])')&&!(e.tagName==='SUMMARY'&&!box.open)};
    targets=declared.filter(e=>e.textContent.trim()&&!e.closest('[hidden]')&&visible(e)).slice(0,40);
    const next=targets.map(e=>{sectionId(e);return {id:e.id,label:e.dataset.tocLabel||e.textContent.trim(),level:Number(e.dataset.toc)||1}});
    const nextSignature=JSON.stringify(next);
    // Re-derive the current section from scroll position: expanding a detail must not reset it.
    if(nextSignature!==signature){signature=nextSignature;setEntries(next);spy()}
    return;
   }
   const depths=[...sc.querySelectorAll('[data-reading-section]')];
   // Only the top-level reading sections: sub-arguments such as individual critique points stay in the body.
   const nodes=depths.length
    ? depths
    : [...sc.querySelectorAll('.reader-primary .reader-document h2,.reader-primary .reader-document h3,.reader-primary .framework-connections>h3')];
   targets=[...new Set(nodes)].filter(e=>e.textContent.trim()&&!e.closest('details')&&!e.closest('[hidden]')).slice(0,18);
   const next=targets.map(e=>{
    sectionId(e);
    return {id:e.id,label:e.dataset.readingSection||e.textContent.trim()};
   });
   const nextSignature=JSON.stringify(next);
   if(nextSignature!==signature) {
    signature=nextSignature;
    setEntries(next);
    spy();
   }
  }
  function spy() {
   // A clicked entry stays current until the reader scrolls: a short last section can never reach the top line.
   if(clicked.current&&targets.some(e=>e.id===clicked.current))return;
   const top=sc.getBoundingClientRect().top+65;
   let id=targets[0]?.id;
   for(const e of targets)if(e.getBoundingClientRect().top<=top)id=e.id;
   if(sc.scrollHeight-sc.clientHeight-sc.scrollTop<3)id=targets.at(-1)?.id;
   if(id)setCurrent(id);
  }
  collect();
  const observer=new MutationObserver(()=>{
   cancelAnimationFrame(frame);
   frame=requestAnimationFrame(collect);
  });
  observer.observe(sc,{childList:true,subtree:true,attributes:true,attributeFilter:['open']});
  const release=()=>{clicked.current=null};
  const inputs=['wheel','touchmove','keydown','pointerdown'];
  sc.addEventListener('scroll',spy,{passive:true});
  for(const name of inputs)sc.addEventListener(name,release,{passive:true});
  return()=>{observer.disconnect();cancelAnimationFrame(frame);sc.removeEventListener('scroll',spy);for(const name of inputs)sc.removeEventListener(name,release)};
 },[identity]);
 function jump(id) {
  const sc=scroller.current,target=document.getElementById(id);
  if(!sc||!target)return;
  if(target.tagName==='SUMMARY'&&target.parentElement)target.parentElement.open=true;
  clicked.current=id;
  sc.scrollTop+=target.getBoundingClientRect().top-sc.getBoundingClientRect().top-24;
  setCurrent(id);
 }
 // `sections` false: a page with its own side panel (Connections) gets no page outline (11-10).
 const toc=sections&&entries.length>1;
 // `aside` is reader-owned context shown above the page outline (e.g. a book's chapters); as a function it receives the
 // outline and places it itself (books nest it under the open chapter).
 const outline=toc&&<nav className="reader-toc" aria-label="页内章节"><small>本页阅读</small>{entries.map((entry,n)=><button key={entry.id} className={entry.level?'toc-level-'+entry.level:undefined} aria-current={current===entry.id?'location':undefined} onClick={()=>jump(entry.id)} onKeyDown={event=>{
   let next;
   if(['ArrowDown','ArrowRight'].includes(event.key))next=(n+1)%entries.length;
   else if(['ArrowUp','ArrowLeft'].includes(event.key))next=(n+entries.length-1)%entries.length;
   else if(event.key==='Home')next=0;
   else if(event.key==='End')next=entries.length-1;
   else return;
   event.preventDefault();
   event.currentTarget.parentElement.querySelectorAll('button')[next].focus();
   jump(entries[next].id);
  }}>{entry.label}</button>)}</nav>;
 return <div className={'reader-body-layout '+(toc||aside?'has-sections':'')}>
  <div className="reading-scroll" ref={scroller} tabIndex={0} aria-label="正文滚动区">{children}</div>
  <BackToTop scroller={scroller} identity={identity}/>
  {(toc||aside)&&<SectionDivider/>}
  {(toc||aside)&&<div className="reader-section-nav">{typeof aside==='function'?aside(outline):<>{aside}{outline}</>}</div>}
 </div>;
}
