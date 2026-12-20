// 12-11 W1 · 在问题里看一篇: the pure part of the in-place card expansion in the 网 question panel (docs/dec11/r5-wireframe, W1), plus how the expanded card
// is written into / read from the history place. Nothing here fetches or calls a model; it only chooses among text that is already stored.
import {plainPreview} from './library.js';

// 为何值得读 (12-11, replaces calling it 为何推荐 here): the full 为何推荐 when the source is a current Today pick (what it teaches + the questions it advances or
// challenges, each with its justification); otherwise the one-sentence reason the screening step wrote (already resolved server-side: the current quick's reason, else the
// screening preview's, see youdianyisi_reads.py); otherwise nothing. Same words as focus-brief.jsx RELATION / KIND (that file is JSX and cannot be imported by node tests).
const RELATION={ADVANCES:'推进',CHALLENGES:'挑战',OPENS:'开启'};
const KIND=id=>id==='NEW_LEAD'?'新线索':/^L\d/.test(String(id))?'研究线索':'研究问题';

/** One Today pick -> {learn, links:[{head, text, why}]}. `learn` is chosen by the caller (focus-brief.jsx learnFor). null when the entry says nothing to show. */
export function pickView(entry,learn){
 if(!entry)return null;
 const links=(Array.isArray(entry.focus_links)?entry.focus_links:[]).map(l=>({head:(RELATION[l.relation]||'')+KIND(l.target),text:String(l.text||'（未命名）'),why:String(l.justification||'')}));
 const text=typeof learn==='string'?learn.trim():'';
 return text||links.length?{learn:text,links}:null;
}

/**
 * What an expanded card shows below the source line.
 *   read   = {quick, reason} from /api/youdianyisi/net-reads for this source, or null when not loaded / not in the library (then only the buttons are shown)
 *   pick   = pickView(...) when this source is a current Today pick
 *   isBook = books are never given a 速览
 * -> {ready, quick, why, noQuick}
 *   quick   '' = no 速览 stored (or a stale one): the 速览 block is not shown
 *   why     {kind:'pick',learn,links} | {kind:'reason',text} | null
 *   noQuick true = say "这一篇还没有速览。" under the reason (never for books, and never before the data is loaded)
 */
export function glanceFor({read=null,pick=null,isBook=false}={}){
 if(!read||typeof read!=='object')return {ready:false,quick:'',why:null,noQuick:false};
 const quick=plainPreview(read.quick||'');
 const reason=typeof read.reason==='string'?read.reason.trim():'';
 const why=pick?{kind:'pick',...pick}:reason?{kind:'reason',text:reason}:null;
 return {ready:true,quick,why,noQuick:!quick&&!isBook};
}

// ---- history place: the 'net' part is {selected, tab} and, while a card is open, `open` (the card's id). A place without an open card stays exactly {selected, tab}. ----
export const netPlace=(selected,tab,open,{source,origin}={})=>({selected:selected||null,tab,...(open?{open}:{}),...(source?{source}:{}),...(origin?{origin}:{})});
export function readNetPlace(p){
 if(!p||typeof p!=='object')return null;
 const selected=typeof p.selected==='string'&&p.selected?p.selected:null;
 const base={selected,tab:p.tab==='sol'?'sol':'inst',open:typeof p.open==='string'&&p.open?p.open:null};
 if(selected?.startsWith('q:')&&typeof p.source==='string'&&p.source)base.source=p.source;
 if(selected?.startsWith('a:')&&typeof p.origin?.selected==='string'&&p.origin.selected.startsWith('q:')&&p.origin.source===selected.slice(2))base.origin=readNetPlace({selected:p.origin.selected,tab:p.origin.tab,open:p.origin.open,source:p.origin.source});
 return base;
}

// Capture the question *at the click*. A source can answer several questions;
// inferring the previous question from article.mids[0] can send a reader to the wrong one.
export function questionPlace(g,selected,ui,key){
 const n=g.NODE[selected],mid=n&&(n.t==='q'||n.t==='d')?n.o.mid:null;
 if(!mid||!g.ART[key]?.mids?.includes(mid))return null;
 return netPlace('q:'+mid,ui.tab,ui.open,{source:key});
}
export function netReaderReturn(g,selected,ui,key){
 const n=g.NODE[selected];
 if(n?.t==='q'||n?.t==='d'){
  // A single-reading solution may not have a verified membership. Return to the
  // real question anyway, but never invent a selected row it doesn't contain.
  const q=g.Q[n.o.mid];
  if(q)return {name:q.name,place:questionPlace(g,selected,ui,key)||netPlace('q:'+q.mid,ui.tab,ui.open)};
 }
 const fromQuestion=selected==='a:'+key?ui.origin:null;
 if(fromQuestion){
  const q=g.Q[fromQuestion.selected.slice(2)];
  if(q&&g.ART[key]?.mids?.includes(q.mid))return {name:q.name,place:fromQuestion};
 }
 // An independently opened article (e.g. search) has no question of origin.
 const article=g.ART[key];
 return selected==='a:'+key&&article?{name:article.title,place:netPlace(selected,'inst')}:null;
}
