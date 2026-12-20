export const TIMEZONE=Intl.DateTimeFormat().resolvedOptions().timeZone;
export function publishedTime(value){const n=Date.parse(value||'');return Number.isFinite(n)?n:-Infinity}
export function publishedDay(value){const n=publishedTime(value);if(!Number.isFinite(n))return '';const parts=new Intl.DateTimeFormat('en-CA',{timeZone:TIMEZONE,year:'numeric',month:'2-digit',day:'2-digit'}).formatToParts(new Date(n));const p=Object.fromEntries(parts.map(x=>[x.type,x.value]));return `${p.year}-${p.month}-${p.day}`}
export function newestFirst(a,b){return publishedTime(b.source.published_at)-publishedTime(a.source.published_at)||a._key.localeCompare(b._key)}
// 最近发布 orders by the same instant the window uses: an item imported by hand counts from its import time (12-07 r4).
export function effectiveTime(item){return Math.max(publishedTime(item?.source?.published_at),publishedTime(item?.source?.imported_at))}
export function recentFirst(a,b){return effectiveTime(b)-effectiveTime(a)||a._key.localeCompare(b._key)}
export function inDateRange(value,from,to){if(from&&to&&from>to)return false;const day=publishedDay(value);return (!from&&!to)||!!day&&(!from||day>=from)&&(!to||day<=to)}

// Presentation only: raw source titles, identities and search indexes stay unchanged.
export function displayTitle(title,sourceName){
 if(typeof title!=='string'||typeof sourceName!=='string'||!sourceName.trim())return title;
 const name=sourceName.trim();
 for(const [open,close] of [['[',']'],['【','】'],['［','］']]){
  const prefix=open+name+close;
  if(title.startsWith(prefix))return title.slice(prefix.length).trim()||title;
 }
 return title;
}
export function quickParagraph(quick={},kind='article'){
 const text=v=>typeof v==='string'?v.trim():'';
 const judgment=quickJudgment(quick,kind),reason=text(quick.recommendation_reason)||text(quick.reason);
 if(!judgment)return reason;
 if(!reason)return judgment;
 const canonical=s=>s.trim().replace(/\s+/g,' ').replace(/[。！？.!?]+$/u,'');
 const sentences=s=>s.split(/(?<=[。！？!?])\s*|(?<=\.)\s+(?=[A-Z])/u).filter(Boolean);
 const known=new Set([canonical(judgment),canonical(text(quick.quick_insight)),...sentences(judgment).map(canonical)]);
 if(known.has(canonical(reason)))return judgment;
 const supporting=sentences(reason).filter(s=>!known.has(canonical(s))).join(' ').trim();
 return supporting?judgment+(/[。！？.!?]$/u.test(judgment)?' ':'。 ')+supporting:judgment;
}
// Same display policy as podcast_reading.show_label; raw source.name remains intact.
export function sourceLabel(item){
 if(item?.kind!=='episode')return item?.source?.name||'';
 return item._source_label||item.source_label||item.podcast?.show_name?.trim()||(item.source.system==='PublisherRSS'?item.source.name:'节目名未核实 · '+item.source.name);
}

// A retained snapshot owns its identity. Current imports can supply matching media,
// never a different revision's show label, cover, paragraphs or transcript status.
// The Reader API sends a Saved snapshot field once when it is byte-identical to the same response's item field.
export function rehydrateReaderResponse(out){
 const restore=row=>{const shared=row.source_snapshot?._shared_with_item;if(!shared)return row;if(!out.item)throw Error('Saved snapshot references a missing reader item');const {_shared_with_item,...snapshot}=row.source_snapshot;for(const f of shared){if(!(f in out.item))throw Error('Saved snapshot field unavailable: '+f);snapshot[f]=out.item[f]}return {...row,source_snapshot:snapshot}};
 return {...out,saved_analyses:(out.saved_analyses||[]).map(restore),saved_frameworks:(out.saved_frameworks||[]).map(restore)};
}
export function savedReaderItem(row,current){
 const source=row.source_snapshot,presentation=row._presentation||{};
 const sameBody=current?.content.sha256===source.content.sha256;
 const sameAudio=!!current?.audio&&current.audio.sha256===source.audio?.sha256&&current._audio_available!==false;
 return {...source,...presentation,_key:row.item,
  _revision:row.source_revision||presentation._revision,
  _analyses:current?._analyses||[row.analysis||row.parent_analysis],
  _audio_available:sameAudio,
  _audio_cleaned:!sameAudio&&Boolean(current?._audio_cleaned&&current?.audio?.sha256===source.audio?.sha256),
  _media:sameBody?current._media:[],
  _quick:sameBody?current._quick:{status:'UNAVAILABLE'}};
}

