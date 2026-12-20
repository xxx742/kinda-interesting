// S1 (2026-11-29): standing questions. Pure helpers for the question panorama and its entry points; /api/atlas carries
// `standing` (may be missing on older servers: everything below tolerates that and shows nothing).
export const standingList=atlas=>Array.isArray(atlas?.standing)?atlas.standing:[];
// The standing question a question id belongs to: the id itself or one of its members.
export const standingFor=(atlas,qid)=>qid?standingList(atlas).find(e=>e.id===qid||(e.members||[]).includes(qid))||null:null;
export const isStandingQid=(atlas,qid)=>!!standingFor(atlas,qid)||!!atlas?.questions?.[qid]?.standing;
// Counted sources: one entry per source key, already filtered by the server (unverified answers are in `excluded`).
export const sourceCount=e=>(e?.sources||[]).length;
export const anchorIds=atlas=>[...new Set(standingList(atlas).flatMap(e=>e.anchors||[]))];
export const anchorText=(atlas,id)=>atlas?.questions?.[id]?.text||'';
// Standing questions grouped under the upper question they serve (Q5 / Q6 as group heads); those without an anchor last.
export function groupByAnchor(atlas){
 const list=standingList(atlas),ids=anchorIds(atlas).sort(),by=id=>list.filter(e=>(e.anchors||[]).includes(id)).sort((a,b)=>sourceCount(b)-sourceCount(a));
 const groups=ids.map(id=>({anchor:id,text:anchorText(atlas,id),items:by(id)})),rest=list.filter(e=>!(e.anchors||[]).length);
 return rest.length?[...groups,{anchor:'',text:'',items:rest}]:groups;
}
const VERDICT={分歧:'分歧',条件差异:'条件差异',重复:'重复'};
export const verdictLabel=e=>VERDICT[e?.compare?.verdict]||'';
// stances may be {key:line} or [{key,line}]; either way a per-key lookup.
export function stanceOf(e,key){const s=e?.compare?.stances;if(!s)return '';return Array.isArray(s)?s.find(x=>x.key===key)?.line||'':s[key]||''}
export const promotedNote=e=>e?.origin==='PROMOTED'?'由两篇内容的回答自动升为常驻问题':'';
export const excludedNote=n=>n>0?`另有 ${n} 篇的回答未通过核验，未计入`:'';
export const mapLink=(atlas,qid)=>{const e=standingFor(atlas,qid);return e?`问题全景 · ${sourceCount(e)} 篇 →`:''};
// One source entry may answer several members: normalise to a list of answers (each with the same fields).
export const answersOf=s=>Array.isArray(s?.answers)&&s.answers.length?s.answers:s?[s]:[];
export const textOf=v=>typeof v==='string'?v:v?.text||v?.quote||'';
// Labels follow the kind of material the quote comes from, never the model's own wording.
export const quoteKind=kind=>kind==='播客'?'机器转录（未经听校）':kind==='书'?'章节分析（AI 解读，不是原书文字）':'原文';
export const canLocate=kind=>kind!=='书';
export const VERIFIED={yes:'已核验',own:'这篇自己写出的问题',legacy:'旧记录 · 未经核验'};
// Where a "为何推荐" link to an anchor goes: only anchors the registry actually holds.
export const anchorTarget=id=>`[data-anchor-group="${id}"]`;
