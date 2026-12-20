// Source ladder (?pi_layout=ladder; 4393 demo 2026-11-14, 4394 reading trio the same day). Pure functions over
// /api/ladder; no DOM, fetch or storage. Node ids: U1 (a question the source answers), C (the source), D2 (a question
// it opens), D2.1 (one level further), D2-r1 / D2.1-r1 (a library item that speaks to it). A reaction is interest
// (有意思 / 值得深入 / 可以看看 / 跳过), never agreement. `links` ties a node to the Deep Dive section, competing
// explanation and Frameworks method that already speak to it, so the three tabs read as one question structure.

export const REACTIONS=[['interesting','有意思'],['deepen','值得深入'],['later','可以看看'],['pass','跳过']];

export const reactionOf=(reactions,slug,node)=>reactions?.[slug+'/'+node]?.value||null;

// Clicking the active reaction again clears it.
export const nextReaction=(reactions,slug,node,value)=>reactionOf(reactions,slug,node)===value?'clear':value;

export function withReaction(reactions,slug,node,value){const next={...(reactions||{})};if(value==='clear')delete next[slug+'/'+node];else next[slug+'/'+node]={value};return next}

export const branchOf=id=>/^D\d+/.exec(id||'')?.[0]||null;
export const childOf=id=>/^D\d+\.\d+/.exec(id||'')?.[0]||null;

export function findNode(ladder,id){
 if(id==='C')return {id:'C',type:'center'};
 const up=ladder.up.find(u=>u.id===id);if(up)return {...up,type:'up'};
 for(const d of ladder.down){
  if(d.id===id)return {...d,type:'down'};
  const r=d.related.find(r=>r.id===id);if(r)return {...r,type:'related',owner:d};
  for(const c of ladder.children?.[d.id]||[]){
   if(c.id===id)return {...c,type:'child',parent:d};
   const rc=c.related.find(r=>r.id===id);if(rc)return {...rc,type:'related',owner:c};
  }
 }
 return null;
}

// The ids on the way from the source to the selected node: the spine segments drawn in the accent colour.
export function pathOf(ladder,selected){
 const n=findNode(ladder,selected);if(!n||n.type==='center')return new Set(['C']);
 const ids=new Set(['C',selected]);
 if(n.type==='child')ids.add(n.parent.id);
 if(n.type==='related'){ids.add(n.owner.id);const d=branchOf(n.owner.id);if(d)ids.add(d)}
 return ids;
}

// The node's ties to Deep Dive and Frameworks; a next-level question or a library item has none of its own.
export const linkOf=(ladder,id)=>ladder.links?.[id]||null;

// For Deep Dive and Frameworks: per analysis, which ladder nodes each section, competing explanation and method
// answers, so those tabs can lead back to the question on the map.
export function trioChips(ladders){
 const out={};
 for(const l of Object.values(ladders||{}))for(const [id,k] of Object.entries(l.links||{})){
  const n=findNode(l,id);if(!n)continue;
  const a=out[k.analysis_id]||={sections:{},alternatives:{},methods:{}};
  const chip={ladder:l.key,node:id,type:n.type,text:n.text};
  (a.sections[k.deep.section]||=[]).push(chip);
  if(k.alternative)(a.alternatives[k.alternative.index]||=[]).push(chip);
  if(k.method)(a.methods[k.method.id]||=[]).push(chip);
 }
 // another stored version of the same Deep Dive: {node, analysis_id, section, alternative?, method?}
 for(const l of Object.values(ladders||{}))for(const e of l.links_extra||[]){
  const n=findNode(l,e.node);if(!n)continue;
  const a=out[e.analysis_id]||={sections:{},alternatives:{},methods:{}},chip={ladder:l.key,node:e.node,type:n.type,text:n.text};
  (a.sections[e.section]||=[]).push(chip);
  if(e.alternative!==undefined)(a.alternatives[e.alternative]||=[]).push(chip);
  if(e.method)(a.methods[e.method]||=[]).push(chip);
 }
 return out;
}

// Other sources tied to a library question this source also answers: the bidirectional link between sources. Chapters
// of one book collapse into the book (its whole-book ladder when there is one); this source and its own book never appear.
export function questionEcho(graph,ladders,ref,selfKey,selfTitle=''){
 const out=new Map(),books=Object.values(ladders||{}).filter(l=>l.key.startsWith('book:')&&!l.key.startsWith('book:book-'));
 for(const l of Object.values(ladders||{}))if(l.key!==selfKey&&l.up.some(u=>u.ref===ref))out.set(l.key,{key:l.key,title:l.title,kind:l.kind_label});
 for(const m of graph?.questions?.[ref]?.mechanisms||[]){const k=graph.mechanisms?.[m]?.source_item,src=graph.sources?.[k];if(!k||k===selfKey)continue;
  if(src?.book){if(src.book===selfTitle)continue;const whole=books.find(l=>l.title===src.book),key=whole?.key||k;if(![...out.values()].some(x=>x.title===src.book))out.set(key,{key,title:src.book,kind:'书'});continue}
  if(src?.title&&!out.has(k))out.set(k,{key:k,title:src.title,kind:src.kind==='episode'?'播客':'文章'})}
 return [...out.values()];
}

export function quoteLabel(kind){return /^原文/.test(kind||'')?'原文':/^机器转录/.test(kind||'')?'转录（未经听校）':'章节分析（AI 解读）'}
