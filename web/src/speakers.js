// 12-07 · who speaks when in a machine transcript. Pure helpers; the data comes from the item's `_speakers` (podcast_speakers.py), already bound to the transcript.
// Presentation only: segments keep their ids, text and order; a speaker turn is a run of consecutive segments with the same code.
const ORDINALS=['一','二','三','四','五','六','七','八','九','十'];
/** Name shown for each speaker: the inferred name, else 说话人一 / 二 / 三… in the order the speakers are listed. */
export const speakerNames=speakers=>Object.fromEntries((speakers||[]).map((s,i)=>[s.key,s.name||'说话人'+(ORDINALS[i]??i+1)]));
/** 0..4 → the five dot colours (the prototype's three first); more speakers cycle. */
export const speakerSlot=(speakers,key)=>{const i=(speakers||[]).findIndex(s=>s.key===key);return i<0?0:i%5};
export const sharePct=s=>Math.round((s?.share||0)*100)+'%';
export const UNSURE='说话人不确定';
/** Split one paragraph's original segments into speaker turns. `codes[i]` is the code of segment `index0+i` (null = uncertain). Without codes: one turn, no label. */
export function groupTurns(segments,codes,index0=0){
 if(!codes)return [{key:undefined,segments:[...segments]}];
 const turns=[];
 segments.forEach((s,i)=>{const key=codes[index0+i]??null,last=turns[turns.length-1];if(last&&last.key===key)last.segments.push(s);else turns.push({key,segments:[s]})});
 return turns;
}
