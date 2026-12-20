// 有点意思 v2 · batch C: pure derivations behind the article Reader figures (v2.4 tab dots, v5 速览 track, v6 原文 layers + minimap,
// v7 读透). Everything is computed from stored data passed in (the open Reader item, the 有意思卡, net2, the reading record);
// nothing here fetches or calls a model. Paragraph numbers P### are the ones the cards and the reading record use: the n-th
// non-empty line of the item's text (mechanism_graph.paragraphs / reading_record_live.build_input).
import {sourceParagraphs,netEntries} from './net-locate.js';
import {firstSentence} from './annotate.js';
import {interestingPoints} from './youdianyisi.js';
import {bookChapterStudies} from './library.js';

const squash=s=>String(s||'').replace(/\s+/g,'');
export const pnum=pid=>{const n=parseInt(String(pid||'').replace(/^\D+/,''),10);return Number.isFinite(n)?n:0};
export const pidOf=n=>'P'+String(n).padStart(3,'0');
export const textLines=item=>String(item?.content?.text||'').split('\n').map(s=>s.trim()).filter(Boolean);

/** The paragraph split of an article: lines (P001…), and for each the DOM id the 原文 tab gives its paragraph (original-<id>), or null. */
export function paragraphMap(item){
 // A podcast episode's paragraphs are the product's spoken paragraphs over the adopted transcript (the ones P001… numbers in the reading record).
 if(item?.kind==='episode'&&Array.isArray(item._paragraphs)&&item._paragraphs.length){
  const segs=item.transcript?.segments||[];
  const lines=item._paragraphs.map(p=>segs.slice(p.start_index,p.end_index).map(x=>x.text).join(' '));
  return {total:lines.length,lines,ids:item._paragraphs.map(p=>p.id),prefix:'',episode:true};
 }
 const lines=textLines(item),doms=sourceParagraphs(item),total=lines.length;
 if(doms.length===total&&doms.every((d,i)=>squash(d.text)===squash(lines[i])))return {total,lines,ids:doms.map(d=>d.id),prefix:'original-'};
 const ids=[];let j=0;
 for(const l of lines){
  const s=squash(l),head=s.slice(0,30);let found=-1;
  for(let k=j;k<doms.length;k++){const d=squash(doms[k].text);if(d===s||(head&&d.includes(head))){found=k;break}}
  if(found>=0){ids.push(doms[found].id);j=found+1}else ids.push(null);
 }
 return {total,lines,ids,prefix:'original-'};
}
/** 1-based paragraph number holding a quote (whitespace ignored), 0 when none does. */
export function paragraphOfQuote(lines,quote){
 const q=squash(quote);if(!q)return 0;
 const i=lines.findIndex(l=>squash(l).includes(q));return i+1;
}

/** v5: the 有意思卡 points of one source, each with where it hangs (names of net questions; empty = in the pool). */
export function pointRows(card,net2,key){
 const Q=Object.fromEntries((net2?.questions||[]).map(q=>[q.mid,q]));
 const b=net2?.by_source?.[key],poolSids=Array.isArray(b?.pool_sids)?new Set(b.pool_sids):null;
 return interestingPoints(card?.points).map((p,i)=>{
  const mids=[...new Set((net2?.materials||[]).filter(m=>m.kind==='point'&&m.article===key&&m.sid===p.sid&&Q[m.mid]).map(m=>m.mid))];
  // 12-06 r4: three states. A point outside every question is in the pool only when the net has seen it there; a card point the net never saw is waiting to be attached.
  // An older payload (no pool_sids) falls back to the source's counts: waiting only when nothing of the source is in the pool.
  const out=mids.length===0,pool=out&&(poolSids?poolSids.has(p.sid):!((b?.waiting||0)>0&&!(b?.pool>0)));
  return {n:i+1,sid:p.sid,kind:p.kind,point:p.this_source,basis:p.basis,quote:p.quote,pid:p.paragraph_id||'',paragraph:pnum(p.paragraph_id),
   inNet:mids.length>0,state:!out?'net':pool?(b?.pool_stopped?.[p.sid]||'pool'):'wait',mids,names:mids.map(m=>Q[m].name),
   who:Array.isArray(p.who)?p.who.filter(Boolean):[],exchange:typeof p.exchange==='string'?p.exchange.trim():''};
 });
}

