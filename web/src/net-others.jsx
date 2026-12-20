import React,{useState,useMemo} from 'react';
import {PositionTag} from './viz.jsx';
import {othersFor} from './net-others.js';
// 12-11 W2 · 在文章里看它挂的问题: ONE component for both places that say where a point or answer of the open source hangs —
// the 有意思在哪 rows of the Reader 速览 (reader-viz.jsx PointsDoc) and the answer rows of "这一篇在网里" (net-strip.jsx). It renders 挂在「…」 and, only when
// that question really has other sources, "· 比较另外 N 篇 ▾"; open, it shows the question in full, the other sources (most material first, at most 5, then 还有 N 篇),
// each with the one sentence it hangs in this question with (as stored), a link to the question in the 网, and the source titles open that source in the Reader.
// Reads the cached net2 passed in as `net`; no fetch, no model. Open/closed is local state: browser Back from a source returns to the page, not to this fold.
export default function NetOthers({net,itemKey,mids,names,prefix='挂在',tag=true,onOpenSource=null,onNet=null}){
 const Wrap=tag?PositionTag:'span';
 const infos=useMemo(()=>(mids||[]).map(m=>othersFor(net,itemKey,m)),[net,itemKey,mids]);
 const [open,setOpen]=useState(null);
 const shown=open&&infos.find(x=>x&&x.mid===open&&x.total>0);
 return <>
  <Wrap>{prefix}{(mids||[]).map((mid,i)=>{
   const info=infos[i],name=names?.[i]??info?.name??'',label='「'+name+'」',n=info?.total||0,isOpen=open===mid;
   return <React.Fragment key={mid}>{i>0&&'、'}{n>0
    ?<button type="button" className="no-seg" aria-expanded={isOpen} aria-label={label+' · '+(isOpen?'收起比较':'比较另外 '+n+' 篇')} onClick={()=>setOpen(isOpen?null:mid)}>{label} · {isOpen?'收起比较':'比较另外 '+n+' 篇'} {isOpen?'▴':'▾'}</button>
    :label}</React.Fragment>})}</Wrap>
  {shown&&<div className="no-panel" role="region" aria-label={'「'+shown.name+'」的其他来源'}>
   {shown.question&&<p className="no-q"><b>「{shown.name}」</b>：{shown.question}</p>}
   {shown.rows.map(r=><div className="no-row" key={r.key}>
    <button type="button" className="no-title" title={'打开《'+r.title+'》'} onClick={()=>onOpenSource?.(r.key)}>{r.title}</button>
    <span className="no-text">{r.text}</span></div>)}
   <div className="no-foot"><span className="no-rest">{shown.rest>0?'还有 '+shown.rest+' 篇':''}</span>
    {onNet&&<button type="button" className="no-net" onClick={()=>onNet(shown.mid)}>在网里看这个问题 →</button>}</div>
  </div>}
 </>;
}