// Only generated article Quick judgments use these exact legacy UI preambles.
// Source prose, quotations, reasoning and recommendation text never pass here.
export function quickJudgment(quick={},kind='article'){
 const raw=plainPreview(quick.quick_insight);
 return kind==='article'?raw.replace(/^文章的(?:核心|具体)判断是[：:]\s*(?=\S)/u,''):raw;
}
export function searchHitKey(hit){return JSON.stringify([hit.chapter_item,hit.field,hit.analysis_id,hit.framework_id,hit.evidence_id,hit.match_type,hit.matched_term,hit.start,hit.snippet])}
export function groupSearchRows(rows=[]){
 const groups=new Map();
 for(const row of rows){
  if(!row.item_key)continue;
  const previous=groups.get(row.item_key);
  if(!previous){groups.set(row.item_key,{...row,hits:[...(row.hits||[])]});continue;}
  const hits=new Map([...previous.hits,...(row.hits||[])].map(h=>[searchHitKey(h),h]));previous.hits=[...hits.values()].sort((a,b)=>(b.score||0)-(a.score||0));
  previous.favorite=previous.favorite||row.favorite;previous.score=Math.max(previous.score||0,row.score||0);if(row.match_tier!=='related')previous.match_tier='direct';
 }
 return [...groups.values()].sort((a,b)=>Number(Boolean(b.favorite))-Number(Boolean(a.favorite))||(b.score||0)-(a.score||0)||a.item_key.localeCompare(b.item_key));
}
export function searchCorpusVersion(items=[]){
 return JSON.stringify(items.map(x=>[x._key,x._revision,(x._analyses||[]).map(a=>a.analysis_id).sort(),x._quick]).sort((a,b)=>a[0].localeCompare(b[0])));
}
export function mergeSavedView(state,row,kind){
 const field=kind==='analysis'?'saved_analyses':'saved_frameworks';const id=kind==='analysis'?row.analysis.analysis_id:row.framework_id;
 if((state[field]||[]).some(x=>(kind==='analysis'?x.analysis.analysis_id:x.framework_id)===id))return state;
 return {...state,[field]:[...(state[field]||[]),row]};
}