/** v7 / v6: the reading record as sections (numbered, with their source paragraphs) and solution cards (with their quote paragraphs). */
export function recordModel(record){
 const secs=(record?.sections||[]).map((s,i)=>{
  const paras=(s.paragraphs||[]).map(p=>({text:p.text,anchors:p.source_paragraphs||[],context:p.context_paragraphs||[]}));
  const anchors=[...new Set(paras.flatMap(p=>p.anchors))].sort();
  return {id:s.id,n:i+1,heading:s.heading,paras,first:firstSentence(paras[0]?.text||''),anchors,speakers:Array.isArray(s.speakers)?s.speakers.filter(Boolean):[]};
 });
 const num=Object.fromEntries(secs.map(s=>[s.id,s.n]));
 const sols=(record?.solutions||[]).map((c,i)=>({...c,index:i,pids:(c.quotes||[]).map(q=>q.paragraph_id),sectionNumbers:(c.sections||[]).map(id=>num[id]).filter(Boolean)}));
 return {secs,num,sols};
}
/** Union of the paragraph numbers (1-based) the sections rely on. */
export const sectionParas=sec=>new Set(sec.anchors.map(pnum).filter(Boolean));

/** v6 net layer: one note per net material of this article that sits in a located paragraph. */
export function netNotes(net2,item,pm){
 const out=[];
 for(const e of netEntries(net2,item?._key)){
  const m=e.m;let n=m.paragraph_id?pnum(m.paragraph_id):0;
  if(!n&&m.quote)n=paragraphOfQuote(pm.lines,m.quote);
  if(!n||n>pm.total)continue;
  out.push({id:'net-'+(m.uid||out.length),n,pid:pidOf(n),mid:e.mid,name:e.name,role:e.role,kind:e.kind,text:e.kind==='answer'?(m.why||e.text):(m.text||e.text),quote:m.quote||''});
 }
 return out.sort((a,b)=>a.n-b.n);
}
/** 12-17 (user): a 点 that is itself the net material shows once, as the 点 note (which already says where it hangs); the identical 网 note is dropped. */
const squashText=t=>String(t||'').replace(/\s+/g,'');
export function dropPointDuplicates(net,pt){const seen=new Set(pt.map(x=>squashText(x.text)).filter(Boolean));return net.filter(x=>!seen.has(squashText(x.text)))}
/** v6 论证 layer: one note per paragraph of each section, anchored at its first source paragraph. */
export function ddNotes(model,total){
 const out=[];
 for(const s of model.secs)s.paras.forEach((p,i)=>{const n=pnum(p.anchors[0]);if(!n||n>total)return;
  // 12-09 context: the paragraphs right before / after what this paragraph cites (podcast v5 records; [] elsewhere). Shown lightly, only while the note is open.
  out.push({id:'dd-'+s.n+'-'+i,n,sec:s.n,para:i,of:s.paras.length,heading:s.heading,text:p.text,first:firstSentence(p.text),anchors:p.anchors.map(pnum).filter(x=>x&&x<=total),context:(p.context||[]).map(pnum).filter(x=>x&&x<=total)})});
 return out.sort((a,b)=>a.n-b.n||a.sec-b.sec||a.para-b.para);
}
/** v6 解法 layer: one note per solution card, at its first quote's paragraph. */
export function solNotes(model,total){
 return model.sols.map(c=>({id:'sol-'+c.index,index:c.index,n:pnum(c.pids[0]),solution:c.solution,when:c.when,quotes:(c.quotes||[]).map(q=>({n:pnum(q.paragraph_id),quote:q.quote}))}))
  .filter(x=>x.n&&x.n<=total).sort((a,b)=>a.n-b.n);
}
/** Paragraph-number sets of each layer (for the minimap and the total track). */
export function layerSets(net,dd,sol){
 return {net:new Set(net.map(x=>x.n)),dd:new Set(dd.flatMap(x=>x.anchors)),sol:new Set(sol.flatMap(x=>x.quotes.map(q=>q.n)).filter(Boolean))};
}
/** Total-track marks: dd < net < sol (a paragraph shows its most specific layer), keyed by 0-based cell. */
export function totalMarks(sets){
 const m={};for(const n of sets.dd)m[n-1]='dd';for(const n of sets.net)m[n-1]='net';for(const n of sets.sol)m[n-1]='sol';return m;
}

/** v7 问题: question nodes of a record (up = 大问题, down = 子问题) with answer sentence, 完整 / 部分 回答, 另有 N 篇, net tags.
 *  12-09 podcast v5 record: the questions are the 网's (reused: qid is the net mid, shown by its short name and linked) or the episode's own (新问题); each also carries its full answer,
 *  alternative (竞争解释) and reversal (反转条件). `netQ` = {mid: question} of net2. */
