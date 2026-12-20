import {looseWord} from './viz-data.js';
import React,{useEffect,useMemo,useRef,useState} from 'react';
import './book-page.css';
import {useJSON} from './youdianyisi.jsx';
import {PositionTag,TypeTag,DocBlock} from './viz.jsx';
import {DutouView} from './reader-viz.jsx';
import {pointRows,usableRecord,recordModel,questionNodes} from './reader-viz.js';
import {BookChapter} from './book.jsx';

// 12-09 · the book page, built to research/dec09-book-proto (plan A): one header, three tabs 速览 / 原文 / 读透, one chapter strip under the tabs on all three.
// Opening and switching only read stored files (GET). The one thing here that calls a model is the 读透 start card's button (POST /api/book-chapter), and only when the user presses it.

const wan=n=>(Math.round(n/1000)/10).toFixed(1);
export function chapterLabel(title){
 const t=String(title||'');let m=/^(\d+)\b/.exec(t);if(m)return m[1];
 if(/^introduction/i.test(t))return '引';if(/^(prologue|preface|foreword)/i.test(t))return '序';
 m=/^chapter\s+([ivxlc]+)\b/i.exec(t);if(m)return m[1].toUpperCase();
 if(/^(epilogue|conclusion|afterword)/i.test(t))return '结';return '·';
}
const stripIds=t=>String(t||'').replace(/\s*[（(]\s*pg\d{3}-\d{3}(?:[、，,;；]\s*pg\d{3}-\d{3})*\s*[）)]/g,'');
const pageOfId=id=>{const m=/^pg0*(\d+)-/.exec(String(id||''));return m?+m[1]:0};
const pagesText=r=>r.pages?.[0]?'第 '+r.pages[0]+(r.pages[1]&&r.pages[1]!==r.pages[0]?'–'+r.pages[1]:'')+' 页':r.paragraphs+' 段';

const chName=title=>{const l=chapterLabel(title);return /^\d+$/.test(l)?'第 '+l+' 章':l==='序'?'序':l==='引'?'引言':l==='结'?'结语':String(title||'')};
const stateText=r=>!r.body?'非正文 · 不读透':r.read?'已读透 · '+r.points+' 个点':r.running?'读透中…':'未读透 · 约 '+wan(r.estimate?.total||0)+' 万 Token';
const firstClause=h=>String(h||'').split(/[，,：:；;]/)[0].trim();

// ---------- scroll helpers shared by the two contents columns ----------
/** Which of `keys` is current while the reader scrolls: the last one whose top has passed the top of the reading area; the last key once the bottom is reached. */
function useSpy(rootRef,keys,resolve){
 const [cur,setCur]=useState(keys[0]);const sig=keys.join('|');
 useEffect(()=>{const root=rootRef.current?.closest('.reading-scroll');if(!root)return;
  const calc=()=>{const top=root.getBoundingClientRect().top+48;let c=keys[0];for(const k of keys){const e=resolve(k);if(e&&e.getBoundingClientRect().top<=top)c=k}
   if(root.scrollHeight>root.clientHeight+4&&root.scrollTop+root.clientHeight>=root.scrollHeight-2)c=keys[keys.length-1];setCur(c)};
  calc();root.addEventListener('scroll',calc,{passive:true});window.addEventListener('resize',calc);
  return()=>{root.removeEventListener('scroll',calc);window.removeEventListener('resize',calc)}},[sig]);
 return [cur,setCur];
}
function scrollToEl(rootRef,el){
 const root=rootRef.current?.closest('.reading-scroll');if(!root||!el)return;
 const d=el.getBoundingClientRect().top-root.getBoundingClientRect().top-14;
 root.scrollTo({top:root.scrollTop+d,behavior:window.matchMedia&&window.matchMedia('(prefers-reduced-motion: reduce)').matches?'auto':'smooth'});
}
/** The right-hand 本页阅读 / 本章读透 column: sticky, the current block marked. items: {key,label,n?,meta?} or {grp}. */
function Toc({label,items,cur,onGo,cls=''}){
 return <nav className={'bk-toc '+cls} aria-label={label}><div className="bk-toc-h">{label}</div>
  {items.map(it=>it.grp?<div key={'g'+it.grp} className="bk-toc-g">{it.grp}</div>
   :<button key={it.key} type="button" className={'bk-toc-a'+(cur===it.key?' is-on':'')} aria-current={cur===it.key?'location':undefined} onClick={()=>onGo(it.key)}>{it.n!=null&&<span className="bk-toc-n">{it.n}</span>}<span className="bk-toc-l">{it.label}</span>{it.meta&&<small>{it.meta}</small>}</button>)}
 </nav>;
}

