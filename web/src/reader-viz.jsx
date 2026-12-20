import React,{createContext,useContext,useState,useEffect,useLayoutEffect,useRef,useMemo} from 'react';
import './reader-viz.css';
import {DocBlock,StatusTag,PositionTag,TypeTag,PositionTrack,Minimap} from './viz.jsx';
import {PointsLine} from './viz-lists.jsx';
import NetOthers from './net-others.jsx';
import {useJSON} from './youdianyisi.jsx';
import {sourcePoints,listPoints,looseWord} from './viz-data.js';
import {locateSpans,stackNotes} from './annotate.js';
import {BASIS} from './record-entry.js';
import {dropPointDuplicates,readingReceiptLine,pointRows,paragraphMap,recordModel,sectionParas,netNotes,ddNotes,solNotes,layerSets,totalMarks,questionNodes,usableRecord,isPodcastRecord,isV5Record,isBookRecord,pnum,timelineModel,paragraphAtMs,mmss,episodeAxis,pointParagraph,bookChapterModel,stripBlocks} from './reader-viz.js';
import {useFullStudy} from './book-b.jsx';
import {speakerNames} from './speakers.js';
import {bookChapterStudies} from './library.js';
// 有点意思 v2 · batch C: the article Reader (prototype frames v2.4 / v5 / v6 / v7). Pure presentation over stored data: the 有意思卡, net2,
// the reading record and the item's own paragraphs. Nothing here fetches except the stored card read, and nothing calls a model.
// Colour = layer: accent = 网, dd = 读透 · 论证, warm = 读透 · 解法.

// ---------- v2.4 · the dot row on the right of the tab bar (every tab) ----------
export function ReaderDots({net2,itemKey}){
 return <PointsLine info={listPoints(net2,itemKey)} reader/>;
}

// ---------- v5 · 速览: the card is read once and shared by the track and the 有意思在哪 block ----------
const InterestCtx=createContext(null);
export function InterestProvider({itemKey,reloadKey,children}){
 const {data}=useJSON(itemKey?'/api/youdianyisi/cards?key='+encodeURIComponent(itemKey):null,[reloadKey]);
 return <InterestCtx.Provider value={data?.card||null}>{children}</InterestCtx.Provider>;
}
function usePoints(item,net2){
 const card=useContext(InterestCtx);
 // 12-08: an episode's points are numbered in the order they are said (the card's own order is not time order), so pins, list and numbers agree.
 return {card,rows:useMemo(()=>{
  const rows=pointRows(card,net2,item?._key);
  if(item?.kind!=='episode'||!item._paragraphs)return rows;
  const pm=paragraphMap(item);
  return rows.map(r=>({r,p:pointParagraph(r,pm)||1e9})).sort((a,b)=>a.p-b.p||a.r.n-b.r.n).map((x,i)=>({...x.r,n:i+1}));
 },[card,net2,item])};
}

