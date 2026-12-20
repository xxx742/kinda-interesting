import React,{useEffect,useState} from 'react';
import {bookChapterStudies,rehydrateReaderResponse,savedReaderItem} from './library.js';
import {chapterRole,HistoricalBookResearch} from './book.jsx';

// Books (B, default in 4393 since 11-09): the whole-book skeleton is the book-level view; Deep Dive, Frameworks and the
// original text show only the open chapter, which carries across the three tabs. The chapters sit in the right-hand
// rail as a two-level outline: the open chapter expands into its own headings (11-09, second pass: a list beside the
// text made five columns at 1440 and narrowed the reading measure).
// Opening any of these reads stored records only and never calls a model.
const day=s=>s?new Date(s).toLocaleDateString('zh-CN',{month:'2-digit',day:'2-digit'}):'';
const STATE={SAVED:'已保存',UNSAVED:'未保存',HISTORY:'仅有试点记录',NONE:'未分析'};
const STATE_LONG={SAVED:'已保存',UNSAVED:'AI 分析 · 未保存',HISTORY:'只有 10 月离线试点记录，不是本次分析',NONE:'本章还没有分析'};

// The skeleton's cited chapter roles, read from the stored record (GET only).
function useSkeletonRoles(book){
 const[roles,setRoles]=useState({});
 useEffect(()=>{let live=true;setRoles({});
  fetch('/api/book-skeleton/'+book.edition_sha256,{cache:'no-store'}).then(r=>r.ok?r.json():null).then(s=>{
   const rec=s?.record;if(!live||rec?.status!=='SUCCESS')return;
   setRoles(Object.fromEntries(rec.output.chapters.filter(c=>c.support==='CITED').map(c=>[c.chapter_id,chapterRole(c,book.chapters.find(x=>x.chapter_id===c.chapter_id))])));
  }).catch(()=>{});
  return()=>{live=false}},[book.edition_sha256]);
 return roles;
}

// Library rows carry transport summaries (the analysis's one-line text, no body, methods or evidence), so the selected
// chapter reads its full record from the Reader endpoint first (GET only, never a model call). 11-07: the summary
// caused a blank page; 11-09: it made Frameworks report "11 chapters not analysed".
export function useFullStudy(row){
 const[state,setState]=useState({id:null,full:null,error:''});
 const id=row?.analysis?.analysis_id,needs=!!(row?.analysis&&(row.item?._reader_summary||!Array.isArray(row.analysis.sections)));
 useEffect(()=>{if(!needs)return;let live=true;setState({id,full:null,error:''});
  fetch('/api/reader?'+new URLSearchParams({item:row.chapter.item,...(row.item?._revision?{revision:row.item._revision}:{})}),{cache:'no-store'})
   .then(async r=>{const raw=await r.json();if(!r.ok)throw Error(raw.error||'本章分析暂不可读');return rehydrateReaderResponse(raw)})
   .then(out=>{if(!live)return;
    const own=(out.item?._analyses||[]).find(a=>a.analysis_id===id),kept=out.saved_analyses.find(s=>s.analysis.analysis_id===id);
    if(!own&&!kept)throw Error('找不到这份分析的完整记录');
    setState({id,full:own?{analysis:own,item:out.item}:{analysis:kept.analysis,item:savedReaderItem(kept,out.item)},error:''})})
   .catch(e=>{if(live)setState({id,full:null,error:e.message})});
  return()=>{live=false}},[needs,id,row?.chapter.item,row?.item?._revision]);
 if(!row?.analysis)return {full:null,error:''};
 if(!needs)return {full:{analysis:row.analysis,item:row.item},error:''};
 return state.id===id?state:{full:null,error:''};
}

