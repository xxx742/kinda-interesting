// 有点意思 Y0: passive view log (no model, no state revision). Fire-and-forget; never throws, never blocks the UI.
// Later surfaces call logView('card'|'question'|'deep_open'|'deep_run', item, detail).
export const SURFACES=['today','card','questions','question','deep_open','deep_run','reader_tab','library','mine','settings'];
const NAV_SURFACE={'Daily Brief':'today','Questions':'questions','All Articles':'library','My Insights':'mine','Settings':'settings'};
export const navSurface=nav=>NAV_SURFACE[nav]||null;

// Identical consecutive entries (same surface, item, detail) are dropped; any different entry resets the memory.
export function createViewLogger(send){
 let last=null;
 return function log(surface,item,detail){
  if(!SURFACES.includes(surface))return false;
  const entry={surface,...(item?{item:String(item).slice(0,300)}:{}),...(detail?{detail:String(detail).slice(0,300)}:{})};
  const key=JSON.stringify(entry);
  if(key===last)return false;
  last=key;
  try{const r=send(entry);if(r&&typeof r.catch==='function')r.catch(()=>{})}catch{}
  return true;
 };
}

let token=null;
export function setViewLogToken(csrf){token=csrf||null}
const logger=createViewLogger(entry=>token?fetch('/api/view',{method:'POST',headers:{'Content-Type':'application/json','X-Workspace-CSRF':token},body:JSON.stringify(entry),keepalive:true}):null);
export function logView(surface,item,detail){return logger(surface,item,detail)}