/** v5.1 · the full-text position track: N paragraphs as cells, a numbered pin per point at its paragraph. filled = in the net, hollow = in the pool. */
export function WhereTrack({item,net2}){
 if(item?.kind==='episode')return <EpisodeWhere item={item} net2={net2}/>;
 return <ArticleWhere item={item} net2={net2}/>;
}
const stateWord=r=>r.inNet?'挂在'+r.names.map(n=>'「'+n+'」').join('、'):looseWord(r);
const minuteTicks=dur=>{const step=dur>90*60000?30:dur>30*60000?20:10,out=[];for(let m=0;m*60000<=dur;m+=step)out.push(m);return out};
/** 12-08 · the minutes track of an episode: paragraph cells placed by start time (tinted by the speaker who talks most, when known), numbered pins at each point's paragraph, optional 主线 spans under it. */
function useWidth(fallback){
 const ref=useRef(null),[w,setW]=useState(fallback);
 useLayoutEffect(()=>{const el=ref.current;if(!el)return;const set=()=>{const n=Math.round(el.getBoundingClientRect().width);if(n>40)setW(n)};set();const ro=new ResizeObserver(set);ro.observe(el);return()=>ro.disconnect()},[]);
 return [ref,w];
}
/** The track drawn at its real pixel width (1 unit = 1px), so pins and labels keep a readable size at any column width. */
function FitTrack({fallback=300,...props}){
 const [ref,W]=useWidth(fallback);
 return <div ref={ref} className="ep-fit"><EpTrack {...props} W={W}/></div>;
}
function EpTrack({axis,pins,spans=[],W,onPin,onSpan,onJump,label,card}){
 // 12-09: many points in a narrow column (17 in the 速览 card) go on 2-3 rows, alternating, with smaller circles; a wide track (the 转录 tab) keeps one row of full-size pins.
 const n=pins.length,avail=W-20;let L=1;while(L<3&&(n-1)*(21/L)>avail)L++;
 const R=L>1?7:9,GAP=21/L,RW=2*R+3,Y=36+(L-1)*RW,CH=10,X=ms=>ms/axis.dur*W;
 const placed=pins.map(r=>{const c=axis.cells[r.p-1];return {r,cx:X(((c.from+c.to)/2))}}).sort((a,b)=>a.cx-b.cx);
 let last=-1e9;for(const q of placed){q.px=Math.max(q.cx,last+GAP,R+1);last=q.px}
 const over=last-(W-R-1);if(over>0)for(let i=placed.length-1,lim=W-R-1;i>=0;i--){placed[i].px=Math.min(placed[i].px,lim);lim=placed[i].px-GAP}
 placed.forEach((q,i)=>{q.cy=R+1+(i%L)*RW});
 const pinned=new Set(pins.map(r=>r.p));
 // 主线 spans: greedy lanes so spans that overlap in time sit on their own thin line
 const lanes=[];const placedSpans=spans.map(sp=>{let l=lanes.findIndex(end=>end<=X(sp.from)-4);if(l<0){l=lanes.length;lanes.push(0)}lanes[l]=X(sp.to);return {...sp,l}});
 const sy=Y+CH+7,SH=4,SG=15,ty=sy+(lanes.length?lanes.length*SG:0)+6,H=ty+14;
 const ticks=minuteTicks(axis.dur);
 return <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={label} onClick={onJump?(e=>{const b=e.currentTarget.getBoundingClientRect();onJump(Math.min(axis.dur,Math.max(0,(e.clientX-b.left)/b.width*axis.dur)))}):undefined} style={onJump?{cursor:'pointer'}:undefined}>
  {placed.map(({r,cx,px,cy})=><g key={r.n} className={'rv-pin'+(r.inNet?' is-in':r.state==='wait'?' is-wait':'')} role="button" tabIndex="0" aria-label={'第 '+r.n+' 个点，'+stateWord(r)} onClick={e=>{e.stopPropagation();onPin(r)}} onKeyDown={e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();onPin(r)}}}>
   <polyline points={`${px},${cy+R} ${px},${Y-13} ${cx},${Y-6} ${cx},${Y}`}/><circle cx={px} cy={cy} r={R}/><text x={px} y={cy+3.6} textAnchor="middle" style={R<9?{fontSize:10}:undefined}>{r.n}</text></g>)}
  {axis.cells.map(c=><rect key={c.n} className={'ep-cell'+(c.slot!=null?' spk-c'+c.slot:'')+(pinned.has(c.n)?' is-pin':'')} x={+X(c.from).toFixed(2)} y={Y} width={+Math.max(X(c.to)-X(c.from)-.5,.8).toFixed(2)} height={CH}/>)}
  {placedSpans.map(sp=>{const x0=+X(sp.from).toFixed(2),w=+Math.max(X(sp.to)-X(sp.from),3).toFixed(2),y0=sy+sp.l*SG,go=e=>{e.stopPropagation();onSpan?.(sp)};
   // 12-08 r3: the number sits under the span's start (inside the picture even for a thread that starts at 0:00) and the whole span + number is one button that jumps to the thread's note.
   return <g key={sp.n} className="ep-span" role={onSpan?'button':undefined} tabIndex={onSpan?0:undefined} aria-label={'主线第 '+sp.n+' 条，'+sp.heading} onClick={onSpan?go:undefined} onKeyDown={onSpan?(e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();go(e)}}):undefined}><title>{'主线第 '+sp.n+' 条 · '+sp.heading}</title>
    <rect className="ep-hit" x={x0} y={y0-2} width={Math.max(w,12)} height={SG} fill="transparent"/><rect className="ep-bar" x={x0} y={y0} width={w} height={SH} rx="1.5"/><text x={Math.max(x0,1)} y={y0+SH+9} textAnchor="start">{sp.n}</text></g>})}
  {ticks.map(m=><text key={m} className="ax" x={Math.min(Math.max(X(m*60000),8),W-8)} y={ty+8} textAnchor={m===0?'start':'middle'}>{m}′</text>)}
 </svg>;
}
function SpeakerKey({item,axis}){
 const sp=item._speakers;if(!axis.speakers)return null;const names=speakerNames(sp.speakers);
 return <p className="ep-key">{sp.speakers.map((s,i)=><span key={s.key}><i className={'spk-dot spk-c'+(i%5)} aria-hidden="true"/>{names[s.key]}</span>)}<span className="ep-key-note">格子 = 那一段谁说得多</span></p>;
}
function EpisodeWhere({item,net2}){
 const {rows}=usePoints(item,net2);
 const pm=useMemo(()=>paragraphMap(item),[item]);
 const axis=useMemo(()=>episodeAxis(item),[item]);
 const pins=useMemo(()=>rows.map(r=>({...r,p:pointParagraph(r,pm)})).filter(r=>r.p>0&&axis&&r.p<=axis.cells.length),[rows,pm,axis]);
 if(!rows.length||!axis||!pins.length)return null;
 const goCard=r=>document.getElementById('rv-point-'+r.n)?.scrollIntoView({block:'center',behavior:'smooth'});
 return <figure className="vz-fig rv-where rv-ep-where" aria-label="这一集的点在整集中的位置">
  <figcaption title="空心 = 未连上问题，实心 = 挂在网里"><span>{rows.length} 个点在整集的哪里 · {Math.round(axis.dur/60000)} 分钟</span></figcaption>
  <div className="rv-where-body">
   <FitTrack axis={axis} pins={pins} onPin={goCard} label={'整集 '+mmss(axis.dur)+'，'+pins.length+' 个点各在哪一段'}/>
   <SpeakerKey item={item} axis={axis}/>
  </div>
 </figure>;
}
function ArticleWhere({item,net2}){
 const {rows}=usePoints(item,net2);
 const pm=useMemo(()=>paragraphMap(item),[item]);
 const pins=rows.filter(r=>r.paragraph>0&&r.paragraph<=pm.total);
 if(!rows.length||!pm.total||!pins.length)return null;
 // ⑧ (12-06): this lives in the 300px right column of the shared Reader grid, so it is drawn at its own width (1 unit = 1px).
 const W=300,cw=W/pm.total,R=9,GAP=21,Y=36;
 // pins keep a minimum distance so neighbouring points never overlap; a bent stem still reaches the cell
 const placed=[...pins].sort((a,b)=>a.paragraph-b.paragraph).map(r=>({r,cx:(r.paragraph-1)*cw+cw/2}));
 let last=-1e9;for(const p of placed){p.px=Math.max(p.cx,last+GAP,R+1);last=p.px}
 const over=last-(W-R-1);if(over>0)for(let i=placed.length-1,lim=W-R-1;i>=0;i--){placed[i].px=Math.min(placed[i].px,lim);lim=placed[i].px-GAP}
 const cells=[];for(let i=0;i<pm.total;i++)cells.push(<rect key={i} className={pins.some(r=>r.paragraph===i+1)?'pin':'c'} x={+(i*cw).toFixed(2)} y={Y} width={+Math.max(cw-.8,.8).toFixed(2)} height="10"/>);
 const goCard=n=>document.getElementById('rv-point-'+n)?.scrollIntoView({block:'center',behavior:'smooth'});
 return <figure className="vz-fig rv-where" aria-label="这一篇的点在全文中的位置">
  <figcaption title="实心 = 挂在网里，空心 = 在池里（还没连上问题）"><span>这一篇的 {rows.length} 个点在哪、去了哪</span><span>全文 {pm.total} 段</span></figcaption>
  <div className="rv-where-body">
   <svg viewBox={`0 0 ${W} 64`} role="img" aria-label={'全文 '+pm.total+' 段，'+pins.length+' 个点各在哪一段'}>
    {placed.map(({r,cx,px})=><g key={r.n} className={'rv-pin'+(r.inNet?' is-in':r.state==='wait'?' is-wait':'')} role="button" tabIndex="0" aria-label={'第 '+r.n+' 个点，'+(r.inNet?'挂在网里':looseWord(r))} onClick={()=>goCard(r.n)} onKeyDown={e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();goCard(r.n)}}}>
     <polyline points={`${px},${R*2+2} ${px},${R*2+5} ${cx},${Y-6} ${cx},${Y}`}/><circle cx={px} cy={R+1} r={R}/><text x={px} y={R+4.6} textAnchor="middle">{r.n}</text></g>)}
    {cells}
    <text className="ax" x="0" y="62">开头</text><text className="ax" x={W} y="62" textAnchor="end">结尾 · 共 {pm.total} 段</text>
   </svg>
   <ol className="rv-where-list">{rows.map(r=><li key={r.n}><b>{r.n}</b>{r.inNet?<PositionTag>{'挂在'+r.names.map(n=>'「'+n+'」').join('、')}</PositionTag>:<span>{looseWord(r)}</span>}</li>)}</ol>
  </div>
 </figure>;
}

