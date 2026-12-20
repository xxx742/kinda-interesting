import React,{useEffect,useState} from 'react';
import {FadeImg} from './loading.jsx';
import PdfReader from './pdf-reader.jsx';
import {bookAuxiliary,bookReadingChapters} from './library.js';
export function BookMap({csrf,onOpen,onImported,onBooks,activeEdition,filterBook=()=>true}){
 const[books,setBooks]=useState([]),[edition,setEdition]=useState(activeEdition||null),[error,setError]=useState(''),[loading,setLoading]=useState(true),[busy,setBusy]=useState(false),[legal,setLegal]=useState(false);
 useEffect(()=>{if(activeEdition)setEdition(activeEdition)},[activeEdition]);
 async function load(){setLoading(true);setError('');try{const r=await fetch('/api/books',{cache:'no-store'});const v=await r.json();if(!r.ok)throw Error(v.error||'Book list unavailable');setBooks(v.books);onBooks?.(v.books)}catch(e){setError(e instanceof TypeError?'无法连接有点意思。请启动本地服务后重试。':e.message)}finally{setLoading(false)}}
 useEffect(()=>{load()},[]);
 const visibleBooks=books.filter(filterBook),b=visibleBooks.find(b=>b.edition_sha256===edition);
 return <section className="book-map" aria-label="Books"><h2>{b?'Book Overview':'Books'}</h2><p>Manually imported editions · Dates unavailable; books are listed by title and never enter Daily Brief.</p>
 {loading&&<p role="status">Loading imported books…</p>}{error&&<p role="alert">{error} <button onClick={async()=>{await onImported();await load()}}>Retry connection</button></p>}
 {!loading&&!error&&!books.length&&<p>No books imported yet. Import a DRM-free EPUB below.</p>}
 {!loading&&books.length>0&&!visibleBooks.length&&<p role="status">No editions match current filters.</p>}{b?<article><button onClick={()=>setEdition(null)}>← Books collection</button><h3>{b.title}</h3><p>Author: {b.authors.join(', ')||'Not recorded'} · EPUB</p><h4>Contents</h4><ol>{b.toc.filter(t=>!bookAuxiliary(t)).map((t,n)=>{const c=b.chapters.find(c=>c.chapter_id===t.chapter_id);return <li key={n} style={{marginLeft:Math.max(0,t.depth-1)*16}}><button disabled={!csrf||t.position==null||!c||c.available===false} onClick={()=>onOpen(c.item,t)}>{t.label}</button>{(!c||c.available===false||t.position==null)&&' · Source or anchor unavailable'}</li>})}</ol><details><summary>版本与授权记录</summary><p>本机已校验版本完整性</p><p>{b.rights.join(' · ')}</p>{b.issues.map(x=><p role="alert" key={x}>{x}</p>)}{b.chapters.filter(bookAuxiliary).map(c=><p key={c.chapter_id}><button disabled={!csrf||c.available===false} onClick={()=>onOpen(c.item)}>{c.title}</button></p>)}<small>共 {b.spine?.length||0} 个章节文件</small></details></article>:visibleBooks.slice().sort((a,b)=>a.title.localeCompare(b.title)||a.edition_sha256.localeCompare(b.edition_sha256)).map(b=><article key={b.edition_sha256} data-edition={b.edition_sha256}><h3>{b.title}</h3><p>Book · Author: {b.authors.join(', ')||'Not recorded'} · EPUB</p><p>{bookReadingChapters(b).length} reading sections</p><button onClick={()=>setEdition(b.edition_sha256)}>Open book overview</button></article>)}
 {!csrf&&<p role="status">Connecting to the local source index…</p>}
 <BookImport csrf={csrf} onImported={async v=>{await onImported();await load();setEdition(v.edition_sha256)}}/></section>
}

