// Question atlas demo (?pi_layout=ladder, 2026-11-15). Pure functions over /api/atlas; no DOM, fetch or storage.
// The node is a question shared across sources. One source's map, top to bottom: the questions it answers (U:qid), the
// source (C), the questions it opens (D:qid); under the selected question, where it connects (O:key another source that
// answers it, R:qid a broader or narrower question from another source); under a selected source, the questions that
// source answers (H:qid), marked when one is also a question this source answers: the two meet there.
// Selection is {q, o, h}: the question on this source's map, the connection under it, the question under that.
import {questionEcho} from './ladder.js';

export const REACTIONS=[['interesting','有意思'],['deepen','值得深入'],['later','可以看看'],['pass','跳过']];
export const reactionOf=(reactions,qid)=>reactions?.[qid]?.value||null;
export const nextReaction=(reactions,qid,value)=>reactionOf(reactions,qid)===value?'clear':value;
export function withReaction(reactions,qid,value){const next={...(reactions||{})};if(value==='clear')delete next[qid];else next[qid]={value};return next}

export const qidOf=id=>/^[UDRH]:/.test(id||'')?id.slice(2):null;
export const nodeOf=(ladder,qid)=>ladder.up.find(n=>n.qid===qid)||ladder.down.find(n=>n.qid===qid)||null;

// Where a question on this map connects: other sources that answer it (with a map when they have one, else from the
// library's mechanism graph) and broader / narrower questions from other sources.
export function connections(atlas,graph,ladder,qid){
 const q=atlas.questions[qid];if(!q)return [];
 const out=[],seen=new Set([ladder.key]);
 for(const s of q.sources)if(!seen.has(s.key)){seen.add(s.key);out.push({id:'O:'+s.key,type:'other',key:s.key,title:s.title,kind:s.kind_label,hasMap:true,answer:s.answer})}
 if(q.origin==='LIBRARY')for(const e of questionEcho(graph,atlas.ladders,qid,ladder.key,ladder.title))if(!seen.has(e.key)&&!out.some(o=>o.title===e.title)){seen.add(e.key);out.push({id:'O:'+e.key,type:'other',key:e.key,title:e.title,kind:e.kind,hasMap:!!atlas.ladders[e.key],answer:null})}
 const onMap=new Set([...ladder.up,...ladder.down].map(n=>n.qid));
 const rel=(list,relation)=>list.filter(r=>!onMap.has(r.id)).map(r=>{const x=atlas.questions[r.id];const src=x?.sources.find(s=>s.key!==ladder.key)||x?.sources[0];
  return x&&{id:'R:'+r.id,type:'rel',qid:r.id,text:x.text,relation,why:r.why,source:src?.title||'资料库已有的问题',sourceKey:src?.key||null}}).filter(Boolean);
 return [...out,...rel(q.parents,'更大的问题'),...rel(q.children,'更细的问题')];
}

// The questions another source answers, marked where they are also a question this source answers.
export function hops(atlas,ladder,key){
 const other=atlas.ladders[key];if(!other)return [];
 const mine=new Set(ladder.up.map(u=>u.qid));
 return other.up.map(u=>({id:'H:'+u.qid,type:'hop',qid:u.qid,text:atlas.questions[u.qid]?.text||'',loop:mine.has(u.qid)}));
}

export const SIZE={up:96,center:76,down:120,other:76,rel:96,hop:84};
const GAP=44,ROW_GAP=12,MIN={up:220,center:260,down:190,other:180,rel:200,hop:200};