// Reading projections only. Compose trusted fields without editing or regenerating stored output.
const diagnosticCopy=/关注价值[：:]|本批优先级|RSS[^。]*字符|字符覆盖率|段落编号|raw validator|问题设定[：:]|机制[：:]|证据[：:]/i;
// Models sometimes open a preview with its source scope ("基于RSS抽取选段：", "全文：", "简介提出："). The scope belongs in
// the boundary note; the reader sees the content. Stored records are not rewritten.
const SCOPE_PREFIX=/^[^。！？：:\n]{0,18}?(?:RSS|选段|节选|全文|简介|摘录|抽取|shownotes)[^。！？：:\n]{0,12}[：:]\s*/iu;
// The same scope note also appears as a closing sentence ("来源：RSS选段（全文长度 4228 字符），外部事实未核。").
const SCOPE_SUFFIX=/[。；;]?\s*(?:来源|依据|输入)[：:][^。]*(?:RSS|选段|节选|全文|简介|字符)[^。]*。?\s*$/u;
export function plainPreview(value){if(typeof value!=='string')return '';const t=value.trim().replace(SCOPE_PREFIX,'').trim();const end=t.replace(SCOPE_SUFFIX,'');return (end!==t&&!/[。！？!?]$/.test(end)?end+'。':end).trim()}
export function usableShortText(value,max=250){
 if(typeof value!=='string')return '';
 const s=plainPreview(value);
 if(diagnosticCopy.test(s))return '';
 if(s!==value.trim()&&[...s].length<8)return '';  // only a scope label was left
 if(!s||/[\r\n]/.test(s)||diagnosticCopy.test(s)||/^\s*(?:#|[-*] |\d+[.、])/.test(s))return '';
 const ceiling=/[\u3400-\u9fff]/.test(s)?max:max*4;
 if([...s].length>ceiling||/[，,:：;；…]$/.test(s))return '';
 return s;
}
function previewSentences(text){return (text.match(/[^。！？!?]+[。！？!?]+[”’」』]?|[^。！？!?]+$/gu)||[]).flatMap(s=>s.split(/(?<=[.!?])\s+(?=[A-Z“"])/u));}
// Verified publisher credits remain in the original text; exclude them only from previews.
export function previewBoilerplate(text){
 return /^(?:本文(?:来自|来源(?:于)?)[：: ]*微信公众号|本文来自微信公众号|来源[：:]|作者[：:]|编辑[：:]|责编[：:]|撰文[：:]|摄影[：:]|(?:题图|头图|封面图|配图|图片)(?:来自|来源|由|[：:])|(?:版权|转载)(?:声明|须知)|未经(?:许可|授权)|Copyright\b|All rights reserved)/iu.test(text.trim());
}
export function sourcePreview(item){
 if(item._article_reading?.changed){const r=item._article_reading;return {text:r.paragraphs.slice(0,2).join(' ').slice(0,220)||'没有可恢复的正文，内容不完整。',origin:r.body_recovered_from_title?'来源正文 · 从原始标题恢复':'来源正文',isQuick:false};}
 const screen=!item._quick_source_stale&&item._preview?.status==='SUCCESS'?usableShortText(item._preview.quick_insight):'';
 // Existing source-bound SCREEN is useful only when its whole short field is usable.
 if(screen&&!previewBoilerplate(screen)){const sentences=previewSentences(screen);return {text:sentences.slice(0,2).join(''),origin:''};}
 const source=item.description_source?.content?.text||item.podcast?.description||(!item.transcript?item.content?.text:'')||'';
 const paragraphs=source.split(/\n\s*\n/).map(s=>s.replace(/\s+/g,' ').trim()).filter(Boolean);
 const candidates=paragraphs.filter(s=>!previewBoilerplate(s));
 // After publisher credits, prefer a substantive body paragraph over a tiny teaser.
 // Short sources still keep their available text; this never changes cached previews.
 if(paragraphs.some(previewBoilerplate)){
  const substantive=candidates.filter(s=>s.length>=50);
  if(substantive.length)candidates.splice(0,candidates.length,...substantive,...candidates.filter(s=>s.length<50));
 }
 for(const paragraph of candidates){
  const sentences=previewSentences(paragraph);
  const selected=[];
  for(const sentence of sentences.slice(0,2)){if(usableShortText([...selected,sentence].join(''),200))selected.push(sentence);else break;}
  // Without a preview this is the source's own opening; it is labelled so it is never read as a synthesis.
  if(selected.length)return {text:selected.join(''),origin:item.kind==='episode'?'发布方简介摘要 · 未分析音频':'原文开头 · 尚未生成速览',fallback:true};
 }
 return {text:'来源未提供可用的简短预览，请打开原始来源。',origin:'来源摘要',fallback:true};
}
export function readerQuick(item){
 const q=item._quick;
 const text=q?.status==='SUCCESS'&&!item._quick_source_stale?usableShortText(quickJudgment(q,item.kind)):'';
 const audioSafe=item.kind!=='episode'||q?.coverage==='SELECTED_CHAPTER_PASSAGES_NOT_EXHAUSTIVE'||/简介|Shownotes|拟讨论/.test(text);
 if(text&&audioSafe&&[...text].length>=40)return {text,origin:['daily-brief-reader-v2','daily-brief-reader-v3','daily-brief-reader-v4'].includes(q.method_version)?'Quick':'复用历史 Quick 短字段',isQuick:true};
 return {...sourcePreview(item),isQuick:false};
}
// 速览 lead (12-06 round 2, frame ②): only two honest states. An AI 速览 (current, or the one made from the previous
// body text) or "还没有". The article's own opening sentences never stand in for a summary. An episode without one shows the
// publisher's own description, labelled 原文. Presentation only; the stored records are untouched.
const DAY_MM=new Intl.DateTimeFormat('en-CA',{timeZone:TIMEZONE,month:'2-digit',day:'2-digit'});
export function monthDay(value){const n=Date.parse(value||'');if(!Number.isFinite(n))return '';const p=Object.fromEntries(DAY_MM.formatToParts(new Date(n)).map(x=>[x.type,x.value]));return p.month+'/'+p.day}
/** True only when the screening window explains the gap: published more than 48 hours before it was captured. */
export function missedScreeningWindow(item){const p=publishedTime(item?.source?.published_at),c=publishedTime(item?.source?.captured_at);return Number.isFinite(p)&&Number.isFinite(c)&&c-p>48*3600*1000}
// The material an overview was made from, in reader language (shown only in the hover note, never in the label).
export function overviewBasis(item,rec){return rec?.coverage==='DESCRIPTION_ONLY_NOT_TRANSCRIBED'?'节目简介':quickBasis(item,rec)}
export function publisherIntro(item){
 const source=item.description_source?.content?.text||item.podcast?.description||(!item.transcript?item.content?.text:'')||'';
 const paragraphs=source.split(/\n\s*\n/).map(s=>s.replace(/[ \t]+/g,' ').trim()).filter(s=>s&&!previewBoilerplate(s));
 const out=[];let n=0;for(const p of paragraphs){if(n>=240)break;out.push(p);n+=[...p].length}
 return out.join('\n\n');
}
export function overviewLead(item,rq=null){
 const make=(rec,stale)=>({kind:'quick',stale,text:plainPreview(rec.quick_insight),basis:overviewBasis(item,rec),at:rec.generated_at||'',title:'依据'+overviewBasis(item,rec)+(rec.generated_at?' · '+monthDay(rec.generated_at)+' 生成':'')});
 if(rq)return make(rq,false);
 const old=item._previous_preview;
 if(old&&String(old.method_version||'').startsWith('daily-brief-reader-')&&plainPreview(old.quick_insight))return make(old,true);
 const pv=item._preview;
 if(!item._quick_source_stale&&pv?.status==='SUCCESS'){const t=plainPreview(pv.quick_insight);if(t&&!previewBoilerplate(t)&&!diagnosticCopy.test(t))return make(pv,false)}
 if(old&&plainPreview(old.quick_insight))return make(old,true);
 // 12-07: show notes never stand in for an episode's 速览; the 节目简介 tab holds them.
 if(item.kind==='episode')return {kind:'none',episode:true,late:false,note:''};
 const r=item._article_reading;
 return {kind:'none',late:item.kind!=='episode'&&missedScreeningWindow(item),note:r?.changed&&!(r.paragraphs||[]).length?'没有可恢复的正文，内容不完整。':''};
}
/** List-row 速览: only an AI 速览 (current Quick / screening preview, or the previous revision's one); never the publisher intro or the article opening. '' when none. */
export function listExcerpt(item){
 if(item.retention)return item.retention_quick||'';
 const q=item._quick,rq=q?.status==='SUCCESS'&&!item._quick_source_stale&&q.quick_insight?q:null;
 const l=overviewLead(item,rq);return l.kind==='quick'?l.text:'';
}
export function recommendationText(reason){
 const sentences=String(reason||'').match(/[^。！？!?；;]+[。！？!?；;]?/gu)||[];
 return sentences.map(s=>s.trim().replace(/[；;]$/u,'。')).filter(s=>!/(?:选段|原文).*(?:约|占).*%|字符|覆盖率|段落编号/.test(s)).find(s=>usableShortText(s,110))||'';
}

// Content and selection value have separate display responsibilities. Never mutate caches.
export function editorialQuick(item,pickReason=''){
 // Cards: a pick shows its screening preview, like ordinary content. Its full Quick (generated automatically since the
 // 2026-11-06 decision) is the Reader overview, read from _reader_quick there.
 const view={...sourcePreview(item),isQuick:false},q=item._quick||{};
 const canonical=s=>s.replace(/[\s，。！？、；：,.!?;:“”"'‘’（）()—-]/gu,'').toLowerCase();
 const text=view.text;
 const generic=/^(?:值得关注|值得一读|建议深读|建议阅读|很重要|推荐阅读|Worth reading|Recommended)[。.!！]?$/i;
 const reasons=item._quick_source_stale?[]:[item._preview?.status==='SUCCESS'?item._preview.attention_value:'',item._preview?.status==='SUCCESS'?item._preview.reason:'',pickReason,q.status==='SUCCESS'?q.attention_value:'',q.status==='SUCCESS'?q.reason:''];
 // Value is supplied by source-bound assessment fields, not a vocabulary classifier.
 // Specific comparisons can be useful without words such as “价值” or “值得”.
 const reason=reasons.map(recommendationText).find(value=>value&&!generic.test(value)&&value.length>=12&&
  !canonical(text).includes(canonical(value)))||'';
 return {...view,text,origin:view.isQuick?'AI 速览':view.origin,reason};
}

// Shared reader navigation is a projection, never a new content or processing store.
export function hasAdoptedTranscript(item){return item?.kind==='episode'&&item._transcript_status?.valid===true&&item.transcript?.coverage==='FULL_ASR_UNREVIEWED';}
// Reading order: what the source says first, then AI analysis, then reusable knowledge and its connections.
// 12-07 r5 D3: no Connections tab on any source; a book gets 问题地图 only when it has a question-atlas record.
// R1b (2026-11-16): the overview comes first — whether to read is decided before reading — then the original. A source
// with a question-atlas record shows its map as 问题地图 after the original, before Deep Dive; any other Connections keep their place at the end.
export function readerTabs(item,connections=false,atlas=false){
 // v2.4: an article reads 速览 · 原文 · 读透 (论证 · 问题 · 解法 in one tab; the 问题地图 merges into it). v9: an episode reads 速览 · 节目简介 · 转录 (only with an adopted transcript) · 读透.
 if(item.kind==='episode')return [['preview','速览'],['source','节目简介'],...(hasAdoptedTranscript(item)?[['transcript','转录']]:[]),['deep','读透']];
 if(item.kind!=='book')return [['preview','速览'],['source','原文'],['deep','读透']];
 const source=[['source','原文']];
 return [['preview','速览'],...source,...(connections&&atlas?[['connections','问题地图']]:[]),['deep','读透'],['framework','方法']];
}


// A metadata refresh must not replace a loaded Reader by a truncated transport
// summary. Source revision + available analysis identities must still match.
export function mergeLibraryRefresh(previous,next){
 if(!previous)return next;
 const prior=new Map((previous.items||[]).map(i=>[i._key,i]));
 const items=next.items.map(i=>{const old=prior.get(i._key);if(old&&old._revision===i._revision&&!old._presentation_pending)i={...i,_cover:old._cover,_channel_logo:old._channel_logo,_podcast_artwork:old._podcast_artwork,_presentation_pending:false};return old&&!old._reader_summary&&old._revision===i._revision&&JSON.stringify((old._analyses||[]).map(a=>a.analysis_id))===JSON.stringify((i._analyses||[]).map(a=>a.analysis_id))?{...old,...i,content:old.content,evidence:old.evidence,transcript:old.transcript,description_source:old.description_source,_analyses:old._analyses,_paragraphs:old._paragraphs,_article_reading:old._article_reading,_reader_summary:false}:i});
 const merge=(field,id)=>{const rows=new Map((previous[field]||[]).map(r=>[id(r),r]));return next[field].map(r=>{const old=rows.get(id(r));return old&&!old.source_snapshot._reader_summary&&old.source_snapshot.content.sha256===r.source_snapshot.content.sha256&&old.analysis_sha256===r.analysis_sha256&&old.framework_sha256===r.framework_sha256?{...old,_archived:r._archived,_test_artifact:r._test_artifact}:r})};
 return {...next,items,saved_analyses:merge('saved_analyses',r=>r.analysis.analysis_id),saved_frameworks:merge('saved_frameworks',r=>r.framework_id),framework_knowledge:previous.knowledge_revision===next.knowledge_revision?previous.framework_knowledge:null};
}

// Visibility is a view policy, separate from automatic discovery eligibility.
// Mixed Library rows: items newest first, each book placed by its import date (a book without one goes last).
export function withBooks(items,books){
 const rows=items.map(item=>({item}));
 for(const book of [...books].sort((a,b)=>publishedTime(b.imported_at)-publishedTime(a.imported_at)||String(a.title).localeCompare(String(b.title)))){
  const t=publishedTime(book.imported_at),at=Number.isFinite(t)?rows.findIndex(r=>r.item&&publishedTime(r.item.source.published_at)<t):-1;
  rows.splice(at<0?rows.length:at,0,{book});
 }
 return rows;
}
export function libraryVisible(item){return !item._discovery_hidden||(item.kind==='book'&&item._library_visible===true)}
export function bookAuxiliary(chapter){return chapter.auxiliary===true||/gutenberg.*licen[sc]e|full.*licen[sc]e|^front matter$/i.test(chapter.title||chapter.label||'')}
export const bookFavoriteKey=edition=>'book-edition:'+edition;
export function bookReadingChapters(book){return (book?.chapters||[]).filter(c=>!bookAuxiliary(c))}

// What the extraction found besides running text, stated as found: figures by caption, notes, missing back matter.
export function coverageNotes(c){
 if(!c||c.figures==null)return '图片、表格、脚注未单独提取。';
 const parts=[c.figures?`图片按图注提取 ${c.figures} 张，图像留在原页`:'没有找到带编号图注的图片页'];
 parts.push(c.note_markers?`正文中有 ${c.note_markers} 处注释编号，注释正文尚未提取`:'正文没有注释编号');
 if(c.back_matter_not_in_pdf?.length)parts.push('印刷目录列有 '+c.back_matter_not_in_pdf.join('、')+'，这份 PDF 不含这些部分');
 return parts.join('；')+'。表格未单独提取。';
}

const BULLETS=/\s*[•●▪◦]\s*/u;
/** PDF extraction breaks bulleted lists at line ends, not at bullets (P&P pg024-027…029 each hold the tail of one bullet
 and the head of the next). For reading, a run of paragraphs that carry bullets, plus the lowercase continuations
 between and after them, is joined and re-split at the bullets. Display only: the stored paragraphs and their ids are
 unchanged, and the run is cited and highlighted as the span of those ids. */
export function groupLists(paras){const out=[];let run=null;
 for(const p of paras){const bullet=BULLETS.test(p.text),cont=run&&/^[a-z]/.test(p.text.trim());
  if(bullet||cont){if(!run){run={list:true,id:p.id,page:p.page,page_end:p.page_end,parts:[]};out.push(run)}run.parts.push(p);run.page_end=p.page_end;continue}
  run=null;out.push(p)}
 for(const g of out)if(g.list){g.ids=g.parts.map(p=>p.id);g.text=g.parts.map(p=>p.text).join(' ');const[lead,...items]=g.text.split(BULLETS);g.lead=lead.trim();g.items=items.map(s=>s.trim()).filter(Boolean);delete g.parts}
 return out}

// B (2026-11-06): a book's Deep Dive is about the whole book; chapter analyses are its evidence layer. Each reading
// chapter gets one status. A saved analysis wins over the newest unsaved one; test fixtures and rejected runs never count.
const realAnalysis=a=>a&&a.status!=='REJECTED'&&a.model!=='test-fixture';
export function bookChapterStudies(book,items,saved=[],assessments=[]){
 return bookReadingChapters(book).map(c=>{
  const item=items.find(i=>i._key===c.item)||null;
  const row=saved.find(s=>s.item===c.item&&!s._archived&&realAnalysis(s.analysis));
  const unsaved=(item?._analyses||[]).filter(realAnalysis).sort((a,b)=>String(b.generated_at).localeCompare(String(a.generated_at)));
  const analysis=row?.analysis||unsaved[0]||null;
  const history=assessments.find(a=>a.framework?.id==='chapter:'+c.chapter_id)||null;
  const state=row?'SAVED':analysis?'UNSAVED':history?'HISTORY':'NONE';
  return {chapter:c,item,analysis,savedAt:row?.saved_at||null,history,state,versions:unsaved.length};
 });
}

// A Quick's coverage describes the material it used, independent of the current item's transcript.
export function quickBasis(item,rq){
 const b=rq?.input_basis||{},excerpt=b.sent_characters&&b.source_characters&&b.sent_characters<b.source_characters;
 if(rq?.coverage==='DESCRIPTION_ONLY_NOT_TRANSCRIBED')return '节目简介';
 if(item.kind==='episode')return excerpt?'机器转录节选':'机器转录';
 if(rq?.coverage==='RSS_TEXT_ONLY')return excerpt?'正文节选':'正文';
 return excerpt?'正文节选':'正文';
}
// Engineering notes stored with sources, said plainly. Unknown notes are shown as stored; null hides an internal marker.
const PLAIN_NOTES=[
 ['Preserved RSS text; original-page completeness and media not independently verified','RSS 保存的正文；原网页是否完整、图片与视频是否齐全未核对。'],
 ['HTML-to-text:','网页转为文字：保留段落，去掉脚本与样式。'],
 ['Images/video references retained in private source HTML','图片与视频只保留了链接，没有下载。'],
 ['not analyzed; RSS ingestion only','只完成 RSS 采集，尚未分析。'],
 ['Publisher RSS only, not analyzed','只有发布方 RSS，尚未分析。'],
 ['DESCRIPTION_ONLY_NOT_TRANSCRIBED','依据节目简介。'],
 ['Local PDF; text projection with page anchors','本地 PDF：按页提取的文字，原 PDF 保留，可对照原页。'],
 ['PDF text projection; paragraph breaks inferred','PDF 文字按缩进推断分段；图表与注释可能不完整。'],
 ['Local DRM-free EPUB; text projection','本地 EPUB：提取的文字，原文件保留。'],
 ['Text reading view; layout, images and fixed page numbers not represented','文字阅读视图：不含版式、图片与固定页码。'],
 ['New unreviewed ASR derivative','新生成的机器转录，未经听校。'],
 ['ASR_UNREVIEWED_NOT_VERIFIED_SPEECH','机器转录，未经听校。'],
 ['Full coverage does not establish word accuracy or factual truth','转录完整不代表逐字准确或事实正确。'],
 ['No model or user judgment is generated by transcription','转录本身不调用模型，也不形成判断。'],
 ['explicit-book-import','手动导入的书。'],
 ['QUICK_INSIGHT_PENDING',null],
];
export function plainNote(text){if(!text)return text;const hit=PLAIN_NOTES.find(([k])=>text.startsWith(k));return hit?hit[1]:text}
// A screening boundary carries a fixed suffix that names podcasts on every item; keep it only where it applies.
export function screeningBoundary(text,item){const t=String(text||'').replace(/\s*·\s*AI草稿与规则排序，未经事实核验；播客仅元数据。?$/,'');return t}

/** 12-07 r5 D4: the pattern the Reader highlights for a search term. A term of Latin letters and digits with at least one digit (155, A100) marks
 *  whole tokens only (no digit or Latin letter right before or after), the same rule the server search applies; any other term is a plain substring. */
export function termPattern(term){
 const escaped=String(term).replace(/[.*+?^${}()|[\]\\]/g,'\\$&');
 return /^[A-Za-z0-9]+$/.test(term)&&/[0-9]/.test(term)?'(?<![A-Za-z0-9])'+escaped+'(?![A-Za-z0-9])':escaped;
}

export function prunedReader(item){
 if(!item?.retention)return null;
 return {
  note:'全文已按保留规则清理，可打开原文',
  summary:item.retention_quick||'',
  url:item.retention.original_url||item.source?.url||'',
 };
}