// Manual import, reachable from the Books collection itself (not only from inside an open book). EPUB only: PDF has no
// reliable chapter or paragraph anchors yet, so a PDF is refused here rather than imported with invented positions.
// The cover the EPUB itself declares; when it has none (or it fails), a typographic cover from title and author,
// never a stock image.
export function BookCover({book}){
 const[failed,setFailed]=useState(false);
 return <span className="book-cover" aria-hidden="true">{failed?<span className="book-cover-text"><b>{book.title}</b><small>{(book.authors||[]).join(', ')}</small></span>:<FadeImg key={book.edition_sha256} src={'/api/book-cover/'+book.edition_sha256} alt="" loading="lazy" onError={()=>setFailed(true)}/>}</span>;
}

export function BookImport({csrf,onImported,open=false}){
 const[legal,setLegal]=useState(false),[busy,setBusy]=useState(false),[error,setError]=useState(''),[done,setDone]=useState('');
 async function intake(e){const file=e.target.files?.[0];if(!file)return;setBusy(true);setError('');setDone('');try{const pdf=/\.pdf$/i.test(file.name);if(file.size>20*1024*1024)throw Error('文件超过 20 MiB');const r=await fetch('/api/book-import',{method:'POST',headers:{'X-Workspace-CSRF':csrf,'X-Legal-DRM-Free':String(legal),'Content-Type':pdf?'application/pdf':'application/epub+zip'},body:file});const v=await r.json();if(!r.ok)throw Error(v.error);setDone('已导入《'+v.title+'》'+(v.skeleton_started?'，全书骨架正在后台生成':''));await onImported?.(v)}catch(e){setError(e.message)}finally{setBusy(false);e.target.value=''}}
 return <details className="book-intake" open={open||undefined}><summary>导入书籍（EPUB 或 PDF）</summary><p>只存在本机，需无 DRM；PDF 需带目录书签。导入后自动生成一次全书骨架（1 次模型调用）。</p><label><input type="checkbox" checked={legal} onChange={e=>setLegal(e.target.checked)}/> 我有权在本机使用这本无 DRM 的书</label><label className={'book-import'+(!legal||busy||!csrf?' is-disabled':'')}><span>选择 EPUB 或 PDF 文件</span><input aria-label="选择 EPUB 或 PDF 文件" type="file" accept=".epub,.pdf" disabled={!legal||busy||!csrf} onChange={intake}/></label>{busy&&<p role="status">正在提取章节与原文锚点…</p>}{error&&<p role="alert">{error}</p>}{done&&<p role="status">{done}</p>}</details>;
}
export function BookChapter({view:controlledView,onView,item,csrf,target,renderLinks,assessment,book,onNavigate,onOverview,notes=null,Note=null,toolbarExtra=null}){
 const[error,setError]=useState(''),[verified,setVerified]=useState(null),[internalView,setInternalView]=useState('source'),[pageView,setPageView]=useState(null);
 const pdf=item.book?.format==='pdf';
 const view=controlledView??internalView,setView=next=>onView?onView(next):setInternalView(next);
 useEffect(()=>{setError('');setVerified(null);if(!onView)setView('source');if(target){const e=item.evidence.find(e=>target.paragraph_id?e.id===target.paragraph_id:e.locator.original_id===target.fragment&&e.locator.href===target.href);if(e)requestAnimationFrame(()=>document.getElementById('original-'+e.id)?.scrollIntoView({block:'center'}));else if(target.fragment||target.paragraph_id)setError('Original chapter anchor unavailable; no approximate jump was made.')}},[item._revision,target]);
 async function verify(e){setError('');setVerified(null);const l=e.locator;try{const r=await fetch('/api/book-citation',{method:'POST',headers:{'Content-Type':'application/json','X-Workspace-CSRF':csrf},body:JSON.stringify({item:item._key,source_revision:item._revision,paragraph_id:e.id,start:l.start,end:l.end,quote:item.content.text.slice(l.start,l.end)})});const v=await r.json();if(!r.ok)throw Error(v.error);setVerified(e.id);document.getElementById('original-'+e.id)?.scrollIntoView({block:'center'})}catch(e){setError(e.message)}}
 const chapters=bookReadingChapters(book),index=chapters.findIndex(c=>c.item===item._key),prev=chapters[index-1],next=index>=0?chapters[index+1]:null;
 return <section className="book-chapter">{!onView&&<header className="book-workspace-header"><p><button onClick={onOverview}>资料库 / 书 / {book?.title||item.title.replace(/ — [^—]*$/,'')}</button> / {item.book.chapter_title}</p><nav aria-label="Chapter navigation"><button disabled={!prev||prev.available===false} onClick={()=>onNavigate?.(prev.item)}>← Previous</button><select aria-label="Book chapter" value={item._key} disabled={!book} onChange={e=>onNavigate?.(e.target.value)}>{index<0&&<option value={item._key}>{item.book.chapter_title}</option>}{chapters.map(c=><option key={c.item} value={c.item} disabled={c.available===false}>{c.title}</option>)}</select><button disabled={!next||next.available===false} onClick={()=>onNavigate?.(next.item)}>Next →</button></nav></header>}{!onView&&<nav className="book-view-tabs" aria-label="Book workspace">{[['source','原文'],['analysis','分析'],['connections','关联']].map(([v,label])=><button key={v} aria-current={view===v?'page':undefined} onClick={()=>setView(v)}>{label}</button>)}</nav>}
 {error&&<p role="alert">{error}</p>}{verified&&!pdf&&<p role="status">{pdf?'Citation verified: original PDF, page, paragraph and exact quote match.':'Citation verified: original EPUB, XHTML location, paragraph and exact quote match.'}</p>}
 {view==='analysis'?(assessment?<section className="book-reasoning"><h3>章节解释候选</h3><p>Offline selection and AI reconstruction · Not saved or confirmed · Independent review pending</p>{assessment.binding_valid?<><p>{assessment.value}</p><p>{assessment.overlap}</p><p>{assessment.transfer}</p><p>{assessment.limits}</p></>:<p role="alert">Reasoning version mismatch; the previous explanation does not apply to this source.</p>}</section>:<p>No stored interpretation for this chapter. Nothing was generated.</p>):view==='connections'?renderLinks?.():pdf?<><PdfReader toolbarExtra={toolbarExtra} notes={notes} Note={Note} item={item} startPage={target?.page||null} onLeave={n=>{const c=chapters.find(c=>c.page_start<=n&&n<=c.page_end);if(c&&c.item!==item._key&&c.available!==false)onNavigate?.(c.item,{page:n})}} onVerify={null}/></>:<div className="prose reader-document book-epub-text">{item.evidence.map(e=><section id={'original-'+e.id} key={e.id}><p>{item.content.text.slice(e.locator.start,e.locator.end)}</p></section>)}</div>}
 </section>
}

