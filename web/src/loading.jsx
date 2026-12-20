import React,{useCallback,useState} from 'react';

// 12-11 (user): waiting must feel calm. Images reserve their box and fade in; first load shows quiet skeleton rows instead of bare text.
/** <img> that fades in once loaded (a cached image shows at once). `ratio` = height/width, reserves the box until the image is there. Give it key={src}. */
export function FadeImg({className='',ratio=0,style,onLoad,onError,...p}){
 const[ok,setOk]=useState(false),ref=useCallback(e=>{if(e&&e.complete&&e.naturalWidth)setOk(true)},[]);
 return <img {...p} ref={ref} className={(className?className+' ':'')+'img-fade'+(ok?' is-loaded':'')} style={!ok&&ratio>0?{aspectRatio:'1 / '+ratio,width:'100%',...style}:style} onLoad={e=>{setOk(true);onLoad?.(e)}} onError={e=>{setOk(true);onError?.(e)}}/>;
}
/** Skeleton shaped like the final rows. The visually hidden text keeps role=status for screen readers. kind: 'list' (56px thumbnail rows) | 'reader' (title + paragraphs). */
export function LoadingSkeleton({kind='list',label,rows=6}){
 return <div className={'loading-skeleton sk-'+kind} role="status" aria-busy="true"><span className="sr-only">{label}</span>
  {kind==='reader'?<div aria-hidden="true"><span className="sk-bar sk-title"/><span className="sk-bar sk-title sk-short"/>{Array.from({length:8},(_,i)=><span key={i} className={'sk-bar sk-line'+(i%4===3?' sk-short':'')}/>)}</div>
  :<div aria-hidden="true">{Array.from({length:rows},(_,i)=><div className="sk-row" key={i}><span className="sk-thumb"/><span className="sk-text"><span className="sk-bar sk-meta"/><span className="sk-bar sk-head"/><span className="sk-bar sk-line"/></span></div>)}</div>}
 </div>;
}
