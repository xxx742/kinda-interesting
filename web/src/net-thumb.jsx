import React,{useMemo} from 'react';
import {questionThumb} from './viz-data.js';
import {NewHalo} from './viz.jsx';
// Rail thumbnail of the 网 (prototype v2 / v3, round 2 ⑦): only the questions, as circles sized by material count (core filled, established hollow), joined by the
// lines between questions that share articles; same positions as the 网 page's 问题 view, scaled down, no text.
// It follows what is open: `halo` = the questions today's update grew (dashed circle + solid green), `hl` = the questions the open source hangs on
// (solid green, the rest faded), `dim` = everything faded (the open source is not in the net). Clicking a question opens the 网 page with it selected.
// Stored files only; no model.
export default function NetThumb({net,newMids=[],halo=false,hl=null,dim=false,onOpen,onPick}){
 const m=useMemo(()=>net&&net.questions?.length?questionThumb(net):null,[net]);
 if(!m)return null;
 const fresh=new Set(halo?newMids:[]),on=new Set(hl||(halo?newMids:[])),px=Math.max(.1,m.box[2]/164); // world units per rail pixel
 const fadeAll=dim&&!hl&&!halo;
 const off=n=>(hl?!on.has(n.mid):fadeAll);
 const name=mid=>net.questions.find(q=>q.mid===mid)?.name||'';
 return <svg className="mini-net" viewBox={m.box.join(' ')} role="group" aria-label="网的缩略图：点任一问题进入网页面" onClick={onOpen}>
  {m.shared.map((e,i)=><line key={'s'+i} className="e" x1={e.ax} y1={e.ay} x2={e.bx} y2={e.by} strokeWidth={Math.min(3.2,.7+.45*e.count)*px} opacity={(hl||fadeAll)?.25:undefined}/>)}
  {m.rel.map((e,i)=><line key={'r'+i} className="rel" x1={e.ax} y1={e.ay} x2={e.bx} y2={e.by} strokeWidth={1.6*px} opacity={(hl||fadeAll)?.25:undefined}/>)}
  {m.nodes.map(n=>{const lit=on.has(n.mid);return <g key={n.mid} className="mini-q" role="button" tabIndex={0} aria-label={'打开网页面并选中「'+name(n.mid)+'」'} opacity={off(n)?.25:1}
   onClick={e=>{e.stopPropagation();onPick?.(n.mid)}} onKeyDown={e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();e.stopPropagation();onPick?.(n.mid)}}}>
   <title>{name(n.mid)}</title>
   {fresh.has(n.mid)&&<NewHalo cx={n.x} cy={n.y} r={n.r+3*px} style={{strokeWidth:1.2*px,strokeDasharray:(2*px)+' '+(2*px)}}/>}
   <circle className={lit?'n-hl':n.status==='core'?'n-core':'n-est'} cx={n.x} cy={n.y} r={n.r} strokeWidth={1.3*px}/>
   <circle cx={n.x} cy={n.y} r={n.r+3*px} fill="transparent" stroke="none"/></g>})}
 </svg>;
}