/** The stored per-chapter facts (size, start-card estimate, 读透 state). Read only. */
export function useBookChapters(edition,deps=[]){
 const {data}=useJSON(edition?'/api/book-chapters/'+edition:null,deps);
 return data;
}
/** The stored whole-book skeleton state (GET only), polled while a generation the user started is running. */
export function useSkeleton(edition,deps=[]){
 const [state,setState]=useState(null),[tick,setTick]=useState(0);
 useEffect(()=>{if(!edition)return;let live=true;fetch('/api/book-skeleton/'+edition,{cache:'no-store'}).then(r=>r.ok?r.json():null).then(v=>{if(live)setState(v)}).catch(()=>{});return()=>{live=false}},[edition,tick,...deps]);
 useEffect(()=>{if(!state?.running_since)return;const t=setInterval(()=>setTick(x=>x+1),5000);return()=>clearInterval(t)},[state?.running_since]);
 return [state,()=>setTick(x=>x+1)];
}
const roleOf=(sk,chapterId,title)=>{
 const c=sk?.record?.status==='SUCCESS'&&sk.record.output.chapters.find(x=>x.chapter_id===chapterId&&x.support==='CITED');
 if(!c)return null;
 const role=c.declared_role.startsWith(title)?c.declared_role.slice(title.length).replace(/^[\s:：，,—-]+/,''):c.declared_role;
 return {role:role.trim(),relation:(c.relation_to_thesis||'').trim()};
};

// ---------- the shared chapter strip (under the tabs, every tab) ----------
export const bodyCount=rows=>({n:(rows||[]).filter(r=>r.body).length,read:(rows||[]).filter(r=>r.body&&r.read).length});
export function BookBand({rows,current,onOpen}){
 if(!rows?.length)return null;
 const w=r=>Math.max(r.chars||0,1500);
 return <div className="bk-band" role="group" aria-label="全书章节">
  <div className="bk-band-meta">
   <BookReadCount rows={rows}/>
   <div className="bk-key" aria-hidden="true"><span><i/>未读透</span><span><i className="is-done"/>已读透</span><span><i className="is-nb"/>非正文</span></div>
  </div>
  <div className="bk-strip-wrap">
   <div className="bk-strip" role="list">{rows.map((r,i)=>{const cur=r.item===current,state=stateText(r);
    return <button key={r.item} type="button" role="listitem" className={'bk-cell'+(r.body?'':' is-nb')+(r.read?' is-done':'')+(cur?' is-cur':'')+(i>rows.length/2?' is-r':'')} style={r.body?{flex:w(r)+' 1 0'}:undefined} aria-label={r.title+' · '+state} aria-current={cur?'true':undefined} onClick={()=>onOpen(r)}>
     <span className="bk-tip" role="tooltip"><b>{r.title}</b>{pagesText(r)} · {state}</span></button>})}</div>
   <div className="bk-slab" aria-hidden="true">{rows.map(r=><span key={r.item} className={(r.item===current?'is-cur ':'')+(r.body?'':'is-nb')} style={r.body?{flex:w(r)+' 1 0'}:undefined}>{r.body?chapterLabel(r.title):'·'}</span>)}</div>
  </div>
 </div>;
}
export const BookReadCount=({rows})=>{const c=bodyCount(rows);return c.n?<span className="bk-count">{c.read} / {c.n} 章已读透</span>:null};