// The connections sit next to the question they belong to, so no line crosses another row: an upper question's
// connections (and the questions above a selected source) open upwards, above the top row; a sub-question's open
// directly under the row it is in, pushing the rest of the sub-questions down.
export function layout(atlas,graph,ladder,sel,width){
 const rows=[],at={};
 const chunk=(items,type)=>{if(!items.length)return [];const per=Math.max(1,Math.min(items.length,Math.floor(width/MIN[type])));
  const out=[];for(let i=0;i<items.length;i+=per)out.push({items:items.slice(i,i+per),type,per});return out};
 const q=qidOf(sel.q),conn=q?connections(atlas,graph,ladder,q):[];
 const hopList=sel.o?.startsWith('O:')?hops(atlas,ladder,sel.o.slice(2)):[];
 const near=[...chunk(conn.filter(c=>c.type==='other'),'other'),...chunk(conn.filter(c=>c.type==='rel'),'rel')],far=chunk(hopList,'hop');
 const empty=q&&!conn.length?[{empty:true}]:[];
 const ups=chunk(ladder.up.map(u=>({...u,id:'U:'+u.qid})),'up'),downs=chunk(ladder.down.map(d=>({...d,id:'D:'+d.qid})),'down');
 if(sel.q.startsWith('U:'))rows.push(...far,...near,...empty);
 rows.push(...ups,...chunk([{id:'C'}],'center'));
 for(const r of downs){rows.push(r);if(r.items.some(d=>d.id===sel.q))rows.push(...near,...empty,...far)}
 const boxes=[];let y=0,emptyAt=null;
 rows.forEach((r,i)=>{if(i)y+=(rows[i-1].type===r.type&&!r.empty?ROW_GAP:GAP);
  if(r.empty){emptyAt={y};y+=28;return}
  const cell=width/r.per,w=Math.max(96,Math.min(cell-14,r.type==='center'?400:260)),off=(width-cell*r.items.length)/2;
  r.items.forEach((node,j)=>{const t=node.type||r.type,b={id:node.id,type:t,node,x:off+cell*(j+.5)-w/2,y,w,h:SIZE[t]};boxes.push(b);at[node.id]=b});
  y+=SIZE[r.type]});
 // Lines are right-angled, like an org chart: out of the parent, along the gap under (or over) its row, into the child.
 // When a box from a row in between stands in the way, the line runs along a free gutter (beside the child, else
 // outside every box) to the gap just before the child's row, and drops in from there, so no line passes behind a box.
 const lines=[];
 const blocked=(x,ya,yb,skip)=>boxes.some(b=>!skip.includes(b.id)&&x>=b.x-2&&x<=b.x+b.w+2&&b.y<Math.max(ya,yb)&&b.y+b.h>Math.min(ya,yb));
 const left=Math.min(...boxes.map(b=>b.x))-7,right=Math.max(...boxes.map(b=>b.x+b.w))+7;
 const link=(a,b,on,kind)=>{const A=at[a],B=at[b];if(!A||!B)return;const down=B.y>A.y,s=down?1:-1;
  const x1=A.x+A.w/2,y1=down?A.y+A.h:A.y,x2=B.x+B.w/2,y2=down?B.y:B.y+B.h;
  const next=Math.min(...boxes.map(o=>down?o.y-y1:y1-(o.y+o.h)).filter(g=>g>0)),turn=y1+s*Math.min(18,next/2,Math.abs(y2-y1)/2);
  let d=`M${x1},${y1} V${turn} H${x2} V${y2}`;
  if(blocked(x2,turn,y2,[a,b])){const near=y2-s*6,gx=[B.x-7,B.x+B.w+7,left,right].find(x=>!blocked(x,turn,near,[a,b]))??left;
   d=`M${x1},${y1} V${turn} H${gx} V${near} H${x2} V${y2}`}
  lines.push({id:a+'>'+b,d,on,kind})};
 ladder.up.forEach(u=>link('U:'+u.qid,'C',sel.q==='U:'+u.qid));
 ladder.down.forEach(d=>link('C','D:'+d.qid,sel.q==='D:'+d.qid));
 for(const c of conn)link(sel.q,c.id,sel.o===c.id,c.type);
 for(const h of hopList)link(sel.o,h.id,sel.h===h.id,'hop');
 lines.sort((x,y)=>x.on-y.on);
 const loops=new Set(hopList.filter(h=>h.loop).map(h=>'U:'+h.qid));
 return {boxes,lines,loops,empty:emptyAt,height:y+8};
}

export function quoteLabel(kind){return /^原文/.test(kind||'')?'原文':/^机器转录/.test(kind||'')?'转录（未经听校）':'章节分析（AI 解读）'}
