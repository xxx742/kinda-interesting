// R1c: what the one-click reading record offers for an item. Pure, so the rules are tested without a browser.
// Books are not supported; an episode needs an adopted transcript (the record quotes it); everything else is ready.
export function recordEntryState(item,hasTranscript){
 if(!item||item.kind==='book')return 'hidden';
 if(item.kind==='episode'&&!hasTranscript)return 'blocked';
 return 'ready';
}
// The reading record follows the selected Deep route.
export const recordModelChoice=m=>['luna56','luna','sol61','hydrogen','hydrogen_low','deepseek','api'].includes(m)?m:'sol61';
export const RECORD_WAIT='正在生成阅读记录…（约 3 分钟）';

// R1h (2026-11-17): 思考路径 (reading-record v3.2): how many moves of a record belong to a question (the map's 思考路径 link).
export const movesCount=(ladder,qid)=>qid?(ladder?.moves||[]).filter(m=>m.qid===qid).length:0;

// R1j (2026-11-21): 解法卡 (reading-record v3.3). The cards a question leads to (the map's exits), by their order on Frameworks.
export const solutionsFor=(record,qid)=>qid?(record?.solutions||[]).map((s,i)=>({...s,index:i})).filter(s=>s.qid===qid):[];
// The cards each Deep Dive section argues for, keyed by section id, in card order (a card citing two sections shows under both).
export function solutionsBySection(record){
 const out={};(record?.solutions||[]).forEach((s,i)=>{for(const id of s.sections||[])(out[id]||=[]).push({...s,index:i})});return out;
}
export const solutionName=s=>(s?.solution||'').replace(/[。.]$/,'');
export const BASIS={author:'出自作者',ai:'AI 归纳',mixed:'部分出自作者，部分是 AI 归纳'};