// ---------- 速览 ----------
function SkeletonStart({book,state,csrf,reload}){
 const [confirm,setConfirm]=useState(false),[error,setError]=useState('');
 const est=state?.estimate;
 const tokens=est?(['deepseek','api'].includes(est.provider)?est.approx_input_tokens:Math.round(10500+0.26*est.input_characters)):0;
 const start=async()=>{setConfirm(false);setError('');const r=await fetch('/api/book-skeleton',{method:'POST',headers:{'Content-Type':'application/json','X-Workspace-CSRF':csrf},body:JSON.stringify({edition:book.edition_sha256,confirmed:true})});const v=await r.json().catch(()=>({}));if(!r.ok)setError(v.error||'未能开始');else reload()};
 return <div className="bk-card bk-skel-card">
  <p className="bk-card-v">还没有全书骨架{tokens?' · 生成约 '+wan(tokens)+' 万 Token':''}</p>
  <p className="bk-card-r">用作者的引言和各章开头结尾提取：核心问题、中心论点、各章在论证中的角色、作者回应的反对意见。1 次调用；更新今日时不会自动生成。</p>
  {state?.running_since?<p role="status" className="bk-card-r">全书骨架生成中…完成后会自动出现在这里。</p>
   :confirm?<div className="skeleton-confirm" role="group" aria-label="确认生成全书骨架"><p>将用 {est.model} 发送作者路标段落 {est.signpost_paragraphs} 段（全书 {est.book_paragraphs} 段，约 {Math.round(tokens/1000)}k 输入 Token），1 次调用。{est.provider==='api'?'按服务商计费。':est.provider==='agy-cli'?'使用 Google AI Pro 额度。':est.provider==='deepseek'?'按 DeepSeek API 用量计费。':'使用 Codex / ChatGPT 额度。'}生成约需几分钟，期间可以继续阅读。</p><button className="bk-go" disabled={!csrf} onClick={start}>确认生成</button><button className="bk-ghost" onClick={()=>setConfirm(false)}>取消</button></div>
   :<button className="bk-ghost" disabled={!csrf||!est} onClick={()=>setConfirm(true)}>生成全书骨架</button>}
  {(error||(!state?.running_since&&state?.last_error))&&<p role="alert" className="bk-card-r">{error||state.last_error}</p>}
 </div>;
}

function NetRow({q,chips,onOpenNet}){
 const [open,setOpen]=useState(false),[cut,setCut]=useState(true),sp=useRef(null);
 // the 展开 link only shows when the one-line question is actually cut
 useEffect(()=>{const e=sp.current;if(!e||open)return;const m=()=>setCut(e.scrollWidth>e.clientWidth+1);m();const ro=typeof ResizeObserver!=='undefined'?new ResizeObserver(m):null;ro?.observe(e);return()=>ro?.disconnect()},[open,q.question]);
 return <div className="bk-nrow"><div className="bk-nm"><button type="button" className="bk-mx-qb" onClick={()=>onOpenNet?.(q.mid)} title="在网里打开这个问题">「{q.name}」</button></div>
  <div className="bk-nbody"><p className={'bk-nq'+(open?'':' is-c1')}><span ref={sp}>{q.question}</span><button type="button" className="bk-lnk" hidden={!open&&!cut} aria-expanded={open} onClick={()=>setOpen(!open)}>{open?'收起':'展开'}</button></p>
   <div className="bk-chips">{chips.map(c=><button key={c.item} type="button" className="bk-chip" title={'在网里打开这个点（《'+c.title+'》）'} onClick={()=>onOpenNet?.(q.mid,c.uid)}>{chName(c.title)} · {c.n}<i>↗</i></button>)}</div></div></div>;
}