// The rail outline: the chapters as a table of contents; the open one carries the page's own headings (`toc`, from
// ReaderFrame). Saved or not is the analysis's state, shown on the page itself, not in the book's contents (11-10); the
// rail marks only chapters that have no analysis yet.
export function BookOutline({book,items,saved,assessments,current,onSelect,toc}){
 const rows=bookChapterStudies(book,items,saved,assessments),done=rows.filter(r=>r.analysis).length;
 const meta=r=>['NONE','HISTORY'].includes(r.state)?STATE[r.state]:'';
 return <nav className="book-outline" aria-label="本书章节">
  <small>本书章节 · 已分析 {done}/{rows.length}</small>
  <ol>{rows.map(r=>{const open=r.chapter.item===current;return <li key={r.chapter.item}>
   <button aria-current={open?'page':undefined} disabled={r.chapter.available===false} onClick={()=>onSelect(r.chapter.item)}>
    <span className="bo-title">{r.chapter.title}</span>{meta(r)&&<span className="bo-state">{meta(r)}</span>}</button>
   {open&&toc}</li>})}</ol>
 </nav>;
}
const pickRow=(rows,current)=>rows.find(r=>r.chapter.item===current)||rows.find(r=>r.analysis)||rows[0];

function ChapterHead({row,role,kicker,children}){
 return <header className="bb-head">
  <small className="document-kicker">{kicker}</small>
  <h2 className="bb-head-title">{row.chapter.title}</h2>
  {role&&<p className="bb-role">{role}</p>}
  {children}
 </header>;
}

export function BookDeepB({book,items,saved,assessments,current,renderAnalysis}){
 const rows=bookChapterStudies(book,items,saved,assessments),roles=useSkeletonRoles(book);
 const row=pickRow(rows,current),{full,error}=useFullStudy(row);
 if(!row)return <article className="reader-document book-research-b"><p role="status">这本书还没有可读的章节。</p></article>;
 return <article className="reader-document book-research-b">
  <section className="bb-workspace" aria-label={row.chapter.title}>
   <ChapterHead row={row} role={roles[row.chapter.chapter_id]} kicker={STATE_LONG[row.state]+(row.savedAt?' · '+day(row.savedAt):'')}>
    {row.versions>1&&<p className="bb-versions">本章有 {row.versions} 个版本，这里显示{row.state==='SAVED'?'已保存的':'最新的'}一个。</p>}
   </ChapterHead>
   {row.analysis?(full?renderAnalysis(full.analysis,full.item):<p role={error?'alert':'status'}>{error||'正在读取本章分析…'}</p>)
    :row.history?<HistoricalBookResearch assessment={row.history}/>
    :<div className="bb-empty"><p>本章还没有分析。</p></div>}
  </section>
 </article>;
}

export function BookFrameworksB({book,items,saved,assessments,savedFrameworks=[],current,renderMethods,onDeep}){
 const rows=bookChapterStudies(book,items,saved,assessments),roles=useSkeletonRoles(book);
 const row=pickRow(rows,current),{full,error}=useFullStudy(row);
 const kept=r=>savedFrameworks.filter(f=>f.item===r.chapter.item&&!f._archived).length;
 if(!row)return <article className="reader-document book-research-b"><p role="status">这本书还没有可读的章节。</p></article>;
 const methods=full?.analysis?.methods||[];
 return <article className="reader-document book-research-b">
  <section className="bb-workspace" aria-label={row.chapter.title}>
   <ChapterHead row={row} role={roles[row.chapter.chapter_id]} kicker={row.analysis?`本章方法 · AI 提议 ${full?methods.length:'…'} · 已保存 ${kept(row)}`:'本章还没有分析，所以还没有方法'}/>
   {row.analysis?(full?(methods.length?renderMethods(full.analysis,full.item):<p className="reader-context">本章分析没有提出可复用的方法。</p>):<p role={error?'alert':'status'}>{error||'正在读取本章分析…'}</p>)
    :<p className="reader-context"><button className="text-button" onClick={onDeep}>先在读透中分析本章 →</button></p>}
  </section>
 </article>;
}
