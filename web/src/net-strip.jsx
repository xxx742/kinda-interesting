import React,{useState,useMemo} from 'react';
import {articleStrip,netEntries,answerSummary,miniGraph,locateQuote,revealAnswer} from './net-locate.js';
import {KIND_ZH,trunc,episodeNetCopy} from './net-model.js';
import NetOthers from './net-others.jsx';
// W3/W4 (dec05 conform): "这一篇在网里" at the top of 速览. Left a mini graph (this source in the middle, the questions it feeds, up to 3
// other sources per question; node outline = question type), right the list of answers this source hangs in the net, each with a jump.
// Reads the cached net2 and the open Reader item; no fetch, no model. Collapsed state is remembered in localStorage.
const KEY='yds-net-strip-collapsed',SHOWN=3;
const TYPE_DASH={'技术与能力':'','人与关系':'5 3','组织与制度':'1.5 2.5','市场与竞争':'7 2 1.5 2','认知与判断':'2 2 8 2'};
const read=()=>{try{return localStorage.getItem(KEY)==='1'}catch{return false}};
const write=v=>{try{localStorage.setItem(KEY,v?'1':'0')}catch{}};
const tabButton=name=>[...document.querySelectorAll('[role="tab"]')].find(b=>b.textContent.trim()===name);
function whenReady(fn,tries=40){let n=0;const t=setInterval(()=>{n++;if(fn()||n>=tries)clearInterval(t)},150)}
const flash=el=>{el.classList.add('net-flash');setTimeout(()=>el.classList.remove('net-flash'),2600)};

export function MiniGraph({g,onOpen}){
 const W=330,H=138,n=g.questions.length,cx=W/2-(n===1?55:0),cy=62;
 const nodes=g.questions.map((q,i)=>{const a=Math.PI+i*2*Math.PI/n,c=Math.cos(a);
  if(n===1)return {q,x:cx+110,y:cy,dir:1};return {q,x:cx+c*104,y:cy+Math.sin(a)*34,dir:c>=0?1:-1}});
 return <svg className="nstrip-graph" viewBox={`0 0 ${W} ${H}`} role="img" aria-label="这一篇连到的问题和这些问题里的其他来源">
  {nodes.map(({q,x,y,dir})=><g key={q.mid}>
   <line className="nstrip-edge" x1={cx} y1={cy} x2={x} y2={y}/>
   {q.others.map((o,j)=>{const k=q.others.length,ox=x+dir*50,oy=y+(j-(k-1)/2)*17;
    return <g key={o.key}><line className="nstrip-edge nstrip-edge-o" x1={x} y1={y} x2={ox} y2={oy}/><rect className="nstrip-other" x={ox-9} y={oy-6} width="18" height="12" rx="3" style={{stroke:'var(--muted)'}}><title>{o.title}</title></rect></g>})}
  </g>)}
  <rect className="nstrip-me" x={cx-26} y={cy-11} width="52" height="22" rx="5"/><text className="nstrip-me-t" x={cx} y={cy+4} textAnchor="middle" fontSize="11">这一篇</text>
  {nodes.map(({q,x,y})=><g key={q.mid} className="nstrip-q" role="button" tabIndex={0} aria-label={q.name+' · 在网里打开'} onClick={()=>onOpen?.(q.mid)} onKeyDown={e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();onOpen?.(q.mid)}}}>
   <title>{q.name+(q.type?' · 节点描边 = 类型：'+q.type:'')}</title>
   <circle cx={x} cy={y} r="15" className="nstrip-qc" strokeDasharray={TYPE_DASH[q.type]||''}/>
   <text x={x} y={y+30} textAnchor="middle" className="nstrip-qname" fontSize="10">{trunc(q.name,9)}</text>
  </g>)}
 </svg>;
}