export function BookOverview({book,rows,skeleton,reloadSkeleton,net2,csrf,sel,scrollSeq,onSelect,onOpenChapter,onOpenSource,onOpenNet}){
 const rec=skeleton?.record,ok=rec?.status==='SUCCESS',out=ok?rec.output:null,shown=c=>c.support==='CITED';
 const body=useMemo(()=>(rows||[]).filter(r=>r.body),[rows]);
 const [allQ,setAllQ]=useState(false),[allObj,setAllObj]=useState(false),[allNs,setAllNs]=useState(false);
 const first=body[0]?.item,ed=book.edition_sha256;
 useEffect(()=>{setAllQ(false);setAllObj(false);setAllNs(false)},[ed]);
 const qs=out?.central_questions.filter(shown)||[],objs=out?.counterarguments.filter(shown)||[],thesis=out&&shown(out.thesis)?out.thesis:null;
 const nsList=out?out.not_stated:[];
 const hiddenClaims=ok?rec.validation.claims-rec.validation.cited:0;
 const nonBody=(rows||[]).filter(r=>!r.body);
 const cur=sel&&body.some(r=>r.item===sel)?sel:first,curRow=body.find(r=>r.item===cur);
 // the net: this book's points per question (net2.materials), per chapter; only questions that have one are listed
 const items=new Set(body.map(r=>r.item)),byQ={},attBy={};let total=0;
 for(const m of net2?.materials||[])if(m.kind==='point'&&items.has(m.article)){const e=((byQ[m.mid]??={})[m.article]??={n:0,uid:m.uid});e.n++;attBy[m.article]=(attBy[m.article]||0)+1;total++}
 const linked=(net2?.questions||[]).filter(q=>byQ[q.mid]),pts=body.reduce((a,r)=>a+(r.points||0),0),readN=body.filter(r=>r.read).length;
 const rest=(net2?.questions?.length||0)-linked.length;
 // the contents column
 const secs=[...(thesis?[{key:'thesis',label:'中心论点'}]:[]),...(qs.length?[{key:'q',label:'核心问题',meta:qs.length+' 个'}]:[]),{key:'ch',label:'章节',meta:body.length+' 章'},
  ...(objs.length?[{key:'obj',label:'作者回应的反对意见',meta:objs.length+' 条'}]:[]),...(nsList.length?[{key:'ns',label:'骨架没说清的',meta:nsList.length+' 条'}]:[]),
  {key:'net',label:'在网里的位置',meta:linked.length?linked.length+' 个问题':''}];
 const keys=secs.map(x=>x.key),root=useRef(null),el=k=>document.getElementById('bk-s-'+k);
 const [spy,setSpy]=useSpy(root,keys,el);
 const go=k=>{setSpy(k);scrollToEl(root,el(k))};
 useEffect(()=>{if(scrollSeq)scrollToEl(root,el('ch'))},[scrollSeq]);
 return <article className="reader-document bk-page bk-overview" aria-label="速览"><div className="bk-layout">
  <div className="bk-main" ref={root}>
   {ok?<section id="bk-s-thesis"><p className="bk-tagline"><span className="bk-tag is-ai">AI 提取{hiddenClaims?' · '+hiddenClaims+' 条引用未通过核对，已隐藏':''}</span></p>
    {thesis&&<p className="bk-lead">{thesis.statement}</p>}</section>
   :<section id="bk-s-thesis"><p className="bk-tagline"><span className="bk-tag">还没有全书骨架</span></p><SkeletonStart book={book} state={skeleton} csrf={csrf} reload={reloadSkeleton}/></section>}
   {qs.length>0&&<section id="bk-s-q"><h3 className="bk-sec">核心问题<small>{qs.length} 个</small></h3>
    <ol className="bk-qs">{(allQ?qs:qs.slice(0,2)).map((q,i)=><li key={i}><b>问题 {i+1}</b><span>{q.question}</span></li>)}</ol>
    {qs.length>2&&<p className="bk-more">{allQ?'':'另有 '+(qs.length-2)+' 个已收起 · '}<button type="button" className="bk-lnk is-dark" aria-expanded={allQ} onClick={()=>setAllQ(!allQ)}>{allQ?'收起':'展开全部'}</button></p>}</section>}
   <section id="bk-s-ch"><h3 className="bk-sec">章节<small>共 {body.length} 个正文部分 · 左边选章，右边看这一章；点上方章节条的格子也一样</small></h3>
    <div className="bk-md">
     <div className={'bk-mdl'+(body.length<=4?' is-few':'')} role="list">
      {body.map(r=><button key={r.item} type="button" role="listitem" className={'bk-mdi'+(r.item===cur?' is-sel':'')} aria-current={r.item===cur?'true':undefined} onClick={()=>onSelect?.(r.item)}>
       <span className="bk-mdt">{r.title}</span><span className="bk-mdm"><i className={'bk-mk'+(r.read?' is-done':'')}/><span className="bk-nw">{pagesText(r)} ·</span> <span className="bk-nw">{stateText(r)}</span></span></button>)}
      {nonBody.length>0&&<div className="bk-mdi is-nb" role="listitem"><span className="bk-mdt">非正文 {nonBody.length} 部分</span><span className="bk-mdm">{nonBody.map(r=>r.title).join('、')} · 不读透</span></div>}
     </div>
     {curRow&&(()=>{const r=curRow,ro=ok?roleOf(skeleton,r.chapter_id,r.title):null,att=attBy[r.item]||0;
      return <div className="bk-mdd" aria-live="polite"><div className="bk-mdk">{chName(r.title)} · {pagesText(r)}</div><h4>{r.title}</h4>
       <span className="bk-stt"><i className={'bk-mk'+(r.read?' is-done':'')}/>{r.read?<><b>已读透</b> · {r.points} 个点</>:r.running?<b>读透中…</b>:<><b>未读透</b> · 约 {wan(r.estimate.total)} 万 Token</>}</span>
       {ro?<dl><dt>本章在论证中的角色</dt><dd>{ro.role}</dd>{ro.relation&&<><dt>与中心论点的关系</dt><dd>{ro.relation}</dd></>}</dl>
        :<p className="bk-hint">{ok?'骨架里没有这一章的角色。':'章在论证中的角色：要等全书骨架生成。'}</p>}
       {ro&&<span className="bk-tag is-ai">AI 提取</span>}
       {r.read&&<p className="bk-hint">{r.points} 个点：{Math.min(att,r.points)} 个挂在网里的问题上，{Math.max(r.points-att,0)} 个在池里。</p>}
       <div className="bk-acts"><button type="button" className="bk-go" onClick={()=>onOpenChapter(r)}>读透这一章 →</button><button type="button" className="bk-ghost" onClick={()=>onOpenSource?.(r)}>看原文 →</button></div>
       </div>})()}
    </div></section>
   {objs.length>0&&<section id="bk-s-obj"><h3 className="bk-sec">作者回应的反对意见<small>{objs.length} 条</small></h3>
    <div className="bk-cards">{(allObj?objs:objs.slice(0,2)).map((x,i)=><div className="bk-card" key={i}><p className="bk-card-v">{x.view}</p><p className="bk-card-r"><b>作者回应</b>{x.author_response}</p></div>)}</div>
    {objs.length>2&&<p className="bk-more">{allObj?'':'另有 '+(objs.length-2)+' 条已收起 · '}<button type="button" className="bk-lnk is-dark" aria-expanded={allObj} onClick={()=>setAllObj(!allObj)}>{allObj?'收起':'展开全部'}</button></p>}</section>}
   {nsList.length>0&&<section id="bk-s-ns"><h3 className="bk-sec">骨架没说清的<small>骨架的边界</small></h3>
    <div className="bk-bound">{(allNs?nsList:nsList.slice(0,1)).map((t,i)=><p key={i}>{stripIds(t)}</p>)}</div>
    {nsList.length>1&&<p className="bk-more">{allNs?'':'另有 '+(nsList.length-1)+' 条已收起 · '}<button type="button" className="bk-lnk is-dark" aria-expanded={allNs} onClick={()=>setAllNs(!allNs)}>{allNs?'收起':'展开全部'}</button></p>}</section>}
   <section id="bk-s-net" className="bk-last"><h3 className="bk-sec">在网里的位置<small>只列这本书已经有点挂上的问题</small></h3>
    {linked.length>0?<>
     <p className="bk-nsum"><b>{readN} 章已读透</b> · <b>{total} 个点挂在 {linked.length} 个问题上</b>{pts>total?' · '+(pts-total)+' 个点在池里':''}</p>
     {linked.map(q=><NetRow key={q.mid} q={q} onOpenNet={onOpenNet} chips={body.filter(r=>byQ[q.mid][r.item]).map(r=>({item:r.item,title:r.title,...byQ[q.mid][r.item]}))}/>)}
     {rest>0&&<p className="bk-nfoot">网里另有 {rest} 个问题与这本书还没有连接</p>}</>
    :<p className="bk-cap">{readN===0?'还没有章读透，这本书的点还没进网。':readN+' 章已读透；它们的 '+pts+' 个点目前没有连上问题。'}</p>}</section>
  </div>
  <Toc label="本页阅读" items={secs} cur={spy} onGo={go}/>
 </div></article>;
}

