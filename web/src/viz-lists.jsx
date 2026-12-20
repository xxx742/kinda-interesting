import React,{useRef,useState,useMemo} from 'react';
import {usePresentationSlot} from './presentation.js';
import FavoriteMark from './favorite-mark.jsx';
import {FadeImg} from './loading.jsx';
import {ListRow} from './viz.jsx';
import {parisDay,lastDays,dayCounts,mdLabel,positionCounts,MATERIAL_KINDS} from './viz-data.js';
// 有点意思 v2 · batch B: the list row shared by 今日 and 资料库 (prototype v2.3 / v4.4) and the two 资料库 figures (v4.2 / v4.3).
// Pure presentation over stored data; nothing here calls a model.

const [pointClass,answerClass,solutionClass]=MATERIAL_KINDS.map(([, ,cls])=>cls);

export function PointsLine({info,reader=false}){
 if(!info)return null;
 const {inNet,pool,answers,solutions,waiting,text}=info;
 const groups=[[pointClass,inNet],['is-pool',pool],[answerClass,answers],[solutionClass,solutions],['is-wait',waiting]].filter(([,n])=>n>0);
 const dots=groups.flatMap(([cls,count])=>Array.from({length:count},(_,i)=><i key={cls+i} className={'vz-point '+cls}/>));
 return <span className={'vz-pointsline'+(reader?' rv-dots':'')+(dots.length<=5?' is-inline':'')} title={text}><span className="vz-points" aria-hidden="true">{dots}</span><span className="vz-pointsline-text">{text}</span></span>;
}

/** List row (prototype ①): 56px thumbnail (same-width empty slot without one) → 来源 · 类型 · 日期 → 标题 → 速览 (two lines, hover = full; only when an AI 速览 exists) → 点排. */
export function FeedListRow({meta,title,info,cover,excerpt,selected,onClick,dataKey,pending=null,retracted=false,favorite,edition,coverSlot}){
 const [failed,setFailed]=useState(null),slot=usePresentationSlot(pending);
 return <ListRow className={'feed-row'+(edition?' book-edition-card':'')+(selected?' is-selected':'')} data-item-key={dataKey} data-edition={edition} onClick={onClick}>
  <span className={meta==null?'vz-li-main':'vz-li'}>{meta!=null&&<span className="vz-li-cv" ref={slot}>{coverSlot||(cover&&failed!==cover?<FadeImg key={cover} src={cover} alt="" loading="lazy" referrerPolicy="no-referrer" onError={()=>setFailed(cover)}/>:null)}</span>}
   <span className="vz-li-main">{meta!=null&&<small className="vz-li-meta">{meta}</small>}<span className="vz-li-title">{title}<FavoriteMark favorite={favorite}/></span>{excerpt&&<span className="vz-li-ex" title={excerpt}>{excerpt}</span>}{retracted&&<small className="retract-list-mark">已退回</small>}</span>
   {!retracted&&<PointsLine info={info}/>}</span>
 </ListRow>;
}
export const kindZh=k=>k==='episode'?'播客':k==='book'?'书':'文章';
export const rowMeta=(source,kind,iso,retentionTier)=>retentionTier==='30'?null:source+' · '+kindZh(kind)+' · '+(mdLabel(parisDay(iso))||'日期未提供');

/** v4.2 · publish date, last 35 local days, article / podcast colours. Drag a range to filter the list (click one bar = that day; click again to clear). */
export function PublishBars({items,from,to,onRange,today=parisDay(new Date()),label='发布时间 · 近 35 天',countFn=dayCounts,ariaLabel='近 35 天每天的发布数；拖动选择日期范围筛选列表'}){
 const days=useMemo(()=>lastDays(today,35),[today]),bars=useMemo(()=>countFn(items,days),[countFn,items,days]);
 const [drag,setDrag]=useState(null),ref=useRef(null);
 const totalOf=b=>b.article+b.episode+(b.book||0);
 const W=300,H=34,bw=W/days.length,max=Math.max(1,...bars.map(totalOf));
 const idxAt=e=>{const r=ref.current.getBoundingClientRect();return Math.max(0,Math.min(days.length-1,Math.floor((e.clientX-r.left)/r.width*days.length)))};
 const lo=days.indexOf(from),hi=days.indexOf(to);
 const sel=drag?[Math.min(drag.a,drag.b),Math.max(drag.a,drag.b)]:(from||to)&&(lo>=0||hi>=0)?[lo>=0?lo:0,hi>=0?hi:days.length-1]:null;
 const commit=d=>{const a=Math.min(d.a,d.b),b=Math.max(d.a,d.b);if(a===b&&from===days[a]&&to===days[a])onRange('','');else onRange(days[a],days[b])};
 const n=sel?bars.slice(sel[0],sel[1]+1).reduce((s,b)=>s+totalOf(b),0):null;
 return <figure className="vz-fig vz-bars"><figcaption><span>{label} <i className="sw is-a"/>文章 <i className="sw is-e"/>播客{bars.some(b=>b.book>0)&&<> <i className="sw is-b"/>书</>}</span>
   <span>{sel?<>{mdLabel(days[sel[0]])}{sel[0]!==sel[1]&&'–'+mdLabel(days[sel[1]])} · {n} 条 {!drag&&<button className="vz-link" onClick={()=>onRange('','')}>清除</button>}</>:'拖动选日期'}</span></figcaption>
  <svg ref={ref} viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none" role="img" aria-label={ariaLabel} style={{touchAction:'none',cursor:'crosshair'}}
   onPointerDown={e=>{try{e.currentTarget.setPointerCapture(e.pointerId)}catch{}const i=idxAt(e);setDrag({a:i,b:i})}}
   onPointerMove={e=>drag&&setDrag({...drag,b:idxAt(e)})}
   onPointerUp={()=>{if(drag){commit(drag);setDrag(null)}}} onPointerCancel={()=>setDrag(null)}>
   {bars.map((b,i)=>{const ha=b.article/max*(H-6),he=b.episode/max*(H-6),hb=(b.book||0)/max*(H-6);return <g key={b.day}>
    <rect className="hit" x={i*bw} y="0" width={bw} height={H}/>
    {ha>0&&<rect className="a" x={i*bw+.6} y={H-ha} width={bw-1.6} height={ha}/>}{he>0&&<rect className="e" x={i*bw+.6} y={H-ha-he} width={bw-1.6} height={he}/>}{hb>0&&<rect className="b" x={i*bw+.6} y={H-ha-he-hb} width={bw-1.6} height={hb}/>}
    {ha+he+hb===0&&<rect className="z" x={i*bw+.6} y={H-1} width={bw-1.6} height="1"/>}</g>})}
   {sel&&<rect className="sel" x={sel[0]*bw} y="1" width={(sel[1]-sel[0]+1)*bw} height={H-1}/>}
  </svg><div className="axis" aria-hidden="true">{days.map((d,i)=>i%7===0&&<span key={d}>{mdLabel(d)}</span>)}</div></figure>;
}