// History from the October offline pilot, shown apart from anything the reader starts now. It is never the chapter's
// analysis: it was selected and written offline, not reviewed, and its relations were made before any extraction.
export function HistoricalBookResearch({assessment,renderLinks}){
 if(!assessment)return null;
 return <details className="historical-research"><summary>历史离线研究 · 2026-10 试点 · 不是本次分析</summary><p className="historical-research-note">离线选择段落、AI 重构，从未经你审阅；关系在提取问题与机制之前生成。保留供对照，不进入新的读透、方法或网。</p>{assessment.binding_valid?<><p>{assessment.value}</p><p>{assessment.overlap}</p><p>{assessment.transfer}</p><p>{assessment.limits}</p></>:<p role="alert">版本不匹配：这份历史解释不适用于当前来源版本。</p>}{renderLinks&&<section className="historical-research-links"><h4>历史离线关系</h4>{renderLinks()}</section>}</details>;
}

// D5 whole-book skeleton: the authors' stated structure, extracted by one explicit call. Claims whose citations did not
// re-extract from the original are hidden; every shown claim lists the paragraph ids it rests on.
const time=s=>s?new Date(s).toLocaleString('zh-CN',{month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit'}):'';
// PDF ids carry the printed page (pg012-003); EPUB anchors do not, so they are shown as they are (11-10).
function Cited({ids}){const page=id=>/^pg\d{3}-/.test(id)?'第 '+(+id.slice(2,5))+' 页':'原文段落';return <small className="skeleton-cite">{ids.map(page).join('；')}</small>}
// A chapter's declared role and its relation to the thesis read as one statement; a leading repeat of the title is dropped.
export function chapterRole(c,ch){const role=ch&&c.declared_role.startsWith(ch.title)?c.declared_role.slice(ch.title.length).replace(/^[\s:：，,—-]+/,''):c.declared_role;
 return [role,c.relation_to_thesis].filter(Boolean).map(s=>s.trim().replace(/[。.]?$/,'。')).join('')}
// Citations open in place on their own line. PDF ids carry the page (pgPPP-NNN); EPUB ids have none.
function CiteToggle({ids}){const[open,setOpen]=useState(false);const label=id=>/^pg\d{3}-/.test(id)?'第 '+(+id.slice(2,5))+' 页':'原文段落';
 return <div className="sk-cite-line"><button className="text-button" aria-expanded={open} onClick={()=>setOpen(!open)}>依据 {ids.length} 段{open?'：':''}</button>{open&&<span>{ids.map(label).join('；')}</span>}</div>}
function SkeletonView({out,shown,title,onOpen}){
 const qs=out.central_questions.filter(shown),chs=out.chapters.filter(shown),cs=out.counterarguments.filter(shown),thesis=shown(out.thesis)?out.thesis:null;
 const[pick,setPick]=useState(chs[0]?.chapter_id),[offset,setOffset]=useState(0);
 const timeline=React.useRef(null),detail=React.useRef(null);
 // The chapter detail sits beside the chapter clicked (kept inside the list's height), not at the top of the list.
 React.useLayoutEffect(()=>{const list=timeline.current,box=detail.current;if(!list||!box)return;const row=list.querySelector('button[aria-pressed=true]');if(!row)return;
  setOffset(Math.max(0,Math.min(row.offsetTop-list.offsetTop,list.offsetHeight-box.offsetHeight)))},[pick]);
 const c=chs.find(x=>x.chapter_id===pick)||chs[0],ch=c&&title(c.chapter_id);
 return <div className="sk">
  <div className="sk-claim"><div><h3>作者声明的核心问题</h3><ol className="sk-questions">{qs.map((q,i)=><li key={i}><span className="sk-q-label">问题 {i+1}</span><p>{q.question}</p><CiteToggle ids={q.evidence_ids}/></li>)}</ol></div>
   <div><h3>中心论点</h3>{thesis&&<blockquote className="sk-thesis"><p>{thesis.statement}</p><CiteToggle ids={thesis.evidence_ids}/></blockquote>}</div></div>
  <h3>各章在论证中的角色</h3><div className="sk-map"><ol className="sk-timeline" ref={timeline}>{chs.map(x=>{const t=title(x.chapter_id);return <li key={x.chapter_id}><button aria-pressed={x.chapter_id===c?.chapter_id} onClick={()=>setPick(x.chapter_id)}>{t?.title||x.chapter_id}</button></li>})}</ol>
   {c&&<div className="sk-map-detail" ref={detail} style={{marginTop:offset}}><h5>{ch?.title}</h5><p>{chapterRole(c,ch)}</p><CiteToggle ids={c.evidence_ids}/>{ch&&<button onClick={()=>onOpen(ch.item)}>打开本章 →</button>}</div>}</div>
  {cs.length>0&&<><h3>作者回应的反对意见</h3><div className="sk-cards">{cs.map((x,i)=><article key={i}><p className="sk-card-view">{x.view}</p><p><span className="sk-q-label">作者回应</span>{x.author_response}</p><CiteToggle ids={x.evidence_ids}/></article>)}</div></>}
  {out.not_stated.length>0&&<aside className="sk-notes"><h3>骨架的边界</h3>{out.not_stated.map((t,i)=><p key={i}>{t}</p>)}</aside>}
 </div>}
export function BookSkeleton({book,csrf,onOpen}){
 const[state,setState]=useState(null),[confirm,setConfirm]=useState(false),[error,setError]=useState('');
 const load=()=>fetch('/api/book-skeleton/'+book.edition_sha256,{cache:'no-store'}).then(r=>r.json()).then(setState).catch(e=>setError(e.message));
 useEffect(()=>{load()},[book.edition_sha256]);
 useEffect(()=>{if(!state?.running_since)return;const t=setInterval(load,5000);return()=>clearInterval(t)},[state?.running_since]);
 const start=async()=>{setConfirm(false);setError('');const r=await fetch('/api/book-skeleton',{method:'POST',headers:{'Content-Type':'application/json','X-Workspace-CSRF':csrf},body:JSON.stringify({edition:book.edition_sha256,confirmed:true})});const v=await r.json();if(!r.ok)setError(v.error||'未能开始');else setState(v)};
 if(!state)return <section className="book-skeleton"><h3>全书骨架</h3><p role="status">{error||'正在读取…'}</p></section>;
 const rec=state.record,est=state.estimate,ok=rec?.status==='SUCCESS',out=rec?.output,shown=c=>c.support==='CITED';
 const title=id=>book.chapters.find(c=>c.chapter_id===id);
 const hidden=ok?rec.validation.claims-rec.validation.cited:0;
 const ask=<>{confirm?<div className="skeleton-confirm" role="group" aria-label="确认生成全书骨架"><p>将用 {est.model} 发送作者路标段落 {est.signpost_paragraphs} 段（全书 {est.book_paragraphs} 段，约 {Math.round(est.approx_input_tokens/1000)}k 输入 token），1 次调用。{est.provider==='api'?'按服务商计费。':est.provider==='agy-cli'?'使用 Google AI Pro 额度。':est.provider==='deepseek'?'按 DeepSeek API 用量计费。':'使用 Codex / ChatGPT 额度。'}生成约需几分钟，期间可以继续阅读。</p><button className="primary-action" disabled={!csrf} onClick={start}>确认生成</button><button onClick={()=>setConfirm(false)}>取消</button></div>:<button disabled={!csrf||state.running_since} onClick={()=>setConfirm(true)}>{rec?'重新生成全书骨架':'生成全书骨架'}</button>}</>;
 return <section className="book-skeleton" aria-label="全书骨架">
  {state.running_since?<p className="preview-pending" role="status">全书骨架生成中…完成后会自动出现在这里。</p>:!rec?<><p>从作者自己的路标段落（引言全文、各章开头与结尾，按位置选取）提取作者声明的核心问题、中心论点与各章角色；每条都标出所依据的原书段落。</p>{ask}</>:!ok?<><p role="alert">上次生成未完成：{rec.error}</p>{ask}</>:<>
   <small className="document-kicker">AI 提取{hidden?` · ${hidden} 条引用未通过核对，已隐藏`:''}</small>
   <SkeletonView out={out} shown={shown} title={title} onOpen={onOpen}/>
  </>}
  {(error||(!state.running_since&&ok&&state.last_error))&&<p role="alert">{error||state.last_error}</p>}
 </section>}

// A book opens on its skeleton; chapters open from it or from the chapter list.
export function BookOverview({book,csrf,onOpen}){return <article className="book-overview book-overview-v2 reader-document"><BookSkeleton book={book} csrf={csrf} onOpen={onOpen}/></article>}