export default function NetStrip({net,itemKey,onOpen,item=null,onSource=null,onDeep=null,dutou=null,onOpenSource=null}){
 const [collapsed,setCollapsed]=useState(read),[all,setAll]=useState(false);
 const entries=useMemo(()=>netEntries(net,itemKey),[net,itemKey]);
 const g=useMemo(()=>miniGraph(net,itemKey),[net,itemKey]);
 const episode=item?.kind==='episode',transcribed=!!item?.transcript?.segments?.length;
 const epLine=episode&&!entries.length?episodeNetCopy(transcribed,dutou):null;
 if(epLine)return <p className="nstrip-line" aria-label="这一集还没进网"><b>这一集还没进网</b> · {epLine}</p>;
 if(!g||!entries.length)return null;
 const sum=answerSummary(entries),shown=all?entries:entries.slice(0,SHOWN),rest=entries.slice(shown.length);
 const hasPoint=entries.some(e=>e.kind==='point');
 const toggle=()=>{const v=!collapsed;setCollapsed(v);write(v)};
 const jump=e=>{
  if(e.kind==='answer'){onDeep?.();whenReady(()=>revealAnswer(document.querySelector('.reader-scroll,.reading-scroll')||document,{qid:e.m.qid,question:e.m.question}))}
  else if(e.kind==='point'){const loc=item&&locateQuote(item,e.m.quote);if(!loc)return;
   if(loc.kind==='transcript')window.dispatchEvent(new CustomEvent('transcript-navigate',{detail:{segmentId:loc.id}}));
   else{onSource?.();whenReady(()=>{const el=document.getElementById('original-'+loc.id);if(!el)return false;el.scrollIntoView({block:'center',behavior:'smooth'});flash(el);return true})}}
  else{const b=tabButton('方法');b?.click()}
 };
 const jumpLabel=e=>episode?'定位':e.kind==='answer'?'对应小节':'定位';
 return <section className={'nstrip'+(collapsed?' is-collapsed':'')} aria-label="这一篇在网里">
  <header className="nstrip-head"><b>这一篇在网里{episode&&transcribed&&(hasPoint?' · 已转录，有点':' · 已转录')}</b>
   <button type="button" className="nstrip-fold" aria-expanded={!collapsed} onClick={toggle}>{collapsed?'展开 ▾':'收起 ▴'}</button></header>
  {!collapsed&&<>
   {!episode&&sum.total>0&&<p className="nstrip-sum">这一篇的读透有 {sum.total} 条回答挂在网里<span>（{sum.text}）</span><button type="button" className="nstrip-see" onClick={()=>setAll(true)}>看这 {sum.total} 条</button></p>}
   <div className="nstrip-body">
    <div className="nstrip-left"><MiniGraph g={g} onOpen={onOpen}/><small>每个问题最多再画 3 篇其他来源</small></div>
    <ul className="nstrip-list">
     {shown.map((e,i)=><li key={e.m.uid||i}><p className="nstrip-text">{e.text}</p>
      <div className="nstrip-meta">{!episode&&KIND_ZH[e.kind]+' · '}<NetOthers net={net} itemKey={itemKey} mids={[e.mid]} names={[e.name]} prefix="挂在：" tag={false} onOpenSource={onOpenSource} onNet={onOpen}/></div><button type="button" className="nstrip-jump" onClick={()=>jump(e)}>{jumpLabel(e)}</button></li>)}
     {rest.length>0&&<li className="nstrip-more"><button type="button" onClick={()=>setAll(true)}>还有 {rest.length} 条（挂在{[...new Set(rest.map(e=>e.name))].map(n=>'「'+n+'」').join('、')}）</button></li>}
    </ul>
   </div></>}
 </section>;
}

// W3 #7: the link after the 为何推荐 items. Sources carry no direction annotation yet (user decision): a click shows that, goes nowhere, calls nothing.
export function NetDirection({net,itemKey}){
 const [note,setNote]=useState(false);
 if(!articleStrip(net,itemKey))return null;
 return <p className="net-direction"><button type="button" className="net-direction-link" onClick={()=>setNote(true)}>在网里按这个方向看 →</button>{note&&<span role="status" className="net-direction-note">方向未标注</span>}</p>;
}
