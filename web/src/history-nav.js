// 12-11 (user): browser Back / Forward. One shared "place" made of parts ({app:{...}, net:{...}}), kept in history.state.pi.
// Pure of React; the factory takes a window-like object so it can be unit-tested with a fake history.
// - record(part,value): merge the part into the place; same JSON as now = nothing; the first write of a page load (or an entry without pi) = replaceState; else pushState.
//   It replaces instead of pushing (a) for ~settleMs after a popstate, so selection effects that fire after a restore don't cut the forward
//   history, and (b) within coalesceMs of the previous write, so a chain of automatic follow-ups to one click (go() then auto-select) is one entry.
// - stage(part,value): change the in-memory place only (no history write); the next record carries it. Used when a caller prepares what the
//   next page should open with (openNet).
// - onRestore(fn): fn(place) after every popstate (place = e.state.pi, {} for entries the app did not write). Returns an unsubscribe.
// - place(): the current place (components that mount later read their part from it).
export function createHistoryNav({win=typeof window!=='undefined'?window:null,now=()=>Date.now(),settleMs=400,coalesceMs=250}={}){
 let cur=win?.history?.state?.pi||{},settleUntil=0,lastAt=-Infinity,fresh=true;const fns=new Set();
 const same=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
 const href=()=>win.location?.href;
 function record(part,value,{replace=false}={}){
  if(!win?.history)return false;
  if(same(cur[part],value))return false;
  const next={...cur,[part]:value},t=now(),st=win.history.state;
  const rep=replace||fresh||!(st&&st.pi)||t<settleUntil||t-lastAt<coalesceMs;
  cur=next;lastAt=t;fresh=false;
  win.history[rep?'replaceState':'pushState']({...(st||{}),pi:next},'',href());
  return true;
 }
 function stage(part,value){cur={...cur,[part]:value}}
 function onRestore(fn){fns.add(fn);return()=>fns.delete(fn)}
 if(win?.addEventListener)win.addEventListener('popstate',e=>{cur=e?.state?.pi||{};settleUntil=now()+settleMs;for(const f of [...fns])f(cur)});
 return {record,stage,onRestore,place:()=>cur};
}
const nav=createHistoryNav();
export const record=nav.record,stage=nav.stage,onRestore=nav.onRestore,place=nav.place;
