import React,{useEffect,useRef,useState} from 'react';

// One top-right channel: info and success fade; errors, notices and progress stay until closed. It overlays the page and
// never shifts content. A row with a `key` is updated in place (e.g. the brief's progress), never stacked.
const DURATION=4500;
let publish=null,remove=null,next=0;
export function toast(message,options={}){publish?.({id:++next,message,kind:'info',...options})}
/** Removes a keyed row without counting as the reader closing it. */
export function dismissToast(key){remove?.(key)}

function Toast({row,onClose}){
 const timer=useRef(null),left=useRef(DURATION),since=useRef(0),[busy,setBusy]=useState(false);
 const sticky=row.kind==='error'||row.kind==='notice'||row.kind==='progress';
 const run=()=>{if(sticky)return;since.current=Date.now();timer.current=setTimeout(onClose,left.current)};
 const pause=()=>{clearTimeout(timer.current);left.current-=Date.now()-since.current};
 useEffect(()=>{run();return()=>clearTimeout(timer.current)},[]);
 async function act(fn){setBusy(true);pause();try{await fn();onClose()}finally{setBusy(false)}}
 return <div className={'app-toast is-'+row.kind} role={sticky?'alert':'status'} onMouseEnter={pause} onMouseLeave={run}><span>{row.message}</span>{(row.actions||(row.action?[row.action]:[])).map(a=><button key={a.label} disabled={busy} onClick={()=>act(a.run)}>{a.label}</button>)}{row.undo&&<button disabled={busy} onClick={()=>act(row.undo)}>撤销</button>}<button className="app-toast-close" aria-label="关闭" onClick={onClose}>×</button></div>;
}

export function Toasts(){
 const [rows,setRows]=useState([]);
 useEffect(()=>{
  publish=row=>setRows(r=>{const i=row.key?r.findIndex(x=>x.key===row.key):-1;
   if(i>=0){const copy=[...r];copy[i]={...row,id:r[i].kind===row.kind?r[i].id:row.id};return copy}
   return [...r.filter(x=>!(x.kind==='error'&&x.message===row.message)).slice(-2),row]});
  remove=key=>setRows(r=>r.filter(x=>x.key!==key));
  return()=>{publish=null;remove=null}},[]);
 // Closing by the reader (× or an action) calls the row's onClose; dismissToast does not.
 return <div className="app-toasts" aria-live="polite">{rows.map(row=><Toast key={row.id} row={row} onClose={()=>{row.onClose?.();setRows(r=>r.filter(x=>x.id!==row.id))}}/>)}</div>;
}