export function questionNodes(record,trial,tagsFor,netQ){
 const texts=record?.questions||{},v5=isV5Record(record),all=v5?[]:Object.entries(trial?.records||{}).filter(([k])=>k!==record?.key).map(([,r])=>r);
 const others=qid=>all.filter(r=>[...(r.up||[]),...(r.down||[])].some(n=>n.qid===qid)).length;
 const node=n=>{const text=n.text||texts[n.qid]?.text||trial?.questions?.[n.qid]?.text||'';
  const o=others(n.qid),a=n.answer||{};
  const base={qid:n.qid,text,answer:firstSentence(a.text||''),quoteN:pnum(a.quote?.paragraph_id||''),secIds:a.sections||[],full:n.verified&&typeof n.verified.answers==='boolean'?n.verified.answers:null,others:o,
   net:tagsFor&&!v5?tagsFor(n.qid,text):[]};
  if(!v5)return base;
  const isNew=!n.reused,mid=isNew?'':n.qid,live=!isNew&&netQ?.[mid];
  return {...base,isNew,mid,name:isNew?'':(live?.name||texts[n.qid]?.short||''),inNet:!!live,kind:n.kind||'',fullText:a.text||'',alternative:a.alternative||'',reversal:a.reversal||'',quote:a.quote?.quote||''};
 };
 return {up:(record?.up||[]).map(node),down:(record?.down||[]).map(node)};
}

/** The reading record a 读透 tab can show in the new three-part form: a production record with sections. */
/** 12-07 r6: a podcast 读透 made by the single-pass method: v4 (main lines + points; it has threads, no 问题 and no 解法) or, since 12-09, v5 (the article's 读透 shape: headline, 论证, 问题, 解法). */
export const isPodcastRecord=r=>r?.contract==='podcast-v4'||r?.contract==='podcast-v5';
/** 12-09: the v5 episode 读透: headline title, boundary, 问题 (the 网's questions by short name, or 新问题) and 解法 like an article's. */
export const isV5Record=r=>r?.contract==='podcast-v5'||r?.contract==='book-chapter-v1';
/** 12-09: a book chapter 读透 (book_chapter_v1): the v5 shape, wording for the author's book (原文 not 转录, 这一章, 作者 not 说话人). */
export const isBookRecord=r=>r?.contract==='book-chapter-v1';
export const usableRecord=r=>!!r&&r.production===true&&Array.isArray(r.sections)&&r.sections.length>0;


// ---------- v9 · podcast transcript timeline ----------
export const mmss=ms=>{const s=Math.max(0,Math.floor((ms||0)/1000)),h=Math.floor(s/3600),m=Math.floor(s%3600/60),x=s%60;return h?h+':'+String(m).padStart(2,'0')+':'+String(x).padStart(2,'0'):m+':'+String(x).padStart(2,'0')};
/** 1-based paragraph holding the time `ms` (the last paragraph that starts at or before it). */
export function paragraphAtMs(paragraphs,ms){let at=1;for(let i=0;i<paragraphs.length;i++){if((paragraphs[i].start_ms||0)<=ms)at=i+1;else break}return at}
/** One row per 读透 section: first..last cited paragraph time and a tick per cited paragraph; solution quote positions as triangles. null when there is nothing to draw. */
export function timelineModel(item,model){
 const ps=item?._paragraphs||[];if(!ps.length||!model?.secs?.length)return null;
 const dur=Math.max(...ps.map(p=>p.end_ms||p.start_ms||0));if(!(dur>0))return null;
 const ok=n=>n>=1&&n<=ps.length;
 const rows=model.secs.map(s=>{const ticks=[...sectionParas(s)].filter(ok).sort((a,b)=>a-b).map(n=>({n,ms:ps[n-1].start_ms||0}));
  return {n:s.n,heading:s.heading,ticks,from:ticks[0]?.ms,to:ticks.at(-1)?.ms}}).filter(r=>r.ticks.length);
 if(!rows.length)return null;
 const sol=[...new Set(model.sols.flatMap(c=>(c.quotes||[]).map(q=>pnum(q.paragraph_id))).filter(ok))].sort((a,b)=>a-b).map(n=>({n,ms:ps[n-1].start_ms||0}));
 return {dur,rows,sol};
}