/** v5.2 / v5.3 · 有意思在哪: the same document block as 为何推荐. Per point: number + type on the left; point (bold) -> position tag + locate (12-06 r3: no 凭什么 and no per-row source caption here; the 原文 notes keep the evidence). No quote. */
export function PointsDoc({item,net2,onLocate,onOpenSource=null,onNet=null}){
 const {rows}=usePoints(item,net2);
 if(!rows.length)return null;
 return <div className="rv-points"><DocBlock title={<span data-reading-section="有意思在哪">有意思在哪</span>} tag={<><StatusTag ai>AI 解读</StatusTag><span className="vz-caption">{rows.length} 个点</span></>}
  rows={rows.map(r=>({label:<span className="rv-pl"><span className="rv-pn">{r.n}</span><TypeTag>{r.kind}</TypeTag></span>,
   children:<div id={'rv-point-'+r.n} className="rv-point"><p className="rv-pt">{r.point}</p>
    {(r.who.length>0||r.exchange)&&<p className="rv-who">{[r.who.join(' · '),r.exchange].filter(Boolean).join(' — ')}</p>}
    <div className="rv-meta">{r.inNet?<NetOthers net={net2} itemKey={item?._key} mids={r.mids} names={r.names} onOpenSource={onOpenSource} onNet={onNet}/>:null}
     {onLocate&&r.quote&&<button type="button" className="vz-link rv-locate" onClick={()=>onLocate(r)}>{item?.kind==='episode'?'在转录中定位 →':'在原文中定位 →'}</button>}</div></div>}))}/></div>;
}

// ---------- v6 · 原文: three side-note layers + minimap ----------
const LAYERS=[['pt','点'],['net','网'],['dd','论证'],['sol','解法']];
const ORDER={pt:0,net:1,dd:2,sol:3};
const canHighlight=()=>typeof CSS!=='undefined'&&!!CSS.highlights&&typeof Highlight!=='undefined';
const scroller=root=>root?.closest('.reading-scroll')||root?.closest('.reader-scroll');
function textNodes(el){const out=[],w=document.createTreeWalker(el,NodeFilter.SHOW_TEXT,{acceptNode:n=>n.parentElement?.closest('small,button')||!n.data.trim()?NodeFilter.FILTER_REJECT:NodeFilter.FILTER_ACCEPT});let n;while((n=w.nextNode()))out.push(n);return out}