// ---------- 读透 ----------
const WHAT='总标题 · 主线 · 解法 · 问题与回答 · 有意思在哪';
export function ChapterStart({book,row,item,skeleton,csrf,onDone}){
 const [busy,setBusy]=useState(false),[error,setError]=useState('');
 const ro=roleOf(skeleton,row.chapter_id,row.title);
 const running=busy||row.running;
 useEffect(()=>{setBusy(false);setError('')},[row.item]);
 useEffect(()=>{if(!row.running||busy)return;const t=setInterval(onDone,6000);return()=>clearInterval(t)},[row.running,busy]);
 async function go(){if(running||!csrf)return;setBusy(true);setError('');
  try{const r=await fetch('/api/book-chapter',{method:'POST',headers:{'Content-Type':'application/json','X-Workspace-CSRF':csrf},body:JSON.stringify({edition:book.edition_sha256,chapter:row.item,source_revision:item?._revision,confirmed:true})});const v=await r.json().catch(()=>({}));if(!r.ok||v.error)throw Error(v.error||'读透没有完成；未重试。');onDone()}
  catch(e){setError(e instanceof TypeError?'无法连接有点意思。请启动本地服务后重试。':e.message)}finally{setBusy(false)}}
 const ghost=<nav className="bk-toc is-out bk-toc-ghost" aria-label="本章读透（尚未读透）"><div className="bk-toc-h">本章读透</div>
  {['总标题','主线','问题','解法','有意思在哪'].map(t=><span key={t} className="bk-toc-gn">{t}</span>)}
  <p className="bk-toc-gnote">还没有读透</p></nav>;
 if(!row.body)return <div className="bk-layout bk-layout-start"><div className="bk-main"><div className="bk-start"><div className="bk-start-k">非正文</div><h2>{row.title}</h2><p className="bk-start-note">这一部分不是正文，不读透。</p></div></div></div>;
 return <div className="bk-layout bk-layout-start"><div className="bk-main"><div className="bk-start">
  <div className="bk-start-k">本章还没有分析</div>
  <h2>{row.title}</h2>
  <dl><dt>位置</dt><dd>{pagesText(row)}</dd>
   {ro?.role&&<><dt>本章在论证中的角色</dt><dd>{ro.role}</dd></>}
   {ro?.relation&&<><dt>与中心论点的关系</dt><dd>{ro.relation}<small>AI 提取</small></dd></>}
   {!ro&&<><dt>本章在论证中的角色</dt><dd className="bk-none">要等全书骨架生成</dd></>}
   <dt>读透后你得到</dt><dd>{WHAT}</dd></dl>
  <p className="bk-start-go"><button type="button" className="bk-go" disabled={running||!csrf||!row.estimate} onClick={go}>{running?'读透中…':'开始读透这一章 · 约 '+wan(row.estimate.total)+' 万 Token'}</button></p>
  {running&&<p className="bk-start-note" role="status">正在读这一章全文并核对引文，约需几分钟，期间可以继续阅读其他内容。结果会自动出现在这里。</p>}
  {error&&<p role="alert" className="bk-start-note is-err">{error}</p>}
 </div></div>{ghost}</div>;
}