/** 12-08 · the minutes axis of an episode: one cell per transcript paragraph placed by start time; `slot` = the speaker who talks most in it (null without a speakers sidecar). */
export function episodeAxis(item){
 const ps=item?._paragraphs||[];if(!ps.length)return null;
 const dur=Math.max(...ps.map(p=>p.end_ms||p.start_ms||0));if(!(dur>0))return null;
 const segs=item.transcript?.segments||[],sp=item._speakers,ok=sp?.speakers?.length&&sp.codes?.length===segs.length?sp:null;
 const cells=ps.map((p,i)=>{
  const from=p.start_ms||0,to=Math.max(from,p.end_ms||(ps[i+1]?.start_ms)||from);
  let slot=null;
  if(ok){const w={};for(let k=p.start_index;k<p.end_index;k++){const key=sp.codes[k];if(key==null)continue;const s=segs[k];w[key]=(w[key]||0)+Math.max(1,(s?.end_ms||0)-(s?.start_ms||0))}
   const top=Object.entries(w).sort((a,b)=>b[1]-a[1])[0];if(top){const j=sp.speakers.findIndex(x=>String(x.key)===top[0]);slot=j<0?0:j%5}}
  return {n:i+1,from,to,slot}});
 return {dur,cells,speakers:!!ok};
}
/** The paragraph (1-based) a point sits in: its stored paragraph id, else the paragraph that holds its quote. */
export function pointParagraph(row,pm){
 if(row.paragraph>0&&row.paragraph<=pm.total)return row.paragraph;
 return row.quote?paragraphOfQuote(pm.lines,row.quote):0;
}

// ---------- v8 · books ----------
/** Page number of a book evidence id such as 'pg024-032' (page 24); 0 when the id has no page. */
export const pageOfEvidence=id=>{const m=/^pg0*(\d+)-/.exec(String(id||''));return m?+m[1]:0};
/** A chapter analysis as 论证 rows with the pages each section cites. pages stay empty for books without fixed pages. */
export function bookChapterModel(a){
 const anchors=a?.anchors||[],pagesOf=an=>(an.evidence||[]).map(e=>pageOfEvidence(e.id)).filter(Boolean);
 const all=anchors.flatMap(pagesOf),p0=all.length?Math.min(...all):0,p1=all.length?Math.max(...all):0;
 const secs=(a?.sections||[]).map((s,i)=>{
  const ids=new Set((s.paragraphs||[]).map(p=>p.id));
  const pages=new Set(anchors.filter(an=>(an.paragraph_ids||[]).some(x=>ids.has(x))).flatMap(pagesOf));
  return {n:i+1,heading:s.heading,paras:(s.paragraphs||[]).map(p=>p.text),pages};
 });
 return {p0,p1,span:p1?p1-p0+1:0,secs,methods:a?.methods||[]};
}
const chapterLabel=c=>{const t=String(c.title||'');const m=/^(\d+)\s/.exec(t);if(m)return m[1];if(/^(prologue|preface|foreword|introduction)/i.test(t))return '序';if(/^(epilogue|conclusion|afterword)/i.test(t))return '结';if(/photo|illustration|figure/i.test(t))return '图';return '·'};
/** One block per part (front matter included): width = text length, read = has a chapter analysis, methods = its method count. */
export function stripBlocks(book,items,saved=[],assessments=[]){
 const rows=new Map(bookChapterStudies(book,items,saved,assessments).map(r=>[r.chapter.item,r]));
 return [...(book?.chapters||[])].sort((a,b)=>(a.order??0)-(b.order??0)).map(c=>{
  const r=rows.get(c.item),it=r?.item||items.find(i=>i._key===c.item);
  const read=!!r&&(r.state==='SAVED'||r.state==='UNSAVED');
  return {item:c.item,title:c.title,label:chapterLabel(c),front:c.auxiliary===true&&!/^\d/.test(c.title||''),len:it?.content?.text?.length||(c.paragraphs||1)*400,read,methods:read?(r.analysis?.methods?.length||0):0,available:c.available!==false};
 });
}


// A total in an old receipt is not a delta. Read-completion and later refreshes are separate events.
export function readingReceiptLine(r){
 if(!r)return '';
 if(r.state==='RUNNING')return '正在处理这份读透的点和连接。';
 const lines=[];
 if(r.state==='FAILED')lines.push(r.reason==='no_card'?'未生成卡片。':'本次处理未完成。');
 if(r.state==='PENDING')lines.push('点或连接尚未处理完。');
 if(r.delta_known)lines.push((r.event==='followup_refresh'?'后续更新':'本次读透')+'新增 '+r.new_points+' 个点、'+r.new_attached+' 条连接；沿用 '+r.reused_points+' 个点、'+r.reused_attached+' 条连接。');
 else if(r.state==='DONE')lines.push('当前有 '+r.points+' 个点、'+r.attached+' 条连接；旧记录未区分本次新增与沿用。');
 return lines.join('');
}
