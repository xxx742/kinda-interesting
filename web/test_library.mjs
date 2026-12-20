import test from 'node:test';import assert from 'node:assert/strict';
import {publishedTime,publishedDay,newestFirst,inDateRange} from './src/library.js';
test('sort actual timestamps across offsets, not ISO strings',()=>{const a={_key:'a',source:{published_at:'2026-10-16T23:30:00-07:00'}},b={_key:'b',source:{published_at:'2026-10-17T08:00:00+08:00'}};assert.deepEqual([b,a].sort(newestFirst),[a,b]);assert.ok(publishedTime(a.source.published_at)>publishedTime(b.source.published_at))});
test('equal instants tie deterministically and unknown last',()=>{const a={_key:'a',source:{published_at:'2026-10-17T08:00:00+08:00'}},b={_key:'b',source:{published_at:'2026-10-17T00:00:00Z'}},unknown={_key:'unknown',source:{published_at:null}};assert.deepEqual([unknown,b,a].sort(newestFirst),[a,b,unknown])});
test('date range uses the local day, inclusive endpoints and missing dates',()=>{
 const timestamp='2026-10-16T23:30:00Z';
 const expected=new Intl.DateTimeFormat('en-CA',{year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date(timestamp));
 assert.equal(publishedDay(timestamp),expected);
 assert.equal(inDateRange(timestamp,expected,expected),true);
 assert.equal(inDateRange(null,expected,''),false);
 assert.equal(inDateRange(null,'',''),true);
 assert.equal(inDateRange(timestamp,'2026-10-18','2026-10-17'),false);
});

import {displayTitle,quickParagraph} from './src/library.js';
import {plainPreview} from './src/library.js';
test('display title strips only an exact trusted source prefix without mutating raw input',()=>{
 const row={title:'[虎嗅APP] 文章标题',source:{name:'虎嗅APP'}};
 assert.equal(displayTitle(row.title,row.source.name),'文章标题');
 assert.equal(row.title,'[虎嗅APP] 文章标题');
 for(const title of ['【虎嗅APP】 标题','［虎嗅APP］标题'])assert.equal(displayTitle(title,'虎嗅APP'),'标题');
 for(const title of ['[作者] 标题','[虎嗅] 标题','标题 [虎嗅APP]','[虎嗅APP]','[虎嗅APP评论] 标题'])assert.equal(displayTitle(title,'虎嗅APP'),title);
 assert.equal(displayTitle('[虎嗅APP] 标题',null),'[虎嗅APP] 标题');
});
test('Quick paragraph composes only judgment and rationale, preserving stored output',()=>{
 const q={quick_insight:'判断成立。',reason:'有相应证据。',boundary:'未验证',priority:'READ'};
 assert.equal(quickParagraph(q),'判断成立。 有相应证据。');
 assert.deepEqual(q,{quick_insight:'判断成立。',reason:'有相应证据。',boundary:'未验证',priority:'READ'});
 assert.equal(quickParagraph({quick_insight:'判断成立。',reason:'判断成立。'}),'判断成立。');
 assert.equal(quickParagraph({quick_insight:'判断成立。',reason:'判断成立。 有相应证据。'}),'判断成立。 有相应证据。');
 assert.equal(quickParagraph({quick_insight:'判断成立',reason:'有相应证据。'}),'判断成立。 有相应证据。');
 assert.equal(quickParagraph({reason:'仅有说明。'}),'仅有说明。');
 assert.equal(quickParagraph({quick_insight:'We are now here.',reason:'It is nowhere.'}),'We are now here. It is nowhere.');
 assert.equal(quickParagraph({quick_insight:'A mechanism matters.',reason:'A mechanism matters. Evidence supports it.'}),'A mechanism matters. Evidence supports it.');
 assert.equal(quickParagraph({quick_insight:'判断。',recommendation_reason:'',reason:'理由。'}),'判断。 理由。');
 assert.equal(quickParagraph({quick_insight:'判断。',boundary:'不能混入的边界',priority:'READ'}),'判断。');
});

test('Podcast primary labels use trusted show names without changing raw sources',async()=>{
 const {sourceLabel}=await import('./src/library.js');
 const item={kind:'episode',source:{name:'小宇宙',system:'Xiaoyuzhou'},podcast:{show_name:'知行小酒馆'}};const before=structuredClone(item);
 assert.equal(sourceLabel(item),'知行小酒馆');assert.deepEqual(item,before);
 assert.equal(sourceLabel({kind:'episode',source:{name:'硅谷101',system:'PublisherRSS'}}),'硅谷101');
 assert.equal(sourceLabel({kind:'episode',source:{name:'小宇宙',system:'Xiaoyuzhou'}}),'节目名未核实 · 小宇宙');
 assert.equal(sourceLabel({kind:'article',source:{name:'原始公众号'}}),'原始公众号');
});

import {savedReaderItem} from './src/library.js';
test('retained podcast identity never borrows a newer import cover or label',()=>{
 const source={kind:'episode',title:'Old episode',source:{name:'old platform'},content:{sha256:'old'}};
 const row={item:'one',source_snapshot:source,source_revision:'old-rev',analysis:{analysis_id:'a'},_presentation:{_source_label:'Old show',_podcast_artwork:'https://example.org/old.png',_paragraphs:['old']}};
 const current={content:{sha256:'new'},_source_label:'New show',_podcast_artwork:'https://example.org/new.png',_paragraphs:['new'],_revision:'new-rev',_quick:{status:'SUCCESS'}};
 const before=structuredClone(row);const view=savedReaderItem(row,current);
 assert.equal(view._source_label,'Old show');assert.equal(view._podcast_artwork,'https://example.org/old.png');assert.equal(view._revision,'old-rev');assert.deepEqual(view._paragraphs,['old']);assert.equal(view._quick.status,'UNAVAILABLE');assert.deepEqual(row,before);
 const missing=savedReaderItem({...row,_presentation:{}},current);assert.equal(missing._podcast_artwork,undefined);
});

import {quickJudgment,groupSearchRows,searchCorpusVersion,mergeSavedView} from './src/library.js';
test('only exact generated article Quick preambles are removed without source mutation',()=>{
 for(const prefix of ['文章的核心判断是：','文章的具体判断是: ']){
  const q={quick_insight:prefix+'真实判断。',reason:'理由。'};const before=structuredClone(q);
  assert.equal(quickJudgment(q,'article'),'真实判断。');assert.equal(quickParagraph(q,'article'),'真实判断。 理由。');assert.deepEqual(q,before);
 }
 for(const raw of ['作者说“文章的核心判断是：X”','文章的核心判断是否成立？','文章的核心判断是：','文章的核心判断是一个开放问题。'])assert.equal(quickJudgment({quick_insight:raw},'article'),raw);
 assert.equal(quickJudgment({quick_insight:'文章的核心判断是：引用。'},'episode'),'文章的核心判断是：引用。');
});
test('ContentItem grouping merges hit locations, never merges different E227 identities',()=>{
 const hit={field:'标题',score:124,matched_term:'E227',snippet:'E227',match_type:'Metadata Match'};
 const rows=[{item_key:'one',hits:[hit],score:124,match_tier:'direct'},{item_key:'two',hits:[hit],score:124,match_tier:'direct'},{item_key:'one',hits:[{...hit,field:'Framework.name',framework_id:'f',score:150}],score:150,match_tier:'related'}];const before=structuredClone(rows);const grouped=groupSearchRows(rows);
 assert.equal(grouped.length,2);assert.equal(grouped.find(r=>r.item_key==='one').hits.length,2);assert.equal(grouped.find(r=>r.item_key==='one').match_tier,'direct');assert.deepEqual(rows,before);
});
test('saved collection updates retain the source corpus and immutable item identities',()=>{
 const state={items:[{_key:'one',_revision:'v1',_quick:{status:'SUCCESS'},_analyses:[{analysis_id:'a'}]}],saved_analyses:[],saved_frameworks:[]};const before=searchCorpusVersion(state.items);const row={item:'one',analysis:{analysis_id:'a'}};
 const next=mergeSavedView(state,row,'analysis');assert.strictEqual(next.items,state.items);assert.equal(before,searchCorpusVersion(next.items));assert.strictEqual(mergeSavedView(next,row,'analysis'),next);
 assert.notEqual(before,searchCorpusVersion([{...state.items[0],_revision:'v2'}]));
});

import {sourcePreview,readerQuick,usableShortText,recommendationText} from './src/library.js';
test('ordinary preview is at most two source-bound sentences, never concatenates Quick reasoning',()=>{
 const item={kind:'article',content:{text:'真实来源的第一句。第二句解释具体观点。第三句。'},_preview:{status:'SUCCESS',quick_insight:'已有初筛具体观点。进一步解释。第三句不进入预览。'},_quick:{status:'SUCCESS',quick_insight:'长'.repeat(400),reasoning:['Mini Deep']}};
 const before=structuredClone(item);assert.equal(sourcePreview(item).text,'已有初筛具体观点。进一步解释。');assert.deepEqual(item,before);
 assert.equal(sourcePreview({...item,_preview:null}).text,'真实来源的第一句。第二句解释具体观点。');
 assert.equal(sourcePreview({...item,_preview:{status:'SUCCESS',quick_insight:'RSS字符覆盖率：9%'}}).text,'真实来源的第一句。第二句解释具体观点。');
});
test('legacy short Quick is reused verbatim; missing, diagnostic or stale results fall back honestly',()=>{
 const text='作者用创始人和投资机构的例子说明，融资叙事如何从产品判断变成注意力与估值的接力，也提出了这种激励结构可能造成的问题。';
 const item={kind:'article',content:{text:'原文第一句。'},_quick:{status:'SUCCESS',quick_insight:text,reasoning:['long','chapters'],method_version:'daily-brief-reader-v1'}};
 const before=structuredClone(item);assert.equal(readerQuick(item).text,text);assert.equal(readerQuick(item).isQuick,true);assert.deepEqual(item,before);
 assert.equal(readerQuick({...item,_quick_source_stale:true}).isQuick,false);
 assert.equal(readerQuick({...item,_quick:{status:'SUCCESS',quick_insight:'问题设定：'+'很长'.repeat(30)}}).text,'原文第一句。');
 assert.equal(usableShortText('句子被截在，'),'');assert.equal(usableShortText('完整内容。\n第二段。'),'');
 assert.equal(recommendationText('选段仅约9%原文；案例体现了融资激励的变化。'),'案例体现了融资激励的变化。');
});

import {editorialQuick} from './src/library.js';
test('Editorial Quick keeps source content and concrete reading value separate without changing cache',()=>{
 const content='文章用融资与媒体的具体案例说明，投资机构如何参与生产叙事，使产品判断让位于把估值故事继续卖给下一轮。';
 const reason='对VC媒体化与融资故事生产的批评，提供创投激励机制的观察视角。';
 const example='某机构在2018年收购媒体，把融资故事传播给更广的读者。';
 const item={kind:'article',content:{text:'来源正文。'},_quick:{status:'SUCCESS',method_version:'daily-brief-reader-v1',quick_insight:content,reasoning:[example]},_preview:{status:'SUCCESS',quick_insight:content,attention_value:reason}};
 const before=structuredClone(item),view=editorialQuick(item);
 assert.equal(view.isQuick,false);assert.equal(view.text,content);assert.equal(view.reason,reason);assert.ok(!view.text.includes(reason));assert.deepEqual(item,before);
 assert.equal(editorialQuick({...item,_preview:{status:'SUCCESS',quick_insight:content,attention_value:content}}).reason,'');
 assert.equal(editorialQuick({...item,_preview:null,_quick:{...item._quick,reason:'值得关注。'}}).reason,'');
 assert.equal(editorialQuick({...item,_quick_source_stale:true}).isQuick,false);
 assert.equal(editorialQuick({...item,_quick_source_stale:true}).reason,'');
});

test('source preview skips publisher credits without rewriting body or normal AI previews',()=>{
 const text='本文来自微信公众号：某刊，作者：甲，题图来自：AI生成\n\n作者：甲\n\n图片来源：视觉中国\n\n真实正文解释需求变化如何影响企业成本。\n\n后续正文。';
 const item={kind:'article',content:{text}};assert.equal(sourcePreview(item).text,'真实正文解释需求变化如何影响企业成本。');assert.equal(item.content.text,text);
 assert.equal(sourcePreview({...item,_preview:{status:'SUCCESS',quick_insight:'一个可信摘要说明具体变化。'}}).text,'一个可信摘要说明具体变化。');
 assert.equal(sourcePreview({kind:'article',content:{text:'本文来自微信公众号：某刊，作者：甲，题图AI生成'}}).text,'来源未提供可用的简短预览，请打开原始来源。');
 assert.equal(sourcePreview({kind:'article',content:{text:'作者认为，成本约束改变组织选择。'}}).text,'作者认为，成本约束改变组织选择。');
});

test('credited article preview prefers substantive source text over a short teaser',()=>{
 const substantive='正文具体描述市场需求和成本变化，说明品牌业务如何应对竞争，并保留足够的原文信息让读者决定是否继续阅读。';
 assert.equal(sourcePreview({kind:'article',content:{text:'本文来自微信公众号：合成样本，作者：甲\n\n一个开场段子。\n\n'+substantive}}).text,substantive);
});

test('SCREEN-only Pick retains specific comparative value without a keyword whitelist',()=>{
 const summary='简介说明真实经营任务与模型榜单之间的落差，并列出比报价、订船期等任务及一个特定评测的成功率。';
 const reason='“107个真实任务、无人干预通过率约61%”是可复用的量化对照，指向垂直产品在业务流程与上下文上的空间。';
 const item={kind:'episode',content:{text:'SYNTHETIC 具体节目简介'},_quick:{status:'PENDING'},_preview:{status:'SUCCESS',quick_insight:summary,attention_value:reason}};
 const before=structuredClone(item),view=editorialQuick(item);assert.equal(view.reason,reason);assert.equal(view.text,summary);assert.equal(view.isQuick,false);assert.deepEqual(item,before);
 assert.equal(editorialQuick({...item,_preview:{...item._preview,attention_value:summary}}).reason,'');
 assert.equal(editorialQuick({...item,_preview:{...item._preview,attention_value:''},_quick:{status:'INVALID',reason:'这是一个不应作为推荐理由显示的错误诊断文本。'}}).reason,'');
});


test('single-pass projection prefers SCREEN over existing reader Quick and keeps historical accessor',()=>{
 const item={kind:'article',content:{text:'只有来源的可信摘要。'},_preview:{status:'SUCCESS',quick_insight:'SCREEN解释一个有来源支持的具体机制。',attention_value:'提供一个可比较的机制案例，便于理解同类决策。'},_quick:{status:'SUCCESS',method_version:'daily-brief-reader-v4',quick_insight:'历史Quick通过更长的具体案例解释同样的来源机制，并保留原来的补充分析内容，读者可以在历史区域看到这些细节。',reason:'旧的推荐理由是独立保存的具体选择价值。'}};
 const before=structuredClone(item);assert.equal(editorialQuick(item).text,sourcePreview(item).text);assert.notEqual(readerQuick(item).text,editorialQuick(item).text);assert.deepEqual(item,before);
 const noReason={kind:'article',content:{text:'只有来源的可信摘要。'}};
 assert.equal(editorialQuick(noReason).reason,'');assert.equal(editorialQuick(noReason).origin,'原文开头 · 尚未生成速览');assert.equal(editorialQuick(noReason).fallback,true);
});

import {readerTabs,hasAdoptedTranscript} from './src/library.js';
test('reader navigation: the original first, then the overview, analysis and connections; transcript only when qualified',()=>{
 const article={kind:'article'};
 assert.deepEqual(readerTabs(article).map(t=>t[1]),['速览','原文','读透'],'v2.4: an article has three tabs');
 const tail=['读透'];  // 12-07 r5 D3: no Connections tab on any source
 assert.deepEqual(readerTabs(article,true).map(t=>t[1]),['速览','原文','读透'],'no Connections tab even when asked');
 assert.deepEqual(readerTabs(article,true,true).map(t=>t[1]),['速览','原文','读透'],'an atlas record merges its map into 读透');
 const episode={kind:'episode',transcript:{coverage:'FULL_ASR_UNREVIEWED'},_transcript_status:{valid:true}};
 assert.deepEqual(readerTabs(episode,true).map(t=>t[1]),['速览','节目简介','转录',...tail]);
 for(const item of [{kind:'episode'},{...episode,_transcript_status:{valid:false}},{...episode,transcript:{coverage:'INCOMPLETE'}},{...episode,transcript:undefined}]){
  assert.equal(hasAdoptedTranscript(item),false);assert.deepEqual(readerTabs(item,true).map(t=>t[1]),['速览','节目简介',...tail]);
 }
});

const {mergeLibraryRefresh}=await import('./src/library.js');
const loaded={_key:'test:lazy',_revision:'r',content:{text:'FULL BODY',sha256:'h'},evidence:[{id:'p1'}],_analyses:[{analysis_id:'a',methods:[{name:'TEST_ONLY'}]}],_reader_summary:false};
const previous={items:[loaded],saved_analyses:[],saved_frameworks:[],knowledge_revision:'k',framework_knowledge:{relationships:[{id:'test'}]}};
const metadata={...loaded,content:{text:'FULL',sha256:'h'},evidence:[],_analyses:[{analysis_id:'a'}],_reader_summary:true};
const next={...previous,framework_knowledge:null,items:[metadata]};
assert.equal(mergeLibraryRefresh(previous,next).items[0].content.text,'FULL BODY');
assert.equal(mergeLibraryRefresh(previous,next).items[0]._reader_summary,false);
assert.equal(mergeLibraryRefresh(previous,{...next,items:[{...metadata,_revision:'r2'}]}).items[0]._reader_summary,true);
assert.equal(mergeLibraryRefresh(previous,{...next,knowledge_revision:'changed'}).framework_knowledge,null);
test('refresh keeps a loaded Saved row but takes its new archive state and drops removed rows',()=>{const row={analysis:{analysis_id:'a'},source_snapshot:{content:{sha256:'s'}},analysis_sha256:'h',loaded:true};const prior={items:[],saved_analyses:[row],saved_frameworks:[]};const archived=mergeLibraryRefresh(prior,{items:[],saved_analyses:[{...row,loaded:false,_archived:{at:'t'}}],saved_frameworks:[]}).saved_analyses[0];assert.equal(archived.loaded,true);assert.deepEqual(archived._archived,{at:'t'});assert.equal(mergeLibraryRefresh(prior,{items:[],saved_analyses:[{...row,_test_artifact:{actor:'x'}}],saved_frameworks:[]}).saved_analyses[0]._test_artifact.actor,'x');assert.equal(mergeLibraryRefresh({...prior,saved_analyses:[archived]},{items:[],saved_analyses:[{...row}],saved_frameworks:[]}).saved_analyses[0]._archived,undefined);assert.deepEqual(mergeLibraryRefresh(prior,{items:[],saved_analyses:[],saved_frameworks:[]}).saved_analyses,[])});

import {withBooks} from './src/library.js';
test('a book sits among items by its import date; a book without a date goes last; items keep their order',()=>{
 const it=(k,d)=>({_key:k,source:{published_at:d}});const items=[it('a','2026-11-04T08:00:00Z'),it('b','2026-10-30T08:00:00Z'),it('c','2026-10-01T08:00:00Z')];
 const rows=withBooks(items,[{title:'B1',imported_at:'2026-10-25T17:00:00Z'},{title:'B0',imported_at:null}]);
 assert.deepEqual(rows.map(r=>r.item?r.item._key:r.book.title),['a','b','B1','c','B0']);
 assert.deepEqual(withBooks(items,[]).map(r=>r.item._key),['a','b','c']);
});
test('source-scope openings are removed from previews without touching the record',()=>{
 const item={kind:'article',content:{text:'原文。'},_preview:{status:'SUCCESS',quick_insight:'基于RSS抽取选段：文章将中国品牌出海概括为从供应链与搜索流量竞争转向理解本地消费者。'}};
 const before=structuredClone(item);
 assert.equal(sourcePreview(item).text.startsWith('文章将中国品牌出海'),true);assert.deepEqual(item,before);
 for(const p of ['全文：','简介提出：','这是选段而非全文：','仅凭简介可见：'])assert.equal(plainPreview(p+'平台通过目标设定持续干预推荐。'),'平台通过目标设定持续干预推荐。');
 assert.equal(plainPreview('全文围绕社区环境展开，说明搬迁年龄的影响。'),'全文围绕社区环境展开，说明搬迁年龄的影响。');
});
test('a closing source-scope sentence is removed instead of discarding the whole preview',()=>{
 const item={kind:'article',content:{text:'原文。'},_preview:{status:'SUCCESS',quick_insight:'文章认为，个人用AI提效不会自动形成组织收益。来源：RSS选段（全文长度 9779 字符），外部事实未核。'}};
 assert.equal(sourcePreview(item).text,'文章认为，个人用AI提效不会自动形成组织收益。');
});
import {groupLists,coverageNotes} from './src/library.js';
test('a bullet list split at line ends is re-split at its bullets; the stored ids stay as the cited span',()=>{
 const g=groupLists([{id:'pg024-026',text:'This book asks:',page:23,page_end:23},{id:'pg024-027',text:'• What determines when new machines',page:24,page_end:24},{id:'pg024-028',text:'raise wages? • What would it take',page:24,page_end:24},{id:'pg024-029',text:'to redirect it?',page:24,page_end:24},{id:'pg024-031',text:'The Bandwagon of Progress',page:24,page_end:24},{id:'x',text:'– a dash is not a list'}]);
 assert.deepEqual(g.map(x=>x.list?x.ids:x.id),['pg024-026',['pg024-027','pg024-028','pg024-029'],'pg024-031','x']);
 assert.deepEqual(g[1].items,['What determines when new machines raise wages?','What would it take to redirect it?']);assert.equal(g[1].lead,'')});
test('book coverage says what was found, not a blanket limit',()=>{assert.match(coverageNotes({figures:34,note_markers:0,back_matter_not_in_pdf:['Bibliographic Essay']}),/34 张.*没有注释编号.*Bibliographic Essay/);assert.equal(coverageNotes({}),'图片、表格、脚注未单独提取。')});
import {bookChapterStudies} from './src/library.js';
test('book chapter studies: saved beats newest unsaved; fixtures, rejected runs and auxiliary chapters do not count',()=>{
 const book={chapters:[{item:'book:a',chapter_id:'a',title:'1 A'},{item:'book:b',chapter_id:'b',title:'2 B'},{item:'book:c',chapter_id:'c',title:'3 C'},{item:'book:d',chapter_id:'d',title:'Copyright',auxiliary:true}]};
 const old={analysis_id:'old',generated_at:'2026-11-01',status:'SUCCESS'},late={analysis_id:'late',generated_at:'2026-11-05',status:'SUCCESS'};
 const items=[{_key:'book:a',_analyses:[late,old]},{_key:'book:b',_analyses:[{analysis_id:'fx',model:'test-fixture'},{analysis_id:'bad',status:'REJECTED'}]},{_key:'book:c',_analyses:[late]}];
 const rows=bookChapterStudies(book,items,[{item:'book:a',analysis:old,saved_at:'2026-11-02'}],[{framework:{id:'chapter:b'}}]);
 assert.deepEqual(rows.map(r=>[r.chapter.item,r.state,r.analysis?.analysis_id||null]),[['book:a','SAVED','old'],['book:b','HISTORY',null],['book:c','UNSAVED','late']]);
 assert.equal(rows[0].versions,2);assert.equal(rows[1].versions,0);
});

// 12-06 round 2 ②: the 速览 lead has only honest states; the article's opening never stands in for a summary.
import {overviewLead,missedScreeningWindow,monthDay,publisherIntro} from './src/library.js';
test('速览 lead: AI 速览, 依据上一版正文, 还没有 (with the 48 h reason only when true), 发布方简介 for episodes',()=>{
 const art={kind:'article',source:{published_at:'2026-12-03T14:00:00+00:00',captured_at:'2026-12-06T09:00:00+00:00'},content:{text:'原文第一句。第二句。'},_quick:{status:'PENDING'}};
 const before=structuredClone(art);
 const none=overviewLead(art);assert.equal(none.kind,'none');assert.equal(none.late,true);assert.equal(none.text,undefined);assert.deepEqual(art,before);
 assert.equal(overviewLead({...art,source:{...art.source,captured_at:'2026-12-04T09:00:00+00:00'}}).late,false);
 const preview={status:'SUCCESS',quick_insight:'一个具体的速览，说明作者的判断与依据。',generated_at:'2026-12-05T13:33:00+00:00',input_basis:{source_characters:5000,sent_characters:3600}};
 const a=overviewLead({...art,_preview:preview});assert.equal(a.kind,'quick');assert.equal(a.stale,false);assert.equal(a.title,'依据正文节选 · 12/05 生成');
 const b=overviewLead({...art,_previous_preview:{quick_insight:'旧版正文生成的速览。',generated_at:'2026-12-05T13:33:00+00:00'}});assert.equal(b.kind,'quick');assert.equal(b.stale,true);assert.equal(b.text,'旧版正文生成的速览。');
 const c=overviewLead({...art,_preview:{status:'SUCCESS',quick_insight:'新版一句话初筛。',generated_at:'2026-12-17T09:18:00+00:00',method_version:'daily-brief-screen-v1'},_previous_preview:{quick_insight:'旧版完整精选速览。',generated_at:'2026-12-16T15:10:00+00:00',method_version:'daily-brief-reader-v4'}});assert.equal(c.kind,'quick');assert.equal(c.stale,true);assert.equal(c.text,'旧版完整精选速览。');
 // a preview bound to an older source never counts as the current one
 assert.equal(overviewLead({...art,_preview:preview,_quick_source_stale:true}).kind,'none');
 const ep={kind:'episode',source:{published_at:'2026-12-01T00:00:00Z',captured_at:'2026-12-06T00:00:00Z'},content:{text:'【赞助】\n\n本期聊睡眠科技。'},podcast:{}};
 const e=overviewLead(ep);assert.equal(e.kind,'none');assert.equal(e.episode,true);assert.equal(e.text,undefined);assert.equal(e.late,false);  // 12-07: show notes never stand in for an episode's 速览
 assert.equal(overviewLead({...ep,content:{text:''}}).kind,'none');assert.equal(overviewLead({...ep,content:{text:''}}).late,false);
 assert.equal(missedScreeningWindow({source:{published_at:'x'}}),false);assert.equal(monthDay('2026-12-05T13:33:43+00:00'),'12/05');
});

import {hideRailCaption} from './src/youdianyisi.js';
test('12-07 an episode that is not in the 网 has no caption under the rail thumbnail; articles keep theirs',()=>{
 assert.equal(hideRailCaption('episode',{points:3,pool:0,waiting:0,mids:[]}),true);
 assert.equal(hideRailCaption('episode',undefined),true);
 assert.equal(hideRailCaption('episode',{points:3,pool:2,waiting:0}),false);
 assert.equal(hideRailCaption('episode',{points:3,pool:0,waiting:1}),false);
 assert.equal(hideRailCaption('episode',{points:0}),false);
 assert.equal(hideRailCaption('article',{points:3,pool:0,waiting:0}),false);
});

import {termPattern} from './src/library.js';
test('12-07 D4 highlight: a digit term marks whole tokens only; Chinese and plain words stay substrings',()=>{
 const mark=(text,term)=>text.split(new RegExp('('+termPattern(term)+')','ig')).filter((s,i)=>i%2===1);
 assert.deepEqual(mark('155. 标题 1554518178 4155d5ce 共155人 a155','155'),['155','155']);
 assert.deepEqual(mark('电话1554518178','155'),[]);
 assert.deepEqual(mark('产品定位与产品','产品'),['产品','产品']);
 assert.deepEqual(mark('SmallRig 与 small','Small'),['Small','small']);
 assert.deepEqual(mark('A100 与 A1000','A100'),['A100']);
 assert.deepEqual(mark('v1.5 与 v1x5','v1.5'),['v1.5']);
});