/** The chapter's paragraphs in the book's own order (headings out), as the reading record numbers them. */
export function chapterParas(item){
 const t=item?.content?.text||'';
 return (item?.evidence||[]).filter(e=>e.kind==='text'&&!e.locator?.heading).map(e=>({id:e.id,page:e.locator?.page||0,text:t.slice(e.locator.start,e.locator.end).replace(/\s+/g,' ').trim()}));
}
/** The record, the card and the net rows with the book's paragraph ids (pg019-003) turned into the P### numbers the shared 读透 components read (the n-th paragraph of the chapter). */
export function adaptChapter(item,record,net2,card){
 const paras=chapterParas(item),idx=new Map(paras.map((p,i)=>[p.id,'P'+String(i+1).padStart(3,'0')]));
 const conv=v=>{if(typeof v==='string')return idx.get(v)||v;if(Array.isArray(v))return v.map(conv);if(v&&typeof v==='object')return Object.fromEntries(Object.entries(v).map(([k,x])=>[k,conv(x)]));return v};
 const ID=['source_paragraphs','context_paragraphs','paragraph_id','extra_paragraphs','support_ids'];
 const walk=v=>{if(Array.isArray(v))return v.map(walk);if(v&&typeof v==='object')return Object.fromEntries(Object.entries(v).map(([k,x])=>[k,ID.includes(k)?conv(x):walk(x)]));return v};
 const rec=walk({...record,paragraphs:undefined,pages:undefined,inventory:undefined});
 const lines=paras.map(p=>p.text);
 const pm={total:lines.length,lines,ids:lines.map(()=>null),prefix:'original-'};
 const net={...net2,materials:(net2?.materials||[]).map(m=>m.article===item._key&&m.paragraph_id?{...m,paragraph_id:idx.get(m.paragraph_id)||m.paragraph_id}:m)};
 return {record:rec,pm,net,paras,idx};
}

function BookPoints({rows,onLocate,onNet}){
 if(!rows.length)return null;
 return <div className="rv-points bk-points"><DocBlock title={<span data-reading-section="有意思在哪">有意思在哪</span>} tag={<span className="vz-caption">{rows.length} 个点</span>}
  rows={rows.map(r=>({label:<span className="rv-pl"><span className="rv-pn">{r.n}</span><TypeTag>{r.kind}</TypeTag></span>,
   children:<div id={'bk-point-'+r.n} className="rv-point"><p className="rv-pt">{r.point}</p>
    {r.basis&&<p className="rv-basis"><span>凭什么</span>{r.basis}</p>}
    <div className="rv-meta">{r.inNet?<PositionTag>挂在{r.names.map(n=>'「'+n+'」').join('、')}</PositionTag>:<PositionTag pool>{looseWord(r)}</PositionTag>}
     <button type="button" className="vz-link rv-locate" onClick={()=>onLocate(r)}>在原文中定位 →{pageOfId(r.pid)?' 第 '+pageOfId(r.pid)+' 页':''}</button></div></div>}))}/></div>;
}

