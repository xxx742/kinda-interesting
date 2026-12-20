import React,{useEffect,useMemo,useRef,useState} from 'react';
import * as pdfjs from 'pdfjs-dist/build/pdf.min.mjs';
import workerUrl from 'pdfjs-dist/build/pdf.worker.min.mjs?url';
import 'pdfjs-dist/web/pdf_viewer.css';
import {groupLists} from './library.js';

// D4 option C (user choice 2026-11-05): the original page and the structured text side by side. Either side can be
// hidden. The two follow each other by page: turning the page scrolls the text to that page; reading into a new page
// turns the original. A paragraph click highlights its words on the page. pdf.js 6.5.438, Apache-2.0.
pdfjs.GlobalWorkerOptions.workerSrc=workerUrl;
const MODES=[['both','原页与文本'],['page','只看原页'],['text','只看文本']];
const norm=s=>s.normalize('NFKD').toLowerCase().replace(/[^a-z0-9㐀-鿿]/g,'');
export const readable=t=>t.replace(/^([A-Z]) (?=[a-z])/,'$1').replace(/^“([A-Z]) (?=[a-z])/,'“$1');

/** Text-layer item ranges of a paragraph on its pages, by normalised text (Poppler and pdf.js differ in spacing). */
export function locate(text,pages){
 const target=norm(readable(text));if(!target)return null;
 let flat='';const owners=[];
 for(const p of pages)p.items.forEach((s,i)=>{const n=norm(s);flat+=n;for(let k=0;k<n.length;k++)owners.push([p.number,i])});
 let at=flat.indexOf(target),len=target.length;
 if(at<0){const head=target.slice(0,60);at=flat.indexOf(head);len=head.length;if(at<0)return null}
 const out={};for(const[page,i]of owners.slice(at,at+len)){out[page]??={page,first:i,last:i};out[page].last=i}
 return Object.values(out);
}

// The reader is a fixed-height frame filling the reading area: original page and text side by side, a draggable divider,
// the page fitted to its column's width; each side scrolls inside.
function storedSplit(){try{return Math.min(.7,Math.max(.3,+localStorage.getItem('pi-pdf-split')||.55))}catch{return .55}}
function storedMode(){try{return localStorage.getItem('pi-pdf-mode')||'both'}catch{return 'both'}}