export function OriginalLayers({item,net2,record,look,onLookDone,focusReq,children}){
 const pm=useMemo(()=>paragraphMap(item),[item]);
 const model=useMemo(()=>usableRecord(record)?recordModel(record):{secs:[],num:{},sols:[]},[record]);
 const dd=useMemo(()=>ddNotes(model,pm.total),[model,pm.total]);
 const sol=useMemo(()=>solNotes(model,pm.total),[model,pm.total]);
 // 12-08 r3 · 点 layer: one note per 有意思卡 point at its paragraph, numbered exactly like the pins and 有意思在哪 (needs an InterestProvider above; none = no 点 notes).
 const {rows:prows}=usePoints(item,net2);
 const secOf=useMemo(()=>{const m=usableRecord(record)&&isPodcastRecord(record)?recordModel(record).secs.map(s=>({n:s.n,set:sectionParas(s)})):[];return n=>m.find(x=>x.set.has(n))?.n||0},[record]);
 const pt=useMemo(()=>prows.map(r=>({id:'pt-'+r.n,n:pointParagraph(r,pm),pn:r.n,kind:r.kind,text:r.point,row:r})).filter(x=>x.n>0&&x.n<=pm.total).sort((a,b)=>a.n-b.n||a.pn-b.pn),[prows,pm]);
 const net=useMemo(()=>dropPointDuplicates(netNotes(net2,item,pm),pt),[net2,item,pm,pt]);
 const sets=useMemo(()=>layerSets(net,dd,sol),[net,dd,sol]);
 const [on,setOn]=useState({pt:true,net:true,dd:true,sol:true}),[only,setOnly]=useState(false),[open,setOpen]=useState(null),[vp,setVp]=useState(null),[openPt,setOpenPt]=useState(()=>new Set());
 const textRef=useRef(null),colRef=useRef(null),noteRefs=useRef({}),els=useRef([]);
 // a podcast 主线 chip counts the lines (sections) like the track and the 读透 header do, not the 2-3 side notes each line has
 const counts={pt:pt.length,net:net.length,dd:record&&isPodcastRecord(record)?new Set(dd.map(x=>x.sec)).size:dd.length,sol:sol.length};
 const shown=useMemo(()=>[...(on.pt?pt.map(x=>({...x,layer:'pt'})):[]),...(on.net?net.map(x=>({...x,layer:'net'})):[]),...(on.dd?dd.map(x=>({...x,layer:'dd'})):[]),...(on.sol?sol.map(x=>({...x,layer:'sol'})):[])]
  .sort((a,b)=>a.n-b.n||ORDER[a.layer]-ORDER[b.layer]),[on,pt,net,dd,sol]);
 const idToN=useMemo(()=>new Map(pm.ids.map((id,i)=>[id,i+1]).filter(x=>x[0])),[pm]);
 const active=on.dd?dd.find(x=>x.id===open):null;

 // One pass: filter paragraphs, mark the evidence of the open 论证 note, mark 解法 quotes, then place every note level with its paragraph.
 useLayoutEffect(()=>{
  const root=textRef.current,col=colRef.current;if(!root||!col)return;
  let frame=0;
  const pass=()=>{
   const body=root.querySelector(pm.episode?'.transcript-paragraphs':'.source-body')||root;
   els.current=pm.ids.map(id=>id?body.querySelector('[id="'+pm.prefix+id+'"]'):null);
   const noted=new Set(shown.map(x=>x.n));let run=0;
   for(const el of body.children){
    const n=idToN.get((el.id||'').replace(pm.prefix,'')),keep=!only||(n&&noted.has(n));
    if(keep){if(only&&run>0)el.setAttribute('data-rv-gap',String(run));else el.removeAttribute('data-rv-gap');el.removeAttribute('data-rv-hide');run=0}
    else{el.setAttribute('data-rv-hide','1');el.removeAttribute('data-rv-gap');if(n)run++}
   }
   for(const el of root.querySelectorAll('[data-rv-evidence],[data-rv-context]')){el.removeAttribute('data-rv-evidence');el.removeAttribute('data-rv-context')}
   if(active){for(const n of active.context||[])els.current[n-1]?.setAttribute('data-rv-context','1');for(const n of active.anchors)els.current[n-1]?.setAttribute('data-rv-evidence','1')}
   if(canHighlight()){
    const ranges=[];
    if(on.sol)for(const s of sol)for(const q of s.quotes){const el=els.current[q.n-1];if(!el)continue;const nodes=textNodes(el),spans=locateSpans(nodes.map(x=>x.data),q.quote);
     if(spans)for(const [i,from,to] of spans){const r=document.createRange();r.setStart(nodes[i],from);r.setEnd(nodes[i],to);ranges.push(r)}}
    CSS.highlights.set('rv-sol',new Highlight(...ranges));
   }
   const base=root.getBoundingClientRect().top,items=[];
   for(const x of shown){const el=noteRefs.current[x.id],pe=els.current[x.n-1];if(!el)continue;
    if(!pe||pe.hasAttribute('data-rv-hide')){el.style.display='none';continue}
    el.style.display='';items.push({id:x.id,top:pe.getBoundingClientRect().top-base,height:el.offsetHeight})}
   let bottom=0;for(const p of stackNotes(items,10)){const el=noteRefs.current[p.id];if(el){el.style.top=p.top+'px';bottom=Math.max(bottom,p.top+p.height)}}
   col.style.minHeight=bottom+'px';
   upd();
  };
  const later=()=>{cancelAnimationFrame(frame);frame=requestAnimationFrame(pass)};
  const sc=scroller(root);
  let vf=0;
  function upd(){
   const box=sc?.getBoundingClientRect();if(!box)return;let lo=0,hi=0;
   els.current.forEach((el,i)=>{if(!el||el.hasAttribute('data-rv-hide'))return;const r=el.getBoundingClientRect();if(r.bottom>box.top&&r.top<box.bottom){if(!lo)lo=i+1;hi=i+1}});
   setVp(prev=>{const next=lo?{at:(lo-1)/pm.total,len:(hi-lo+1)/pm.total}:null;return JSON.stringify(prev)===JSON.stringify(next)?prev:next});
  }
  const onScroll=()=>{cancelAnimationFrame(vf);vf=requestAnimationFrame(upd)};
  pass();
  const mo=new MutationObserver(later);mo.observe(root,{childList:true,subtree:true});
  const ro=new ResizeObserver(later);ro.observe(root);
  sc?.addEventListener('scroll',onScroll,{passive:true});
  return()=>{cancelAnimationFrame(frame);cancelAnimationFrame(vf);mo.disconnect();ro.disconnect();sc?.removeEventListener('scroll',onScroll);if(canHighlight())CSS.highlights.delete('rv-sol')};
 },[pm,shown,only,active,sol,on.sol,idToN,openPt]);

 const goTo=n=>{ // scroll the Reader so paragraph n (or the next visible one) sits near the top
  const sc=scroller(textRef.current);let el=null;
  for(let k=n;k<=pm.total&&!el;k++){const e=els.current[k-1];if(e&&!e.hasAttribute('data-rv-hide'))el=e}
  if(!el||!sc)return false;
  sc.scrollTo({top:sc.scrollTop+el.getBoundingClientRect().top-sc.getBoundingClientRect().top-90,behavior:'smooth'});return true;
 };
 // 12-08 r3: bring a point (kind 'pt', n = its number) or a 主线 thread (kind 'dd', n = its number) into view with its paragraph AND its side note, and flash both.
 const focusNote=(kind,n)=>{
  const note=kind==='pt'?pt.find(x=>x.pn===n):[...dd.filter(x=>x.sec===n)].sort((a,b)=>a.n-b.n||a.para-b.para)[0];
  if(!note)return false;
  setOn(o=>o[kind]?o:{...o,[kind]:true});setOnly(false);
  const go=k=>{
   const el=noteRefs.current[note.id],pe=els.current[note.n-1],sc=scroller(textRef.current);
   if(!el||!pe||!sc||el.style.display==='none'||pe.hasAttribute('data-rv-hide')){if(k<25)setTimeout(()=>go(k+1),120);return}
   const box=sc.getBoundingClientRect(),pr=pe.getBoundingClientRect(),nr=el.getBoundingClientRect();
   let d=pr.top-box.top-90;const over=nr.bottom-d-(box.bottom-24);if(over>0)d+=over;d=Math.min(d,pr.top-box.top-12);
   sc.scrollTo({top:Math.max(0,sc.scrollTop+d),behavior:'smooth'});
   pe.classList.remove('rv-flash');el.classList.remove('rv-hit');void el.offsetWidth;pe.classList.add('rv-flash');el.classList.add('rv-hit');
   setTimeout(()=>{pe.classList.remove('rv-flash');el.classList.remove('rv-hit')},2600);
  };
  setTimeout(()=>go(0),60);return true;
 };
 const focusRef=useRef(focusNote);focusRef.current=focusNote;
 useEffect(()=>{const h=e=>{const {kind,n}=e.detail||{};if(focusRef.current(kind,n))e.preventDefault()};window.addEventListener('rv-focus',h);return()=>window.removeEventListener('rv-focus',h)},[]);
 // Arriving from 有意思在哪 "在转录中定位 / 在原文中定位": after the Reader has put the paragraph in view, land on the point's own note too.
 useEffect(()=>{
  if(!focusReq?.n)return;let tries=0,t;const go=()=>{if(focusRef.current('pt',focusReq.n)||tries++>25)return;t=setTimeout(go,150)};t=setTimeout(go,450);return()=>clearTimeout(t);
 },[focusReq?.at]);
 // Arriving from 读透 "在原文里看 →": 论证 layer on, that section's first note open, scrolled to its first paragraph.
 useEffect(()=>{
  if(!look)return;
  setOn(o=>({...o,dd:true}));
  const note=dd.find(x=>x.sec===look.sec&&x.para===0)||dd.find(x=>x.sec===look.sec);if(note)setOpen(note.id);
  let tries=0;const go=()=>{if(goTo(look.n)||tries++>25)return;setTimeout(go,120)};const t=setTimeout(go,200);onLookDone?.();
  return()=>clearTimeout(t);
 },[look?.at]);

 // 12-06 r3: an article without 旁注 still gets the full-text minimap (no chips: there is nothing to switch); podcasts keep their plain transcript.
 if(!pm.total||(!pt.length&&!net.length&&!dd.length&&!sol.length&&pm.episode))return children;
 const noNotes=!pt.length&&!net.length&&!dd.length&&!sol.length;
 const N=pm.total,H=Math.max(160,Math.min(520,N*4));
 const blocks=[];for(let n=1;n<=N;n++){const at=(n-1)/N,len=1/N;
  if(on.net&&sets.net.has(n))blocks.push({at,len,kind:'net',x:0,w:8});if(on.dd&&sets.dd.has(n))blocks.push({at,len,kind:'dd',x:8,w:7});if(on.sol&&sets.sol.has(n))blocks.push({at,len,kind:'sol',x:15,w:7})}
 const toggle=k=>setOn(o=>({...o,[k]:!o[k]}));
 return <div className={'rv-orig'+(on.net?'':' rv-net-off')+(noNotes?' rv-nonotes':'')}>
  {!noNotes&&<div className="rv-layers" role="group" aria-label="旁注层">
   <span className="vz-caption">旁注</span>
   {LAYERS.filter(([k])=>counts[k]>0).map(([k,l0])=>{const label=k==='dd'&&isPodcastRecord(record)?'主线':l0;return <button key={k} type="button" className={'rv-chip is-'+k+(on[k]?' on':'')} aria-pressed={on[k]} disabled={!counts[k]} onClick={()=>toggle(k)}><i/>{label} {counts[k]}</button>})}
   <span className="rv-sep"/><button type="button" className={'rv-chip'+(only?' on':'')} aria-pressed={only} onClick={()=>setOnly(!only)}>只看有旁注的段落</button>
  </div>}
  <div className="rv-body">
   <div className="rv-text" ref={textRef}>{children}</div>
   <aside className="rv-col" ref={colRef} aria-label="旁注">
    {shown.map(x=>x.layer==='pt'?<article key={x.id} ref={el=>{noteRefs.current[x.id]=el}} className="rv-note is-pt" data-point={x.pn}><small><b>点 {x.pn}</b> · {x.kind}{secOf(x.n)>0&&' · 在主线 '+secOf(x.n)+' 内'}</small>
      <p className={'rv-pt-text'+(openPt.has(x.id)?'':' is-clamp')}>{x.text}</p>
      <p className="rv-pt-state">{stateWord(x.row)}{x.text.length>44&&<button type="button" className="rv-more" aria-expanded={openPt.has(x.id)} onClick={()=>setOpenPt(s=>{const n=new Set(s);n.has(x.id)?n.delete(x.id):n.add(x.id);return n})}>{openPt.has(x.id)?'收起 ▴':'展开 ▾'}</button>}</p></article>
     :x.layer==='net'?<article key={x.id} ref={el=>{noteRefs.current[x.id]=el}} className="rv-note is-net"><small>网 · 「{x.name}」的{x.role}</small><p>{x.text}</p></article>
     :x.layer==='dd'?<article key={x.id} ref={el=>{noteRefs.current[x.id]=el}} className={'rv-note is-dd'+(open===x.id?' is-open':'')} data-sec={x.sec}><small>{isPodcastRecord(record)?'读透 · 主线第 '+x.sec+' 条':'读透 · 论证第 '+x.sec+' 节'}</small><h5>{x.heading}</h5>
      {open===x.id?<><p className="rv-full">{x.text}</p><p className="rv-basis-line">依据：左侧加竖线的 {x.anchors.length} 段{x.context?.length>0&&<> · 淡线是前后相邻的 {x.context.length} 段（上下文，不是引用）</>}</p></>:<p>{x.first}</p>}
      <button type="button" className="rv-more" aria-expanded={open===x.id} onClick={()=>setOpen(open===x.id?null:x.id)}>{open===x.id?'收起 ▴':'展开 ▾'}</button></article>
     :<article key={x.id} ref={el=>{noteRefs.current[x.id]=el}} className="rv-note is-sol"><small>读透 · 解法</small><h5>{x.solution}</h5>{x.when&&<p>适用：{x.when}</p>}</article>)}
   </aside>
   <div className="rv-mini"><Minimap blocks={blocks} viewport={vp} height={H} onJump={f=>goTo(Math.min(N,Math.floor(f*N)+1))} label={'全文 '+N+' 段缩略，点击跳转'}/><span className="vz-caption">全文 {N} 段</span></div>
  </div>
 </div>;
}