export function ChapterRead({book,row,item,record,net2,card,tagsFor,csrf,onLocate,onNet,onDone}){
 const ad=useMemo(()=>adaptChapter(item,record,net2,card),[item,record,net2,card]);
 const rows=useMemo(()=>pointRows(card,net2,item._key),[card,net2,item._key]);
 const [busy,setBusy]=useState(false),[error,setError]=useState('');
 // the 主线 sections start collapsed (heading + first paragraph); 全部展开 / 全部收起 and the contents column act on them
 const [open,setOpen]=useState(()=>new Set());
 const model=useMemo(()=>recordModel(ad.record),[ad.record]);
 const netQ=useMemo(()=>Object.fromEntries((net2?.questions||[]).map(q=>[q.mid,q])),[net2]);
 const Q=useMemo(()=>questionNodes(ad.record,null,tagsFor,netQ),[ad.record,tagsFor,netQ]);
 const nQ=Q.up.length+Q.down.length,nSol=model.sols.length;
 const root=useRef(null);
 const secCtl=useMemo(()=>({open,toggle:n=>setOpen(v=>{const x=new Set(v);x.has(n)?x.delete(n):x.add(n);return x})}),[open]);
 const allN=model.secs.map(x=>x.n);
 const items=[{key:'title',label:'总标题'},{grp:'主线'},...model.secs.map(x=>({key:'s'+x.n,n:x.n,label:firstClause(x.heading)})),{grp:'其他'},
  ...(nQ?[{key:'q',label:'问题',meta:String(nQ)}]:[]),...(nSol?[{key:'sol',label:'解法',meta:String(nSol)}]:[]),...(rows.length?[{key:'pts',label:'有意思在哪',meta:String(rows.length)}]:[])];
 const keys=items.filter(x=>x.key).map(x=>x.key);
 const el=k=>{const r=root.current;if(!r)return null;return k==='title'?r.querySelector('.bk-tagline'):k==='q'?r.querySelector('section[aria-label="问题"]'):k==='sol'?r.querySelector('section[aria-label="解法"]'):k==='pts'?r.querySelector('.bk-points'):r.querySelector('[data-sec-n="'+k.slice(1)+'"]')};
 const [spy,setSpy]=useSpy(root,keys,el);
 const go=k=>{setSpy(k);if(/^s\d+$/.test(k))setOpen(v=>new Set(v).add(+k.slice(1)));scrollToEl(root,el(k))};
 // a section's 在原文里看 → the 原文 tab at the page of its first cited paragraph
 const look=({n})=>{const p=ad.paras[n-1];onLocate({page:p?.page||0,paragraph_id:p?.id})};
 async function again(){if(busy||!csrf)return;if(!window.confirm('重新读透会再调用两次模型（约 '+wan(row.estimate.total)+' 万 Token），并替换现有记录；旧记录留在历史里。继续？'))return;setBusy(true);setError('');
  try{const r=await fetch('/api/book-chapter',{method:'POST',headers:{'Content-Type':'application/json','X-Workspace-CSRF':csrf},body:JSON.stringify({edition:book.edition_sha256,chapter:row.item,source_revision:item._revision,confirmed:true,regenerate:true})});const v=await r.json().catch(()=>({}));if(!r.ok||v.error)throw Error(v.error||'读透没有完成；未重试。');onDone()}
  catch(e){setError(e.message)}finally{setBusy(false)}}
 return <div className="bk-read bk-layout">
  <div className="bk-main" ref={root}>
   <DutouView item={item} record={ad.record} trial={null} net2={ad.net} tagsFor={tagsFor} onLook={look} onNet={onNet} pm={ad.pm} secCtl={secCtl} tools={allN.length>0?<p className="bk-tagline bk-tools"><span className="bk-tb"><button type="button" className="bk-tbb" onClick={()=>setOpen(new Set(allN))} disabled={open.size>=allN.length}>全部展开</button><button type="button" className="bk-tbb" onClick={()=>setOpen(new Set())} disabled={!open.size}>全部收起</button></span></p>:null}/>
   <BookPoints rows={rows} onLocate={r=>{const p=ad.paras.find(x=>x.id===r.pid);onLocate({page:pageOfId(r.pid)||p?.page||0,paragraph_id:r.pid,point:r.n})}} onNet={onNet}/>
   <p className="bk-again"><button type="button" className="bk-lnk" disabled={busy||!csrf} onClick={again}>{busy?'重新读透中…':'重新读透这一章'}</button><small>需要你确认；会替换现有记录，旧记录留在历史里。</small></p>
   {error&&<p role="alert" className="bk-start-note is-err">{error}</p>}
  </div>
  <Toc label="本章读透" items={items} cur={spy} onGo={go} cls="is-out"/>
 </div>;
}