export default function PdfReader({item,onVerify=null,startPage=null,onLeave=null,notes=null,Note=null,toolbarExtra=null}){
 const paras=useMemo(()=>item.evidence.filter(e=>e.kind==='text').map(e=>({id:e.id,page:e.locator.page,page_end:e.locator.page_end||e.locator.page,text:item.content.text.slice(e.locator.start,e.locator.end)})),[item._revision]);
 const first=paras[0]?.page||1,last=Math.max(...paras.map(p=>p.page_end||p.page),first);
 const[mode,setModeState]=useState(storedMode),[page,setPage]=useState(first),[doc,setDoc]=useState(null),[error,setError]=useState(''),[active,setActive]=useState(null);
 const frame='reader-v2',[split,setSplit]=useState(storedSplit),[size,setSize]=useState(0);
 const root=useRef(null),pageCol=useRef(null);
 // The frame takes the reading area's full height; the page re-renders when its column changes size.
 useEffect(()=>{if(!frame||!root.current)return;const el=root.current,scroller=el.closest('.reading-scroll');
  // book-v2: the page itself never scrolls; the frame fills what is left below anything above it.
  const fit=()=>{if(!scroller)return;const pad=parseFloat(getComputedStyle(scroller).paddingBottom)||0;el.style.height=Math.max(420,scroller.getBoundingClientRect().bottom-pad-el.getBoundingClientRect().top)+'px'};
  if(scroller)scroller.scrollTop=0;fit();
  addEventListener('resize',fit);return()=>{removeEventListener('resize',fit);el.style.height=''}},[frame]);
 useEffect(()=>{if(!pageCol.current)return;const o=new ResizeObserver(([e])=>setSize(Math.round(e.contentRect.width)*10000+Math.round(e.contentRect.height)));o.observe(pageCol.current);return()=>o.disconnect()},[mode,frame]);
 const box=useRef(null),textCol=useRef(null),layer=useRef(null),cache=useRef(new Map()),steering=useRef(0);
 const setMode=m=>{setModeState(m);try{localStorage.setItem('pi-pdf-mode',m)}catch{}};
 useEffect(()=>{let gone=false;setError('');const task=pdfjs.getDocument({url:'/api/book-pdf/'+item.book.edition_sha256,isEvalSupported:false});
  task.promise.then(d=>{if(!gone)setDoc(d)},e=>{if(!gone)setError('原始 PDF 无法打开：'+e.message)});return()=>{gone=true;task.destroy()}},[item.book.edition_sha256]);
 // Opening at a given page (e.g. arriving from the previous chapter's last page) also moves the text there.
 useEffect(()=>{setActive(null);const n=startPage&&startPage>=first&&startPage<=last?startPage:first;setPage(n);if(n===first)return;
  // The new chapter's frame gets its height after this effect; scroll again once it has settled.
  requestAnimationFrame(()=>turn(n));const later=setTimeout(()=>turn(n),350);return()=>clearTimeout(later)},[item._key,startPage]);
 async function items(n){if(!cache.current.has(n)){const p=await doc.getPage(n),tc=await p.getTextContent();cache.current.set(n,{number:n,page:p,tc,items:tc.items.map(i=>i.str||'')})}return cache.current.get(n)}
 // Render the current page and its text layer whenever the page (or the visible side) changes.
 useEffect(()=>{if(!doc||mode==='text'||!box.current)return;let gone=false;(async()=>{
  const {page:p,tc}=await items(page);if(gone)return;const width=box.current.clientWidth||620,base=p.getViewport({scale:1});
  const v=p.getViewport({scale:Math.min(2.4,width/base.width)});
  const holder=document.createElement('div');holder.className='pdf-pagebox';holder.style.width=v.width+'px';holder.style.height=v.height+'px';
  const c=document.createElement('canvas');c.width=Math.floor(v.width*devicePixelRatio);c.height=Math.floor(v.height*devicePixelRatio);c.style.width=v.width+'px';c.style.height=v.height+'px';holder.append(c);
  const tl=document.createElement('div');tl.className='textLayer';tl.style.setProperty('--scale-factor',v.scale);tl.style.setProperty('--total-scale-factor',v.scale);holder.append(tl);
  box.current.replaceChildren(holder);
  await p.render({canvasContext:c.getContext('2d'),viewport:v,canvas:c,transform:devicePixelRatio!==1?[devicePixelRatio,0,0,devicePixelRatio,0,0]:null}).promise;
  const t=new pdfjs.TextLayer({textContentSource:tc,container:tl,viewport:v});await t.render();if(gone)return;layer.current={page,t};mark(active);
 })().catch(e=>setError('原页渲染失败：'+e.message));return()=>{gone=true}},[doc,page,mode,frame,size]);
 async function mark(p){const l=layer.current;if(!l)return;l.t.textDivs.forEach(d=>d.classList.remove('pdf-hit'));if(!p||!doc)return;
  const pages=[];for(let n=p.page;n<=p.page_end;n++)pages.push(await items(n));
  for(const r of locate(p.text,pages)||[])if(r.page===l.page)for(let i=r.first;i<=r.last;i++)l.t.textDivs[i]?.classList.add('pdf-hit')}
 // Text → page: the paragraph at the top of the text column sets the page. Scroll events from whichever ancestor
 // scrolls are caught in the capture phase.
 const pageRef=useRef(page);pageRef.current=page;
 useEffect(()=>{if(mode==='page'||!textCol.current)return;const col=textCol.current;let frame=0;
  const onScroll=()=>{cancelAnimationFrame(frame);frame=requestAnimationFrame(()=>{if(Date.now()<steering.current)return;
   // Reading starts just below the sticky toolbar; the first paragraph still visible there is the one being read.
   const bar=col.closest('.pdf-reader')?.querySelector('.pdf-toolbar');const top=Math.max(col.getBoundingClientRect().top,bar?bar.getBoundingClientRect().bottom:0)+8;
   const el=[...col.querySelectorAll('[data-page]')].find(e=>e.getBoundingClientRect().bottom>top+8);
   if(el&&+el.dataset.page!==pageRef.current)setPage(+el.dataset.page)})};
  document.addEventListener('scroll',onScroll,{capture:true,passive:true});return()=>{cancelAnimationFrame(frame);document.removeEventListener('scroll',onScroll,{capture:true})}},[mode]);
 // Page → text: turning the page scrolls the text to the first paragraph on that page.
 function turn(n){if(n<1||(doc&&n>doc.numPages))return;
  // A page outside this chapter belongs to another one: the book moves there, original and text together.
  if((n<first||n>last)&&onLeave){onLeave(n);return}
  steering.current=Date.now()+600;setPage(n);
  const el=textCol.current?.querySelector(`[data-page="${paras.find(p=>p.page>=n)?.page??n}"]`);if(!el)return;
  if(frame){const col=textCol.current;col.scrollTop+=el.getBoundingClientRect().top-col.getBoundingClientRect().top-8;return}
  const bar=el.closest('.pdf-reader')?.querySelector('.pdf-toolbar');el.style.scrollMarginTop=((bar?.offsetHeight||0)+12)+'px';el.scrollIntoView({block:'start'})}
 // Dragging the divider sets the page/text split (30–70%), remembered.
 function drag(e){const cols=e.currentTarget.parentElement,r=cols.getBoundingClientRect();e.preventDefault();
  const move=ev=>{const v=Math.min(.7,Math.max(.3,(ev.clientX-r.left)/r.width));setSplit(v);try{localStorage.setItem('pi-pdf-split',v)}catch{}};
  const up=()=>{removeEventListener('pointermove',move);removeEventListener('pointerup',up)};addEventListener('pointermove',move);addEventListener('pointerup',up)}
 function choose(p){setActive(p);if(p.page!==page){steering.current=Date.now()+600;setPage(p.page)}else mark(p)}
 useEffect(()=>{mark(active)},[active]);
 const noteOf=ids=>notes?.by?ids.flatMap(i=>notes.by[i]||[]):[];
 const seen=new Set();const firstOnPage=n=>{if(seen.has(n))return false;seen.add(n);return true};
 const noteBox=ids=>{const ns=noteOf(ids);return Note&&ns.length>0?<div className="bk-notes">{ns.map((n,i)=><Note key={i} note={n}/>)}</div>:null};
 const para=(p,Tag,text)=><Tag key={p.id} id={'original-'+p.id} data-page={p.page} className={(active?.id===p.id?'is-active':'')+(notes?' has-notes':'')} onClick={()=>choose(p)}><div className="bk-para"><div><p>{text}</p>{notes?(firstOnPage(p.page)&&<small className="bk-pgmark">第 {p.page} 页</small>):<small>{p.id} · 原书第 {p.page}{p.page_end!==p.page?'–'+p.page_end:''} 页{onVerify&&<> · <button className="text-button" onClick={e=>{e.stopPropagation();onVerify(p.id)}}>核对引文</button></>}</small>}</div>{noteBox([p.id])}</div></Tag>;
 return <section ref={root} className={'pdf-reader mode-'+mode+(frame?' is-frame '+frame:'')} aria-label="PDF 阅读">
  <div className="pdf-toolbar" role="toolbar" aria-label="阅读视图"><span role="group" aria-label="显示">{MODES.map(([m,l])=><button key={m} aria-pressed={mode===m} onClick={()=>setMode(m)}>{l}</button>)}</span>
   {mode!=='text'&&<span className="pdf-pager"><button onClick={()=>turn(page-1)} disabled={page<=1} aria-label="上一页">‹</button><span>原书第 {page} 页{doc?` / ${doc.numPages}`:''}</span><button onClick={()=>turn(page+1)} disabled={doc&&page>=doc.numPages} aria-label="下一页">›</button></span>}
   {!toolbarExtra&&<small>本章第 {first}–{last} 页 · 原页与文本按页联动</small>}{toolbarExtra&&<span className="pdf-toolbar-dots">{toolbarExtra}</span>}</div>
  {error&&<p role="alert">{error}</p>}
  <div className="pdf-columns" style={mode==='both'?{gridTemplateColumns:`minmax(0,${split}fr) 8px minmax(0,${1-split}fr)`}:undefined}>
   {mode!=='text'&&<div ref={pageCol} className="pdf-page-column"><div ref={box} className="pdf-page-host">{!doc&&!error&&<p role="status">正在打开原始 PDF…</p>}</div></div>}
   {mode==='both'&&<div className="pdf-divider" role="separator" aria-orientation="vertical" aria-label="拖动调整原页与文本宽度" onPointerDown={drag}/>}
   {mode!=='page'&&<div ref={textCol} className="pdf-text-column prose reader-document">{notes&&notes.by===null&&notes.body&&<p className="bk-unread" role="status">{notes.empty}。读透之后，这一章的点会钉在它们所在的页上。</p>}{groupLists(paras).map(g=>g.list?<section key={g.id} id={'original-'+g.id} data-page={g.page} className={'pdf-list-block'+(active?.id===g.id?' is-active':'')} onClick={()=>choose(g)}>{g.lead&&<p>{readable(g.lead)}</p>}<ul className="pdf-list">{g.items.map((t,i)=><li key={i}>{t}</li>)}</ul>{notes?(firstOnPage(g.page)&&<small className="bk-pgmark">第 {g.page} 页</small>):<small>{g.ids[0]}{g.ids.length>1?'–'+g.ids.at(-1).split('-')[1]:''} · 原书第 {g.page}{g.page_end!==g.page?'–'+g.page_end:''} 页 · 列表按项目符号重排显示{onVerify&&<> · <button className="text-button" onClick={e=>{e.stopPropagation();onVerify(g.ids[0])}}>核对引文</button></>}</small>}{noteBox(g.ids)}</section>:para(g,'section',readable(g.text)))}</div>}
  </div>
 </section>;
}