// ---------- v7 · 读透: 论证 -> 问题 -> 解法, one tab ----------
/** 12-06: each 读透 section's title row carries its paragraph bar on the right (static, never sticky). */
const SecTop=({head,bar})=><div className="rv-sec-top">{head}{bar}</div>;
const SecBar=({total,marks,label})=><div className="rv-allbar"><PositionTrack total={total} marks={marks} width={300} label={label}/></div>;
export const SecHead=({n,kind,title,note})=><h3 className="rv-sec-h" data-reading-section={title}><span className={'rv-sn is-'+kind}>{n}</span><span>{title}</span>{note&&<small>{note}</small>}</h3>;

const EP_BASIS={author:'出自说话人',ai:'AI 归纳',mixed:'部分出自说话人，部分是 AI 归纳'};
function SolutionFull({c,ep=false}){
 return <div className="rv-sol-full">
  {c.gist&&<p>{c.gist}</p>}
  {c.check?.q&&<p className="vz-caption">{(ep?EP_BASIS:BASIS)[c.check.basis]||BASIS.ai}</p>}
  {c.ask?.length>0&&<><b>自问</b><ol>{c.ask.map((a,k)=><li key={k}>{a}</li>)}</ol></>}
  {c.overturns&&<><b>它推翻了什么</b><p>{c.overturns}</p></>}
  {c.examples?.length>0&&<><b>{ep?'说话人的例子':'作者的例子'}</b><ul>{c.examples.map((x,k)=><li key={k}>{x}</li>)}</ul></>}
  {c.why&&<><b>为什么成立</b><p>{c.why}</p></>}
  {c.quotes?.length>0&&<><b>{ep?'转录引文':'原文'}</b>{c.quotes.map((x,k)=><blockquote key={k}>{x.quote}</blockquote>)}</>}
  {c.warned&&<><b>{ep?'说话人的提醒':'作者的提醒'}</b><p>{c.warned}</p></>}
 </div>;
}

