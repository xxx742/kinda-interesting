import React,{useState,useEffect} from 'react';
import './youdianyisi.css';
import FavoriteMark from './favorite-mark.jsx';
import {useJSON} from './youdianyisi.jsx';
import {logView} from './view-log.js';
import AnimDots from './anim-dots.jsx';
import {RUNNING_LINE} from './focus-hold.js';
import {bandGrowing,bandShown,bandSegments,bandQuiet,bandCaption,bandWaitNote,bandOpenGroup,bandToggleGroup,bandNewQuestions,bandAttachedGroups} from './youdianyisi.js';
// 今日 top card (12-06 r4): one card in the 资料库 visual language (.vz-top / .vz-fig / .vz-seg). The Daily Brief tabs (精选 / 最近发布) sit on top, then
// 「网今天长了什么」 with the 去向条 and its legend; the groups below open by clicking a segment. Reads stored files only; no button here calls a model.
// 读透 only opens the Deep Dive tab (it never starts one); 在网里看 → opens 网 with the question selected; 来自 … opens that source.
const KEY='yds-band-open'; // remembered across visits: '1' open, '0' collapsed
const readOpen=()=>{try{return localStorage.getItem(KEY)!=='0'}catch{return true}};

const Link=({children,...p})=><button type="button" className="yds-link" {...p}>{children}</button>;

function Point({row,onOpen,favorite}){
 return <div className="yds-pt-wrap"><p className="yds-pt">{row.text}</p>
  {row.title&&row.key&&<div className="yds-src">来自 <Link title={row.title} onClick={()=>{logView('card',row.key,row.pid);onOpen?.(row.key)}}>{row.title}<FavoriteMark favorite={favorite}/> →</Link></div>}</div>;
}

function NewGroup({band,onNet,onOpen,favorites}){
 const qs=bandNewQuestions(band);
 return <section className="yds-grow" aria-label="长出新问题"><h4><span>长出新问题 · {qs.length}</span></h4>
  {qs.map(q=><div className="yds-q" key={q.mid}>
   <div className="nm">「{q.name}」</div>
   {q.question&&<p className="qs">{q.question}</p>}
   <div className="meta"><span>{q.dots.length>0&&<span className="yds-dots" aria-hidden="true">{q.dots.map(d=><i key={d.pid} className={d.new?'f':''}/>)}</span>}{q.dots.length>0?`新点 ${q.today} 个 + 原来池里 ${q.before} 个`:`新点 ${q.points.length} 个`}</span><Link onClick={()=>onNet?.(q.mid)}>在网里看 →</Link></div>
   {q.points.map(r=><Point key={r.pid} row={r} onOpen={onOpen} favorite={favorites?.[r.key]}/>)}</div>)}</section>;
}

function AttachedGroup({band,onOpen,favorites}){
 const groups=bandAttachedGroups(band),[open,setOpen]=useState('');
 const total=groups.reduce((n,g)=>n+g.points.length,0);
 return <section className="yds-grow" aria-label="挂进已有问题"><h4><span>挂进已有问题 · {total}</span></h4>
  {groups.map(g=><div className="yds-q" key={g.mid}>
   <button type="button" className="yds-qrow" aria-expanded={open===g.mid} onClick={()=>setOpen(open===g.mid?'':g.mid)}><span className="nm">「{g.name}」</span><span className="yds-plus">+{g.points.length}</span><span className="yds-caret" aria-hidden="true">{open===g.mid?'▴':'▾'}</span></button>
   {open===g.mid&&g.points.map(r=><Point key={r.pid} row={r} onOpen={onOpen} favorite={favorites?.[r.key]}/>)}</div>)}</section>;
}

function PoolGroup({band,onOpen,favorites}){
 const rows=band.pool_list||[],[open,setOpen]=useState(false);
 return <section className="yds-grow yds-pool" aria-label="留在池里"><h4><span>留在池里 · {rows.length} 个点</span><button type="button" className="yds-fold" aria-expanded={open} onClick={()=>setOpen(v=>!v)}>{open?'收起 ▴':'展开 ▾'}</button></h4>
  <p className="why">这些点目前没有连上问题。{rows.some(r=>r.retry_state==='exhausted')&&'已用完三次自动尝试的点不会再自动匹配。'}</p>
  {open&&rows.map(r=><div key={r.pid}><Point row={r} onOpen={onOpen} favorite={favorites?.[r.key]}/>
   <small>{({exhausted:'已用完三次自动尝试',retired:'已停止自动匹配',eligible:'仍可参与自动匹配'})[r.retry_state]||'自动匹配状态未记录'}</small></div>)}</section>;
}

