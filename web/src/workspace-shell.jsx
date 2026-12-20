import React,{useLayoutEffect,useRef,useState} from 'react';
import {publishedDay} from './library.js';
import SourceIdentity,{SourceMark} from './source-identity.jsx';
import {Dian} from './viz.jsx';
import NetThumb from './net-thumb.jsx';
import {netInfo} from './net-position.js';
import {hideRailCaption} from './youdianyisi.js';
import {parisDay,mdLabel} from './viz-data.js';
import {isAgentTest} from './agent-mode.js';
import {FavoriteIcon} from './favorite-mark.jsx';
const railStamp=iso=>{if(!iso)return '';const d=new Date(iso);if(Number.isNaN(d.getTime()))return '';const f=Object.fromEntries(new Intl.DateTimeFormat('en-GB',{month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit',hour12:false}).formatToParts(d).map(x=>[x.type,x.value]));return +f.month+'/'+ +f.day+' '+f.hour+':'+f.minute};
// Rail (v2.1): two-row logo, nav with counts, a thumbnail of the 网 (same layout as the 网 page) with one count line, one footer line.
// 网 = number of questions; 资料库 = every item; counts come from the stored net2 / library data, nothing is invented.
export function WorkspaceRail({page,onNavigate,count,favoriteCount,net,newMids=[],latest=null,focusKey=null,focusKind=null,onPickQuestion,theme='system',onTheme=()=>{}}){
 const items=[['Daily Brief','今日','brief',null],['Questions','网','questions',net?.counts?.questions],['Favorites','收藏','star',favoriteCount],['All Articles','资料库','library',count],['Settings','设置','settings',null]];
 const q=net?.counts?.questions,pts=net?.counts?.materials?.point,pool=Array.isArray(net?.pool_unattached)?net.pool_unattached.length:net?.pool_unattached,at=railStamp(net?.meta?.net_updated_at);
 return <aside className="workspace-rail"><RailDivider/><div className="brand">有<Dian/><br/>意思</div><p className="brand-slogan">值得留意，值得想深。</p><nav aria-label="全局导航">{items.map(([id,label,icon,n])=><button key={id} aria-label={label} aria-current={page===id?'page':undefined} onClick={()=>onNavigate(id)}><span>{label}</span>{['Questions','Favorites','All Articles'].includes(id)&&<small>{n==null?'—':n.toLocaleString('en-US')}</small>}</button>)}</nav>
  {q!=null&&page!=='Questions'&&<RailNet net={net} page={page} q={q} pts={pts} pool={pool} newMids={newMids} latest={latest} focusKey={focusKey} focusKind={focusKind} onOpen={()=>onNavigate('Questions')} onPick={onPickQuestion}/>}
  <div className="rail-foot">
   <div className="rail-theme-switch" role="group" aria-label="外观">
    {[['light','浅色'],['dark','深色'],['system','跟随']].map(([id,label])=><button key={id} type="button" aria-pressed={theme===id} className={theme===id?'is-on':''} onClick={()=>onTheme(id)}>{label}</button>)}
   </div>
   <div className="rail-foot-meta">数据在本机{at&&' · '+at+' 更新'}{isAgentTest()&&<small className="rail-agent" role="status">测试模式</small>}</div>
  </div></aside>;
}
// ⑦ The thumbnail follows what is open (stored data only): 今日 = what grew today; an open source = the questions it hangs on (rest faded) or
// “还没进网”; 网 page = hidden (it repeats the canvas); anywhere else = the plain thumbnail.
function RailNet({net,page,q,pts,pool,newMids,latest,focusKey,focusKind=null,onOpen,onPick}){
 const names=ms=>ms.map(m=>net.questions.find(x=>x.mid===m)?.name).filter(Boolean);
 let thumb,cap;
 if(focusKey){
  const info=netInfo(net,focusKey),mids=(info?.mids||[]).filter(m=>net.questions.some(x=>x.mid===m));
  if(mids.length){thumb={hl:mids};cap=<>这一篇挂在 {mids.length} 个问题上<br/>{names(mids).map(n=>'「'+n+'」').join('、')}</>}
  else{const left=info?.pool||0,wait=info?.waiting||0;thumb={dim:true};cap=hideRailCaption(focusKind,info)?null:info?.points===0?<>这一篇没读出点</>:wait>0&&!left?<>这一篇的 {wait} 个点等着挂进网</>:<>这一篇还没进网{left>0?<><br/>池里有它的 {left} 个点{wait>0&&<> · {wait} 个点等着挂进网</>}</>:wait>0?<><br/>{wait} 个点等着挂进网</>:<><br/>池里也没有它的点</>}</>}
 }else if(page==='Daily Brief'){
  const day=latest?.day,label=!day||day===parisDay(new Date())?'今天':mdLabel(day),grew=newMids.length,p=Number.isFinite(latest?.new_points)?latest.new_points:null;
  thumb={halo:grew>0};cap=grew?<>{label}{p!=null?' +'+p+' 个点':''}<br/>长出 {grew} 个问题（虚线圈）</>:<>{label}没有新长出的问题</>;
 }else{thumb={halo:true};cap=<>网里 {q} 个问题、{pts} 个点，池里另有 {pool??'—'} 个点。</>}
 return <section className="rail-net" aria-label="网"><h2>网</h2><NetThumb net={net} newMids={newMids} {...thumb} onOpen={onOpen} onPick={onPick}/>{cap&&<p>{cap}</p>}</section>;
}
// Top bar (v2.2): search and Update my brief only. The theme choice lives in Settings -> 外观. When the last update left items
// unfinished, a small always-visible line under the button says so (「上次更新：N 条未完成 · 查看」); 查看 is its own button and only opens
// the progress panel (update.panel) — it never starts an update. Only the Update button itself refreshes.
export function WorkspaceToolbar({query,onQuery,update}){
 return <header className="workspace-topbar"><div className="toolbar-search"><label className="global-search"><WorkspaceIcon name="search"/><input type="search" aria-label="搜索文章、播客、书与点" value={query} placeholder="搜索标题、来源、点" onChange={e=>onQuery(e.target.value)}/>{query&&<button aria-label="清空搜索" onClick={()=>onQuery('')}>×</button>}</label></div><div className="toolbar-actions">{update&&<>{update.firstNote&&<p className="brief-first-note" id="brief-first-note">{update.firstNote}</p>}<span className="brief-update-wrap"><button className="brief-update" aria-label="更新今日" aria-describedby={update.firstNote?'brief-first-note':undefined} disabled={update.disabled} onClick={update.onClick}>{update.running?'正在更新…':'更新今日'}</button>{update.left&&<span className="brief-left-line">{update.left.message} · <button type="button" className="brief-left-open" onClick={update.left.onView}>查看</button></span>}{update.panel}</span></>}</div></header>;
}
export function WorkspaceReaderHeader({title,item,label,page,onBack,onFocus,focused,onClose,favorite,children}){
 // A book shows its own cover, as on its Library card.
 const titleOnly=item?.retention?.tier==='30';
 const url=item?.kind==='book'&&item.book?.edition_sha256?'/api/book-cover/'+item.book.edition_sha256:item?._podcast_artwork||item?._cover?.url||item?._channel_logo;
 return <header className="workspace-reader-header reader-top"><div className="reader-header-inner"><nav className="reader-breadcrumb" aria-label="面包屑"><button onClick={onBack}>{page}</button><span> / {label}</span><div className="reader-header-actions">{favorite&&<button type="button" className="favorite-toggle" aria-pressed={!!favorite.record} disabled={favorite.disabled} title={favorite.reason||(favorite.record?.agent_test?'测试记录':null)||undefined} onClick={favorite.onToggle}><FavoriteIcon/>{favorite.record?'已收藏':favorite.book?'收藏这本书':'收藏'}</button>}{onFocus&&<button onClick={onFocus}>{focused?'退出专注':'专注阅读'}</button>}{onClose&&<button aria-label="关闭阅读器" onClick={onClose}>关闭</button>}</div></nav><div className="reader-heading">{!titleOnly&&<div className="header-source-mark"><SourceMark url={url} label={item?.source?.name||'Book'} artwork={item?.kind==='episode'}/></div>}<div className="reader-title-group">{!titleOnly&&<div className="reader-identity"><SourceIdentity item={item} metadata={false}/><small>{label}</small></div>}<h1>{title}</h1>{!titleOnly&&<div className="reader-source-meta">{publishedDay(item?.source?.published_at)||'本地保留版本'}{item?.kind==='book'?(item.book?.format==='pdf'?' · PDF · 段落标注原书页码':' · EPUB · 无固定页码'):''}</div>}</div></div>{children}</div></header>;
}
export function CollectionTabs({items,value,onChange,label}){return <nav className="collection-tabs" role="tablist" aria-label={label}>{items.map(([id,text,count,note])=><button role="tab" key={id} aria-selected={id===value} onClick={()=>onChange(id)}>{text}{count!=null&&<small>{count}</small>}{note&&<small style={{opacity:.7}}>{note}</small>}</button>)}</nav>}
// A per-browser layout preference (localStorage) applied as a CSS variable on the app root, so it survives
// navigation and reloads and changing it re-renders nothing. Pointer drag, arrow keys (Shift = larger step),
// Home/End, and double-click / Enter to restore the default. `edge` says which side of the panel the divider sits on.
export function PanelDivider({cssVar,storageKey,min,limit,panel,edge='left',label,className=''}){
 const ref=useRef(null),[value,setValue]=useState(null);
 const root=()=>ref.current?.closest('.editorial-app');
 const apply=width=>{const r=root();if(!r)return;if(width==null)r.style.removeProperty(cssVar);else r.style.setProperty(cssVar,width+'px')};
 const bounds=()=>[min,Math.max(min,limit(ref.current))];
 const sync=()=>{const p=panel(ref.current);if(p)setValue(Math.round(p.getBoundingClientRect().width))};
 useLayoutEffect(()=>{let v=null;try{const raw=localStorage.getItem(storageKey);v=raw===null?null:Number(raw)}catch{}if(Number.isFinite(v)&&v>=min)apply(v);sync();window.addEventListener('resize',sync);return()=>window.removeEventListener('resize',sync)},[]);
 function set(width,persist){const[lo,hi]=bounds();const v=Math.round(Math.min(hi,Math.max(lo,width)));apply(v);setValue(v);if(persist)try{localStorage.setItem(storageKey,String(v))}catch{}}
 function reset(){try{localStorage.removeItem(storageKey)}catch{}apply(null);requestAnimationFrame(sync)}
 function drag(e){if(e.button!==0)return;e.preventDefault();const node=ref.current,start=e.clientX,base=panel(node).getBoundingClientRect().width,sign=edge==='left'?1:-1;let moved=false;node.setPointerCapture(e.pointerId);document.body.classList.add('is-resizing-collection');const width=ev=>base+sign*(ev.clientX-start);const move=ev=>{if(ev.clientX!==start)moved=true;if(moved)set(width(ev),false)};const end=ev=>{if(moved)set(width(ev),true);node.removeEventListener('pointermove',move);node.removeEventListener('pointerup',end);node.removeEventListener('pointercancel',end);document.body.classList.remove('is-resizing-collection')};node.addEventListener('pointermove',move);node.addEventListener('pointerup',end);node.addEventListener('pointercancel',end)}
 function key(e){const[lo,hi]=bounds(),current=panel(ref.current)?.getBoundingClientRect().width??value??lo,step=(e.shiftKey?64:16)*(edge==='left'?1:-1);const next={ArrowLeft:current-step,ArrowRight:current+step,Home:lo,End:hi}[e.key];if(next!=null){e.preventDefault();set(next,true)}else if(e.key==='Enter'){e.preventDefault();reset()}}
 return <div ref={ref} className={'panel-divider '+className} role="separator" aria-orientation="vertical" aria-label={label} aria-valuemin={min} aria-valuenow={value??undefined} tabIndex={0} title={label+'：拖动或用方向键调整；双击或 Enter 恢复默认'} onPointerDown={drag} onKeyDown={key} onDoubleClick={reset}/>;
}
const READER_MIN=480;
export function CollectionDivider(){
 return <PanelDivider className="collection-divider" cssVar="--collection-user" storageKey="personal-insight-collection-width-v1" min={240} label="调整列表宽度" panel={n=>n.parentElement.firstElementChild} limit={n=>Math.min(560,n.parentElement.clientWidth-READER_MIN)}/>;
}
export function RailDivider(){
 return <PanelDivider className="rail-divider" cssVar="--rail-user" storageKey="personal-insight-rail-width-v1" min={165} label="调整导航宽度" panel={n=>n.parentElement} limit={()=>260}/>;
}
export function InspectorDivider(){
 return <PanelDivider className="inspector-divider" edge="right" cssVar="--inspector-user" storageKey="personal-insight-inspector-width-v1" min={220} label="调整图谱与右侧面板宽度" panel={n=>n.nextElementSibling} limit={n=>n.parentElement.clientWidth-314}/>;
}
export function SectionDivider(){
 return <PanelDivider className="collection-divider section-divider" edge="right" cssVar="--section-user" storageKey="personal-insight-section-width-v1" min={140} label="调整右侧阅读目录宽度" panel={n=>n.nextElementSibling} limit={()=>360}/>;
}
export function CollectionEmpty({title,text}){return <section className="collection-empty"><h2>{title}</h2><p>{text}</p></section>}

function WorkspaceIcon({name}){const paths={brief:'M5 4h14v16H5z M8 8h8 M8 12h8 M8 16h5',library:'M4 5h4v15H4z M10 3h4v17h-4z M16 6l4-1 3 14-4 1z',insights:'M5 4h14v5H5z M4 12h7v8H4z M14 12h6v8h-6z',settings:'M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8 M12 2v3 M12 19v3 M2 12h3 M19 12h3 M5 5l2 2 M17 17l2 2 M5 19l2-2 M17 7l2-2',questions:'M12 3a7 7 0 0 0-4 12.7V18h8v-2.3A7 7 0 0 0 12 3z M9.5 21h5',search:'M17 17l5 5 M17 10a7 7 0 1 1-14 0 7 7 0 0 1 14 0'};return <svg className="workspace-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={paths[name]}/></svg>}