/** One question of a podcast v5 读透: the 网's question by its short name (a button to that question on the 网 page) or 新问题; its answer, 竞争解释 and 反转条件; the full answer folds. No ids on screen. */
function EpQuestion({q,N,open,onToggle,onNet,qMarks,src='转录'}){
 return <div className="rv-node rv-ep-node" data-v3-note={q.qid}>
  <div className="rv-qhead">{q.isNew?<StatusTag>新问题</StatusTag>:q.name?<button type="button" className="rv-nettag rv-qname" title="在网里打开这个问题" onClick={()=>onNet?.(q.mid)}><PositionTag>网 · 「{q.name}」</PositionTag></button>:null}
   {q.kind&&<span className="vz-caption">{q.kind}</span>}</div>
  <p className="rv-q">{q.text||'（问题文本未记录）'}</p>
  {q.answer&&<p className="rv-a">{q.answer}</p>}
  {q.alternative&&<p className="rv-alt"><b>竞争解释</b>{q.alternative}</p>}
  {q.reversal&&<p className="rv-alt"><b>反转条件</b>{q.reversal}</p>}
  {open&&<div className="rv-a-full">{q.fullText&&<p>{q.fullText}</p>}{q.quote&&<blockquote>{q.quote}</blockquote>}</div>}
  {N>0&&(q.quoteN>0||q.secIds.length>0)&&<div className="rv-nbar"><PositionTrack total={N} marks={qMarks(q)} width={300} stretch label={'这个问题的回答引用的'+src+'段'}/></div>}
  {(q.fullText||q.quote)&&<button type="button" className="vz-link" aria-expanded={open} onClick={onToggle}>完整回答 {open?'▴':'▾'}</button>}
 </div>;
}

export function DutouView({item,record,trial,net2,tagsFor,onLook,onNet,pm:pmGiven,secCtl,tools}){
 const model=useMemo(()=>recordModel(record),[record]);
 const pm=useMemo(()=>pmGiven||paragraphMap(item),[item,pmGiven]);
 const net=useMemo(()=>netNotes(net2,item,pm),[net2,item,pm]);
 const dd=useMemo(()=>ddNotes(model,pm.total),[model,pm.total]);
 const sol=useMemo(()=>solNotes(model,pm.total),[model,pm.total]);
 const sets=useMemo(()=>layerSets(net,dd,sol),[net,dd,sol]);
 const netQ=useMemo(()=>Object.fromEntries((net2?.questions||[]).map(q=>[q.mid,q])),[net2]);
 const Q=useMemo(()=>questionNodes(record,trial,tagsFor,netQ),[record,trial,tagsFor,netQ]);
 const [openSecI,setOpenSec]=useState(()=>new Set([1])),[openSol,setOpenSol]=useState(()=>new Set()),[openQ,setOpenQ]=useState(()=>new Set());
 const N=pm.total;
 const flip=(set,setSet,k)=>setSet(prev=>{const n=new Set(prev);n.has(k)?n.delete(k):n.add(k);return n});
 const openSec=secCtl?secCtl.open:openSecI,flipSec=n=>secCtl?secCtl.toggle(n):flip(openSecI,setOpenSec,n);  // secCtl: the book page owns the sections' open state (all collapsed; expand all / collapse all)
 const book=isBookRecord(record),podcast=isPodcastRecord(record)||book,v5=isV5Record(record),src=isPodcastRecord(record)?'转录':'原文',unit=book?'这一章':podcast?'这一集':'这一篇';  // 12-07 r6: v4 = threads as sections (title 主线), speakers under each, no 解法 / 问题; 12-09: v5 = the article's 读透 shape, 主线 wording kept for an episode
 const linked=[...Q.up,...Q.down].filter(q=>v5?q.inNet:q.net.length).length,nQ=Q.up.length+Q.down.length,nNew=[...Q.up,...Q.down].filter(q=>q.isNew).length;
 const secParas=Object.fromEntries(model.secs.map(s=>[s.id,sectionParas(s)]));
 // A question / solution bar: its own quoted paragraphs in the section colour, the paragraphs of the 论证 sections it rests on in light 论证.
 const itemMarks=(own,secIds,kind)=>{const m={};for(const id of secIds)for(const n of secParas[id]||[])if(n<=N)m[n-1]='lt';for(const n of own)if(n&&n<=N)m[n-1]=kind;return m};
 const unionMarks=list=>Object.assign({},...list.map(x=>Object.fromEntries(Object.entries(x).filter(([,v])=>v==='lt'))),...list.map(x=>Object.fromEntries(Object.entries(x).filter(([,v])=>v!=='lt'))));
 const qMarks=q=>itemMarks([q.quoteN],q.secIds,'net');
 const solOwn=c=>c.pids.map(pnum).filter(Boolean);
 const sMarks=c=>itemMarks(solOwn(c),c.sections||[],'sol');
 const toSection=n=>document.querySelector('[data-sec-n="'+n+'"]')?.scrollIntoView({block:'start',behavior:'smooth'});
 const node=q=><div className="rv-node" key={q.qid} data-v3-note={q.qid}>
  <p className="rv-q">{q.text||'（问题文本未记录）'}</p>{q.answer&&<p className="rv-a">{q.answer}</p>}
  <div className="rv-tags">{q.full===true&&<StatusTag>完整回答</StatusTag>}{q.full===false&&<StatusTag>部分回答</StatusTag>}
   <StatusTag>{q.others>0?'另有 '+q.others+' 篇也回答':'这一篇提出'}</StatusTag>
   {q.net.map(t=><button key={t.mid} type="button" className="rv-nettag" title="在网里打开这个问题" onClick={()=>onNet?.(t.mid)}><PositionTag>网 · 「{t.name}」</PositionTag></button>)}</div>
  {N>0&&(q.quoteN>0||q.secIds.length>0)&&<div className="rv-nbar"><PositionTrack total={N} marks={qMarks(q)} width={300} stretch label={'这个问题的回答引用的原文段'}/></div>}</div>;
 const enode=q=>v5?<EpQuestion key={q.qid} q={q} N={N} open={openQ.has(q.qid)} onToggle={()=>flip(openQ,setOpenQ,q.qid)} onNet={onNet} qMarks={qMarks} src={src}/>:node(q);
 return <article className="rv-dutou">
  {(!podcast||v5)&&record.thesis?.title&&record.thesis.title!==item?.title&&<h2 className="rv-thesis">{record.thesis.title}</h2>}
  {record.thesis?.text&&<p className="rv-lead">{record.thesis.text}</p>}
  {record.net_points&&<p className="net-muted">{readingReceiptLine(record.net_points)}</p>}
  {tools}
  <section className="rv-sec" aria-label="论证">
   <SecTop head={<SecHead n="1" kind="dd" title={podcast?'主线':'论证'} note={model.secs.length+(podcast?' 条':' 节')+' · AI 解读'}/>}
    bar={N>0&&<SecBar total={N} marks={totalMarks(sets)} label={podcast?'全文 '+N+' 段，主线引用了哪些段':'全文 '+N+' 段，三种来源各引用了哪些段'}/>}/>
   <div className="rv-chainwrap">
   <div className="rv-chain">{model.secs.map(s=>{const open=openSec.has(s.n),ps=sectionParas(s),marks={};for(const n of ps)marks[n-1]='dd';
    const firstN=Math.min(...[...ps],Infinity);
    return <div key={s.id} className={'rv-cn'+(open?' on':'')} data-v3-section={s.id} data-sec-n={s.n}>
     <div className="rv-no">{s.n}</div>
     <div className="rv-cb"><h4>{s.heading}</h4>{s.speakers.length>0&&<small className="rv-who">{s.speakers.join(' · ')}</small>}{open?s.paras.map((p,i)=><p key={i} className="rv-full">{p.text}</p>):<p>{secCtl?s.paras[0]?.text||s.first:s.first}</p>}
      <div className="rv-tk"><span>{s.paras.length} 段解读</span><button type="button" className="vz-link" aria-expanded={open} onClick={()=>flipSec(s.n)}>{open?'收起 ▴':'展开 ▾'}</button>
       {Number.isFinite(firstN)&&<button type="button" className="vz-link rv-look" onClick={()=>onLook?.({sec:s.n,n:firstN})}>{podcast&&!book?'在转录里看 →':'在原文里看 →'}</button>}</div></div>
     <div className="rv-ct">{N>0&&<PositionTrack total={N} marks={marks} width={300} label={'论证第 '+s.n+' 节引用的原文段'}/>}</div>
    </div>})}</div>
   </div>
   {record.boundary&&<div className="rv-bdry"><span>边界</span><p>{record.boundary}</p></div>}
  </section>

  {nQ>0&&<section className="rv-sec" aria-label="问题">
   <SecTop head={<SecHead n="2" kind="net" title="问题" note={v5?unit+'回答了 '+nQ+' 个问题 · '+linked+' 个是网里已有的问题'+(nNew?' · '+nNew+' 个新问题':''):'这一篇回答了 '+nQ+' 个问题 · '+linked+' 个连到网里'}/>}
    bar={N>0&&<SecBar total={N} marks={unionMarks([...Q.up,...Q.down].map(qMarks))} label={'全文 '+N+' 段，问题的回答引用了哪些段'}/>}/>
   <div className="rv-tree">
    {Q.up.length>0&&<><div className="rv-lev"><span className="rv-lab">大问题</span><div className="rv-nodes">{Q.up.map(enode)}</div></div><div className="rv-conn"/></>}
    <div className="rv-lev"><span className="rv-lab">{unit}</span><div className="rv-me">{record.thesis?.title}</div></div>
    {Q.down.length>0&&<><div className="rv-conn"/><div className="rv-lev"><span className="rv-lab">子问题</span><div className="rv-nodes">{Q.down.map(enode)}</div></div></>}
   </div></section>}

  {(!podcast||v5)&&model.sols.length>0&&<section className="rv-sec" aria-label="解法">
   <SecTop head={<SecHead n="3" kind="sol" title="解法" note={model.sols.length+' 张'}/>}
    bar={N>0&&<SecBar total={N} marks={unionMarks(model.sols.map(sMarks))} label={'全文 '+N+' 段，解法卡引用了哪些段'}/>}/>
   <div className="rv-sols">{model.sols.map(c=>{const open=openSol.has(c.index),hasBar=N>0&&(solOwn(c).length>0||(c.sections||[]).length>0);return <div key={c.index} className="rv-solrow"><article className="rv-sol" data-solution={c.index}>
    <h4>{c.solution}</h4>
    {c.when&&<p className="rv-w"><span>适用</span>{c.when}</p>}
    {c.check?.q&&<div className="rv-fork"><p className="rv-fq">先判断：{c.check.q}</p><div className="rv-fb"><p><b>是</b>{c.check.yes}</p><p><b>否</b>{c.check.no}</p></div></div>}
    {c.sectionNumbers.length>0&&<div className="rv-chips">{c.sectionNumbers.map(n=><button key={n} type="button" className="vz-tag vz-tag-status rv-basis-chip" aria-label={podcast?'依据主线第 '+n+' 条':'依据论证第 '+n+' 节'} onClick={()=>toSection(n)}>{(podcast?'主线 ':'论证 ')+n}</button>)}</div>}
    {hasBar&&<div className="rv-nbar"><PositionTrack total={N} marks={sMarks(c)} width={300} stretch label={'这张解法卡引用的原文段'}/></div>}
    <button type="button" className="vz-link" aria-expanded={open} onClick={()=>flip(openSol,setOpenSol,c.index)}>完整卡片 {open?'▴':'▾'}</button>
    {open&&<SolutionFull c={c} ep={podcast&&!book}/>}</article>
    {/* 12-17: the card's bar sits in the right rail beside it, like 论证 (layout-1217.css); the in-card copy is hidden there */}
    {hasBar&&<div className="rv-solside"><PositionTrack total={N} marks={sMarks(c)} width={300} stretch label={'这张解法卡引用的原文段'}/></div>}</div>})}</div>
  </section>}
 </article>;
}


