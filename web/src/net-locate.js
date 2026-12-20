// 有点意思 v2 · 网 ↔ Reader (S3): pure mapping from a net card to where it lands in the Reader, plus the lookups behind the
// "这一篇在网里" strip and the Deep Dive tags. Reads only what net2 and the already-loaded Reader item carry; no fetch, no model.
import {STATUS_ZH} from './net-model.js';

const squash=s=>String(s||'').replace(/\s+/g,'');

// ---------- where a card opens ----------
// point -> 原文 (paragraph found by its quote) · answer -> Deep Dive (the note for its question id) · solution -> Frameworks (that card)
// framework -> Frameworks · article -> 速览.
export function readerTarget(m){
 if(!m)return null;
 const base={key:m.article,kind:m.kind};
 if(m.kind==='point')return {...base,tab:'source',quote:m.quote||'',paragraphId:m.paragraph_id||null};
 if(m.kind==='answer')return {...base,tab:'deep',qid:m.qid||null,question:m.question||''};
 if(m.kind==='record_solution')return {...base,tab:'deep',index:m.index,recordAt:m.record_at||'',solution:m.text||'',qid:m.qid||null};
 if(m.kind==='solution')return {...base,tab:'framework',solution:m.text||''};
 if(m.kind==='framework')return {...base,tab:'framework'};
 return {...base,tab:'preview'};
}

// The paragraphs the 原文 tab renders, with the ids it gives them (mirrors SourceBody in main.jsx).
export function sourceParagraphs(item){
 const reading=item?._article_reading;
 if(reading?.changed)return (reading.blocks||(reading.paragraphs||[]).map((text,i)=>({id:'recovered-'+i,text}))).map(p=>({id:p.id,text:p.text}));
 const text=Array.from(item?.content?.text||'');
 return (item?.evidence||[]).filter(e=>e.kind==='text'&&e.locator).map(e=>({id:e.id,text:text.slice(e.locator.start,e.locator.end).join('')}));
}
export function marked(raw,quote){ // the part of the quote that appears verbatim in the paragraph, so the Reader's own <mark> can show it
 if(raw.toLowerCase().includes(quote.toLowerCase()))return quote;
 const parts=quote.split(/\n+|(?<=[。！？!?；;])/).map(x=>x.trim()).filter(x=>x.length>=6).sort((a,b)=>b.length-a.length);
 return parts.find(x=>raw.toLowerCase().includes(x.toLowerCase()))||'';
}
// -> {kind:'source'|'transcript', id, term} or null. id is the DOM id suffix (original-<id> / transcript-<id>).
export function locateQuote(item,quote){
 const q=String(quote||'').trim();if(!q||!item)return null;
 const cands=[...new Set([squash(q),squash(q).slice(0,24),squash(q).slice(0,12)])].filter(x=>x.length>=6);
 if(item.kind==='episode'){
  const segs=item.transcript?.segments||[];
  for(const c of cands){const s=segs.find(s=>squash(s.text).includes(c));if(s)return {kind:'transcript',id:s.id,term:''}}
  return null;
 }
 const paras=sourceParagraphs(item);
 for(const c of cands){const p=paras.find(p=>squash(p.text).includes(c));if(p)return {kind:'source',id:p.id,term:marked(p.text,q)}}
 return null;
}

// Frameworks tab: which solution card (data-solution index) is this net solution? Matched by the card's own sentence.
export function solutionIndex(record,text){
 const t=squash(text).replace(/[。.]$/,'');if(!t)return -1;
 return (record?.solutions||[]).findIndex(s=>squash(s.solution).replace(/[。.]$/,'')===t);
}

// A saved pointer to a reading never lands on an unrelated card if the source was regenerated.
export function recordSolutionIndex(record,target){
 if(!record||!target)return -1;
 const sols=record.solutions||[];
 if(target.recordAt&&record.generated_at===target.recordAt&&Number.isInteger(target.index)&&sols[target.index])return target.index;
 if(!target.qid||!target.solution)return -1;
 return sols.findIndex(s=>s.qid===target.qid&&squash(s.solution)===squash(target.solution));
}

// Deep Dive tab: DOM lookups for the note of one reading-record question (id first, then its exact text).
export const answerSelector=qid=>qid?`[data-v3-note="${String(qid).replace(/["\\]/g,'\\$&')}"]`:null;
export function revealAnswer(root,t){
 let el=t.qid?root.querySelector(answerSelector(t.qid)):null;
 if(!el&&t.question)el=[...root.querySelectorAll('[data-v3-note]')].find(n=>squash(n.querySelector('.src-note-q')?.textContent)===squash(t.question))||null;
 if(!el)return false;
 const sec=el.getAttribute('data-v3-note-section'),section=sec?root.querySelector(`[data-v3-section="${sec.replace(/["\\]/g,'\\$&')}"]`):null;
 (section||el).scrollIntoView({block:'start',behavior:'smooth'});
 for(const x of [section,el].filter(Boolean)){x.classList.add('net-flash');setTimeout(()=>x.classList.remove('net-flash'),2600)}
 return true;
}