/** v4.3 · 在网里的位置 for the items that have points: 桥 / 挂在网里 / 只在池里; click a segment to filter, click again to clear. */
export const POS_SEGMENTS=[['bridge','桥','is-bridge'],['linked','挂在网里','is-linked'],['pool','只在池里','is-pool']];
export function PositionBar({items,net2,value,onChange,total=null,word='篇'}){
 const c=useMemo(()=>positionCounts(items,net2),[items,net2]);
 if(!net2)return null;
 const all=total==null?items.length:total,inn=c.inNet,rest=Math.max(0,all-c.withPoints),n=x=>x.toLocaleString('en-US');
 const toggle=id=>onChange(value[0]===id?[]:[id]);
 const cls=id=>(value[0]===id?' on':'')+(value.length&&value[0]!==id?' off':'');
 const segs=POS_SEGMENTS.filter(([id])=>c[id]>0);
 return <figure className="vz-fig vz-posbar"><figcaption><span>在网里的位置 · 共 {n(all)} {word}，网里 {inn} {word}{c.pool>0&&`，只在池里 ${c.pool} ${word}`}</span><span>点一段筛选</span></figcaption>
  <div className="vz-seg vz-seg-main" role="group" aria-label="在网里的位置（分母为当前分类全部条数）">{segs.map(([id,label,k])=><button key={id} className={k+cls(id)} style={{flex:c[id]}} aria-pressed={value[0]===id} title={label+' '+c[id]} onClick={()=>toggle(id)}/>)}{rest>0&&<i className="is-rest" style={{flex:rest}} title={'还没进网 '+n(rest)}/>}</div>
  {inn>0&&<><div className="vz-zoom-k">↑ 网里的 {inn} {word}放大</div>
  <div className="vz-seg vz-seg-zoom" role="group" aria-label="网里的部分（放大）">{segs.filter(([id])=>id!=='pool').map(([id,label,k])=><button key={id} className={k+cls(id)} style={{flex:c[id]}} aria-pressed={value[0]===id} title={label+' '+c[id]} onClick={()=>toggle(id)}>{c[id]}</button>)}</div></>}
  <div className="vz-seg-key">{segs.map(([id,label,k])=><button key={id} className={value[0]===id?'on':''} onClick={()=>toggle(id)}><i className={k}/>{label} {c[id]}</button>)}{rest>0&&<span><i className="is-rest"/>还没进网 {n(rest)}</span>}</div></figure>;
}

/** v10 · per-source publish sparkline: the last 35 local days from the items' own published_at (not sync history; the product has none).
 *  green = article source, blue-grey = podcast; the right side says the total and the last publish day, or that nothing is new in 35 days. */
export function SourceSpark({items,kind,today=parisDay(new Date())}){
 const days=lastDays(today,35),c=dayCounts(items,days),max=Math.max(1,...c.map(b=>b.article+b.episode));
 const W=175,H=26,bw=W/days.length,last=[...c].reverse().find(b=>b.article+b.episode>0);
 const all=items.map(x=>parisDay(x.source?.published_at)).filter(Boolean).sort().pop();
 return <div className="vz-spark"><svg viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none" role="img" aria-label="近 35 天每天的发布数（按发布时间，不是同步记录）">
   {c.map((b,i)=>{const v=b.article+b.episode,h=v?Math.max(3,v/max*(H-2)):1.2;return <rect key={b.day} className={v?(kind==='podcast'?'e':'a'):'z'} x={i*bw+.4} y={H-h} width={bw-1} height={h}/>})}</svg>
  <span><b>{items.length}</b> · {last?'最近 '+mdLabel(last.day):'近 35 天无新内容'}{!last&&all&&' · 最近 '+mdLabel(all)}</span></div>;
}