// ---------- v9 · 播客 · 转录: whole-episode track (12-08: one row, same language as the 速览 位置卡) ----------
/** One row of paragraph cells over the minutes (tinted by speaker when known), point pins above, 主线 as thin numbered spans under it. Click anywhere to jump to that paragraph. */
export function EpisodeTimeline({item,record,net2}){
 const {rows}=usePoints(item,net2);
 const pm=useMemo(()=>paragraphMap(item),[item]);
 const axis=useMemo(()=>episodeAxis(item),[item]);
 const model=useMemo(()=>usableRecord(record)?recordModel(record):null,[record]);
 const tl=useMemo(()=>model?timelineModel(item,model):null,[item,model]);
 const pins=useMemo(()=>rows.map(r=>({...r,p:pointParagraph(r,pm)})).filter(r=>r.p>0&&axis&&r.p<=axis.cells.length),[rows,pm,axis]);
 if(!axis)return null;
 const spans=(tl?.rows||[]).map(r=>({n:r.n,heading:r.heading,firstPara:r.ticks[0].n,from:r.from,to:Math.max(item._paragraphs[r.ticks.at(-1).n-1]?.end_ms||0,r.to)}));
 // 12-08 r3: a pin or a 主线 span asks the 旁注 layer (OriginalLayers, same tab) to scroll to the paragraph AND its note and flash both; a bare click on the track only moves to the time.
 const jump=n=>{const p=item._paragraphs[n-1],el=p&&document.getElementById(p.id);if(!el)return;el.scrollIntoView({block:'start',behavior:'smooth'});el.classList.add('rv-flash');setTimeout(()=>el.classList.remove('rv-flash'),1600)};
 const focus=(kind,n,fallbackPara)=>{if(!document.querySelector('.rv-col')||!window.dispatchEvent(new CustomEvent('rv-focus',{detail:{kind,n},cancelable:true})))return;jump(fallbackPara)};
 return <figure className="vz-fig rv-where rv-ep-track" aria-label="整集位置" title="点击任意位置跳到那一段">
  <figcaption><span>整集 {Math.round(axis.dur/60000)} 分钟{pins.length>0&&<> · {pins.length} 个点</>}{spans.length>0&&<> · {spans.length} 条主线</>}</span></figcaption>
  <FitTrack fallback={680} axis={axis} pins={pins} spans={spans} onPin={r=>focus('pt',r.n,r.p)} onSpan={sp=>focus('dd',sp.n,sp.firstPara)} onJump={ms=>jump(paragraphAtMs(item._paragraphs,ms))} label={'整集 '+mmss(axis.dur)+'，点和主线的位置'}/>
 </figure>;
}