// ---------- the strip and the tags ----------
// Questions an article feeds, largest material count first. null when the article is not in the net (no strip then).
export function articleStrip(d,key){
 if(!d||!key)return null;
 const a=(d.articles||[]).find(x=>x.key===key);if(!a)return null;
 const Q=Object.fromEntries(d.questions.map(q=>[q.mid,q]));
 const rows=a.mids.filter(m=>Q[m]).map(m=>({mid:m,name:Q[m].name,status:Q[m].status,statusZh:STATUS_ZH[Q[m].status],count:d.materials.filter(x=>x.article===key&&x.mid===m).length}));
 return rows.length?rows.sort((x,y)=>y.count-x.count||x.mid.localeCompare(y.mid)):null;
}
// Deep Dive tags for one article: tagsFor(questionId, questionText) -> [{mid,name,status}] of verified answers attached to that note.
export function deepTags(d,key){
 const byQid=new Map(),byText=new Map();
 if(d&&key){
  const Q=Object.fromEntries(d.questions.map(q=>[q.mid,q]));
  for(const m of d.materials)if(m.kind==='answer'&&m.article===key&&Q[m.mid]){
   const tag={mid:m.mid,name:Q[m.mid].name,status:Q[m.mid].status,role:roleWord(m.role)};
   if(m.qid){const l=byQid.get(m.qid)||[];l.push(tag);byQid.set(m.qid,l)}
   if(m.question){const l=byText.get(squash(m.question))||[];l.push(tag);byText.set(squash(m.question),l)}
  }
 }
 return (qid,text)=>{const l=(qid&&byQid.get(qid))||byText.get(squash(text))||[];return l.filter((t,i)=>l.findIndex(u=>u.mid===t.mid)===i)};
}

// ---------- W3/W4 (dec05 conform): the "这一篇在网里" panel, the Deep Dive tag word, the 原文 side note ----------
// Brief: 回应 -> "Mxx 的回应", 条件 -> "Mxx 的条件", everything else -> "Mxx 的实例". 限定 (points) keeps its own word rather than being called an instance.
export const roleWord=r=>r==='回应'||r==='条件'||r==='限定'?r:'实例';
const LISTED=new Set(['answer','point','solution']);
// Every answer / point / solution this source holds in the net, in the net's own order. [] when none.
export function netEntries(d,key){
 if(!d||!key)return [];
 const Q=Object.fromEntries(d.questions.map(q=>[q.mid,q]));
 return d.materials.filter(m=>m.article===key&&LISTED.has(m.kind)&&Q[m.mid]).map(m=>({m,mid:m.mid,name:Q[m.mid].name,kind:m.kind,role:roleWord(m.role),
  text:m.kind==='answer'?(m.question||m.text||''):(m.text||m.question||'')}));
}
// "M04 × 3 · M08 × 2" for the answers only (the line under the panel header), largest first.
export function answerSummary(entries){
 const n=new Map(),nm=new Map();for(const e of entries)if(e.kind==='answer'){n.set(e.mid,(n.get(e.mid)||0)+1);nm.set(e.mid,e.name)}
 const list=[...n].sort((a,b)=>b[1]-a[1]||a[0].localeCompare(b[0]));
 return {total:list.reduce((s,x)=>s+x[1],0),text:list.map(([mid,c])=>'「'+(nm.get(mid)||'')+'」× '+c).join(' · ')};
}
// Mini graph: this source in the middle, the questions it feeds, and per question up to 3 other sources that also feed it.
export function miniGraph(d,key,per=3){
 const a=(d?.articles||[]).find(x=>x.key===key);if(!a)return null;
 const Q=Object.fromEntries(d.questions.map(q=>[q.mid,q]));
 const count=(k,mid)=>d.materials.filter(x=>x.article===k&&x.mid===mid).length;
 const qs=a.mids.filter(m=>Q[m]).map(mid=>({mid,name:Q[mid].name,type:Q[mid].type||'',status:Q[mid].status,
  others:d.articles.filter(x=>x.key!==key&&x.mids.includes(mid)).sort((x,y)=>count(y.key,mid)-count(x.key,mid)||x.title.localeCompare(y.title)).slice(0,per).map(x=>({key:x.key,title:x.title}))}));
 return qs.length?{key,title:a.title,kind:a.kind,questions:qs}:null;
}
// 原文 tab: paragraph id -> [{mid,role,term}] for the paragraphs that hold the quote of one of this source's net entries.
export function paragraphMarks(d,item){
 const out=new Map();if(!d||!item)return out;
 for(const e of netEntries(d,item._key)){
  if(!e.m.quote)continue;const loc=locateQuote(item,e.m.quote);if(!loc||loc.kind!=='source')continue;
  const l=out.get(loc.id)||[];l.push({mid:e.mid,name:e.name,role:e.role,term:loc.term});out.set(loc.id,l);
 }
 return out;
}
// "这一段是 M04、M08 的实例" (roles grouped; one role -> one sentence).
export function noteText(marks){
 const by=new Map();for(const x of marks){const l=by.get(x.role)||[];if(!l.includes(x.name))l.push(x.name);by.set(x.role,l)}
 return '这一段是'+[...by].map(([r,l])=>l.map(n=>'「'+n+'」').join('、')+'的'+r).join(' · ');
}