/** The 读透 tab of a book chapter: the start card until the chapter is read, then the record. */
export function BookDutou({book,rows,current,item,skeleton,record,net2,tagsFor,csrf,onLocate,onNet,onDone}){
 const row=rows?.find(r=>r.item===current);
 const {data:cd}=useJSON(item?'/api/youdianyisi/cards?key='+encodeURIComponent(item._key):null,[record?.generated_at]);const card=cd?.card||null;
 if(!rows)return <p role="status">正在读取…</p>;
 if(!row)return <div className="bk-start"><div className="bk-start-k">读透</div><p className="bk-start-note">这一章不在书的目录里。</p></div>;
 if(!row.body||!usableRecord(record)||record.contract!=='book-chapter-v1')return <ChapterStart book={book} row={row} item={item} skeleton={skeleton} csrf={csrf} onDone={onDone}/>;
 return <ChapterRead book={book} row={row} item={item} record={record} net2={net2} card={card} tagsFor={tagsFor} csrf={csrf} onLocate={onLocate} onNet={onNet} onDone={onDone}/>;
}

// ---------- 原文: the side notes beside the PDF text ----------
/** Notes by paragraph id: each 有意思卡 point at its paragraph, and each 主线 section at its first cited paragraph. null = the chapter is not read (the column says so). */
export function chapterNotes(item,record,card,net2){
 if(!usableRecord(record)||record.contract!=='book-chapter-v1')return null;
 const paras=chapterParas(item),order=new Map(paras.map((p,i)=>[p.id,i])),by={};
 const put=(id,n)=>{if(id&&order.has(id))(by[id]??=[]).push(n)};
 for(const r of pointRows(card,net2,item._key))put(r.pid,{kind:'pt',n:r.n,type:r.kind,text:r.point,quote:r.quote,inNet:r.inNet,names:r.names,state:r.state});
 (record.sections||[]).forEach((s,i)=>{const ids=[...new Set((s.paragraphs||[]).flatMap(p=>p.source_paragraphs||[]))].filter(x=>order.has(x)).sort((a,b)=>order.get(a)-order.get(b));
  put(ids[0],{kind:'dd',n:i+1,text:s.heading})});
 return by;
}
export function BookNote({note}){
 const [open,setOpen]=useState(false);
 if(note.kind==='dd')return <article className="bk-note is-dd" data-sec={note.n}><small>读透 · 主线第 {note.n} 条</small><p>{note.text}</p></article>;
 const where=note.inNet?'挂在'+note.names.map(n=>'「'+n+'」').join('、'):looseWord(note);
 return <article className={'bk-note is-pt'+(open?' is-open':'')} data-point={note.n}><small><b>点 {note.n}</b> · {note.type}</small>
  <p className={open?'':'bk-clamp'}>{note.text}</p>
  {open&&note.quote&&<blockquote>{note.quote}</blockquote>}
  <p className="bk-note-st">{where}<button type="button" className="bk-lnk" aria-expanded={open} onClick={()=>setOpen(!open)}>{open?'收起 ▴':'展开 ▾'}</button></p></article>;
}

/** 原文 tab: BookChapter with the notes column. The chapter's card is read once (GET). */
export function BookSource({book,rows,current,item,record,net2,csrf,target,onNavigate,onOverview,renderLinks,assessment,toolbarExtra=null}){
 const {data}=useJSON('/api/youdianyisi/cards?key='+encodeURIComponent(item._key),[record?.generated_at]);
 const card=data?.card||null;
 const row=rows?.find(r=>r.item===current);
 const notes=useMemo(()=>({by:chapterNotes(item,record,card,net2),empty:'这一章还没读透',body:row?row.body:true}),[item,record,card,net2,row?.body]);
 return <BookChapter view="source" onView={()=>{}} item={item} csrf={csrf} book={book} onNavigate={onNavigate} onOverview={onOverview} target={target} assessment={assessment} renderLinks={renderLinks} notes={notes} Note={BookNote} toolbarExtra={toolbarExtra}/>;
}
