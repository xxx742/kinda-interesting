// R1 U-2 (2026-11-16): question notes beside the original. Pure helpers, so the matching and the note layout are tested
// without a browser. The original text is never changed: the page marks quotes with the CSS Custom Highlight API.

const SPACE=/\s/;

// Where a quote sits in an ordered list of text-node strings. Whitespace is ignored on both sides (transcripts and
// article paragraphs differ from the generation input only in spacing). Returns [[textIndex, from, to], ...] with `to`
// exclusive, covering the quote across node boundaries, or null when the quote is not there.
export function locateSpans(texts,quote){
 const want=[...(quote||'')].filter(c=>!SPACE.test(c)).join('');
 if(!want)return null;
 const chars=[],where=[];
 texts.forEach((t,i)=>{for(let k=0;k<t.length;k++)if(!SPACE.test(t[k])){chars.push(t[k]);where.push([i,k])}});
 const at=chars.join('').indexOf(want);
 if(at<0)return null;
 const spans=[];
 for(let n=at;n<at+want.length;n++){const[i,k]=where[n],last=spans[spans.length-1];
  if(last&&last[0]===i)last[2]=k+1;else spans.push([i,k,k+1])}
 return spans;
}

// Notes want to sit level with their quote; when two quotes are close, the later note moves down just enough to clear
// the one above. Input order is kept; tops never move up.
export function stackNotes(notes,gap=12){
 let floor=-Infinity;
 return notes.map(n=>{const top=Math.max(n.top,floor);floor=top+n.height+gap;return {...n,top}});
}

// The questions a source record offers to the original, in reading order of their kind (bigger first, then those it
// opens), each with the words it rests on. A book's quotes come from AI chapter analyses, not the book's own text, so
// a book offers none (the hint still shows the counts).
// shown=true (R1c): the publisher's show notes carry the notes instead, from each node's verbatim shownotes_quote.
export function noteQuestions(atlas,ladder,shown=false){
 if(!atlas||!ladder)return [];
 const own=shown||/^(原文|机器转录)/.test(ladder.quote_kind||'');
 const row=(n,role)=>({qid:n.qid,role,kind:role==='up'?'大问题':n.kind||'小问题',text:atlas.questions?.[n.qid]?.text||'',
  why:n.why||'',quote:shown?n.shownotes_quote||'':own?n.answer?.quote?.quote||'':'',paragraph:n.answer?.quote?.paragraph_id||''});
 return [...(ladder.up||[]).map(n=>row(n,'up')),...(ladder.down||[]).map(n=>row(n,'down'))];
}

export const quotesInOriginal=ladder=>/^(原文|机器转录)/.test(ladder?.quote_kind||'');
// R1c: does a production record hold any show-notes quote (so the publisher page can carry margin notes)?
export const hasShowNotesQuotes=ladder=>[...(ladder?.up||[]),...(ladder?.down||[])].some(n=>!!n.shownotes_quote);

// R1 U-6: Deep Dive notes. The first sentence of an answer, keeping a closing quote mark with its sentence.
export const firstSentence=t=>{const m=(t||'').match(/^[\s\S]*?[。！？!?](?=\s|$|[^”’」』）)])/);return (m?m[0]:t||'').trim()};

// Questions grouped by the first reconstruction section their answer names, in reconstruction order.
export function notesBySection(record,questions){
 const order=new Map(record.sections.map((s,i)=>[s.id,i]));const rows=[];
 for(const[role,list]of [['up',record.up],['down',record.down]])for(const n of list){
  const at=(n.answer.sections||[]).filter(id=>order.has(id)).sort((a,b)=>order.get(a)-order.get(b));
  rows.push({qid:n.qid,role,kind:role==='up'?'大问题':n.kind,text:questions?.[n.qid]?.text||'',first:firstSentence(n.answer.text),answer:n.answer,section:at[0]||null,also:at.slice(1)})}
 return rows.sort((a,b)=>(a.section===null)-(b.section===null)||order.get(a.section)-order.get(b.section));
}