// ---------- v8 · 书 ----------
/** Chapter strip: one block per part, width = text length; blue-grey = 已读透, warm dots above = number of methods; front matter dashed grey; current chapter outlined; click switches. */
export function BookStrip({book,items,saved,assessments,current,onSelect}){
 const blocks=useMemo(()=>stripBlocks(book,items,saved,assessments),[book,items,saved,assessments]);
 if(!blocks.length)return null;
 const done=blocks.filter(b=>b.read).length,cur=blocks.find(b=>b.item===current);
 return <figure className="vz-fig rv-strip"><figcaption><span>全书 {blocks.length} 个部分：宽度 = 篇幅，<i className="sw is-dd"/>已读透（{done} 个），<i className="sw is-sol dot"/>= 方法数</span><span>{cur?'当前：'+(/^\d+$/.test(cur.label)?'第 '+cur.label+' 章':cur.title):''}</span></figcaption>
  <div className="rv-chs" role="list" aria-label="全书章节">{blocks.map(b=><button key={b.item} type="button" role="listitem" className={'rv-ch'+(b.front?' is-front':'')+(b.read?' is-read':'')+(b.item===current?' is-current':'')} style={{flexGrow:Math.max(b.len,500),flexBasis:0}} title={b.title+(b.read?' · 已读透':b.front?'':' · 还没有读透')} disabled={!b.available} aria-current={b.item===current?'true':undefined} onClick={()=>onSelect(b.item)}>
   <span className="rv-chm">{Array.from({length:b.methods},(_,i)=><i key={i}/>)}</span><span className="rv-chb"/><span className="rv-chl">{b.label}</span></button>)}</div></figure>;
}

/** The chapter's 读透: 论证 (with a page track per section) -> 方法. No 问题 section: a book has no questions hung in the net. */
export function BookDutou({book,items,saved,assessments,current,legacyDeep,legacyMethods}){
 const rows=useMemo(()=>bookChapterStudiesRow(book,items,saved,assessments,current),[book,items,saved,assessments,current]);
 const {full}=useFullStudy(rows);
 const a=full?.analysis;
 const m=useMemo(()=>a&&Array.isArray(a.sections)&&a.sections.length?bookChapterModel(a):null,[a]);
 const [openSec,setOpenSec]=useState(()=>new Set([1])),[openM,setOpenM]=useState(()=>new Set());
 useEffect(()=>{setOpenSec(new Set([1]));setOpenM(new Set())},[current]);
 const legacy=(deepOpen)=><>{legacyDeep&&(deepOpen?<details className="deep-legacy rv-legacy"><summary>完整分析（旧版读透呈现，含替代解释、边界与反转条件）· 展开对照</summary>{legacyDeep}</details>:legacyDeep)}{legacyMethods&&<details className="deep-legacy rv-legacy"><summary>旧版方法：保存与组合 · 展开对照</summary>{legacyMethods}</details>}</>;
 if(!m)return legacy(false);
 const flip=(set,setSet,k)=>setSet(prev=>{const n=new Set(prev);n.has(k)?n.delete(k):n.add(k);return n});
 const title=rows.chapter.title,num=/^(\d+)\s+(.*)$/.exec(title);
 return <article className="rv-dutou rv-book">
  <small className="rv-kicker">{num?'第 '+num[1]+' 章 '+num[2]:title}</small>
  <h2 className="rv-thesis rv-book-title">{a.title}</h2>
  <section className="rv-sec rv-sec-first" aria-label="论证">
   <SecHead n="1" kind="dd" title="论证" note={m.secs.length+' 节 · AI 解读'}/>
   <div className="rv-chain">{m.secs.map(s=>{const open=openSec.has(s.n),marks={};for(const pg of s.pages)marks[pg-m.p0]='dd';
    return <div key={s.n} className={'rv-cn'+(open?' on':'')} data-sec-n={s.n}>
     <div className="rv-no">{s.n}</div>
     <div className="rv-cb"><h4>{s.heading}</h4>{open&&s.paras.map((t,i)=><p key={i} className="rv-full">{t}</p>)}
      <div className="rv-tk"><span>{s.paras.length} 段解读</span><button type="button" className="vz-link" aria-expanded={open} onClick={()=>flip(openSec,setOpenSec,s.n)}>{open?'收起 ▴':'展开 ▾'}</button></div></div>
     <div className="rv-ct">{m.span>0&&<PositionTrack total={m.span} marks={marks} width={300} label={'论证第 '+s.n+' 节引用的页'}/>}</div>
    </div>})}</div>
  </section>
  <section className="rv-sec" aria-label="方法">
   <SecHead n="3" kind="sol" title="方法" note={m.methods.length?m.methods.length+' 个':''}/>
   {!m.methods.length?<p className="rv-none">这一章没有提出可复用的方法。</p>:<div className="rv-sols">{m.methods.map((x,i)=>{const open=openM.has(i);return <article key={x.id||i} className="rv-sol">
    <h4>{x.name}</h4>{x.question&&<p className="rv-w">{x.question}</p>}
    {(x.use||x.limits)&&<button type="button" className="vz-link" aria-expanded={open} onClick={()=>flip(openM,setOpenM,i)}>完整卡片 {open?'▴':'▾'}</button>}
    {open&&<div className="rv-sol-full">{x.use&&<><b>用于</b><p>{x.use}</p></>}{x.limits&&<><b>局限</b><p>{x.limits}</p></>}{x.adaptation&&<><b>改写说明</b><p>{x.adaptation}</p></>}</div>}</article>})}</div>}
  </section>
  {legacy(true)}
 </article>;
}
function bookChapterStudiesRow(book,items,saved,assessments,current){
 return bookChapterStudies(book,items,saved,assessments).find(r=>r.chapter.item===current)||null;
}