export default function TodayBand({tabs,reloadKey,onNet,onRead,onOpenSource,favorites,sourceFailures=0,onOpenSettingsData=null,running=false}){
 const {data}=useJSON('/api/youdianyisi/today-band',[reloadKey]);
 const [open,setOpen]=useState(readOpen);
 const [group,setGroup]=useState(null); // null = the default group; '' = all closed
 const shown=bandShown(data);
 useEffect(()=>{if(shown)logView('today',data.day,'band')},[shown,data?.day]);
 if(!shown)return <div className="vz-top yds-today">{tabs}{running&&<p className="yds-running" role="status">{RUNNING_LINE}<AnimDots/></p>}</div>;
 const set=v=>{setOpen(v);try{localStorage.setItem(KEY,v?'1':'0')}catch{}};
 const quiet=running||bandQuiet(data),segs=bandSegments(data),cap=bandCaption(data,running),w=data.worth_reading;
 const total=segs.reduce((n,s)=>n+s.n,0),current=bandOpenGroup(group,data),note=bandWaitNote(data);
 const pick=id=>{setGroup(bandToggleGroup(current,id));if(!open)set(true)};
 const hasBody=!running&&(!quiet||!!w);
 return <div className="vz-top yds-today">{tabs}
  <div className="vz-figs"><figure className="vz-fig" aria-label="网今天长了什么">
   <figcaption role={running?'status':undefined}><span><b>{cap.lead}{cap.dots&&<AnimDots/>}</b>{cap.rest}</span>{hasBody&&<button type="button" className="yds-fold" aria-expanded={open} onClick={()=>set(!open)}>{open?'收起 ▴':'展开 ▾'}</button>}</figcaption>
   {!quiet&&total>0&&<>
    <div className="vz-seg vz-seg-zoom" role="group" aria-label="今天新点的去向">{segs.filter(s=>s.n>0).map(s=>s.id==='rest'
     ?<i key={s.id} className="is-rest yds-wait" style={{flex:s.n}} title={s.label+' '+s.n+' 个点'}>{s.n} 个点</i>
     :<button type="button" key={s.id} className={s.cls+(current===s.id?' on':'')} style={{flex:s.n}} aria-pressed={current===s.id} title={s.label+' '+s.n+' 个点'} onClick={()=>pick(s.id)}>{s.n} 个点</button>)}</div>
    <div className="vz-seg-key">{segs.map(s=>s.id==='rest'?(s.n>0&&<span key={s.id}><i className="is-rest"/>{s.label} {s.n} 个点</span>):<button type="button" key={s.id} className={current===s.id?'on':''} onClick={()=>pick(s.id)}><i className={s.cls}/>{s.label} {s.n} 个点</button>)}</div>
    {open&&note&&!bandGrowing(data)&&<p className="yds-waitnote">{note}</p>}</>}
   {sourceFailures>0&&<div className="yds-fail-row"><button type="button" className="yds-link" onClick={onOpenSettingsData}>{sourceFailures} 个来源这次没取到内容 →</button></div>}
  </figure></div>
  {open&&!quiet&&current==='new'&&<NewGroup band={data} favorites={favorites} onNet={onNet} onOpen={onOpenSource}/>}
  {open&&!quiet&&current==='attached'&&<AttachedGroup band={data} favorites={favorites} onOpen={onOpenSource}/>}
  {open&&!quiet&&current==='pool'&&<PoolGroup band={data} favorites={favorites} onOpen={onOpenSource}/>}
  {open&&!running&&w&&<div className="yds-read"><span className="k">值得读透 · 挂在「{w.question_name}」上，还没读透</span>
   <div className="t"><span title={w.title}>{w.title}<FavoriteMark favorite={favorites?.[w.key]}/>{w.publisher?' · '+w.publisher:''}</span><Link onClick={()=>onRead?.(w.key)}>读透 →</Link></div></div>}
 </div>;
}
