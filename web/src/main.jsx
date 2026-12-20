import './agent-mode.js';
import React,{useState,useEffect,useRef,useMemo,useCallback} from 'react';
import{createRoot}from'react-dom/client';
import './reader-components.css';
import './editorial-workspace.css';
import './viz.css';
import './layout-1217.css';
import ReaderFrame from './reader-frame.jsx';
import {FadeImg,LoadingSkeleton} from './loading.jsx';
import {WorkspaceRail,WorkspaceToolbar,WorkspaceReaderHeader,CollectionTabs,CollectionEmpty,CollectionDivider} from './workspace-shell.jsx';
import Settings from './settings.jsx';
import FirstRunWizard from './first-run.jsx';
import {shouldShowWizard} from './first-run.js';
import QuestionsPage from './questions-page.jsx';
import NetPage from './net-page.jsx';
import FavoriteMark from './favorite-mark.jsx';
import {NO_FAVORITES,favoriteOrder,favoriteKindCounts,favoriteDayCounts} from './favorites.js';
import {isAgentTest} from './agent-mode.js';
import {resolveNetVersion} from './net-model.js';
import NetParagraph from './net-para.jsx';
import {netMark,netClass,NET_CLASSES} from './net-position.js';
import {useNet2,useLatestRun} from './net-store.js';
import {FeedListRow,rowMeta,PublishBars,PositionBar} from './viz-lists.jsx';
import {usePresentationSlot,pendingPresentation} from './presentation.js';
import {listPoints,itemCover,mdLabel} from './viz-data.js';
import {deepTags,locateQuote,solutionIndex,recordSolutionIndex,revealAnswer} from './net-locate.js';
import {logView,setViewLogToken,navSurface} from './view-log.js';
import {PickLine,getJSON} from './youdianyisi.jsx';
import TodayBand from './today-band.jsx';
import {BRIEF_TAB_LABEL} from './youdianyisi.js';
import {SHOW_READING_RATING} from './flags.js';
import ApplyKnowledge from './apply-knowledge.jsx';
import {BookMap,BookChapter,BookOverview,BookImport,BookCover,HistoricalBookResearch} from './book.jsx';
import {BookDeepB,BookFrameworksB} from './book-b.jsx';
import {BookBand,BookOverview as BookOverviewNew,BookDutou as BookDutouNew,BookSource,useBookChapters,useSkeleton} from './book-page.jsx';
import {ReaderDots,InterestProvider,WhereTrack,PointsDoc,OriginalLayers,DutouView,EpisodeTimeline,BookStrip,BookDutou} from './reader-viz.jsx';
import {usableRecord} from './reader-viz.js';
import EditorialDeep from './editorial-deep.jsx';
import SharedIntelligence from './shared-intelligence.jsx';
import FrameworkLinks,{FrameworkLinkEntry} from './framework-links.jsx';
import {reconcileReference,shouldRestoreSession,autoSelectAllowed,autoSelectTarget,hasReference,holdReader} from './navigation.js';
import DeepV2Reading,{MethodCandidates} from './deep-v2.jsx';
import DeepReaderV2,{V2Methods,LensView} from './deep-reader-v2.jsx';
import ResearchReview from './research-review.jsx';
import FocusDiagnostics,{focusRows,FocusStatus,FocusFacts,learnFor} from './focus-brief.jsx';
import {focusHold} from './focus-hold.js';
import {BriefPanel} from './refresh-status.jsx';
import {leftMessage,makeViewHandler} from './brief-progress.js';
import SourceIdentity from './source-identity.jsx';
import ReadingOverview,{ReaderOverviewStatus} from './reading-overview.jsx';
import {EpisodeIdentity,PodcastOverview,PodcastTranscript,SpeakerLegend,PodcastPublisher,PodcastReaderStatus,PodcastDeepGate} from './podcast.jsx';
import {DeepDiveBar,DeepPanel,DeepRunForm} from './deep-dive-bar.jsx';
import {Toasts,toast,dismissToast} from './toast.jsx';
import {RelationGraphView} from './relation-graph.jsx';
import {LadderView} from './ladder.jsx';
import {AtlasView,AtlasAnswers} from './atlas.jsx';
import SourceNotes,{NotesHint} from './source-notes.jsx';
import DeepNotes from './deep-notes.jsx';
import {RecordMethods} from './record-entry.jsx';
import {recordEntryState,recordModelChoice,RECORD_WAIT} from './record-entry.js';
import {hasShowNotesQuotes} from './annotate.js';
import {trioChips} from './ladder.js';
import {TrioContext} from './trio-context.js';
import {anchorFor,centresFor} from './relation-graph.js';
import {deepEntry,transcriptionState,versionLabel,geminiModelName,generationRecord,runRequest,isShared,openingVersion} from './deep-workflow.js';
import {relationshipView,groupSaved} from './reasoning.js';
import * as histNav from './history-nav.js';
import {evidenceIndex,evidencePage,transcriptStatus,evidenceFor} from './evidence.js';
import {bookFavoriteKey,termPattern,listExcerpt,plainNote,newestFirst,recentFirst,inDateRange,publishedDay,TIMEZONE,displayTitle,quickParagraph,sourceLabel,savedReaderItem,rehydrateReaderResponse,quickJudgment,searchHitKey,groupSearchRows,searchCorpusVersion,mergeSavedView,mergeLibraryRefresh,sourcePreview,readerQuick,recommendationText,editorialQuick,readerTabs,hasAdoptedTranscript,libraryVisible,bookReadingChapters,withBooks} from './library.js';
import {prunedReader} from './library.js';
import {SYNC_OK,firstUpdateCostNote} from './model-settings.js';
import {humanModelName,humanProvider,humanStatus,humanCoverage,humanContract,humanStage,humanTimestamp,humanUsage,humanMessage} from './plain-codes.js';
const priority={READ:'建议深读',SKIM:'快速了解',SKIP:'跳过',CANNOT_ASSESS:'无法判断'};const navLabel={'Daily Brief':'今日','Questions':'网','Favorites':'收藏','All Articles':'资料库','Books':'书','Inbox':'收件箱','My Insights':'资料库','Settings':'设置'};
const time=ms=>`${Math.floor(ms/60000).toString().padStart(2,'0')}:${Math.floor(ms/1000%60).toString().padStart(2,'0')}`;
function Icon({type}){return <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{type==='gear'?<><path d="M9.5 3h5l.6 2.6 2 1.2 2.6-.8 2.5 4.3-2 1.8v2.3l2 1.8-2.5 4.3-2.6-.8-2 1.2-.6 2.6h-5l-.6-2.6-2-1.2-2.6.8-2.5-4.3 2-1.8v-2.3l-2-1.8 2.5-4.3 2.6.8 2-1.2z" transform="translate(1 0) scale(.9)"/><circle cx="12" cy="12" r="3"/></>:type==='audio'?<><path d="M4 14v-3a8 8 0 0116 0v3"/><rect x="3" y="12" width="4" height="8" rx="1"/><rect x="17" y="12" width="4" height="8" rx="1"/></>:type==='folder'?<path d="M3 6h7l2 3h9v12H3z"/>:type==='search'?<><circle cx="10" cy="10" r="6"/><path d="m15 15 6 6"/></>:<><path d="M5 3h9l5 5v13H5z"/><path d="M14 3v6h5M9 13h6M9 17h6"/></>}</svg>}
function safeUrl(url){try{const u=new URL(url);return ['https:','http:'].includes(u.protocol)?u.href:null}catch{return null}}
function SafeText({text,highlight}){text=text.replace(/&(amp|lt|gt|quot|apos|#39|#34);/g,(m,k)=>({amp:'&',lt:'<',gt:'>',quot:'"',apos:"'",'#39':"'",'#34':'"'}[k]));return <div className="prose reader-document">{text.split(/\n\s*\n/).map((p,i)=>{const m=p.match(/^(#{1,3}) (.+)$/);return m?<h3 key={i}>{m[2]}</h3>:<p key={i}><Highlight text={p} term={highlight}/></p>})}</div>}
function reviewState(events,item,candidate){const history=events.filter(e=>e.item===item&&e.candidate===candidate);let status='unreviewed',text,challenge='';for(const e of history){if(['confirm','reject','reopen','revise','challenge'].includes(e.action))status={confirm:'confirmed',reject:'rejected',reopen:'unreviewed',revise:'revised',challenge:'challenged'}[e.action];if(e.action==='revise')text=e.text;if(e.action==='challenge')challenge=e.text}return{history,status,text,challenge}}
function Highlight({text='',term=''}){if(!term)return <>{text}</>;return <>{String(text).split(new RegExp('('+termPattern(term)+')','ig')).map((s,i)=>s.toLowerCase()===term.toLowerCase()?<mark key={i}>{s}</mark>:s)}</>}
// Source images render at most at intrinsic size (never upscaled). A tall image is bounded by CSS;
// `clipped` is only true when that bound actually shortened it, and then the full height can be expanded.
function SourceImage({image,thumbnail=false,pending=false,observeRef}){const[failed,setFailed]=useState(false),[clipped,setClipped]=useState(false),[expanded,setExpanded]=useState(false),[retry,setRetry]=useState(0);useEffect(()=>{setFailed(false);setClipped(false);setExpanded(false);setRetry(0)},[image?.url]);/* 12-12: a first-open fetch can fail transiently; retry twice (1.5 s, 5 s) before showing the fallback */const src=image?.url&&retry?image.url+(image.url.includes('?')?'&':'?')+'retry='+retry:image?.url;const onImgError=()=>{if(retry<2&&image?.url?.startsWith('/api/image/')){const n=retry+1;setTimeout(()=>setRetry(n),n===1?1500:5000)}else setFailed(true)};const measure=e=>{const i=e.currentTarget;setClipped(i.naturalWidth>0&&i.clientHeight+1<Math.min(i.naturalHeight,i.naturalHeight*i.closest('figure').clientWidth/i.naturalWidth))};const img=<FadeImg key={src} ratio={thumbnail?0:Number(image?.ratio)||0} src={src} alt={image?.alt||'原文图片'} loading={thumbnail?'eager':'lazy'} referrerPolicy="no-referrer" onLoad={thumbnail?undefined:measure} onError={onImgError}/>;return <figure ref={observeRef} className={thumbnail?'source-thumbnail':'source-figure'+(expanded?' is-expanded':'')}>{failed||!image?.url?<div className="image-fallback" role="status">{pending?'封面载入中':image?.url?'图片暂不可用':'暂无封面'}{!thumbnail&&<a href={image.remote_url||image.url} target="_blank" rel="noreferrer">打开图片引用 ↗</a>}</div>:thumbnail?img:<a className="source-figure-link" href={image.url} target="_blank" rel="noreferrer" aria-label="在新标签页查看原图">{img}</a>} {!thumbnail&&(clipped||expanded)&&<figcaption><button type="button" aria-expanded={expanded} onClick={()=>setExpanded(!expanded)}>{expanded?'收起长图':'展开完整长图'}</button></figcaption>}</figure>}
function LazyThumbnail({item}){
 const ref=usePresentationSlot(pendingPresentation(item));
 return <SourceImage observeRef={ref} image={item._cover||item._media?.[0]} thumbnail pending={item._presentation_pending}/>;
}
function ReaderLimit({item,tab,jobs=[],ladder=false}){
 const episode=item.kind==='episode',valid=!!item._transcript_status?.valid;
 const framework=episode&&tab==='framework';
 const job=framework?jobs.find(j=>j.item===item._key&&j.adopted_revision===item._revision):null;
 const message=tab==='connections'?(ladder?'问题、每篇的回答和跨来源的连接都由 AI 生成；你的选择只表示兴趣。':'关联是独立的比较候选；各端证据、版本与适用边界分别核对，不代表用户采用。')
  :framework&&valid?(item._speakers?.speakers?.length?'机器转录未经逐字听校，说话人由本机推断；引文只定位转录文字。':'机器转录未经逐字听校，说话人未标注；引文只定位转录文字。')
  :episode&&!valid?(item.transcript?'现有转录尚未达到完整使用条件。':tab==='source'?'这一集还没有转录。':(tab==='quick'||tab==='preview')?'':'这一集只有发布方简介，没有转录。'):'';
 const sample=job?.sample_assessment?.summary,tail=framework&&item.transcript?.tail_exclusion;
 if(!message&&!sample&&!tail)return null;
 return <aside className="reader-limit" aria-label="阅读来源限制">{message&&<p>{message}</p>}{sample&&<p>{sample}</p>}{tail&&<p>末尾隔离片段未纳入分析，仍待听校。</p>}</aside>;
}
function Atomic({atom,item,highlight,hideLabel=false}){return <div className={'atomic '+atom.support_status.toLowerCase()}>{!hideLabel&&<small>{atom.support_status==='SOURCE-SUPPORTED'?'来源陈述':atom.support_status==='AI-INFERRED'?'AI 推断':atom.support_status==='AI-CALCULATED'?'AI 计算 · 基于来源数字':'未单列依据'}</small>}<p><Highlight text={atom.text} term={highlight}/></p>{atom.evidence?.length>0&&<details className="step-evidence"><summary>来源依据（{atom.evidence.length}）</summary>{atom.evidence.map((r,i)=>{const e=evidenceFor(item,r.id),loc=r.source_locator?{...e?.locator,...r.source_locator}:e?.locator;return <blockquote key={i}><small>{loc?.segment_id?`${time(loc.start_ms)}–${time(loc.end_ms)} · ASR 待核对`:e?`原文字符 ${loc.start}–${loc.end}`:'来源定位缺失'}</small><p>{r.quote}</p>{loc?.segment_id&&<button className="evidence-link" onClick={()=>window.dispatchEvent(new CustomEvent('transcript-navigate',{detail:{segmentId:loc.segment_id}}))}>定位转录片段 →</button>}{!loc?.segment_id&&e&&<button className="evidence-link" onClick={()=>window.dispatchEvent(new CustomEvent('article-navigate',{detail:{evidenceId:r.id,quote:r.quote}}))}>定位原文段落 →</button>}</blockquote>})}</details>}</div>}
function DecisionRules({framework:f}){return f.decision_rules?.length>0?<section className="decision-rules"><h4>选择条件 · 与变量机制关系分开</h4>{f.decision_rules.map((r,i)=><p key={i}><b>{r.from_dimension} → {r.to_choice==='BOTH'?'A/B取舍':'选择 '+r.to_choice}</b><br/>{r.mechanism}<br/><small>成立条件：{r.assumptions}</small></p>)}</section>:null}
function FrameworkBody({framework:f}){if(!f||f.status!=='PROPOSED')return <p>未提炼方法 · {f?.boundary||'没有足够新增方法。'}</p>;if(!f.decision_question)return <><h4>{f.name} · 待验证</h4><p>{f.shared_structure}</p><ol>{f.decision_steps?.map((s,i)=><li key={i}>{String(s).replace(/^\s*\d+[.)、]\s*/,'')}</li>)}</ol><p>{f.boundary}</p><p>{f.reversal}</p></>;return <div className="framework-body"><h4>{f.name} · 待验证候选</h4><p><b>可重复的决策问题：</b>{f.decision_question}</p><p><b>超出原文的增量：</b>{f.novelty_delta}</p><div className="dimension-grid">{f.dimensions.map(d=><article key={d.name}><h4>{d.name}</h4><p>{d.diagnostic_question}</p><small>为何影响选择：{d.why_choice_changes}</small></article>)}</div><h4>维度之间如何作用</h4>{f.relations.map((r,i)=><p key={i}><b>{r.from_dimension} → {r.to_dimension}</b><br/>{r.mechanism}<br/><small>成立条件：{r.assumptions}</small></p>)}<div className="choice-grid"><article><h4>A · {f.choices.a}</h4><p>{f.choices.choose_a_when}</p></article><article><h4>B · {f.choices.b}</h4><p>{f.choices.choose_b_when}</p></article></div><DecisionRules framework={f}/><h4>观察什么会支持或推翻</h4>{f.signals.map((s,i)=><p key={i}><b>{s.observe}</b><br/>支持：{s.supports}<br/>推翻：{s.refutes}</p>)}<details><summary>另一个领域的应用假设</summary><h4>{f.different_domain.domain}</h4><p>{f.different_domain.application_hypothesis}</p><p>因果对应：{f.different_domain.causal_mapping}</p><p>类比失效：{f.different_domain.breaks_when}</p></details><p className="evidence-boundary">适用边界：{f.boundary}</p></div>}
function ArgumentV2({analysis:a,item,highlight}){return <div className="argument-reading reader-document"><p className="analysis-summary">{a.text}</p><section><h3>问题与作者主张</h3><p>{a.core_question}</p>{a.source_thesis_parts.map((x,i)=><Atomic atom={x} item={item} highlight={highlight} key={i}/>)}</section><section><h3>论证如何成立</h3><p className="argument-note">这是公开论证的重建。来源陈述与AI延伸逐项分开，标签不代表事实已验证。</p>{a.steps.map((s,n)=><article className={'argument-step '+(s.parts.length===1?'single-part':'multi-part')} id={'analysis-'+s.id} key={s.id}><h4>{n+1} · 推导关系</h4>{s.parts.map((x,i)=><Atomic key={i} atom={x} item={item} highlight={highlight}/>)}{s.depends_on.length>0&&<p className="dependency">承接 {s.depends_on.map(id=>id.replace('step','第')+'步').join(' → ')} → {s.id.replace('step','第')}步</p>}{s.assumptions.length>0&&<details><summary>这一步依赖哪些假设</summary>{s.assumptions.map((x,i)=><Atomic key={i} atom={x} item={item}/>)}</details>}</article>)}</section><section><h3>主要反例与竞争解释</h3>{a.competing_explanations.map((r,i)=><article className="rival" key={i}>{r.parts.map((x,j)=><Atomic key={j} atom={x} item={item}/>)}<p><b>不同预测：</b>{r.different_prediction}</p><p><b>需要观察：</b>{r.evidence_needed}</p><p><b>当前取舍：</b>{r.judgment}</p></article>)}</section><section><h3>何时需要反转判断</h3>{a.reversal_conditions.map((x,i)=><Atomic key={i} atom={x} item={item}/>)}</section><section id="framework-candidate"><h3>可迁移方法 · 待验证</h3><FrameworkBody framework={a.transferable_framework}/></section><details><summary>查看完整来源观察与关键假设</summary><h4>原文观察</h4>{a.observations.map((x,i)=><Atomic key={i} atom={x} item={item}/>)}<h4>关键假设</h4>{a.key_assumptions.map((x,i)=><Atomic key={i} atom={x} item={item}/>)}</details>{a.evidence_repairs?.length>0&&<details><summary>来源定位修正记录</summary>{a.evidence_repairs.map((_,i)=><p key={i}>已对齐至同一原文中唯一逐字匹配段落；原始模型响应保留。</p>)}</details>}</div>}
function SourceBody({item,highlight}){const reading=item._article_reading;if(reading?.changed)return <div className="prose source-body reader-document">{(reading.blocks||reading.paragraphs.map((text,i)=>({id:'recovered-'+i,text}))).map(p=><NetParagraph key={p.id} item={item} id={p.id} text={p.text} render={t=><Highlight text={t} term={highlight}/>}/>)}{!reading.body_available&&<p>没有可恢复的正文，内容不完整。</p>}{(item._media||[]).map((im,i)=><SourceImage key={i} image={im}/>)}{reading.links.length>0&&<details><summary>正文保留的完整链接</summary>{reading.links.map(url=><p key={url}><a href={safeUrl(url)} target="_blank" rel="noreferrer">{url}</a></p>)}</details>}</div>;const images=item._media||[],placed=new Set();const chunks=[];for(const e of item.evidence){if(e.kind!=='text')continue;for(let n=0;n<images.length;n++){const im=images[n];if(im.position_verified&&!placed.has(n)&&im.offset<=e.locator.start){chunks.push(<SourceImage key={'img'+n} image={im}/>);placed.add(n)}}{const t=Array.from(item.content.text).slice(e.locator.start,e.locator.end).join('');chunks.push(<NetParagraph key={e.id} item={item} id={e.id} text={t} render={x=><Highlight text={x} term={highlight}/>}/>)}}for(let n=0;n<images.length;n++)if(!placed.has(n))chunks.push(<SourceImage key={'img'+n} image={images[n]}/>);return <div className="prose source-body reader-document">{chunks.length?chunks:<p>{item.content.text}</p>}</div>}
function FrameworkPresentation({framework:f,item,linkEntry,saved=false,testArtifact=null}){
 if(f?.method_contract==='deep-reader-v2-lens')return <LensView lens={f} testArtifact={testArtifact}/>;
 if(f?.method_contract)return <MethodCandidates methods={[f]} item={item} Atom={Atomic}/>;
 if(!f||f.status!=='PROPOSED')return <div className="reader-empty"><h3>这份分析没有提出可复用的方法</h3><p>{f?.boundary||'可以保留文章判断，不必为它补造一个框架。'}</p></div>;
 if(!f.decision_question)return <div className="framework-reading reader-document"><h2>{f.name}</h2><p>{f.shared_structure}</p><ol>{f.decision_steps?.map((s,i)=><li key={i}>{String(s).replace(/^\s*\d+[.)、]\s*/,'')}</li>)}</ol><p>{f.boundary}</p><p>{f.reversal}</p></div>;
 const view=relationshipView(f);
 return <div className="framework-reading reader-document"><header className="framework-intro"><span className="review-state">{saved?'已保存':'AI 候选'}</span><p className="decision-question">{f.decision_question}</p>{linkEntry}</header>{view.edges.length>0&&<section className="mechanism-overview"><h2>机制概览</h2><p>仅呈现此框架已有的条件性关系，不代表已验证的普遍规律。</p><ol>{view.edges.map((r,i)=><li key={i}><strong>{r.from_dimension}</strong><span>→</span><strong>{r.to_dimension}</strong><p>{r.mechanism}</p></li>)}</ol></section>}<section><h3>四个关键维度 · {f.dimensions.length}</h3><div className="dimension-list">{f.dimensions.map(d=><article key={d.name}><h4>{d.name}</h4><p>{d.diagnostic_question}</p><p className="dimension-context">{d.why_choice_changes}</p></article>)}</div></section><section className="mechanism-section"><h3>这些维度如何关联</h3><p className="view-qualification">AI机制假设，不是已验证的因果规律。</p>{view.type==='chain'?<div className="mechanism-path" aria-label="已有机制关系图">{view.nodes.map((d,i)=><React.Fragment key={d.name}><div className="mechanism-node">{d.name}</div>{i<view.nodes.length-1&&<span className="mechanism-arrow" aria-label="存储分析中的机制关系">→</span>}</React.Fragment>)}</div>:view.type==='text'?<p>{view.reason}</p>:<p>{view.reason}</p>}{view.type!=='text'&&<div className="relation-list">{view.edges.map((r,i)=><article key={i}><h4>{r.from_dimension} <span>→</span> {r.to_dimension}</h4><p>{r.mechanism}</p><details><summary>成立条件</summary><p>{r.assumptions}</p></details></article>)}</div>}{view.type==='text'&&f.relations?.map((r,i)=><p key={i}>{r.mechanism}</p>)}</section><section><h3>什么时候选哪一种</h3><div className="decision-branches"><article><span>选择 A</span><h4>{f.choices.a}</h4><p>{f.choices.choose_a_when}</p></article><article><span>选择 B</span><h4>{f.choices.b}</h4><p>{f.choices.choose_b_when}</p></article></div></section><DecisionRules framework={f}/><section><h3>用什么观察来检验</h3><div className="signal-list">{f.signals.map((s,i)=><article key={i}><h4>{s.observe}</h4><p><b>支持这一判断：</b>{s.supports}</p><p><b>应改变判断：</b>{s.refutes}</p></article>)}</div></section><section className="method-boundary"><h3>何时不适用</h3><p>{f.boundary}</p></section><details className="transfer-hypothesis"><summary>跨领域应用假设 · {f.different_domain.domain}</summary><p className="unverified-note">尚未在这个领域独立验证；以下是AI迁移假设，不是行业结论。</p><p>{f.different_domain.application_hypothesis}</p><p><b>结构对应：</b>{f.different_domain.causal_mapping}</p><p><b>类比失效：</b>{f.different_domain.breaks_when}</p></details><details><summary>与原文相比，新增了什么</summary><p>{f.novelty_delta}</p></details></div>
}
function ReasoningReading({analysis:a,item,highlight}){
 if(isShared(a))return <SharedIntelligence analysis={a} item={item}/>;
 if(a.schema_version==='editorial-deep-v1')return <EditorialDeep analysis={a} item={item}/>;
 if(a.schema_version==='deep-reader-v2')return <DeepReaderV2 analysis={a} item={item} Atom={Atomic} highlight={highlight}/>;
 if(a.schema_version==='deep-intelligence-v2')return <DeepV2Reading analysis={a} item={item} Atom={Atomic}/>;
 if(a.schema_version!=='argument-v2')return <AnalysisBody analysis={a} item={item} highlight={highlight}/>;
 return <article className="reasoning-reading reader-document"><div className="review-state">AI 分析</div><section className="reading-depth research-orientation" data-reading-section="即时理解"><h2>01 · 即时理解</h2><div className="research-question"><small>既有研究问题</small><p>{a.core_question}</p></div><div className="primary-interpretation"><small>主解释 · 原分析</small><p>{a.text}</p></div>{a.novelty_delta&&<section className="incremental-understanding"><h3>理解增量 · 既有字段</h3><p>{a.novelty_delta}</p></section>}</section><section className="reading-depth" data-reading-section="主要论证"><h2>02 · 主要论证</h2>{a.steps.map((step,i)=><section className="reasoning-chapter" id={'analysis-'+step.id} key={step.id}><h3>论证 {i+1}</h3>{step.parts.map((x,n)=><Atomic key={n} atom={x} item={item} highlight={highlight}/>)}{step.depends_on.length>0&&<small>承接 {step.depends_on.join('、')}</small>}{step.assumptions.length>0&&<details><summary>这一步的成立条件</summary>{step.assumptions.map((x,n)=><Atomic key={n} atom={x} item={item}/>)}</details>}</section>)}</section><section className="reading-depth critical-review" data-reading-section="批判审阅"><h2>03 · 批判审阅</h2><section><h3>关键假设</h3>{a.key_assumptions.map((x,n)=><Atomic key={n} atom={x} item={item}/>)}</section><section><h3>竞争解释</h3>{a.competing_explanations.map((r,n)=><section key={n}>{r.parts.map((x,j)=><Atomic key={j} atom={x} item={item}/>)}<p><b>可区分预测：</b>{r.different_prediction}</p><p><b>需要观察：</b>{r.evidence_needed}</p><p><b>既有取舍：</b>{r.judgment}</p></section>)}</section><section><h3>反证与逆转条件</h3>{a.reversal_conditions.map((x,n)=><Atomic key={n} atom={x} item={item}/>)}</section><details className="reader-footnote"><summary>来源与解释局限</summary><p>{a.boundary}</p></details></section><details className="source-reconstruction"><summary>核对作者主张与完整来源观察</summary><h4>作者主张</h4>{a.source_thesis_parts.map((x,n)=><Atomic key={n} atom={x} item={item}/>)}<h4>来源观察</h4>{a.observations.map((x,n)=><Atomic key={n} atom={x} item={item}/>)}</details>{a.transferable_framework?.status==='PROPOSED'&&<details><summary>原分析附带的框架 · 与独立收藏区分</summary><FrameworkPresentation framework={a.transferable_framework} item={item}/></details>}</article>
}
const readableStatus=v=>({SUCCESS:'已完成',PENDING:'待处理',FAILED:'处理未完成',UNKNOWN:'尚未判断',READ:'精读',SKIM:'略读',SKIP:'跳过',SAVED:'已保存',CANNOT_ASSESS:'材料不足',unread:'未读',reading:'阅读中',read:'已读',saved:'已收藏',full:'正文完整',partial:'部分内容',metadata_only:'仅有简介',unavailable:'来源不可用',confirmed:'已确认',unreviewed:'待评审',rejected:'已拒绝',revised:'已修订',challenged:'有待澄清'})[v]||'待核对';
// My Insights lists newest saves first; the server returns them in file order.
// Demo layouts are chosen with ?pi_layout=<name> and kept for the tab's session; ?pi_layout= clears it.
const PI_LAYOUT=(()=>{try{const q=new URLSearchParams(location.search).get('pi_layout');if(q!==null)sessionStorage.setItem('pi_layout',q);return sessionStorage.getItem('pi_layout')||''}catch{return ''}})();
const PI_NET=(()=>{try{const q=new URLSearchParams(location.search).get('pi_net');if(q!==null)sessionStorage.setItem('pi_net',q);return resolveNetVersion(sessionStorage.getItem('pi_net'))}catch{return 'v2'}})();
// 11-09: B is the default book layout in 4393; ?pi_layout=classic returns to the previous one.
// 12-07 r5 D3: saved analyses / saved frameworks (the old Saved Reader and My Insights lists) are no longer read by the UI; the files stay on disk.
const NO_ROWS=[];
const BOOK_B=PI_LAYOUT!=='classic';
// 11-13 prototype: ?pi_layout=questions gives research questions their distinctions (区分 / 对照与演化 / 资料) and links them
// from Daily Brief, a source's Connections tab and Deep Dive. Without it the app is unchanged.
// 11-14: ?pi_layout=questions-v2 is the same page with each distinction carrying its context in place (原文 / 别处也有 /
// 相反情况 / 相关问题), comparison questions and the graph highlighting what the distinctions correspond to.
const LADDER=PI_LAYOUT==='ladder';
// R1 (2026-11-16): the question atlas is part of the Reader wherever a source has a record; ?pi_layout=classic turns it off.
const ATLAS=PI_LAYOUT!=='classic';
const newestSaved=rows=>[...(rows||[])].sort((a,b)=>String(b.saved_at||'').localeCompare(String(a.saved_at||'')));
const readableError=value=>/[\u3400-\u9fff]/.test(value||'')?value:'操作暂未完成，请刷新后重试。技术记录可展开查看。';
// Interest feedback only steers recommendations: 不感兴趣 leaves the item out of Daily Brief and Research Focus picks;
// 感兴趣 ranks this one source first when it comes up again among equals (it is about this source, not a topic). It trains no model, and the copy says only that.
function InterestFeedback({value,onChoose,disabled,retraction=null}){
 async function choose(v){const previous=value||'interest_reset',next=value===v?'interest_reset':v;if(await onChoose(next))toast(next==='interest_reset'?'已撤销兴趣反馈':next==='interested'?'已记录：感兴趣':'已记录：不感兴趣',{undo:()=>onChoose(previous)})}
 return <span className="interest-inline" role="group" aria-label="兴趣反馈"><span className="interest-label">对你有用吗</span>
  <button aria-pressed={value==='interested'} disabled={disabled} title="这一篇再出现在推荐里时，排得更前" onClick={()=>choose('interested')}>感兴趣</button>
  <button aria-pressed={value==='not_interested'} disabled={disabled} title="今后不再出现在今日与关注的推荐里" onClick={()=>choose('not_interested')}>不感兴趣</button>{retraction}</span>;
}
function RetractSource({onRetract,disabled,favorite}){
 const [open,setOpen]=useState(false),[note,setNote]=useState('');
 const trigger=useRef(null);
 function close(){
  setOpen(false);
  setNote('');
  requestAnimationFrame(()=>trigger.current?.focus());
 }
 if(favorite)return <button disabled>已收藏，先取消收藏再退回</button>;
 if(!open)return <button ref={trigger} disabled={disabled} onClick={()=>setOpen(true)}>退回这篇</button>;
 return <span className="retract-confirm" role="group" aria-label="确认退回" onKeyDown={e=>{if(e.key==='Escape'&&!disabled){e.stopPropagation();close()}}}>
  <span>从精选与推荐中移除，这篇的点从网上拿掉，可撤销</span>
  <input autoFocus type="text" aria-label="为什么退回（可不填）" placeholder="为什么退回（可不填）" maxLength={160} value={note} disabled={disabled} onChange={e=>setNote(e.target.value)}/>
  <button disabled={disabled} onClick={async()=>{if(await onRetract(note))close()}}>退回</button>
  <button disabled={disabled} onClick={close}>取消</button>
 </span>;
}
function ReadingStatus({analysis:a}){
 const r=a.reading_acceptance;if(!r)return null;
 const modelLabel=humanModelName(a.returned_model||a.model)||geminiModelName(a.model);
 const providerLabel=a.provider&&a.provider!=='agy-cli'?humanProvider(a.provider):'';
 const methodLabel=a.method_version?humanContract(a.method_version):'';
 return <aside className="reading-status" aria-label="Analysis provenance"><span>{r.status==='REJECTED'?'此版本已拒绝':'AI 解读'}{modelLabel&&` · 模型：${modelLabel}`}</span><details><summary>来源与限制</summary><p>{[providerLabel,methodLabel,r.structure==='PASS'?'结构与来源引用校验通过':'校验未通过'].filter(Boolean).join(' · ')}。</p>{(r.limitations||[]).map((t,i)=><p key={i}>{humanMessage(t)}</p>)}</details></aside>
}
function Pagination({page,total,size,onChange}){const pages=Math.ceil(total/size);return pages>1?<nav className="library-pagination" aria-label="Library pagination"><button disabled={page===0} onClick={()=>onChange(page-1)}>上一页</button><span>第 {page+1} / {pages} 页 · 共 {total} 条</span><button disabled={page+1>=pages} onClick={()=>onChange(page+1)}>下一页</button></nav>:null}
function DeepProgress({job,onResult,onRetry}){
 const[value,setValue]=useState(job),[pollError,setPollError]=useState('');const delivered=useRef('');
 useEffect(()=>{
  if(job.status!=='RUNNING'&&!job._requested)return;
  let stopped=false,timer;async function poll(){let active=true;try{const r=await fetch('/api/deep-job/'+job.id);if(!r.ok)throw Error('进度暂不可用');const v=await r.json();if(stopped)return;setValue(v);setPollError('');active=v.status==='RUNNING';if(v.result&&delivered.current!==v.status){delivered.current=v.status;onResult(v.result,v)}}catch{if(!stopped)setPollError('暂时无法连接进度；请求不会自动重发，恢复连接后继续查看。')}if(!stopped&&active)timer=setTimeout(poll,2000)}poll();return()=>{stopped=true;clearTimeout(timer)}
 },[job.id,job.attempt,job._requested]);
 return <aside className="deep-progress" role={['ERROR','INTERRUPTED'].includes(value.status)?'alert':'status'} aria-label="Deep generation progress"><strong>{value.status==='RUNNING'?'正在分析':value.status==='SUCCESS'?(job.cache_hit?'缓存命中 · 无新增费用':'已完成 · 已保存缓存'):'分析未完成'}</strong><p>{humanStage(value.phase)||humanMessage(value.phase)}</p><p>{humanMessage(job.cache_hit?job.message:value.message)}</p>{pollError&&<p>{pollError}</p>}{value.usage&&<small>{value.cache_hit?'原生成用量（本次读取无新增费用）：':'用量：'}{humanUsage(value.usage)}{value.cost_usd_range&&` · 估算 $${value.cost_usd_range[0]}–$${value.cost_usd_range[1]}`}</small>}{['ERROR','INTERRUPTED'].includes(value.status)&&<>{!value.analysis_strategy&&<button onClick={onRetry}>手动重试一次（可能产生费用）</button>}{value.result?.diagnostic&&<details><summary>失败原因与来源校验诊断</summary><p>{humanMessage(value.result.diagnostic.message)}</p></details>}</>}</aside>
}
function CalibrationView({value,all,onOpen}){
 if(!value)return <p>校准记录暂不可用。</p>;
 if(value.repair_round)return <><p role="status">接口修复证据：此前两次原始结构 / 引用契约 PASS；阅读草稿与知识晋升分别验收。历史 BLOCKED 仅描述当时请求。</p><CalibrationView value={value.repair_round} all={all} onOpen={onOpen}/><details><summary>历史八次基准与当时的 BLOCKED / FAILED（保留原件）</summary><CalibrationView value={{...value,repair_round:null}} all={all} onOpen={onOpen}/></details></>;
 return <section aria-label={value.round==='contract-repair-20261021'?'Contract repair calibration':'DeepSeek calibration'}>{value.repair_round&&<CalibrationView value={value.repair_round} all={all} onOpen={onOpen}/>}<h3>DeepSeek / GPT-6 Luna · {value.status}</h3><p>{value.summary}</p><p>Deep：{value.deep_verdict} · Recommendation：{value.recommendation_verdict}</p><details><summary>本轮调用账本（含失败与 BLOCKED）</summary>{value.ledger?.map(r=><p key={r.case}>{r.case} · {r.provider} / {r.model} · {r.status} · {r.latency_seconds??'—'}s · {typeof r.reason==='object'?JSON.stringify(r.reason):r.reason||r.semantic_status}{r.response_id&&<><br/><small>effort requested {r.effort_requested} / returned {r.effort_returned} · tokens {r.usage?.input_tokens} in / {r.usage?.output_tokens} out · cost {r.estimated_cost_usd==null?'账户额度，现金费用未知':'$'+r.estimated_cost_usd+'（估算）'}<br/>response {r.response_id}<br/>source {r.source_revision}<br/>prompt {r.prompt_sha256}<br/>schema {r.schema_sha256}<br/>request {r.request_sha256}</small></>}</p>)}</details>{value.examples?.map(e=><article className="acceptance-card" key={e.case}><h4>{e.title} · {e.provider} / {e.model}</h4><p>{e.case} · {e.status} · {e.semantic_status} · {e.method}</p>{e.acceptance_layers&&<p>结构：{e.acceptance_layers.structural} · 证据：{e.acceptance_layers.evidence} · Argument Contract：{e.acceptance_layers.argument_contract} · 语义：{e.acceptance_layers.semantic} · 产品：{e.acceptance_layers.product}</p>}{e.diagnosis&&<p>历史原件未改：{e.diagnosis}</p>}<p>{e.analysis?.text||(typeof e.reason==='object'?JSON.stringify(e.reason):e.reason)}</p>{e.core_excerpt&&<blockquote>{e.core_excerpt}</blockquote>}{e.analysis&&e.status==='SUCCESS'&&<button onClick={()=>onOpen(e.item_key,e.analysis)}>打开真实 Deep 与 Evidence Locator</button>}<details><summary>真实输出全文（已拒绝版本仅阅读，不可保存）</summary>{!e.preview_analysis&&e.raw_output_text&&<><p>原始JSON未通过契约，不提供有效证据定位或保存；以下仅为失败原件。</p><pre style={{whiteSpace:'pre-wrap',overflowWrap:'anywhere'}}>{e.raw_output_text}</pre></>}{e.preview_analysis&&all.find(i=>i._key===e.item_key)&&<ReasoningReading analysis={{...e.preview_analysis,schema_version:'argument-v2'}} item={all.find(i=>i._key===e.item_key)}/>}</details><details><summary>语义缺陷与摘录</summary>{e.defects?.map((d,i)=><p key={i}>{d.kind||'review'} / {d.severity} · {d.excerpt} → {d.reason}</p>)}</details></article>)}{value.recommendations?.map(b=><details key={b.case} open><summary>{b.provider} / {b.model} · 固定8项 · {b.status}</summary>{b.boundaries?.map((x,i)=><p key={'boundary-'+i}>入选内容边界：{x.boundary}</p>)}{b.defects?.map((d,i)=><p key={i} role="note">{d.kind||'review'} / {d.severity} · {d.excerpt} → {d.reason}</p>)}{b.decisions?.map(d=><article className="acceptance-card" key={d.item_key}><h4>{d.title}</h4><p>Attention Value：{d.attention_value}</p><p>Editorial Priority：{d.editorial_priority} · Reading Depth：{d.reading_depth} · {d.action} · 最终入选 {d.final_selected?'是':'否'}</p><p>{d.reason}</p><p>{d.comparison}</p><p>{d.reading_delta}</p><details><summary>来源证据（模型选择，非事实验证）</summary>{d.source_evidence?.map((e,i)=><blockquote key={i}>{e.quote}</blockquote>)}</details></article>)}</details>)}<small>真实输出与历史示例分列；测试 fixtures 不作为内容验收。AI操作员审查，用户验收待定。</small></section>
}
function App(){
 const[rfFocus,setRfFocus]=useState(null),[rfQuestionId,setRfQuestionId]=useState(null);
 const[askFor,setAskFor]=useState(null); // ③: a 为何推荐 research-question link opened this source's 读透 with the question prefilled
 const[objective,setObjective]=useState('open_discovery'),[decisionQuestion,setDecisionQuestion]=useState(''),[decisionBackground,setDecisionBackground]=useState(''),[contextIds,setContextIds]=useState([]),[acceptance,setAcceptance]=useState(null),[contextPreview,setContextPreview]=useState(null);
 const[savedLinksOpen,setSavedLinksOpen]=useState(false);
 const[providerChoice,setProviderChoice]=useState('deepseek'),[calibration,setCalibration]=useState(null),[recommendationResult,setRecommendationResult]=useState(null);
 const[settings,setSettings]=useState(null),[settingsPanel,setSettingsPanel]=useState(null),[archiveScope,setArchiveScope]=useState('all');
 async function loadSettings(){try{const r=await fetch('/api/settings',{cache:'no-store'});if(r.ok){const v=await r.json();setSettings(v);return v}}catch{setError('Settings 暂不可用')}}
 useEffect(()=>{loadSettings().then(v=>{if(v){setProviderChoice(v.default_model)}})},[]);
 const[feedToken,setFeedToken]=useState(''),[refreshMode,setRefreshMode]=useState('reindex'),[libraryPage,setLibraryPage]=useState(0),[searchPage,setSearchPage]=useState(0);
 const[refreshStarting,setRefreshStarting]=useState(false),[retryFailed,setRetryFailed]=useState(false),[curate,setCurate]=useState(false);
 const[theme,setTheme]=useState(()=>{try{return localStorage.getItem('personal-insight-theme-v1')||'system'}catch{return 'system'}});
 useEffect(()=>{const media=matchMedia('(prefers-color-scheme: dark)');const apply=()=>{document.documentElement.dataset.theme=theme==='system'?(media.matches?'dark':'light'):theme};apply();media.addEventListener('change',apply);try{if(theme==='system')localStorage.removeItem('personal-insight-theme-v1');else localStorage.setItem('personal-insight-theme-v1',theme)}catch{}return()=>media.removeEventListener('change',apply)},[theme]);
 const[pilotSelected,setPilotSelected]=useState(false);
 const[briefCollection,setBriefCollection]=useState('picks');
 const[reviewOpen,setReviewOpen]=useState(false);
 const[bookEdition,setBookEdition]=useState(null);
 const[bookTarget,setBookTarget]=useState(null),[bookMaps,setBookMaps]=useState([]),[libraryCollection,setLibraryCollection]=useState('content');
 const initialReference=useRef(false),referenceHold=useRef(hasReference(location.search));
 const readerClosed=useRef(false),insightSelection=useRef({});const[bookError,setBookError]=useState('');
 const loadBooks=()=>fetch('/api/books',{cache:'no-store'}).then(r=>r.ok?r.json():null).then(v=>{if(v){setBookMaps(v.books);setBookError('')}else setBookError('Book Map 读取失败，不能解释为空书架')}).catch(()=>setBookError('Book Map 连接失败'));
 useEffect(()=>{loadBooks()},[]);
 const[readerError,setReaderError]=useState(''),lastReader=useRef(null),arriveFade=useRef(true);
 const[deepFailure,setDeepFailure]=useState(null),[activeJob,setActiveJob]=useState(null),[podcastSeek,setPodcastSeek]=useState(null);
 useEffect(()=>{try{const v=JSON.parse(sessionStorage.getItem('pi-reader-v1'));if(v&&shouldRestoreSession(location.search)){setSelection({key:v.key});setTab(v.tab==='quick'?'preview':v.tab||'preview');setNav('All Articles');if(v.key?.startsWith('book:'))setLibraryCollection('books');setObjective(v.objective||'open_discovery');setDecisionQuestion(v.question||'');setDecisionBackground(v.background||'')}}catch{}},[]);
 const refreshInFlight=useRef(false),refreshQueued=useRef(false);
 const refreshSequence=useRef(0),searchSequence=useRef(0),saveInFlight=useRef(false),lastSaved=useRef(null),libraryEtag=useRef(null);
 const[searchBusy,setSearchBusy]=useState(false);
 // 12-06 (v2.2): the scope buttons and the 相关概念 checkbox are gone from the top bar; search always runs with the default scope.
 const scope='all',related=false;
 const[focusRecord,setFocusRecord]=useState(null),[listCollapsed,setListCollapsed]=useState(false),[data,setData]=useState(null),[error,setError]=useState(''),[nav,setNav]=useState('Daily Brief'),[collection,setCollection]=useState('saved'),[query,setQuery]=useState(''),[type,setType]=useState('all'),[filter,setFilter]=useState('all'),[sourceFilter,setSourceFilter]=useState('all'),[dateFrom,setDateFrom]=useState(''),[dateTo,setDateTo]=useState(''),[statusFilter,setStatusFilter]=useState('all'),[selection,setSelection]=useState(null),[arrival,setArrival]=useState(null),[graphReturn,setGraphReturn]=useState(null),[candidate,setCandidate]=useState(null),[busy,setBusy]=useState(false),[deep,setDeep]=useState(null),[tab0,setTab]=useState('preview'),[focus,setFocus]=useState(false),[highlight,setHighlight]=useState(''),[anchor,setAnchor]=useState(null),[searchResults,setSearchResults]=useState(null),[searchError,setSearchError]=useState('');
 const hasFocusQuestions=(settings?.research_focus?.questions||data?.focus_brief?.research_focus?.questions||[]).some(q=>!q.archived);
 const subscribedCount=(settings?.sources||[]).filter(s=>!s.removed&&s.enabled!==false).length;
 const noContentHint=subscribedCount?`已订阅 ${subscribedCount} 个来源，点「更新今日」获取内容。`:'在设置 → 来源里添加订阅，然后点「更新今日」。';
 const sourceFailCount=(data?.refresh?.last_rss?.sources||[]).filter(s=>!SYNC_OK.includes(s.status)).length;
 useEffect(()=>{if(nav==='Settings')loadSettings()},[nav]);
 // Errors are transient notices in the top-right channel; they never push the page down. Without data the loading state keeps them.
 useEffect(()=>{if(!error)return;toast(readableError(error),{kind:'error'});if(data)setError('')},[error]);
 const fixtureRequested=new URLSearchParams(location.search).get('pi_fixture')==='1';
 // While an update runs, items whose preview or recommendation Quick is still being generated show a placeholder.
 const runningBrief=data?.refresh?.running&&data?.refresh?.brief?.state==='processing'?data.refresh.brief:null;
 const pendingPreview=new Map((runningBrief?.tasks||[]).filter(t=>t.status==='PENDING'||t.status==='RUNNING').map(t=>[t.item,t.stage==='QUICK'?'quick':'screen']));
 // 12-07 r4: while an Update runs 精选 keeps the selection it showed; once the job has ended the new one replaces it by itself.
 const shownFocus=useRef(null);
 // A selection is "not yet new" while the snapshot has none, or still carries the previous snapshot's (current:false).
 const fbRec=data?.focus_brief?.record,fbStale=!fbRec||data?.focus_brief?.current===false;
 // Derived during render, so not even one frame falls back to another list.
 const hold=focusHold({shown:shownFocus.current,rec:fbStale?null:fbRec,running:Boolean(data?.refresh?.running)});
 const held=hold.holding?hold.show:null;
 useEffect(()=>{if(hold.show)shownFocus.current=hold.show},[hold.show?.selection_id]);
 // Connections centre picked in this Reader; keyed by item and by the Saved Framework the Reader opened, never persisted.
 const[connectionCenter,setConnectionCenter]=useState(null);
 useEffect(()=>{
  const queue=new Map();let timer,stopped=false;
  async function flush(){const rows=[...queue.values()].slice(0,50);if(!rows.length)return;for(const r of rows)queue.delete(r.key);try{const response=await fetch('/api/presentation?'+new URLSearchParams({items:JSON.stringify(rows)}));if(!response.ok)throw Error();const value=await response.json();if(!stopped)setData(previous=>previous&&({...previous,items:previous.items.map(i=>{const row=rows.find(r=>r.key===i._key&&r.revision===i._revision);if(!row)return i;const result=value.items.find(r=>r._key===i._key&&r._revision===i._revision);return {...i,...result,_presentation_pending:false}})}))}catch{if(!stopped)setData(previous=>previous&&({...previous,items:previous.items.map(i=>rows.some(r=>r.key===i._key&&r.revision===i._revision)?{...i,_presentation_pending:false}:i)}))}if(queue.size)timer=setTimeout(flush,30)}
  const request=e=>{queue.set(e.detail.key,e.detail);clearTimeout(timer);timer=setTimeout(flush,30)};window.addEventListener('presentation-needed',request);return()=>{stopped=true;clearTimeout(timer);window.removeEventListener('presentation-needed',request)};
 },[]);
 useEffect(()=>setReviewOpen(false),[selection?.key,selection?.savedId,selection?.frameworkId]);
 async function refresh(){if(refreshInFlight.current){refreshQueued.current=true;return}refreshInFlight.current=true;const sequence=++refreshSequence.current;try{const r=await fetch('/api/state?view=library',{cache:'no-store',headers:libraryEtag.current?{'If-None-Match':libraryEtag.current}:{}});if(r.status===304){if(sequence===refreshSequence.current)setError(previous=>['Failed to fetch','无法连接有点意思。请启动本地服务后重试。'].includes(previous)?'':previous);return}if(!r.ok)throw Error('Workspace unavailable');const next=await r.json();if(sequence===refreshSequence.current){libraryEtag.current=r.headers.get('ETag');setData(previous=>mergeLibraryRefresh(previous,next));setError(previous=>['Failed to fetch','无法连接有点意思。请启动本地服务后重试。'].includes(previous)?'':previous)}}catch(e){if(sequence===refreshSequence.current)setError(e instanceof TypeError?'无法连接有点意思。请启动本地服务后重试。':e.message)}finally{refreshInFlight.current=false;if(refreshQueued.current){refreshQueued.current=false;queueMicrotask(refresh)}}}
 useEffect(()=>{const done=()=>refresh();window.addEventListener('podcast-adopted',done);return()=>window.removeEventListener('podcast-adopted',done)},[]);
 const ydBusy=Boolean(data?.refresh?.running||data?.refresh?.brief?.youdianyisi?.state==='RUNNING'); // 12-10: 有点意思 cards + attach finish in the background after the brief is ready
 useEffect(()=>{refresh();const tick=()=>{if(document.visibilityState==='visible'||ydBusy)refresh()};const visible=()=>{if(document.visibilityState==='visible')refresh()};const timer=setInterval(tick,ydBusy?3000:60000);document.addEventListener('visibilitychange',visible);return()=>{clearInterval(timer);document.removeEventListener('visibilitychange',visible)}},[ydBusy]);
 useEffect(()=>{if(data?.candidate&&!data?.operational)fetch('/api/calibration').then(r=>r.json()).then(setCalibration).catch(()=>setError('校准账本暂不可用'))},[data?.candidate,data?.version]);
 useEffect(()=>{if(data?.candidate&&!data?.operational)fetch('/api/acceptance').then(r=>r.json()).then(setAcceptance).catch(()=>setError('验收材料暂不可用'))},[data?.candidate,data?.candidate_calls]);
 const[showArchived,setShowArchived]=useState(false),[showFixtures,setShowFixtures]=useState(false),[removing,setRemoving]=useState(null),[netPos,setNetPos]=useState([]),[railOpened,setRailOpened]=useState(false),[filterOpen,setFilterOpen]=useState(false);
 const [retractionPending,setRetractionPending]=useState(false),[retractionTick,setRetractionTick]=useState(0);
 const retractionFlight=useRef(false);
 const [onlyFavorites,setOnlyFavorites]=useState(false),[favoritePending,setFavoritePending]=useState(false);
 const [favType,setFavType]=useState('all'),[favFrom,setFavFrom]=useState(''),[favTo,setFavTo]=useState(''),[favPos,setFavPos]=useState([]);
 const favoriteFlight=useRef(false);
 const favorites=data?.favorites||NO_FAVORITES,isFavorites=nav==='Favorites';
 const orderedFavorites=useMemo(()=>favoriteOrder(favorites),[favorites]);
 const favoriteSignature=JSON.stringify(Object.keys(favorites).sort());
 async function changeFavorite(key,action,undo){
  if(favoriteFlight.current)return;
  favoriteFlight.current=true;
  setFavoritePending(true);
  try{
   const r=await fetch('/api/favorites',{method:'POST',headers:{'Content-Type':'application/json','X-Workspace-CSRF':data.csrf},body:JSON.stringify({item:key,action,undo})});
   const out=await r.json();
   if(!r.ok)throw Error(out.error||'暂时无法保存收藏');
   refreshSequence.current+=1;
   setData(previous=>({...previous,favorites:out.favorites}));
   const toastKey='source-favorite:'+key;
   dismissToast(toastKey);
   if(action==='remove'&&out.undo)toast('已取消收藏',{key:toastKey,kind:'success',undo:()=>changeFavorite(key,'undo',out.undo)});
   if(action==='undo')toast('已恢复收藏',{kind:'success'});
  }catch(e){toast(e.message,{kind:'error'})}
  finally{favoriteFlight.current=false;setFavoritePending(false)}
 }
 const retractedKeys=useMemo(()=>new Set(data?.retracted_sources||[]),[data?.retracted_sources]);
 const ydsKey=JSON.stringify([data?.refresh?.brief?.updated_at||'',data?.retracted_sources||[],retractionTick]);
 async function changeRetraction(key,operation,note='',undo){
  if(retractionFlight.current)return false;
  retractionFlight.current=true;
  setRetractionPending(true);
  try{
   const r=await fetch('/api/youdianyisi/retract',{method:'POST',headers:{'Content-Type':'application/json','X-Workspace-CSRF':data.csrf},body:JSON.stringify({item:key,action:operation,note,undo})});
   const out=await r.json();
   if(!r.ok)throw Error(out.error);
   refreshSequence.current+=1;
   setData(previous=>{
    const keys=new Set(previous.retracted_sources||[]);
    if(out.retracted)keys.add(key);else keys.delete(key);
    return {...previous,retracted_sources:[...keys].sort()};
   });
   setRetractionTick(n=>n+1);
   const toastKey='source-retract:'+key;
   if(operation==='retract'&&out.undo)toast('已退回这篇',{key:toastKey,kind:'success',undo:()=>changeRetraction(key,'undo','',out.undo)});
   if(operation==='undo'&&!out.retracted){dismissToast(toastKey);toast('已撤销退回',{key:'source-retract-undone:'+key,kind:'success'})}
   void refresh();
   return true;
  }catch(e){toast(readableError(e.message),{kind:'error'});return false}
  finally{retractionFlight.current=false;setRetractionPending(false)}
 }
 const latestRun=useLatestRun(ydsKey);
 const {data:netReply}=useNet2(true,ydsKey);
 // A card may load before its net placements. Avoid showing obsolete counts or incorrect pool labels during retract/undo.
 const netRetractionPending=!!netReply&&JSON.stringify(netReply.meta?.retracted_sources||[])!==JSON.stringify(data?.retracted_sources||[]);
 const net2=netRetractionPending?null:netReply;
 const retained=useMemo(()=>(data?.items||[]).map(x=>x._analyses?.length?{...x,_analyses:[]}:x),[data?.items]),libraryItems=retained.filter(libraryVisible),all=libraryItems.filter(x=>x.kind!=='book'),events=data?.events||[],saved=NO_ROWS,frameworks=NO_ROWS,reliable=data?.history_reliable!==false;
 const FIXTURE='【测试夹具';
 const fixtureFramework=useMemo(()=>new Set(frameworks.filter(f=>JSON.stringify([f.framework,f.source_snapshot?.title]).includes(FIXTURE)).map(f=>f.framework_id)),[frameworks]),fixtureSaved=useMemo(()=>new Set(saved.filter(r=>JSON.stringify([r.analysis,r.source_snapshot?.title]).includes(FIXTURE)).map(r=>r.analysis.analysis_id)),[saved]);
 const shownFrameworks=showFixtures?frameworks:frameworks.filter(f=>!fixtureFramework.has(f.framework_id)),shownSaved=showFixtures?saved:saved.filter(r=>!fixtureSaved.has(r.analysis.analysis_id)),fixturesHere=collection==='frameworks'?fixtureFramework.size:collection==='saved'?fixtureSaved.size:collection==='archived'?fixtureFramework.size+fixtureSaved.size:0;
 const activeSaved=shownSaved.filter(r=>!r._archived),activeFrameworks=shownFrameworks.filter(f=>!f._archived),visibleSaved=activeSaved,visibleFrameworks=activeFrameworks,archivedSaved=shownSaved.filter(r=>r._archived),archivedFrameworks=shownFrameworks.filter(f=>f._archived),archivedCount=archivedSaved.length+archivedFrameworks.length;
 const current=retained.find(x=>x._key===selection?.key),frameworkRow=frameworks.find(f=>f.framework_id===selection?.frameworkId),savedRow=frameworkRow?{...frameworkRow,analysis:frameworkRow.parent_analysis}:saved.find(x=>x.analysis.analysis_id===selection?.savedId);
 const item=savedRow?savedReaderItem(savedRow,current):current;
 const selectedKeyRef=useRef(null);selectedKeyRef.current=item?._key||null;
 const[atlas,setAtlas]=useState(null);
 // v2.4: an article reads 速览 · 原文 · 读透; Frameworks and the 问题地图 are parts of 读透 now (a stored tab value of an older session maps there).
 const mergedRead=!!item&&!savedRow&&!frameworkRow&&item.kind!=='book';
 const bookMerged=!!item&&!savedRow&&!frameworkRow&&item.kind==='book'&&BOOK_B;
 const tab=(mergedRead&&(tab0==='framework'||(tab0==='connections'&&!!atlas?.ladders?.[item._key])))||(bookMerged&&tab0==='framework')?'deep':tab0;
 useEffect(()=>{
  if(!selection?.key||!current?._reader_summary&&!savedRow?.source_snapshot?._reader_summary)return;
  const abort=new AbortController();setReaderError('');
  const params=new URLSearchParams({item:selection.key,...(current?._revision?{revision:current._revision}:{})});
  fetch('/api/reader?'+params,{signal:abort.signal}).then(async r=>{const raw=await r.json();if(!r.ok)throw Error(raw.error||'正文暂不可用');if(abort.signal.aborted)return;const out=rehydrateReaderResponse(raw);
   setData(previous=>({...previous,items:out.item?previous.items.map(i=>i._key===out.item._key&&i._revision===out.item._revision?out.item:i):previous.items,saved_analyses:previous.saved_analyses.map(r=>out.saved_analyses.find(x=>x.analysis.analysis_id===r.analysis.analysis_id)||r),saved_frameworks:previous.saved_frameworks.map(r=>out.saved_frameworks.find(x=>x.framework_id===r.framework_id)||r)}));
   const available=[...(out.item?._analyses||[]),...out.saved_analyses.map(r=>r.analysis),...out.saved_frameworks.map(r=>r.parent_analysis)];setDeep(prior=>available.find(a=>a.analysis_id===prior?.analysis_id)||prior);
  }).catch(e=>{if(!abort.signal.aborted)setReaderError(e.message)});return()=>abort.abort();
 },[selection?.key,current?._reader_summary,savedRow?.source_snapshot?._reader_summary]);
 useEffect(()=>{
  if(!data?.csrf||!selection?.key||current?._reader_summary||data?.framework_knowledge)return;
  const abort=new AbortController();fetch('/api/framework-knowledge',{signal:abort.signal}).then(r=>{if(!r.ok)throw Error('关联框架暂不可用');return r.json()}).then(value=>{if(!abort.signal.aborted)setData(previous=>({...previous,framework_knowledge:value}))}).catch(e=>{if(!abort.signal.aborted)setReaderError(e.message)});return()=>abort.abort();
 },[tab,selection?.key,current?._reader_summary,data?.knowledge_revision,Boolean(data?.framework_knowledge)]);
 useEffect(()=>{if(!selection?.key)return;try{sessionStorage.setItem('pi-reader-v1',JSON.stringify({key:selection.key,tab,objective,question:decisionQuestion,background:decisionBackground}))}catch{}},[selection?.key,tab,objective,decisionQuestion,decisionBackground]);
 useEffect(()=>{if(!item||item._reader_summary)return;if(selection?.frameworkId||selection?.methodId){setActiveJob(null);return}const j=(data?.deep_jobs||[]).filter(j=>j.item===item._key&&j.source_revision===item._revision&&(!pilotSelected||j.analysis_strategy===pilotSelected)).sort((a,b)=>b.started_at.localeCompare(a.started_at))[0];setActiveJob(prev=>prev?._requested&&prev.item===item._key?prev:j?.status==='RUNNING'?j:null);if(!deep){const a=openingVersion(item._analyses);if(a)setDeep(a)}},[item?._reader_summary,selection?.key,selection?.frameworkId,selection?.methodId,pilotSelected,data?.deep_jobs?.map(j=>j.id+j.status).join(',')]);
 useEffect(()=>{if(item&&tab==='transcript'&&!hasAdoptedTranscript(item))setTab('source')},[item?._key,item?._revision,tab]);
 const versions=[...new Map([...(current?._analyses||[]),...saved.filter(s=>s.item===selection?.key).map(s=>s.analysis)].map(a=>[a.analysis_id,a])).values()];
 const versionsHere=selection?.savedId?versions.filter(v=>saved.some(s=>s.analysis.analysis_id===v.analysis_id)):versions;
 const sourceNames=[...new Set((nav==='All Articles'?libraryItems:all).map(x=>sourceLabel(x)))].sort();
 function matchesFilter(x){return (nav!=='All Articles'||!onlyFavorites||Object.hasOwn(favorites,x.kind==='book'?bookFavoriteKey(x.book.edition_sha256):x._key))&&(nav!=='All Articles'||archiveScope==='all'||(archiveScope==='archive'?x._intake&&!x._intake.automatic:!x._intake||x._intake.automatic))&&(sourceFilter==='all'||sourceLabel(x)===sourceFilter)&&inDateRange(x.source.published_at,dateFrom,dateTo)&&(type==='all'||x.kind===type)&&(!netPos.length||(nav==='All Articles'&&netPos.includes(netClass(net2,x._key))))&&(filter==='all'||(x._preview?.priority||x._quick?.priority||'UNKNOWN')===filter)&&(statusFilter==='all'||(statusFilter==='SAVED'?saved.some(s=>s.item===x._key)||frameworks.some(s=>s.item===x._key):x._quick?.status===statusFilter))}
 useEffect(()=>{setLibraryPage(0);setSearchPage(0)},[sourceFilter,type,filter,statusFilter,dateFrom,dateTo,query,scope,related,archiveScope,onlyFavorites]);
 const matches=[...all].sort(newestFirst).filter(matchesFilter),groups=groupSaved(saved).filter(g=>matchesFilter({...g.rows[0].source_snapshot,_key:g.key,_quick:all.find(x=>x._key===g.key)?._quick}));
 const picks=(data?.daily_brief?.picks||[]).map(p=>({...p,item:all.find(i=>i._key===p.item_key)})).filter(p=>p.item&&!retractedKeys.has(p.item_key));
 const isPick=key=>picks.some(p=>p.item._key===key);
 const archivePicks=(data?.historical_featured?.picks||data?.editorial?.picks||[]).filter(p=>!picks.some(v=>v.item._key===p.item_key)).map(p=>({...p,item:all.find(i=>i._key===p.item_key)})).filter(p=>p.item&&(!p.item._intake||p.item._intake.automatic)&&matchesFilter(p.item));
 const recentItems=[...all].sort(recentFirst).filter(x=>data?.daily_brief?.item_keys.includes(x._key));
 const interest=data?.daily_brief?.interest?.[item?._key]||'interest_reset';
 const retracted=retractedKeys.has(item?._key);
 const favorite=favorites[item?._key];
 const retractionProps=item?{favorite,disabled:retractionPending||!reliable,onRetract:note=>changeRetraction(item._key,'retract',note),onUndo:()=>changeRetraction(item._key,'undo')}:null;
 const alreadySaved=deep&&saved.some(s=>s.analysis.analysis_id===deep.analysis_id),savedFramework=frameworkRow||(!deep?.method_candidates&&deep&&frameworks.find(f=>f.parent_analysis_id===deep.analysis_id)),isDescription=item?.kind==='episode'&&transcriptStatus(item).state!=='full';
 const searchInputKey=JSON.stringify([query.trim(),scope,related,sourceFilter,type,dateFrom,dateTo,onlyFavorites]);
 const corpusVersion=useMemo(()=>searchCorpusVersion(libraryItems),[data?.items]);
 useEffect(()=>{
  const sequence=++searchSequence.current;
  if(!query.trim()){setSearchResults(null);setSearchError('');setSearchBusy(false);return}
  const c=new AbortController();setSearchError('');setSearchBusy(true);
  const timer=setTimeout(async()=>{try{
   const p=new URLSearchParams({q:query.trim(),scope,related:related?'1':'0',...(onlyFavorites?{favorites:'1'}:{}),...(sourceFilter!=='all'?{source:sourceFilter}:{}),...(type!=='all'?{kind:type}:{}),...(dateFrom?{from:dateFrom}:{}),...(dateTo?{to:dateTo}:{})});
   const r=await fetch('/api/search?'+p,{signal:c.signal,cache:'no-store'});if(!r.ok)throw Error('搜索暂不可用');const out=await r.json();
   if(!c.signal.aborted&&sequence===searchSequence.current){setSearchResults({key:searchInputKey,rows:groupSearchRows(out.results)});setSearchBusy(false)}
  }catch(e){if(!c.signal.aborted&&sequence===searchSequence.current){setSearchError(e.message);setSearchBusy(false)}}},180);
  return()=>{clearTimeout(timer);c.abort()}
 },[searchInputKey,corpusVersion,favoriteSignature]);
 useEffect(()=>{const navigate=e=>{setTab('transcript');setAnchor('transcript-'+e.detail.segmentId)};window.addEventListener('transcript-navigate',navigate);return()=>window.removeEventListener('transcript-navigate',navigate)},[]);
 useEffect(()=>{const navigate=e=>{setTab('source');setHighlight(e.detail.quote||'');setAnchor('original-'+e.detail.evidenceId)};window.addEventListener('article-navigate',navigate);return()=>window.removeEventListener('article-navigate',navigate)},[]);
 useEffect(()=>{if(!anchor)return;if(anchor.startsWith('evidence:')){if(!item||item._reader_summary)return;const e=item.evidence.find(e=>e.id===anchor.slice(9));if(!e){setError('此保留版本无法定位引用；未替换为其他来源。');return}setTab(e.locator.segment_id&&hasAdoptedTranscript(item)?'transcript':'source');setAnchor(e.locator.segment_id?'transcript-'+e.locator.segment_id:'original-'+e.id);return}return maintainAnchor(anchor)},[anchor,selection,deep,tab,item?._reader_summary]);
 useEffect(()=>setSavedLinksOpen(false),[selection?.frameworkId]);
 function openItem(x,which){setFilterOpen(false);setGraphReturn(null);readerClosed.current=false;setPilotSelected(false);which=which||(isPick(x._key)?'quick':'preview');setActiveJob(null);setObjective('open_discovery');setDecisionQuestion('');setRfQuestionId(null);setAskFor(null);setDecisionBackground('');setContextIds([]);setDeepFailure(null);setSelection({key:x._key});setNotesOpen(false);setLegacyOpen(false);setCandidate(x.candidates?.[0]?.id||null);setDeep(openingVersion(x._analyses));setTab(which);setHighlight('');setAnchor(null)}
 function openSaved(s){readerClosed.current=false;insightSelection.current.saved=s.analysis.analysis_id;setPilotSelected(s.analysis.analysis_strategy||false);setSelection({key:s.item,savedId:s.analysis.analysis_id});setDeep(s.analysis);setTab('deep');setHighlight('');setAnchor(null)}
 function openFramework(f){setGraphReturn(null);readerClosed.current=false;insightSelection.current.frameworks=f.framework_id;setActiveJob(null);setPilotSelected(f.parent_analysis.analysis_strategy||false);setSelection({key:f.item,frameworkId:f.framework_id});setDeep(f.parent_analysis);setTab('framework');setHighlight('');setAnchor(null)}
 function clearBookReference(){const url=new URL(location.href);for(const k of [...url.searchParams.keys()])if(k.startsWith('pi_'))url.searchParams.delete(k);history.replaceState(history.state,'',url)}
 function go(n){setRailOpened(false);setFilterOpen(false);readerClosed.current=false;setGraphReturn(null);setError('');const settingsRoute=new URLSearchParams(location.search).get('pi_settings')||'sources';clearBookReference();if(n==='Settings'){const url=new URL(location.href);url.searchParams.set('pi_settings',settingsRoute);history.replaceState(history.state,'',url)}try{sessionStorage.removeItem('pi-reader-v1')}catch{}setActiveJob(null);setDeepFailure(null);if(n==='Favorites')setLibraryPage(0);setNav(n);if(n==='My Insights'&&lastSaved.current)setCollection(lastSaved.current);setQuery('');setSelection(null);setFocus(false);setHighlight('');setAnchor(null)}
 function openBook(key,target=null){const x=retained.find(i=>i._key===key);if(!x){setError('Chapter unavailable. Refresh Books and check edition diagnostics.');return}if(target?.source_revision&&target.source_revision!==x._revision){setError('Chapter search result is stale; search again.');return}setBookTarget(target);openItem(x,'source');setNav('All Articles');setLibraryCollection('books');const c=bookMaps.flatMap(b=>b.chapters).find(c=>c.item===key);if(c?.source_revision===x._revision&&c.node_version){const url=new URL(location.href);url.search=new URLSearchParams({pi_item:key,pi_node:'chapter:'+x.id,pi_source_revision:c.source_revision,pi_node_version:c.node_version});history.replaceState(history.state,'',url)}}
 function openKnowledgeNode(node,evidence=null,via=null){
  if(!node)return;setArrival(via?{to:node.id,...via}:null);if(node.kind==='BOOK_CHAPTER'){openBook(node.item,evidence);return}setFocus(false);setHighlight('');setAnchor(null);
  if(node.saved_framework_id){const f=frameworks.find(f=>f.framework_id===node.saved_framework_id);if(!f){setError('保留的框架版本不可用');return}openFramework(f)}
  else{const x=retained.find(i=>i._key===node.item),a=x?._analyses?.find(a=>a.analysis_id===node.analysis_id);if(!a){setError('候选版本不可用；没有自动生成替代内容');return}openItem(x,'framework');setPilotSelected(a.analysis_strategy||a.schema_version);setDeep(a);setSelection({key:x._key,methodId:node.method_id});setTab('framework')}
  if(evidence){const x=retained.find(i=>i._key===node.item);setTab(hasAdoptedTranscript(x)?'transcript':'source');setAnchor('evidence:'+evidence.paragraph_id)}
  requestAnimationFrame(()=>document.querySelector('.reading-scroll')?.scrollTo(0,0));
 }
 useEffect(()=>{
  if(!data?.csrf||!Array.isArray(data.items)||initialReference.current)return;
  const params=new URLSearchParams(location.search),key=params.get('pi_item'),nodeId=params.get('pi_node');
  initialReference.current=true;if(!key)return;
  setSelection(null);
  async function openReference(){
   const r=await fetch('/api/framework-knowledge'),knowledge=await r.json();if(!r.ok)throw Error(knowledge.error||'本地引用暂不可用');
   const n=knowledge.nodes.find(n=>n.id===nodeId&&n.item===key);
   if(!n||n.source_revision!==params.get('pi_source_revision')||n.version!==params.get('pi_node_version'))throw Error('来源或解释版本已变化；旧投影引用已停用，没有自动跳到新版本。');
   setData(previous=>({...previous,framework_knowledge:knowledge}));
   const x=retained.find(i=>i._key===key);
   if(n.kind==='BOOK_CHAPTER'){openBook(key);return}
   if(n.saved_framework_id){const f=frameworks.find(f=>f.framework_id===n.saved_framework_id);if(!f)throw Error('保留框架不可用');setNav('My Insights');openFramework(f);return}
   if(!x)throw Error('候选来源不可用');setNav('All Articles');openItem(x,'framework');setSelection({key,methodId:n.method_id});setDeep(x._analyses.find(a=>a.analysis_id===n.analysis_id)||{analysis_id:n.analysis_id});
  }
  openReference().catch(e=>setError(e.message)).finally(()=>{referenceHold.current=false});
 },[data?.version,data?.csrf]);
 // Choosing a version never changes the Reader context: a Library Reader stays a Library Reader. Inside an explicitly opened
 // Saved Deep Dive only saved versions are offered, so the Saved context follows the chosen saved record.
 function openVersion(a){if(!a)return;setDeep(a);setPilotSelected(a.analysis_strategy||false);setAnchor(null);if(selection?.savedId&&saved.some(s=>s.analysis.analysis_id===a.analysis_id))setSelection({key:selection.key,savedId:a.analysis_id})}
 function describeItem(key){const x=retained.find(i=>i._key===key);if(!x)return null;const book=x.kind==='book';const[head,part='']=book?x.title.split(' — '):[displayTitle(x.title,x.source?.name)];const title=head;const short=book?(x.source?.name||'').split(' ').slice(-1)[0]||'书籍':(/^(E\d+|Vol\.\d+)/.exec(title)?.[0]||title.slice(0,8));
 // A recognisable identity from stored metadata only: publisher or show, and the title; chapters in Chinese numerals.
 const chapter=(/CHAPTER\s+([IVX]+)/.exec(part)||[])[1];const publisher=book?(x.source?.name||''):sourceLabel(x);
 const label=book?`${short}《${title}》${chapter?'第'+({I:'一',II:'二',III:'三',IV:'四',V:'五'}[chapter]||chapter)+'章':part}`:`${publisher} · ${title}`;
 return {title,short,asr:x.kind==='episode',kind:x.kind,publisher,label,chapter:chapter?'第'+({I:'一',II:'二',III:'三',IV:'四',V:'五'}[chapter]||chapter)+'章':''}}
 // Only an explicit “打开来源” leaves the graph; the snapshot lets the reader come back to the same graph and tab.
 function openFromGraph(node,evidence=null){if(!node)return;const back={nav,selection,deep,pilot:pilotSelected,title:frameworkRow?frameworkRow.framework.name:displayTitle(item.title,item.source?.name)};openKnowledgeNode(node,evidence);setGraphReturn(back)}
 function returnToGraph(){const r=graphReturn;if(!r)return;setGraphReturn(null);setArrival(null);clearBookReference();setNav(r.nav);setSelection(r.selection);setDeep(r.deep);setPilotSelected(r.pilot);setTab('connections');setAnchor(null)}
 useEffect(()=>{const open=e=>{const node=data?.framework_knowledge?.nodes?.find(n=>n.id===e.detail.node_id);if(node)openKnowledgeNode(node,e.detail)};const settings=()=>go('Settings');window.addEventListener('pi-open-evidence',open);window.addEventListener('pi-open-settings',settings);return()=>{window.removeEventListener('pi-open-evidence',open);window.removeEventListener('pi-open-settings',settings)}});
 function frameworkLinkEntry(id,props={}){return <FrameworkLinkEntry data={data?.framework_knowledge} id={id} {...props}/>}
 function describeNode(n){const x=retained.find(i=>i._key===n.item);return x?displayTitle(x.title,x.source?.name):''}
 function frameworkLinks(id){return <FrameworkLinks data={data?.framework_knowledge} id={id} describe={describeNode} onOpen={(n,ctx)=>openKnowledgeNode(n,null,ctx)} onEvidence={(node,e)=>openKnowledgeNode(node,e)}/>}
 // Hand a question from the Apply panel to the existing question-led Deep controls. Nothing runs until the reader clicks analyse.
 function exploreQuestion(q){const x=all.find(x=>x._key===item._key);if(!x)return;openItem(x,'deep');setDecisionQuestion(q);requestAnimationFrame(()=>{const d=document.querySelector('.deep-reanalyze');if(d){d.open=true;d.scrollIntoView({block:'start'})}})}
 function openSearchHit(row,hit){const x=retained.find(x=>x._key===(hit.chapter_item||row.item_key));if(!x)return;if(x.kind==='book'){openBook(x._key,hit.evidence_id?{paragraph_id:hit.evidence_id,source_revision:hit.source_revision}:null);return}setFocus(false);setHighlight(hit.matched_term);setAnchor(null);if(hit.framework_id){const f=frameworks.find(f=>f.framework_id===hit.framework_id);if(f){setSelection({key:f.item,frameworkId:f.framework_id});setDeep(f.parent_analysis);setTab('framework');return}}
 const s=saved.find(s=>s.analysis.analysis_id===hit.saved_analysis_id);if(s&&nav==='My Insights'){setSelection({key:s.item,savedId:s.analysis.analysis_id});setDeep(s.analysis)}else if(s){setSelection({key:x._key});setDeep(s.analysis)}else{setSelection({key:x._key});setDeep(hit.analysis_id?x._analyses.find(a=>a.analysis_id===hit.analysis_id):x._analyses?.[0]||null)}
 if(!hit.evidence_id&&!hit.analysis_id&&!s){setTab(isPick(x._key)&&hit.field.startsWith('Quick')?'quick':'preview');return}
 setTab(hit.evidence_id||!hit.analysis_id&&!s?(hit.field.startsWith('Quick')&&isPick(x._key)?'quick':(hasAdoptedTranscript(x)&&x.evidence.find(e=>e.id===hit.evidence_id)?.locator.segment_id?'transcript':'source')):hit.field.startsWith('Framework')?'framework':'deep');setAnchor(hit.evidence_id?(x.kind==='episode'&&x.evidence.find(e=>e.id===hit.evidence_id)?.locator.segment_id?'transcript-'+x.evidence.find(e=>e.id===hit.evidence_id).locator.segment_id:'original-'+hit.evidence_id):hit.field.startsWith('Framework')?'framework-candidate':'analysis-reading')}
async function action(action,c,text,extra={}){setBusy(true);setError('');try{const r=await fetch(action==='export'?'/api/export':'/api/event',{method:'POST',headers:{'Content-Type':'application/json','X-Workspace-CSRF':data.csrf},body:JSON.stringify({version:data.version,item:item._key,source_revision:item._revision,candidate:c,action,text,...extra})});const out=await r.json();if(!r.ok)throw Error(out.error);if(action!=='feedback')toast('已保存');await refresh();return out}catch(e){setError(e.message)}finally{setBusy(false)}}
 async function refreshNow(mode='brief',token='',retry=false,itemKey=null){setRefreshStarting(true);setError('');try{const r=await fetch('/api/refresh',{method:'POST',headers:{'Content-Type':'application/json','X-Workspace-CSRF':data.csrf},body:JSON.stringify({mode:typeof mode==='string'?mode:'brief',...(itemKey?{item:itemKey}:{}),retry_failed:data?.operational?retry:retryFailed,curate:data?.operational?false:curate,token})});const out=await r.json();if(!r.ok)throw Error(out.error);setFeedToken('');await refresh()}catch(e){setError(e.message)}finally{setRefreshStarting(false)}}
async function requestRecommendation(){setBusy(true);setError('');try{const r=await fetch('/api/recommendation',{method:'POST',headers:{'Content-Type':'application/json','X-Workspace-CSRF':data.csrf},body:JSON.stringify({provider_choice:providerChoice})});const out=await r.json();if(!r.ok)throw Error(out.error);setRecommendationResult(out);toast('已生成推荐候选');}catch(e){setError(e.message)}finally{setBusy(false)}}
async function previewDeep(){setError('');setContextPreview(null);try{const r=await fetch('/api/deep-preview',{method:'POST',headers:{'Content-Type':'application/json','X-Workspace-CSRF':data.csrf},body:JSON.stringify({item:item._key,source_revision:item._revision,provider_choice:providerChoice,reading_pilot:true,thinking_objective:objective,decision_context:objective==='decision_focus'?{decision_question:decisionQuestion,relevant_background:decisionBackground}:{},context_source_ids:objective==='decision_focus'?contextIds:[]})});const out=await r.json();if(!r.ok)throw Error(out.error);setContextPreview(out)}catch(e){setError(e.message)}}
async function requestDeep(requireTranscript=false,retry=false,strategy=null,opts=null){const run=opts?.run;const pilot=strategy||(run?'shared-intelligence-v2':false);setPilotSelected(pilot);setBusy(true);setError('');try{const r=await fetch('/api/deep',{method:'POST',headers:{'Content-Type':'application/json','X-Workspace-CSRF':data.csrf},body:JSON.stringify({item:item._key,source_revision:item._revision,upgrade:true,...runRequest({question:decisionQuestion,background:decisionBackground,rfQuestionId}),...(opts?.fixture?{fixture:true}:{}),require_transcript:requireTranscript===true,retry})});const out=await r.json();if(!r.ok)throw Error(out.error);if(out.id){setActiveJob({...out,_requested:true,_select_result:true});await refresh();loadSettings();return}if(out.status!=='SUCCESS'){if(out.status==='FAILED')setDeepFailure({...out,item:item._key});else setError(out.text||'当前材料不足，未生成新的分析');return}setDeepFailure(null);setDeep(out);await refresh()}catch(e){setError(e.message)}finally{setBusy(false)}}
async function readingFeedback(feedback){setBusy(true);setError('');try{const r=await fetch('/api/reading-feedback',{method:'POST',headers:{'Content-Type':'application/json','X-Workspace-CSRF':data.csrf},body:JSON.stringify({version:data.version,item:item._key,source_revision:item._revision,analysis_id:deep.analysis_id,feedback})});const out=await r.json();if(!r.ok)throw Error(out.error);toast('已记录');await refresh()}catch(e){setError(e.message)}finally{setBusy(false)}}
async function saveDeep(){if(saveInFlight.current)return;saveInFlight.current=true;setBusy(true);setError('');try{const r=await fetch('/api/save-deep',{method:'POST',headers:{'Content-Type':'application/json','X-Workspace-CSRF':data.csrf},body:JSON.stringify({item:item._key,source_revision:item._revision,analysis_id:deep.analysis_id})});const out=await r.json();if(!r.ok)throw Error(out.error);refreshSequence.current++;setData(previous=>mergeSavedView(previous,out.saved,'analysis'));lastSaved.current='saved';const row=out.saved;toast('已保存这份读透',{...(out.reused?{}:{undo:()=>savedLifecycle('analysis',deep.analysis_id,'remove',true)})})}catch(e){setError(e.message)}finally{saveInFlight.current=false;setBusy(false)}}
async function savedLifecycle(kind,id,action,undoing=false){setBusy(true);setError('');try{const r=await fetch('/api/saved-lifecycle',{method:'POST',headers:{'Content-Type':'application/json','X-Workspace-CSRF':data.csrf},body:JSON.stringify({kind,id,action,origin:'READER_UI',...(action==='remove'?{confirm:id}:{})})});const out=await r.json();if(!r.ok)throw Error(out.error);setRemoving(null);if(action==='remove'&&!undoing)setSelection(s=>s&&{key:s.key});await refresh();toast(undoing?'已撤销':action==='archive'?'已归档':action==='restore'?'已恢复':'已移除',undoing||action==='remove'?{}:{undo:()=>savedLifecycle(kind,id,action==='archive'?'restore':'archive',true)})}catch(e){setError(e.message)}finally{setBusy(false)}}
async function saveFramework(candidateId=null){if(saveInFlight.current)return;saveInFlight.current=true;setBusy(true);setError('');try{const r=await fetch('/api/save-framework',{method:'POST',headers:{'Content-Type':'application/json','X-Workspace-CSRF':data.csrf},body:JSON.stringify({item:item._key,source_revision:item._revision,analysis_id:deep.analysis_id,save_origin:'READER_UI',...(typeof candidateId==='string'?{candidate_id:candidateId}:{})})});const out=await r.json();if(!r.ok)throw Error(out.error);refreshSequence.current++;setData(previous=>mergeSavedView(previous,out.framework,'framework'));lastSaved.current='frameworks';const row=out.framework;toast('已保存这份 Framework',{...(out.reused||!row?.framework_id?{}:{undo:()=>savedLifecycle('framework',row.framework_id,'remove',true)})})}catch(e){setError(e.message)}finally{saveInFlight.current=false;setBusy(false)}}
async function exportKnowledge(frameworkId=null){setBusy(true);setError('');try{const r=await fetch('/api/export-analysis',{method:'POST',headers:{'Content-Type':'application/json','X-Workspace-CSRF':data.csrf},body:JSON.stringify(frameworkId?{framework_id:frameworkId}:{analysis_id:deep.analysis_id})});const out=await r.json();if(!r.ok)throw Error(out.error);const a=document.createElement('a');a.href=out.url;a.download=out.file.split('/').at(-1);a.click();toast('已导出 Markdown')}catch(e){setError(e.message)}finally{setBusy(false)}}
 useEffect(()=>{if(!data?.deep_v2||rfFocus)return;fetch('/api/research-focus').then(r=>r.ok?r.json():null).then(v=>v&&setRfFocus(v)).catch(()=>{})},[data?.deep_v2]);
 function rfSuggestions(x){if(!rfFocus?.questions||!x)return [];const text=(x.title||'')+(x.content?.text||'');return rfFocus.questions.map(q=>({...q,score:q.keywords.filter(k=>text.includes(k)).length})).filter(q=>q.score>=2).sort((a,b)=>b.score-a.score).slice(0,3)}
 function previewText(x){return sourcePreview(x).text}
 // List row (v2.3 / v4.4): 来源 · 类型 · 日期 → 标题 → dots + 「短名」 for sources with 有意思卡 points. No thumbnail / excerpt, as in the approved prototype.
 function feedRow(x,pick=null){
  return <FeedListRow key={x._key} dataKey={x._key} favorite={favorites[x._key]} retracted={retractedKeys.has(x._key)} meta={rowMeta(sourceLabel(x),x.kind,x.source.published_at,x.retention?.tier)} title={displayTitle(x._article_reading?.display_title||x.title,x.source.name)} info={retractedKeys.has(x._key)?null:listPoints(net2,x._key)} cover={itemCover(x)} pending={!x.retention?pendingPresentation(x):null} excerpt={listExcerpt(x)} selected={selection?.key===x._key} onClick={()=>{setRailOpened(true);openItem(x,x.kind==='book'?'source':undefined)}}/>;
 }
 const currentSearchRows=searchResults?.key===searchInputKey?searchResults.rows:null;
 const results=currentSearchRows?.filter(row=>{const x=libraryItems.find(i=>i._key===row.item_key);return x&&matchesFilter(x)});
 const confirmedItems=reliable?all.filter(x=>x.candidates?.some(c=>reviewState(events,x._key,c.id).status==='confirmed')):[];
 const activeBook=(nav==='All Articles'&&(libraryCollection==='books'||item?.kind==='book')||isFavorites&&item?.kind==='book')?bookMaps.find(b=>b.edition_sha256===(item?.kind==='book'?item.book.edition_sha256:bookEdition)):null;
 const bookEd=item?.kind==='book'?item.book.edition_sha256:activeBook?.edition_sha256||null,[bookTick,setBookTick]=useState(0),bookData=useBookChapters(bookEd,[bookTick,ydsKey]),bookRows=bookData?.chapters||null,[bookSkel,reloadBookSkel]=useSkeleton(bookEd,[bookTick]);
 const [ovSel,setOvSel]=useState(null),[ovSeq,setOvSeq]=useState(0);useEffect(()=>{setOvSel(null)},[bookEd]); // 速览: the chapter picked in the chapter block (strip cell or list row); ovSeq bumps when a strip cell asks the page to scroll to it
 const NB=!!item&&!savedRow&&!frameworkRow&&item.kind==='book'&&BOOK_B&&!!activeBook;
 const previewBookChapter=bookRows?.find(row=>row.body&&row.item===ovSel)||bookRows?.find(row=>row.body);
 const targetBookKey=item?.kind==='book'?bookFavoriteKey(item.book.edition_sha256):null;
 const favoriteKey=targetBookKey||item?._key;
 const targetFavorite=favorites[favoriteKey];
 const targetRetracted=retractedKeys.has(item?._key);
 const readOnlyFavorite=Boolean(isAgentTest()&&targetFavorite&&!targetFavorite.agent_test);
 const bookMatches=b=>{const x=retained.find(i=>i.kind==='book'&&i.book.edition_sha256===b.edition_sha256);return !x||matchesFilter(x)};
 const visibleBookEditions=bookMaps.filter(bookMatches);
 // In the mixed list a book sits where its import date falls among publication dates, not above everything.
 const favoriteRows=useMemo(()=>{
  const byKey=new Map(retained.map(x=>[x._key,x]));
  const books=new Map(bookMaps.map(b=>[bookFavoriteKey(b.edition_sha256),b]));
  return orderedFavorites.map(record=>({record,item:byKey.get(record.item),book:books.get(record.item)}));
 },[retained,orderedFavorites,bookMaps]);
 const favTotals=useMemo(()=>favoriteKindCounts(orderedFavorites),[orderedFavorites]);
 const favKindRows=useMemo(()=>favoriteRows.filter(r=>favType==='all'||r.record.kind===favType),[favoriteRows,favType]);
 const favKindRecords=useMemo(()=>favKindRows.map(r=>r.record),[favKindRows]);
 const favPosItems=favKindRows.map(r=>{
  if(!r.book)return r.item||{_key:r.record.item};
  const chapters=r.book.chapters.map(c=>({key:c.item,position:netClass(net2,c.item)}));
  const best=['bridge','linked','pool','none'].map(pos=>chapters.find(c=>c.position===pos)).find(Boolean);
  return {_key:best?.key||r.record.item};
 });
 const favoritePositions=new Map(favKindRows.map((r,i)=>[r.record.item,netClass(net2,favPosItems[i]._key)]));
 const favoriteFilter=nav==='All Articles'&&onlyFavorites;
 // 12-12 (user): search is per page — on 收藏 it filters the favorites in place (title, source, AI 速览 text, or the title snapshot).
 const favQ=isFavorites?query.trim().toLowerCase():'';
 const favHay=r=>[r.record?.title,r.book?.authors.join(' '),r.item?.title,r.item?.source?.name,r.item?._quick?.quick_insight,r.item?._quick?.reason,r.item?._screening?.quick_insight,r.item?._screening?.source_evidence].filter(v=>typeof v==='string').join(' ').toLowerCase();
 const libraryRows=isFavorites?favKindRows.filter(r=>inDateRange(r.record.at,favFrom,favTo)&&(!favPos.length||favPos.includes(favoritePositions.get(r.record.item)))&&(!favQ||favQ.split(/\s+/).every(w=>favHay(r).includes(w)))):favoriteFilter?favoriteRows.filter(r=>r.book?bookMatches(r.book):r.item&&matchesFilter(r.item))
  .sort((a,b)=>(b.book?.imported_at||b.item?.source.published_at||'').localeCompare(a.book?.imported_at||a.item?.source.published_at||'')):libraryCollection==='content'?withBooks(matches,bookError?[]:visibleBookEditions):matches.map(x=>({item:x}));
 const bookCard=b=><FeedListRow key={b.edition_sha256} edition={b.edition_sha256} coverSlot={<BookCover book={b}/>}
  meta={'书 · '+(b.format==='pdf'?'PDF':'EPUB')+' · '+(b.imported_at?publishedDay(b.imported_at)+' 导入':'手动导入')}
  title={b.title} excerpt={[b.authors.join(', '),bookReadingChapters(b).length+' 章'].filter(Boolean).join(' · ')}
  favorite={favorites[bookFavoriteKey(b.edition_sha256)]} selected={activeBook?.edition_sha256===b.edition_sha256}
  onClick={()=>openBookEdition(b.edition_sha256)}/>;
 // 资料库 count, one definition everywhere (rail, tabs): non-book items + book editions. Book chapters are reader pages of an edition, not library entries.
 const kindTotals={article:all.filter(x=>x.kind==='article').length,episode:all.filter(x=>x.kind==='episode').length,book:bookError?0:bookMaps.length};
 const libraryTotal=kindTotals.article+kindTotals.episode+kindTotals.book;
 const kindItems=all.filter(x=>type==='all'||x.kind===type);
 const libraryResultCount=isFavorites||favoriteFilter?libraryRows.length:(libraryCollection==='books'?0:matches.length)+(['content','books'].includes(libraryCollection)?visibleBookEditions.length:0);
 const knowledgeMatches=(value,title)=>!query.trim()||JSON.stringify([title,value]).toLocaleLowerCase().includes(query.toLocaleLowerCase().trim());
 // The graph's centre: the Saved Framework in view, else this source's Saved Framework, else its primary source method.
 const pickedCenter=connectionCenter&&connectionCenter.item===item?._key&&connectionCenter.from===(frameworkRow?.framework_id||null)?connectionCenter.centerId:null;
 const graphAnchor=data?.framework_knowledge&&item?anchorFor(data.framework_knowledge,{item:item._key,centerId:pickedCenter,savedId:frameworkRow?.framework_id,analysisId:deep?.analysis_id}):null;
 const graphCenters=data?.framework_knowledge&&item?centresFor(data.framework_knowledge,item._key,deep?.analysis_id):[];
 const frameworkDetail=id=>{const f=(data?.saved_frameworks||[]).find(f=>'saved:'+f.framework_id===id);return f?{dimensions:(f.framework.dimensions||[]).map(d=>d.name||d.dimension||(typeof d==='string'?d:'')).filter(Boolean)}:null};
 // The list stays open by default. Collapsing it for a wider graph is the user's explicit choice and is kept across tabs,
 // contexts and source round trips; it only applies to Connections. A new search reopens the list for its results.
 useEffect(()=>{if(query.trim())setListCollapsed(false)},[query]);
 const graphWide=tab==='connections'&&!!item&&item.kind!=='book'&&listCollapsed;
 // Connections exists only where this source already has knowledge objects (Deep Dive methods or a Saved Framework).
 // Question → mechanism → source graph (11-08): an article's Connections and My Insights → Connections. A Saved Framework
 // reader keeps the framework relation graph. Reading the graph never calls a model.
 const[mechGraph,setMechGraph]=useState(null);
 // A book's Connections shows the whole book unless a chapter was picked from it (11-10, I-1 A).
 const[bookScope,setBookScope]=useState(null);
 useEffect(()=>{if(!data||mechGraph)return;fetch('/api/mechanism-graph',{cache:'no-store'}).then(r=>r.ok?r.json():null).then(g=>{if(g)setMechGraph(g)}).catch(()=>{})},[Boolean(data),mechGraph]);
 // ?pi_layout=ladder: the source ladder demo (ladder_demo.py), read once.
 const[ladders,setLadders]=useState(null);
 // 4394 reading trio: hand-offs between Connections, Deep Dive and Frameworks. A hand-off opens the tab (and the
 // analysis version or book chapter the link names) and then scrolls to the section or method once it renders.
 const[ladderFocus,setLadderFocus]=useState(null),[trioTarget,setTrioTarget]=useState(null);
 // R1 U-2: whether the original shows its question notes (two columns). Closed again whenever another source opens.
 const[notesOpen,setNotesOpen]=useState(false),[notesFocus,setNotesFocus]=useState(null),[legacyOpen,setLegacyOpen]=useState(false);
 // A search or evidence jump into the old Deep v2 opens its fold first, so the jump still lands.
 useEffect(()=>{if(anchor&&/^(analysis|framework-candidate)/.test(anchor))setLegacyOpen(true)},[anchor]);
 function locateInOriginal(qid){if(!item)return;setTab(item.kind==='episode'&&hasAdoptedTranscript(item)?'transcript':'source');setNotesOpen(true);setNotesFocus({qid,n:Date.now()})}
 function openTrio(link,which){const x=retained.find(i=>i._key===link.item);if(!x){setError('这个来源不在当前资料库中。');return}
  if(x._key!==item?._key)openItem(x,which);else setTab(which);
  if(x.kind!=='book'){const a=(x._analyses||[]).find(a=>a.analysis_id===link.analysis_id);if(a)openVersion(a)}
  setTrioTarget({sel:which==='framework'?`[data-trio-method="${link.analysis_id}:${link.method.id}"]`:link.deep?`[data-trio-section="${link.analysis_id}:${link.deep.section}"]`:'#analysis-reading',n:Date.now()})}
 function openTrioNode(c){if(c.ladder!==ladderKey)openLadderSource(c.ladder);else{if(item?.kind==='book')setBookScope(null);setTab('connections')}setLadderFocus({node:c.node,n:Date.now()})}
 useEffect(()=>{if(!trioTarget)return;let tries=0,raf;const step=()=>{const el=document.querySelector(trioTarget.sel);
  if(el){for(let d=el.closest('details');d;d=d.parentElement?.closest('details'))d.open=true;el.scrollIntoView({block:'start'});el.classList.add('trio-arrived');setTimeout(()=>el.classList.remove('trio-arrived'),1800);return}
  if(tries++<300)raf=requestAnimationFrame(step)};raf=requestAnimationFrame(step);return()=>cancelAnimationFrame(raf)},[trioTarget?.n]);
 useEffect(()=>{if(!LADDER||!data||ladders)return;fetch('/api/ladder',{cache:'no-store'}).then(r=>r.ok?r.json():null).then(v=>{if(v)setLadders(v)}).catch(()=>{})},[Boolean(data),ladders]);
 // 11-15 question atlas (atlas_demo.py): where a source has an atlas record, Connections shows its question map and Deep
 // Dive leads with "这篇的回答" from the same reading. The two hand-offs below move between them.
 useEffect(()=>{if(!ATLAS||!data||atlas)return;fetch('/api/atlas',{cache:'no-store'}).then(r=>r.ok?r.json():null).then(v=>{if(v)setAtlas(v)}).catch(()=>{})},[Boolean(data),atlas]);
 // R1 M6: reading-record v3 trial records (comparison only), read once; Deep Dive shows them as two columns.
 const[trial,setTrial]=useState(null),[netTarget,setNetTarget]=useState(null),[look,setLook]=useState(null),[ptFocus,setPtFocus]=useState(null);
 useEffect(()=>{if(!ATLAS||!data||trial)return;fetch('/api/reading-v3',{cache:'no-store'}).then(r=>r.ok?r.json():null).then(v=>{if(v)setTrial(v)}).catch(()=>{})},[Boolean(data),trial]);
 function openAnswers(qid){setTab('deep');setTrioTarget({sel:qid?'#atlas-answer-'+qid:'.atlas-answers',n:Date.now()})}
 function openNotesMap(q){if(q)openMapNode((q.role==='up'?'U:':'D:')+q.qid);else{if(item?.kind==='book')setBookScope(null);setTab('connections')}}
 // R1c: the one-click reading record. Only this click calls a model; on success the atlas and v3 payloads are read again.
 const[recordBusy,setRecordBusy]=useState(null),[recordError,setRecordError]=useState(''),[deepContract,setDeepContract]=useState('record');
 async function generateRecord(opts={}){if(!item||recordBusy)return;const key=item._key;setRecordBusy(key);setRecordError('');
  // 12-12 (user): 读透 runs for minutes; if the reader has moved to another source meanwhile, a sticky notice says it is done (or failed) and opens that source's 读透 tab.
  const source=item,away=()=>selectedKeyRef.current!==key,go={label:'打开',run:()=>openItem(source,'deep')};
  try{const r=await fetch('/api/reading-record',{method:'POST',headers:{'Content-Type':'application/json','X-Workspace-CSRF':data.csrf},body:JSON.stringify({item:key,source_revision:item._revision,...(opts.regenerate?{regenerate:true}:{}),...(opts.focus?.trim()?{focus:opts.focus.trim()}:{})})});const out=await r.json().catch(()=>({}));if(!r.ok||out.error)throw Error(out.error||'生成没有完成；未重试。');setAtlas(null);setTrial(null);if(away())toast('读透完成 ·「'+(source.title||'这一篇')+'」',{kind:'notice',action:go})}
  catch(ex){setRecordError(readableError(ex.message));if(away())toast('读透没有完成 ·「'+(source.title||'这一篇')+'」',{kind:'error',action:go})}finally{setRecordBusy(null)}}
 // ③ 为何推荐 → 读透: a question this source's reading record answers scrolls to its row; otherwise the start card opens with the question
 // prefilled. Opening or switching tabs never calls a model; only the card's own button does.
 function openResearchQuestion(l){
  const rec=item&&trialRecord&&usableRecord(trialRecord)?trialRecord:null,hit=!!rec&&[...(rec.up||[]),...(rec.down||[])].some(n=>n.qid===l.target);
  if(hit){setAskFor(null);openDeepNote(l.target);return}
  setDecisionQuestion(l.text||'');setRfQuestionId(l.target);setAskFor({key:item._key,id:l.target});setTab('deep');setAnchor(null);
 }
 function openDeepNote(qid){setTab('deep');setTrioTarget({sel:`[data-v3-note="${qid}"]`,n:Date.now()})}
 // R1h (2026-11-17): from the question map to the first 思考路径 move that serves the question, on Frameworks.
 function openMoves(qid){setTab('framework');setTrioTarget({sel:`[data-move-q="${qid}"]`,n:Date.now()})}
 // R1j (2026-11-21): from a map answer or a Deep Dive note to one 解法卡 on Frameworks.
 function openSolution(i){setTab('framework');setTrioTarget({sel:`[data-solution="${i}"]`,n:Date.now()})}
 // R1h (2026-11-17): a move's link to the Deep Dive section it happens in (the section carries data-v3-section={R id}).
 function openDeepSection(rid){setTab('deep');setTrioTarget({sel:`[data-v3-section="${rid}"]`,n:Date.now()})}
 function openMapNode(node){if(item?.kind==='book')setBookScope(null);setTab('connections');setLadderFocus({node,n:Date.now()})}
 // A ladder item opens in its own Reader on Connections; a whole-book ladder key opens the book in whole-book scope.
 function openLadderSource(key){if(retained.some(i=>i._key===key)){openGraphSource(key);return}
  const c=retained.find(i=>i.kind==='book'&&'book:'+i.book.edition_sha256===key);if(!c){setError('这个来源不在当前资料库中。');return}
  setBookScope(null);openItem(c,'connections')}
 // Connections follows a Deep Dive: no Deep Dive, no Connections tab (a Saved Deep Dive always has one).
 const mechAvailable=!!item&&item.kind!=='book'&&(!!savedRow||(item._analyses||[]).some(a=>a.status==='SUCCESS'&&a.model!=='test-fixture'&&!a.test_fixture)||(ATLAS&&!!atlas?.ladders?.[item._key]));  // an atlas record counts (11-15 demo)
 useEffect(()=>{if(tab==='connections'&&item&&item.kind!=='book'&&!frameworkRow&&mechGraph&&!mechAvailable)setTab(savedRow?'deep':'preview')},[tab,item?._key,mechAvailable,Boolean(mechGraph)]);
 const activeNodeIds=frameworkRow?['saved:'+frameworkRow.framework_id]:(data?.framework_knowledge?.nodes||[]).filter(n=>n.item===item?._key&&n.kind!=='BOOK_CHAPTER'&&n.analysis_id===deep?.analysis_id&&(!selection?.methodId||n.method_id===selection.methodId)).map(n=>n.id);
 // A chapter offers Connections only after the reader saved a Framework from it: relations come after extraction and review.
 // A chapter's Connections leads are local and free once it has a Deep v2 method; comparing them stays an explicit call.
 const bookConnections=item?.kind==='book'&&(frameworks.some(f=>f.item===item._key&&!f._archived)||(item._analyses||[]).some(a=>a.schema_version==='shared-intelligence-v2'&&a.status==='SUCCESS'&&!a.test_fixture&&a.model!=='test-fixture'&&a.methods?.length));
 // 12-07 r5 D3: no Connections tab on a source. A book keeps 问题地图 only when it has a question-atlas record; the old 关联 view is gone from the Reader.
 const atlasBook=item?.kind==='book'&&ATLAS&&!!atlas?.ladders?.['book:'+activeBook?.edition_sha256];
 const activeReaderTabs=item?.kind==='book'&&NB?[['preview','速览'],['source','原文'],['deep','读透']]:item?.kind==='book'?[['skeleton','全书骨架'],['source','原文'],BOOK_B?['deep','读透']:['deep','读透'],...(BOOK_B?[]:[['framework','方法']]),...(atlasBook?[['connections','问题地图']]:[])]:readerTabs(item||{},false,false);
 const lastChapter=useRef({});
 useEffect(()=>{if(item?.kind==='book')lastChapter.current[item.book.edition_sha256]=item._key},[item?._key]);
 // The skeleton is the book's first tab; the chapter tabs act on the last chapter read (else the first).
 function openBookTab(edition,v){setBookScope(null);const b=bookMaps.find(b=>b.edition_sha256===edition);const key=lastChapter.current[edition]||bookReadingChapters(b)[0]?.item;if(!key)return;openBook(key);setTab(v)}
 function openBookEdition(id){
  setFilterOpen(false);readerClosed.current=false;clearBookReference();setBookEdition(id);setSelection(null);
  if(!isFavorites){setLibraryCollection('books');setType('book');setNav('All Articles')}
  const book=bookMaps.find(b=>b.edition_sha256===id);
  const chapter=bookReadingChapters(book).find(c=>c.available!==false);
  const source=chapter&&retained.find(i=>i._key===chapter.item);
  if((BOOK_B||isFavorites)&&source)openItem(source,'preview');
 }
 // My Insights → Connections: each Saved Framework is a research context; its local network opens in the shared Connections view.
 function openConnections(f){insightSelection.current.connections=f.framework_id;openFramework(f);setTab('connections')}
 // From a graph, a source opens on its own Connections (its local view) when it has a Deep Dive; a chapter opens as a chapter.
 // Switching chapter inside a book tab keeps the tab (Deep Dive, Frameworks or 原文); openBook always opens 原文.
 function selectBookChapter(key){const x=retained.find(i=>i._key===key);if(x)openItem(x,tab)}
 function openGraphSource(key){const x=retained.find(i=>i._key===key);if(!x){setError('这个来源不在当前资料库中。');return}if(x.kind==='book'){openBook(key);return}openItem(x,'source')}
 // Declared before auto-selection: a reference left over from another selection is removed first.
 useEffect(()=>{if(!data)return;const next=reconcileReference(location.search,selection,referenceHold.current);referenceHold.current=next.hold;if(next.search!==location.search)history.replaceState(history.state,'',location.pathname+next.search+location.hash)},[Boolean(data),selection?.key,selection?.frameworkId,selection?.savedId,nav,collection,libraryCollection,briefCollection]);
 // 12-09 fix: a book edition shown without a chapter (auto-select after coming back from 网, etc.) used to render the old
 // 全书骨架 overview. The new book page always opens through a chapter, so open the edition's first reading chapter on 速览.
 useEffect(()=>{if(!BOOK_B||item||!activeBook||readerClosed.current)return;const bc=bookReadingChapters(activeBook)[0],bx=bc&&retained.find(i=>i._key===bc.item);if(bx)openItem(bx,'preview')},[activeBook?.edition_sha256,item?._key]);
 useEffect(()=>{const target=autoTarget;if(!target)return;if(target.kind==='item')openItem(target.value);else if(target.kind==='framework')openFramework(target.value);else if(target.kind==='saved')openSaved(target.value);else setBookEdition(target.value)},[data?.version,nav,collection,libraryCollection,briefCollection,selection?.key,bookMaps.length]);
 useEffect(()=>{if(savedRow&&!deep)setDeep(savedRow.analysis)},[savedRow?.analysis?.analysis_id]);
 useEffect(()=>{try{const value=JSON.parse(sessionStorage.getItem('pi-workspace-v2')||'null');if(value&&shouldRestoreSession(location.search)){setNav(value.nav&&value.nav!=='My Insights'?value.nav:'Daily Brief');setLibraryCollection(value.libraryCollection||'content');setCollection(['frameworks','saved','archived'].includes(value.collection)?value.collection:'saved');setBriefCollection(value.briefCollection==='recent'?'recent':'picks');setBookEdition(value.bookEdition||null);if(value.selection)setSelection(value.selection);setTab(value.tab||'preview');setType(value.type||'all');setSourceFilter(value.sourceFilter||'all');setDateFrom(value.dateFrom||'');setDateTo(value.dateTo||'');setFilter(value.filter||'all');setStatusFilter(value.statusFilter||'all');setArchiveScope(value.archiveScope||'all');setQuery(value.query||'');}}catch{}},[]);
 useEffect(()=>{if(!data)return;try{sessionStorage.setItem('pi-workspace-v2',JSON.stringify({nav,libraryCollection,collection,briefCollection,bookEdition,selection,tab,type,sourceFilter,dateFrom,dateTo,filter,statusFilter,archiveScope,query,scope,related}))}catch{}},[Boolean(data),nav,libraryCollection,collection,briefCollection,bookEdition,selection,tab,type,sourceFilter,dateFrom,dateTo,filter,statusFilter,archiveScope,query,scope,related]);
 useEffect(()=>{const restore=()=>{if(new URLSearchParams(location.search).has('pi_settings'))setNav('Settings')};restore();const pop=()=>{if(!history.state?.pi)restore()};window.addEventListener('popstate',pop);return()=>window.removeEventListener('popstate',pop)},[]); // 12-11 (user): an entry with a recorded place is restored by history-nav below; this only serves entries without one
 // 12-11 (user): browser Back / Forward. Part 'app' = where the workspace is; every change of it is one history entry (see history-nav.js for the replace rules).
 useEffect(()=>{if(!data)return;histNav.record('app',{nav,selection,tab:tab0,railOpened,briefCollection,libraryCollection,collection,bookEdition})},[Boolean(data),nav,selection,tab0,railOpened,briefCollection,libraryCollection,collection,bookEdition]);
 const placeNow=useRef(null);placeNow.current={nav,selection};
 // Restoring applies the recorded states and resets what go() / openItem() reset. Same item = only the tab (the open Deep Dive version stays); another item = open it like openItem does.
 function restorePlace(p){const a=p?.app;if(!a||!data)return;
  const was=placeNow.current;setFilterOpen(false);setGraphReturn(null);setError('');setActiveJob(null);setDeepFailure(null);setHighlight('');setAnchor(null);setFocus(false);
  if(a.nav!==was.nav)setQuery('');
  readerClosed.current=!a.selection&&a.nav==='All Articles';
  setNav(a.nav||'Daily Brief');setCollection(a.collection||'saved');setLibraryCollection(a.libraryCollection||'content');setBriefCollection(a.briefCollection==='recent'?'recent':'picks');setBookEdition(a.bookEdition||null);setRailOpened(!!a.railOpened);
  const sel=a.selection||null;
  if(!sel){setSelection(null);setDeep(null)}
  else if(sel.key&&sel.key!==was.selection?.key){const x=retained.find(i=>i._key===sel.key);setPilotSelected(false);setObjective('open_discovery');setDecisionQuestion('');setRfQuestionId(null);setAskFor(null);setDecisionBackground('');setContextIds([]);setNotesOpen(false);setLegacyOpen(false);setCandidate(x?.candidates?.[0]?.id||null);setSelection(sel);setDeep(x?openingVersion(x._analyses):null)}
  else setSelection(sel);
  setTab(a.tab||'preview');
  const url=new URL(location.href);if(a.nav==='Settings'){if(!url.searchParams.has('pi_settings'))url.searchParams.set('pi_settings','sources')}else{url.searchParams.delete('pi_settings');url.searchParams.delete('pi_tab')}if(url.href!==location.href)history.replaceState(history.state,'',url)}
 const restoreRef=useRef();restoreRef.current=restorePlace;
 useEffect(()=>histNav.onRestore(p=>restoreRef.current(p)),[]);
 // 有点意思 Y0: passive view log. Fire-and-forget, deduplicated, never blocks and never changes workspace state.
 useEffect(()=>{setViewLogToken(data?.csrf)},[data?.csrf]);
 const [ydsCards,setYdsCards]=useState({});
 useEffect(()=>{if(!data?.csrf)return;const s=navSurface(nav);if(s)logView(s)},[nav,!!data?.csrf]);
 useEffect(()=>{if(!data?.csrf||nav==='Settings'||nav==='Questions')return;const k=selection?.key;if(k)logView('reader_tab',k,tab)},[tab,selection?.key,selection?.savedId,selection?.frameworkId,!!data?.csrf]);
 // Search results reuse the Library card: the source is the selectable object; matches are secondary detail.
 function resultGroup(rows,label){return rows.length>0&&<section className="search-section"><h3>{label} <span>{rows.length} 条内容 · {rows.reduce((n,row)=>n+row.hits.length,0)} 处匹配</span></h3>{rows.map(row=>{const x=all.find(x=>x._key===row.item_key),where=[...new Set(row.hits.map(hit=>hit.field.startsWith('Framework')?'方法':hit.analysis_id||hit.saved_analysis_id?'分析':hit.location_label))].join(' · ');return <article className="retrieval-result search-card" key={row.item_key} data-item-key={row.item_key}>{x?feedRow(x):row.kind==='book'&&bookMaps.some(b=>b.edition_sha256===row.edition_sha256)?(()=>{const b=bookMaps.find(b=>b.edition_sha256===row.edition_sha256);return <FeedListRow edition={b.edition_sha256} coverSlot={<BookCover book={b}/>} meta={'书 · '+(b.format==='pdf'?'PDF':'EPUB')} title={displayTitle(row.title,row.source.name)} excerpt={(b.authors||[]).join(', ')} favorite={favorites[bookFavoriteKey(b.edition_sha256)]} selected={selection?.key===row.item_key} onClick={()=>openBook(row.item_key)}/>})():<button className={'collection-card feed-row '+(selection?.key===row.item_key?'is-selected':'')} disabled={row.kind!=='book'} onClick={()=>openBook(row.item_key)}><span className="card-copy"><small className="card-source"><SourceIdentity item={row}/></small><h3>{displayTitle(row.title,row.source.name)}<FavoriteMark favorite={favorites[bookFavoriteKey(row.edition_sha256)]}/></h3></span></button>}<details className="match-details"><summary><span>{row.hits.length} 处匹配</span><span>{where}</span><span>{saved.some(s=>s.item===row.item_key)?'分析已保存':''}{frameworks.some(f=>f.item===row.item_key)?' · 方法已保存':''}</span></summary>{row.hits.map(hit=><button className="retrieval-hit" key={searchHitKey(hit)} onClick={()=>openSearchHit(row,hit)}><span>{hit.chapter_title?hit.chapter_title+' · ':''}{hit.location_label} · {hit.match_type==='Related Concept Match'?'相关概念':hit.match_type==='Metadata Match'?'元数据匹配':'文字直接匹配'}</span><p><Highlight text={hit.snippet} term={hit.matched_term}/></p>{hit.relation&&<small>实际出现“{hit.matched_term}” · {hit.relation}</small>}</button>)}</details></article>})}</section>}
 const reviewVisible=reviewOpen&&tab==='deep'&&item?.id==='publisher-91c337b109a42fdfba7c135b';
 const researchView=!!deep&&deep.status!=='REJECTED'&&(tab==='deep'||tab==='framework');
 // The single place a Deep job reports progress or failure.
 const deepProgress=(tab==='deep'||tab==='framework')&&activeJob&&(activeJob.status!=='SUCCESS'||activeJob._requested)&&<DeepProgress key={activeJob.id+activeJob.attempt} job={activeJob} onResult={(out,j)=>{const running=activeJob.status==='RUNNING';setActiveJob({...j,_details_loaded:true});if(out.status==='SUCCESS'&&(running||activeJob._select_result))setDeep(out);if(running){refresh();loadSettings()}}} onRetry={()=>requestDeep(false,true)}/>;
 const recordable=!!item&&recordEntryState(item,hasAdoptedTranscript(item))==='ready',useRecord=recordable&&deepContract==='record';
 const deepRunForm=()=><DeepRunForm contract={recordable?deepContract:null} onContract={setDeepContract} waitText={useRecord?RECORD_WAIT:''} error={useRecord?recordError:''} question={decisionQuestion} onQuestion={v=>{setDecisionQuestion(v);setRfQuestionId(null)}} background={decisionBackground} onBackground={setDecisionBackground} suggestions={data?.deep_v2?rfSuggestions(item):[]} rfQuestionId={rfQuestionId} onSuggestion={q=>{setDecisionQuestion(q.text);setRfQuestionId(q.id)}} busy={busy} running={useRecord?recordBusy===item?._key:activeJob?.status==='RUNNING'} model={useRecord?recordModelChoice(settings?.deep_model||'luna56'):settings?.deep_model||'luna56'} apiLabel={settings?.api_model?.model} access={settings?.manual_deep_models} onSettings={()=>go('Settings')} ready={useRecord||!!data?.deep_v2} onStart={useRecord?()=>generateRecord({focus:decisionQuestion}):()=>requestDeep(false,false,null,{run:true})} onFixture={!useRecord&&data?.deep_fixture&&fixtureRequested?()=>requestDeep(false,false,null,{run:true,fixture:true}):null} costLine={useRecord?(item?.kind==='episode'?'调用模型 · 约 5 万 Token · 失败不自动重试':'约 4 万 Token · 约 3–4 分钟'):'调用模型 · 失败不自动重试'} note=""/>;
 const reanalyze=data?.candidate&&!item?._reader_summary&&(selection?.savedId||selection?.frameworkId?(all.some(x=>x._key===item?._key)&&<button className="deep-reanalyze-link" onClick={()=>{openItem(all.find(x=>x._key===item._key),'deep');setNav('All Articles')}}>在来源 Reader 中再分析 →</button>):<details className="deep-reanalyze"><summary>新的读透</summary>{deepRunForm()}</details>);
 // A failed analysis is said in the open, above the records disclosure, never folded into it.
 const deepFailureView=deepFailure&&<section className="deep-failure" role="alert"><h3>这次分析没有通过校验</h3><p>{humanMessage(deepFailure.text)}</p>{deepFailure.retry_available?<button disabled={busy} onClick={()=>requestDeep(false,true)}>重试一次引用校验</button>:<p>已达到本版本重试上限，请先阅读原文或已有分析。</p>}<details><summary>技术诊断</summary><p>{humanMessage(deepFailure.diagnostic?.message||deepFailure.text||'校验未通过，未写入分析结果。')}</p>{deepFailure.diagnostic?.stage&&<p>阶段：{humanStage(deepFailure.diagnostic.stage)}</p>}</details></section>;
 const readerStatus=item&&(<section className="reader-tab-status" aria-label="本页来源与处理信息">
 {item.kind==='book'?<p>本地 EPUB · 版本与原始锚点校验</p>:item.kind==='episode'?<PodcastReaderStatus key={item._key+item._revision} item={item} jobs={data?.podcast_jobs||[]} csrf={data?.operational?data.csrf:null}/>:<ArticleSourceStatus item={item} quick={!!(item._reader_quick||item._preview||item._quick?.status==='SUCCESS'&&!item._quick_source_stale)} points={net2?.by_source?.[item._key]?.points||0} deep={usableRecord(trial?.records?.[item._key])||(item._analyses||[]).some(a=>a.status==='SUCCESS')}/>}
 {((tab==='quick'||tab==='preview')||(tab==='deep'||tab==='framework')&&deep)&&<details className="technical-record" open><summary>技术记录</summary>
 {(tab==='quick'||tab==='preview')&&<ReaderOverviewStatus item={item} pick={picks.some(p=>p.item._key===item._key)} recommendation={picks.find(p=>p.item._key===item._key)?.reason}/>}
 {(tab==='deep'||tab==='framework')&&deep?.reading_acceptance&&<ReadingStatus analysis={deep}/>}
 {(tab==='deep'||tab==='framework')&&deep&&<div className="technical-boundary">{deep.acceptance_layers&&<p>生成时契约记录：结构 {humanStatus(deep.acceptance_layers.structural)} · 证据 {humanStatus(deep.acceptance_layers.evidence)} · 契约 {humanStatus(deep.acceptance_layers.argument_contract)} · 语义 {humanStatus(deep.acceptance_layers.semantic)} · 产品 {humanStatus(deep.acceptance_layers.product)}</p>}{deep.operator_review&&<p>{humanMessage(deep.operator_review)}</p>}<p>{humanMessage(deep.boundary)||'原分析未单列证据边界。'}</p>{data?.analysis_diagnostics?.[deep.analysis_id]&&<p>{humanMessage(data.analysis_diagnostics[deep.analysis_id].summary)}</p>}{deep.evidence_corrections?.length>0&&<details><summary>引文校对记录</summary><p>原始模型输出保持不变，仅以原文逐字短引校对引用；主张和证据标签未改变，仍需读者核对。</p>{deep.evidence_corrections.map((c,i)=><p key={i}>原引文：{c.original_quote}<br/>校对后：{c.corrected_quote}</p>)}</details>}<small>{[deep.provider?humanProvider(deep.provider):'历史记录',humanModelName(deep.returned_model||deep.model),humanContract(deep.method_version||deep.prompt_version),humanStatus(deep.status),deep.generated_at&&('生成于 '+humanTimestamp(deep.generated_at))].filter(Boolean).join(' · ')}</small>{deep.evidence_repairs?.map((_,i)=><p key={i}>来源定位修正：已对齐至同一原文中的唯一逐字匹配段落。</p>)}</div>}
 {(tab==='deep'||tab==='framework')&&deep?.visual_input&&<p className="reader-context">{deep.visual_input.mode==='TEXT_AND_IMAGES'?`已识读 ${deep.visual_input.images.length} 张原文图片`:'仅文字分析 · 无可用图片'} · {deep.visual_input.disclosure}</p>}
 </details>}
 </section>);
 const SavedActions=({row,kind,long=false})=>{const id=kind==='framework'?row.framework_id:row.analysis.analysis_id,where='已保存';return <span className="saved-lifecycle">{row._archived?<button disabled={busy} onClick={()=>savedLifecycle(kind,id,'restore')}>{long?'恢复到'+where:'恢复'}</button>:<button disabled={busy} onClick={()=>savedLifecycle(kind,id,'archive')}>归档</button>}{removing===id?<span className="remove-confirm" role="group" aria-label="确认移除"><small>只从{where}移除这份保存；原始分析版本仍在来源 Reader，可重新保存，已导出的 Markdown 不受影响。</small><button disabled={busy} onClick={()=>savedLifecycle(kind,id,'remove')}>确认移除</button><button onClick={()=>setRemoving(null)}>取消</button></span>:<button disabled={busy} onClick={()=>setRemoving(id)}>{long?'从'+where+'移除…':'移除…'}</button>}</span>};
 const analysisControls=item&&!item._reader_summary&&(<>{!reviewVisible&&<><div className="analysis-toolbar">{deep?.thinking_task&&<p className="analysis-objective">当前分析：{deep.thinking_task.objective==='decision_focus'?'探索我的问题':'开放发现'}{deep.thinking_task.decision_context?.decision_question&&' · '+deep.thinking_task.decision_context.decision_question}</p>}{versionsHere.length>0&&tab!=='deep'&&<label>分析版本<select aria-label="Analysis version" value={deep?.analysis_id||''} onChange={e=>openVersion(versionsHere.find(a=>a.analysis_id===e.target.value))}>{versionsHere.map((a,i)=><option key={a.analysis_id} value={a.analysis_id}>{versionLabel(a)}{saved.some(s=>s.analysis.analysis_id===a.analysis_id)?' · 已保存':''} · v{i+1}</option>)}</select></label>}{deep&&<div className="save-tools">{tab!=='deep'&&<button disabled={busy||alreadySaved||['REJECTED','FAILED','READ_ONLY_NOT_ADOPTED'].includes(deep.status)} onClick={saveDeep}>{alreadySaved?'读透已保存':'保存读透'}</button>}{deep.status!=='REJECTED'&&deep.transferable_framework?.status==='PROPOSED'&&<button disabled={busy||!!savedFramework} onClick={saveFramework}>{savedFramework?'方法已收藏':'收藏这个方法'}</button>}{(tab==='framework'?savedFramework:alreadySaved)&&<button disabled={busy} onClick={()=>exportKnowledge(tab==='framework'?savedFramework?.framework_id:null)}>导出 Markdown</button>}{(()=>{const kind=tab==='framework'?'framework':'analysis',row=kind==='framework'?savedFramework:saved.find(s=>s.analysis.analysis_id===deep.analysis_id);if(!row)return null;const id=kind==='framework'?row.framework_id:row.analysis.analysis_id;return <SavedActions row={row} kind={kind} long/>})()}</div>}</div></>}</>);
 const collectionFilters=(<>{nav==='All Articles'&&<details className="filter-drawer" open={filterOpen} onToggle={e=>setFilterOpen(e.currentTarget.open)}><summary>筛选来源、日期与内容类型{onlyFavorites?' · 只看收藏':''}{sourceFilter!=='all'?' · '+sourceFilter:''}{archiveScope!=='all'?' · '+(archiveScope==='active'?'近期播客':'历史播客'):''}</summary><div className="studio-filters"><label className="favorite-filter"><input type="checkbox" checked={onlyFavorites} onChange={e=>{setOnlyFavorites(e.target.checked);setLibraryPage(0);setSearchPage(0)}}/>只看收藏</label><label>播客范围<select aria-label="Podcast archive scope" value={archiveScope} onChange={e=>setArchiveScope(e.target.value)}><option value="active">近期播客 · 21天</option><option value="archive">历史播客归档 / 日期待补</option><option value="all">全部历史与当前</option></select></label><select aria-label="Source filter" value={sourceFilter} onChange={e=>{setSourceFilter(e.target.value);setLibraryPage(0)}}><option value="all">全部来源</option>{sourceNames.map(s=><option key={s} value={s}>{s}</option>)}</select><select aria-label="Content type" value={type} onChange={e=>{setType(e.target.value);setLibraryCollection({all:'content',article:'articles',episode:'podcasts',book:'books'}[e.target.value]);setLibraryPage(0)}}><option value="all">全部类型</option><option value="article">文章</option><option value="episode">播客</option><option value="book">书</option></select><select aria-label="在网里的位置" value={netPos[0]||'all'} onChange={e=>{setNetPos(e.target.value==='all'?[]:[e.target.value]);setLibraryPage(0)}}><option value="all">全部位置</option>{NET_CLASSES.map(([id,label])=><option key={id} value={id}>{label}</option>)}</select><label>起日<input type="date" aria-label="Published from" value={dateFrom} onChange={e=>setDateFrom(e.target.value)}/></label><label>止日<input type="date" aria-label="Published to" value={dateTo} onChange={e=>setDateTo(e.target.value)}/></label><select aria-label="Priority filter" value={filter} onChange={e=>setFilter(e.target.value)}><option value="all">全部优先级</option>{['READ','SKIM','SKIP','UNKNOWN'].map(s=><option key={s} value={s}>{readableStatus(s)}</option>)}</select><button onClick={()=>{setSourceFilter('all');setType('all');setLibraryCollection('content');setDateFrom('');setDateTo('');setStatusFilter('all');setFilter('all');setArchiveScope('all');setNetPos([]);setOnlyFavorites(false);setLibraryPage(0)}}>重置筛选</button></div></details>}{dateFrom&&dateTo&&dateFrom>dateTo&&nav==='All Articles'&&<p role="alert">起日不能晚于止日。</p>}</>);
 const collectionHeader=isFavorites?<header className="collection-heading"><small>值得留下的，留下</small><h1>收藏</h1><p>你收藏的来源，系统永不删除</p></header>:(<header className="collection-heading"><small>{nav==='Daily Brief'?'注意力留给重要的事':'原始来源，有据可回'}</small><h1>{navLabel[nav==='My Insights'?'All Articles':nav]||nav}</h1><p>{nav==='Daily Brief'?'今天值得读、值得留意的新内容':nav==='My Insights'?'已收藏的读透与方法':'文章、播客与手动导入的书'}</p></header>);
 const favoriteTabs=<CollectionTabs label="Favorite collections" value={favType} onChange={v=>{readerClosed.current=false;setSelection(null);setFavType(v);setLibraryPage(0)}} items={[["all","全部",favTotals.all.toLocaleString('en-US')],["article","文章",favTotals.article.toLocaleString('en-US')],["episode","播客",favTotals.episode.toLocaleString('en-US')],["book","书",favTotals.book.toLocaleString('en-US')]]}/>;
 const libraryTabs=<CollectionTabs label="Library collections" value={libraryCollection} onChange={v=>{readerClosed.current=false;setSelection(null);setQuery('');setLibraryCollection(v);setType({content:'all',articles:'article',podcasts:'episode',books:'book'}[v]);setLibraryPage(0)}} items={[["content","全部",libraryTotal.toLocaleString('en-US')],["articles","文章",kindTotals.article.toLocaleString('en-US')],["podcasts","播客",kindTotals.episode.toLocaleString('en-US')],["books","书",kindTotals.book.toLocaleString('en-US')]]}/>;
 const connectionContexts=visibleFrameworks.map(row=>{const rels=(data?.framework_knowledge?.relationships||[]).filter(r=>r.binding_valid&&(r.a.id==='saved:'+row.framework_id||r.b.id==='saved:'+row.framework_id));return {row,stored:rels.length,recommended:rels.filter(r=>r.quality?.disposition==='RECOMMENDED'&&r.quality?.binding_valid).length}}).sort((a,b)=>b.stored-a.stored||a.row.framework.name.localeCompare(b.row.framework.name));
 const currentLibraryPage=Math.min(libraryPage,Math.max(0,Math.ceil(libraryRows.length/50)-1));
 const renderRows=rows=>rows.map(r=>r.book?bookCard(r.book):r.item?feedRow(r.item):
  <p className="favorite-unavailable" key={r.record.item}><FavoriteMark favorite={r.record}/>{r.record.title} · 来源暂不可用</p>);
 const pagedSources=<>{renderRows(libraryRows.slice(currentLibraryPage*50,(currentLibraryPage+1)*50))}
  <Pagination page={currentLibraryPage} total={libraryRows.length} size={50} onChange={setLibraryPage}/></>;
 const searchSlice=results?.slice(searchPage*25,(searchPage+1)*25);
 const searchSections=searchSlice&&[true,false].map(group=>{
  const rows=searchSlice.filter(r=>Boolean(r.favorite)===group),prefix=group?'收藏 · ':'';
  return <React.Fragment key={String(group)}>
   {resultGroup(rows.filter(r=>r.match_tier!=='related'),prefix+'直接命中')}
   {resultGroup(rows.filter(r=>r.match_tier==='related'),prefix+'相关概念')}
  </React.Fragment>;
 });
 const questionHits=query.trim()?(net2?.questions||[]).filter(q=>q.name.toLowerCase().includes(query.trim().toLowerCase()))
  .sort((a,b)=>Number(b.name.toLowerCase()===query.trim().toLowerCase())-Number(a.name.toLowerCase()===query.trim().toLowerCase())):[];
 const sourceList=isFavorites?(favoriteRows.length?(libraryRows.length?pagedSources:<p className="favorite-unavailable">收藏里没有匹配的。</p>):<p className="favorite-unavailable">还没有收藏。</p>):
  query.trim()?<div className="retrieval-results" aria-busy={searchBusy}>
   {searchError?<p role="alert">{searchError}</p>:results==null?<p role="status">正在检索已有内容…</p>:<>
    {searchSections}<Pagination page={searchPage} size={25} total={results.length} onChange={setSearchPage}/>
    {!results.length&&!questionHits.length&&<CollectionEmpty title="当前搜索与筛选无匹配" text={retained.length?'可以清除筛选或更换查询。':'还没有内容。'+noContentHint}/>}
   </>}
  </div>:<>
   {libraryCollection==='books'&&!favoriteFilter?<>{bookError?<p role="alert">{bookError}</p>:visibleBookEditions.map(bookCard)}</>:<>
    {libraryCollection==='content'&&bookError&&<p role="alert">{bookError}</p>}{pagedSources}
   </>}
   {!bookError&&libraryResultCount===0&&(libraryCollection==='books'&&!bookMaps.length?<CollectionEmpty title="还没有导入的书" text="在上方导入 EPUB 或 PDF，导入后即可按章节阅读。"/>:retained.length?<CollectionEmpty title="当前筛选无匹配" text="保留内容未删除；检查来源、类型和日期条件。"/>:<CollectionEmpty title="还没有内容" text={noContentHint}/>)}
  </>;
 const insightList=!reliable?<p role="alert">历史记录不完整，不能把当前状态解释为零项确认。</p>:confirmedItems.length?confirmedItems.map(x=>feedRow(x)):<CollectionEmpty title="没有用户确认的判断" text={`还没有你确认过的判断。已保存的 ${frameworks.length} 个 Framework 与 ${saved.length} 份读透不会自动进入此处。`}/>;
 function switchBriefCollection(value){readerClosed.current=false;setSelection(null);setDeep(null);setBriefCollection(value)}
 const completedDeep=(data?.daily_brief?.deep_completed_keys||[]).length;
 const focusBrief=data?.focus_brief&&focusRecord?{...data.focus_brief,record:data.focus_brief.records?.find(x=>x.selection_id===focusRecord)||data.focus_brief.record}:data?.focus_brief&&held?{...data.focus_brief,record:held,current:true}:data?.focus_brief;
 const focusList=focusBrief?.current===false?[]:focusRows(focusBrief).filter(row=>!retractedKeys.has(row.item_key));
 // 来源事实 / 内容局限 of the Focus entry live in the records fold of the 速览 (12-06 r3).
 const factsEntry=item&&(tab==='quick'||tab==='preview')?focusList.find(r=>r.item_key===item._key)||null:null;
 // Focus is the curated selection when this snapshot has one; the legacy rule ranking is only the fallback.
 const focusPicks=focusList.map(r=>({entry:r,item:all.find(i=>i._key===r.item_key)})).filter(x=>x.item).map(x=>({item:x.item,item_key:x.item._key,reason:learnFor(x.entry,x.item),focus:x.entry}));
 const curated=focusPicks.length?focusPicks:picks;
 // 有点意思: cards reload after a refresh finishes; a pick card shows its own line when it has a visible card.
 const ydsKind=k=>retained.find(i=>i._key===k)?.kind;
 const pickKeys=curated.map(p=>p.item._key).join('\n');
 useEffect(()=>{if(!pickKeys||nav!=='Daily Brief')return;let live=true;getJSON('/api/youdianyisi/cards?'+pickKeys.split('\n').map(k=>'key='+encodeURIComponent(k)).join('&')).then(o=>live&&setYdsCards(o.cards||{})).catch(()=>{});return()=>{live=false}},[pickKeys,ydsKey,nav]);
 // 网 (S2/S3): a card opens its source in the closest existing Reader tab ('source' 原文 · 'deep' · 'framework' · 'preview' 速览) and hands the Reader a
 // target to locate (net-locate.js readerTarget): the point's paragraph by its quote, the Deep Dive note of the answer's question, the solution card.
 // Opening never calls a model; everything located here is already stored.
 const pendingRecordOpen=useRef(null);
 function openNetSource(key,which,hook){
  // The net and the library load independently. A fast click is not evidence that its source is missing.
  if(hook?.target?.kind==='record_solution'&&!Array.isArray(data?.items)){pendingRecordOpen.current={key,which,hook};return}
  const x=retained.find(i=>i._key===key);
  if(!x||(x.kind==='book'&&!BOOK_B)){setError('这份来源目前不在资料库中，无法打开');return}
  setRailOpened(true);setError('');setFocus(false);
  if(x.kind==='book'){
   const pid=hook?.target?.paragraphId||null,pg=pid&&/^pg0*(\d+)-/.exec(pid);
   openBook(key,pid?{paragraph_id:pid,page:pg?+pg[1]:null}:null);
   if(which==='deep'||which==='preview')setTab(which);
  }else{
   setNav('All Articles');setLibraryCollection('content');setType('all');setQuery('');
   openItem(x,which==='source'&&x.kind==='episode'&&hasAdoptedTranscript(x)?'transcript':which||'preview');
  }
  setNetTarget(hook?.target?{...hook.target,at:Date.now()}:null);
  if(hook?.question)setSelection(sel=>({...sel,netReturn:hook.question}));
 }
 useEffect(()=>{
  const p=pendingRecordOpen.current;if(!p||!Array.isArray(data?.items))return;
  pendingRecordOpen.current=null;
  if(nav==='Questions')openNetSource(p.key,p.which,p.hook);
 },[data?.items,nav]);
 const openedSolutionHash=useRef(null);
 useEffect(()=>{
  function follow(){
   const h=location.hash;if(!h||openedSolutionHash.current===h)return;
   const u=new URLSearchParams(h.slice(1)),key=u.get('reading'),i=u.get('solution');
   if(!key||i===null||!/^\d+$/.test(i)||!retained.some(x=>x._key===key))return;
   openedSolutionHash.current=h;openNetSource(key,'deep',{target:{kind:'record_solution',key,index:Number(i),recordAt:u.get('at')||''}});
  }
  follow();window.addEventListener('hashchange',follow);return()=>window.removeEventListener('hashchange',follow);
 },[retained]);
 function returnToNet(){
  const dest=selection?.netReturn;
  if(!dest)return;
  // Old history entries have mid/tab/open; current entries also know the selected source.
  histNav.stage('net',dest.place||{selected:'q:'+dest.mid,tab:dest.tab,open:dest.open});
  go('Questions');
 }
 // Reader -> 网: a question chip (速览 strip) or tag (Deep Dive) opens 网 with that question selected on its 实例 tab.
 function openNet(mid,uid){const sel=typeof uid==='string'&&uid?'d:'+uid:'q:'+mid;try{sessionStorage.setItem('yds-net-v2',JSON.stringify({depth:'deep',selected:sel}))}catch{}histNav.stage('net',{selected:sel,tab:'inst'});go('Questions')} // uid = one point of the question (the book page's chapter chips)
 const itemsByKey=useMemo(()=>new Map(retained.map(x=>[x._key,x])),[retained]);
 const netCover=useCallback(key=>{const x=itemsByKey.get(key);return {url:x?._channel_logo||itemCover(x)||null,pending:pendingPresentation(x)}},[itemsByKey]);
 function openYdsSource(key){const x=retained.find(i=>i._key===key);if(!x||x.kind==='book'){setError('这份来源目前不在资料库中，无法打开');return}setError('');setNav(n=>n==='Daily Brief'?n:'All Articles');setLibraryCollection('content');setType('all');setQuery('');openItem(x,'preview')}
 function openYdsDeep(key){const x=retained.find(i=>i._key===key);if(!x||x.kind==='book'){setError('这份来源目前不在资料库中，无法打开');return}setError('');openItem(x,'deep')} // opens the Deep Dive tab only; starting one stays a separate, explicit step
 const briefTabs=<CollectionTabs label="Daily Brief collections" value={briefCollection} onChange={switchBriefCollection} items={[["picks",BRIEF_TAB_LABEL.picks,curated.length],["recent",BRIEF_TAB_LABEL.recent,recentItems.length]]}/>;
 // 精选 never pads with completed research or history; the shortfall is stated instead.
 const picksNote=!focusPicks.length&&picks.length<4&&(picks.length||completedDeep)?<p className="collection-note">{picks.length?`今天只有 ${picks.length} 条新的研究机会。`:'今天没有新的研究机会。'}{completedDeep?`已完成 Deep 分析的 ${completedDeep} 条不再重复推荐，仍在「最近发布」与资料库。`:'不使用历史推荐补位。'}</p>:null;
 // Both Daily Brief collections share one list structure; selection rules live in the same secondary disclosure.
 const briefAbout=<details className="collection-secondary"><summary>关于这个列表</summary>{briefCollection==='recent'?<p>文章发布 48 小时内、播客 21 天内的全部新来源，按发布时间排列，不经筛选。</p>:<><p>{focusPicks.length?`从同一时间窗口（文章 48 小时、播客 21 天）的已发布快照中挑选 ${focusPicks.length} 条：AI 判断质量与研究关联，入选、上限与救回由程序执行。`:'从同一时间窗口（文章 48 小时、播客 21 天）中挑选最多四条新的研究机会，由规则与 AI 草稿排序。'}已完成读透的内容不再重复推荐。选择依据见设置 → 数据 → 推荐依据。</p>{archivePicks.length>0&&<><h3>历史推荐 · 非今日精选</h3>{archivePicks.slice(0,4).map(p=>feedRow(p.item,p))}</>}</>}</details>;
 // 12-12 (user): search on 今日 stays on 今日 — it filters both 精选 and 最近发布 by title, source and the AI 速览 text; one link
 // carries the same words to the whole 资料库. 网 already searches in place; 设置 still hands the query to 资料库.
 const todayQ=nav==='Daily Brief'?query.trim().toLowerCase():'';
 const todayHay=x=>[x.title,x.source?.name,x._quick?.quick_insight,x._quick?.reason,x._screening?.quick_insight,x._screening?.source_evidence].filter(v=>typeof v==='string').join(' ').toLowerCase();
 const todayRows=todayQ?(()=>{const seen=new Set(),out=[];for(const [x,p] of [...curated.map(p=>[p.item,p]),...recentItems.map(x=>[x,null])]){if(!x||seen.has(x._key))continue;seen.add(x._key);if(todayQ.split(/\s+/).every(w=>todayHay(x).includes(w)))out.push([x,p])}return out})():null;
 const toLibrary=<p className="today-search-more"><button className="text-button" onClick={()=>{clearBookReference();setNav('All Articles');setLibraryCollection('content');setType('all')}}>在资料库里搜索全部「{query.trim()}」 →</button></p>;
// 12-19 (user): the first-run cost note sits in the empty 今日 card, not squeezed between search and 更新今日.
 const firstUpdateNote=nav==='Daily Brief'&&data?.refresh&&!data.refresh.brief?firstUpdateCostNote(settings):'';
 const briefList=todayRows?<>{todayRows.length?todayRows.map(([x,p])=>feedRow(x,p||undefined)):questionHits.length?null:<CollectionEmpty title="今日里没有匹配" text="精选与最近发布里都没有这些字；可以到资料库里搜索全部。"/>}{toLibrary}</>:briefCollection==='recent'?<>{recentItems.length?recentItems.map(x=>feedRow(x)):retained.length?<CollectionEmpty title="近期没有新发布" text="文章48小时、播客21天内没有新来源；已有内容保留在资料库。"/>:<CollectionEmpty title="还没有内容" text={firstUpdateNote?noContentHint+firstUpdateNote:noContentHint}/>}{briefAbout}</>:<><FocusStatus fb={focusBrief} csrf={data?.csrf} onGenerated={()=>refresh()} running={Boolean(data?.refresh?.running)} hasPicks={focusPicks.length>0} hasFallback={curated.length>0}/>{curated.map(p=>feedRow(p.item,p))}{picksNote}{!curated.length&&!completedDeep&&(retained.length?<CollectionEmpty title="今天没有新的精选" text="时间窗口内没有符合条件的新内容；不使用历史推荐补位。已有内容保留在资料库。"/>:<CollectionEmpty title="还没有内容" text={firstUpdateNote?noContentHint+firstUpdateNote:noContentHint}/>)}{briefAbout}</>;
 const filterLabel=(pos,from,to,order)=>'筛选：'+[pos.length?NET_CLASSES.find(c=>c[0]===pos[0])?.[1]:'',from||to?mdLabel(from||to)+((to&&to!==from)?'–'+mdLabel(to):''):''].filter(Boolean).join(' · ')+' · '+order;

 const collectionView=<section className="collection-panel intelligence-feed" aria-label="Content collection" aria-busy={!data}>{collectionHeader}{!data?(error?<p role="alert">{error}</p>:<LoadingSkeleton kind="list" label="正在读取本地资料库…"/>):<>{nav==='All Articles'&&<div className="vz-top">{libraryTabs}{libraryCollection==='books'?<BookImport csrf={data.csrf} open={!bookMaps.length} onImported={async()=>{await loadBooks();await refresh()}}/>:<div className="vz-figs"><PublishBars items={kindItems} from={dateFrom} to={dateTo} onRange={(a,b)=>{setDateFrom(a);setDateTo(b);setLibraryPage(0)}}/><PositionBar items={kindItems} net2={net2} value={netPos} onChange={v=>{setNetPos(v);setLibraryPage(0)}} total={type==='all'?libraryTotal:kindItems.length} word={type==='episode'?'集':'篇'}/></div>}</div>}{isFavorites&&<div className="vz-top">{favoriteTabs}<div className="vz-figs"><PublishBars items={favKindRecords} countFn={favoriteDayCounts} from={favFrom} to={favTo} onRange={(a,b)=>{setFavFrom(a);setFavTo(b);setLibraryPage(0)}} label="收藏时间 · 近 35 天" ariaLabel="近 35 天每天的收藏数；拖动选择日期范围筛选列表"/><PositionBar items={favPosItems} net2={net2} value={favPos} onChange={v=>{setFavPos(v);setLibraryPage(0)}} total={favKindRows.length} word={favType==='episode'?'集':favType==='book'?'本':'篇'}/></div></div>}{nav==='Daily Brief'&&<TodayBand tabs={briefTabs} reloadKey={ydsKey} onNet={openNet} onRead={openYdsDeep} onOpenSource={openYdsSource} favorites={favorites} sourceFailures={sourceFailCount} onOpenSettingsData={()=>{setSettingsPanel('data');go('Settings')}} running={Boolean(data?.refresh?.running)}/>}{collectionFilters}<div className="collection-result"><span>{query?'检索结果':nav==='Daily Brief'?(briefCollection==='recent'?'按发布时间':'按推荐顺序'):isFavorites?((favPos.length||favFrom||favTo)?filterLabel(favPos,favFrom,favTo,'按收藏时间'):'按收藏时间'):nav==='All Articles'&&(netPos.length||dateFrom||dateTo)?(netPos[0]==='pool'&&!dateFrom&&!dateTo?<>{'筛选：只在池里'} · <button className="text-button" onClick={()=>{setNetPos([]);setLibraryPage(0)}}>清除</button></>:filterLabel(netPos,dateFrom,dateTo,'按发布时间')):'当前集合'}</span><span>{nav==='All Articles'&&query.trim()?(results?results.length+questionHits.length:'…'):nav==='Daily Brief'?(todayRows?todayRows.length+questionHits.length:briefCollection==='recent'?recentItems.length:curated.length):nav==='My Insights'?confirmedItems.length:libraryResultCount+questionHits.length} 条</span></div><div className={'collection-list'+(arriveFade.current?' pi-fade-in':'')}>{questionHits.map(q=><button type="button" className="collection-card feed-row" key={q.mid} onClick={()=>openNet(q.mid)}><span className="vz-li-main"><small className="vz-li-meta">网 · 问题</small><span className="vz-li-title">{q.name}</span></span></button>)}{nav==='Daily Brief'?briefList:nav==='My Insights'?<>{insightList}{Array.isArray(insightList)&&!insightList.length&&<CollectionEmpty title="当前知识检索无匹配" text="已收藏的记录完整保留；请更换查询。"/>}</>:sourceList}</div></>}</section>;
 // ?pi_layout=ladder: a source with a generated ladder shows it on Connections (a book only in whole-book scope).
 const ladderKey=(LADDER||ATLAS)&&item&&!frameworkRow?(item.kind==='book'?(BOOK_B&&activeBook&&bookScope!==item._key?'book:'+activeBook.edition_sha256:null):item._key):null;
 const trioValue=LADDER&&ladders&&!atlas?{chips:trioChips(ladders.ladders),onNode:openTrioNode}:null;
 const ladder=ladderKey&&ladders?.ladders?.[ladderKey],atlasLadder=ladderKey&&atlas?.ladders?.[ladderKey];
 const atlasAnswers=atlasLadder&&<AtlasAnswers atlas={atlas} ladder={atlasLadder} onMap={openMapNode} onOpenSource={openLadderSource}/>;
 const trialRecord=ladderKey&&trial?.records?.[ladderKey];
 const v3Up=new Set((trialRecord?.up||[]).map(n=>n.qid)),mapUp=new Set((atlasLadder?.up||[]).map(n=>n.qid));
 const prod=!!trialRecord?.production;
 const recordRegenNode=trialRecord&&recordable?<div className="record-regenerate"><button type="button" disabled={!!recordBusy} onClick={()=>{if(window.confirm('重新生成会再调用一次模型（约 3 分钟），并替换这份阅读记录。继续？'))generateRecord({regenerate:true,focus:decisionQuestion})}}>重新生成阅读记录</button>{recordBusy===item._key&&<small role="status">{RECORD_WAIT}</small>}{recordError&&<small role="alert">{recordError}</small>}</div>:null;
 const deepTop=trialRecord?<><DeepNotes trial={prod?{questions:trialRecord.questions}:trial} record={trialRecord} onSolution={prod&&trialRecord.solutions?.length?openSolution:null} netTagsFor={net2?deepTags(net2,item._key):null} onNet={net2?openNet:null} onMap={atlasLadder?qid=>(prod||mapUp.has(qid))&&(()=>openMapNode((v3Up.has(qid)?'U:':'D:')+qid)):null}/>{atlasAnswers&&!prod&&<details className="deep-notes-legacy"><summary>11-15 问题地图里的逐题回答（另一次生成，与问题地图页签同一份记录）</summary>{atlasAnswers}</details>}</>:atlasAnswers;
 const dutouNew=mergedRead&&tab==='deep'&&usableRecord(trialRecord)&&!reviewVisible;
 const tagsForItem=useMemo(()=>net2&&item?deepTags(net2,item._key):null,[net2,item?._key]);
 useEffect(()=>{if(tab!=='source'&&tab!=='transcript'){setLook(null);setPtFocus(null)}},[tab]);
 function lookInOriginal(t){setTab(item?.kind==='episode'?'transcript':'source');setLook({...t,at:Date.now()})}
 // ③ / ⑤ start card wording, from what is actually known: the source type, the transcript and whether a question is filled in.
 const startCopy=(x,q)=>x.kind==='episode'?{heading:'转录已完成，可以读透',lead:'机器转录（未经听校）'+(x.podcast?.duration?'· '+x.podcast.duration:'')+'。读透读的是转录全文。'}:x.kind==='book'?{}:{heading:q.trim()?'带着这个问题读透':'读透这一篇'};
 const legacyFor=tab=>{const legacy=reviewVisible?<ResearchReview key={item._revision} item={item}/>:deep?<>{tab==='deep'&&<DeepDiveBar deep={deep} versions={versionsHere} savedRow={saved.find(s=>s.analysis.analysis_id===deep.analysis_id)} busy={busy} onSave={saveDeep} onRestore={()=>savedLifecycle('analysis',deep.analysis_id,'restore')} onSelect={openVersion}>{reanalyze}</DeepDiveBar>}{deep.visual_observations?.length>0&&<section className="visual-reading">{deep.visual_observations?.length>0&&<details><summary>模型的视觉观察 · 与文字依据分开</summary>{deep.visual_observations.map((v,i)=><article key={i}><b>原文配图 {i+1}</b><p>{v.observation}</p><small>局限：{humanMessage(v.limit)}</small></article>)}</details>}</section>}<div id="analysis-reading">{deep.status==='REJECTED'?<p>{deep.text}</p>:tab==='framework'?<div id="framework-candidate">{arrival&&arrival.to===(frameworkRow?'saved:'+frameworkRow.framework_id:'method:'+deep.analysis_id+':'+selection?.methodId)&&<p className="relation-arrival" role="status"><span>经由关联到达 · {arrival.sentence} · AI 推断关系</span><button onClick={()=>openKnowledgeNode(arrival.from)}>← 返回「{arrival.from.name}」</button></p>}<ApplyKnowledge key={selection?.frameworkId||selection?.methodId||item._key} csrf={data.csrf} emptyHint={deep?.schema_version==='deep-reader-v2'?'Deep v2 的来源方法需要先保存，才能打包到你的问题上。':''} onExplore={all.some(x=>x._key===item._key)?exploreQuestion:null} nodes={(data.framework_knowledge?.nodes||[]).filter(n=>n.item===item._key&&n.kind!=='BOOK_CHAPTER'&&(!frameworkRow||n.saved_framework_id===frameworkRow.framework_id)&&(!selection?.methodId||n.method_id===selection.methodId))}/>{selection?.methodId&&<button onClick={()=>setSelection({...selection,methodId:null})}>查看本篇全部方法</button>}{isShared(deep)?<SharedIntelligence analysis={deep} item={item} methodsOnly renderLinkEntry={m=>frameworkLinkEntry('method:'+deep.analysis_id+':'+m.id)} renderLinks={m=>frameworkLinks('method:'+deep.analysis_id+':'+m.id)} onSave={saveFramework} saved={frameworks.filter(f=>f.parent_analysis_id===deep.analysis_id).map(f=>f.framework.id)} testArtifacts={Object.fromEntries(frameworks.filter(f=>f.parent_analysis_id===deep.analysis_id&&f._test_artifact).map(f=>[f.framework.id||'framework',f._test_artifact]))} onlyId={frameworkRow?.framework.id||selection?.methodId} arrivedId={arrival?.to==='method:'+deep.analysis_id+':'+selection?.methodId?selection.methodId:null}/>:deep.schema_version==='editorial-deep-v1'?<EditorialDeep analysis={deep} item={item} methodsOnly/>:deep.schema_version==='deep-reader-v2'&&!frameworkRow?<V2Methods analysis={deep} item={item} Atom={Atomic} FrameworkPresentation={FrameworkPresentation} onSave={saveFramework} saved={frameworks.filter(f=>f.parent_analysis_id===deep.analysis_id).map(f=>f.framework.id||'framework')} testArtifacts={Object.fromEntries(frameworks.filter(f=>f.parent_analysis_id===deep.analysis_id&&f._test_artifact).map(f=>[f.framework.id||'framework',f._test_artifact]))}/>:deep.schema_version==='deep-intelligence-v2'&&!frameworkRow?<MethodCandidates methods={deep.method_candidates} item={item} Atom={Atomic} onSave={saveFramework} saved={frameworks.filter(f=>f.parent_analysis_id===deep.analysis_id).map(f=>f.framework.id)}/>:<><FrameworkPresentation saved={!!frameworkRow} testArtifact={frameworkRow?._test_artifact} framework={frameworkRow?.framework||deep.transferable_framework} item={item} linkEntry={frameworkLinkEntry('saved:'+(frameworkRow?.framework_id||frameworks.find(f=>f.parent_analysis_id===deep.analysis_id)?.framework_id),{open:savedLinksOpen,onToggle:()=>setSavedLinksOpen(v=>!v)})}/>{savedLinksOpen&&frameworkLinks('saved:'+(frameworkRow?.framework_id||frameworks.find(f=>f.parent_analysis_id===deep.analysis_id)?.framework_id))}</>}<button onClick={()=>setTab('deep')}>核对支撑论证与来源 →</button></div>:<ReasoningReading analysis={deep} item={item} highlight={highlight}/>}</div>{SHOW_READING_RATING&&data?.candidate&&deep.status!=='REJECTED'&&<div className="reading-feedback" aria-label="Optional reading feedback"><span>这份分析如何？（可选）</span>{[['useful','有用'],['confusing','难理解'],['substantive_error','实质错误']].map(([v,t])=><button key={v} disabled={busy} onClick={()=>readingFeedback(v)}>{t}</button>)}</div>}</>:<div className="reader-empty">{(()=>{const entry=deepEntry({item,deep,versions,transcription:transcriptionState(item,null)});if(entry==='OPEN_EXISTING')return <DeepPanel episode={item.kind==='book'?'book':item.kind==='episode'} versions={versions} onSelect={openVersion}>{data?.candidate&&deepRunForm()}</DeepPanel>;if(entry==='TRANSCRIBE_FIRST')return <PodcastDeepGate key={item._key+item._revision} item={item} jobs={data?.podcast_jobs||[]} csrf={data?.operational?data.csrf:null}/>;if(!data?.candidate||item._reader_summary)return <><h2>还没有已生成的读透</h2><p>可以先阅读来源。打开页面不会自动调用模型。</p></>;return <DeepPanel episode={item.kind==='book'?'book':item.kind==='episode'} {...startCopy(item,decisionQuestion)}>{deepRunForm()}</DeepPanel>})()}</div>;return !deep&&trialRecord&&!reviewVisible&&(tab==='deep'||prod&&tab==='framework')?null:tab==='deep'&&trialRecord&&deep&&!reviewVisible?<details className="deep-legacy" open={legacyOpen} onToggle={e=>setLegacyOpen(e.currentTarget.open)}><summary>旧版读透 · 单独生成 · 展开对照</summary>{legacy}</details>:legacy};
 const pruned=prunedReader(item);
 const sourceReader=item?(<aside className={'workspace-reader context-reader'+(arriveFade.current?' pi-fade-in':'')} aria-label="Reading panel" aria-busy={!!item._reader_summary}><WorkspaceReaderHeader title={frameworkRow?frameworkRow.framework.name:BOOK_B&&activeBook&&item.kind==='book'&&(NB||['deep','framework'].includes(tab)||tab==='connections'&&bookScope!==item._key)?activeBook.title:displayTitle(item._article_reading?.display_title||item.title,item.source.name)} item={item} favorite={!savedRow&&!frameworkRow&&{record:targetFavorite,book:!!targetBookKey,
  disabled:favoritePending||targetRetracted||!reliable||readOnlyFavorite,
  reason:targetRetracted?'已退回，先撤销退回再收藏。':readOnlyFavorite?'测试模式无法更改正式收藏。':undefined,
  onToggle:()=>changeFavorite(favoriteKey,targetFavorite?'remove':'add')}} label={frameworkRow?(frameworkRow._test_artifact?'已收藏的方法 · Agent 测试写入 · 非你的收藏':'已收藏的方法'):savedRow?'已收藏的读透':item.kind==='book'?'书':item.kind==='episode'?'播客':'文章'} page={selection?.netReturn?`← 回到「${selection.netReturn.name}」`:navLabel[nav]||nav} onBack={selection?.netReturn?returnToNet:()=>go(nav)} onFocus={()=>setFocus(!focus)} focused={focus} onClose={()=>{if(selection?.netReturn){returnToNet();return}readerClosed.current=true;setSelection(null);setFocus(false)}}>
 {(()=>{const tabs=<nav className="reader-tabs reading-tabs" role="tablist" aria-label="阅读内容导航">{activeReaderTabs.map(([v,n])=><button key={v} role="tab" aria-selected={tab===v||(['preview','quick'].includes(tab)&&v==='preview')} onClick={()=>{if(v==='skeleton'){openBookEdition(item.book.edition_sha256);return}setTab(v);setAnchor(null);if(NB&&v==='preview')setBookTick(x=>x+1)}}>{n}</button>)}{!retracted&&!savedRow&&!frameworkRow&&!(NB&&tab==='source'&&item.book?.format==='pdf')&&<ReaderDots net2={net2} itemKey={NB&&['preview','quick'].includes(tab)?previewBookChapter?.item||item._key:item._key}/>}</nav>;
  return NB?<div className="bk-tabrow">{tabs}<BookBand rows={bookRows} current={tab==='preview'||tab==='quick'?(ovSel||bookRows?.find(r=>r.body)?.item||item._key):item._key} onOpen={r=>{if(tab==='preview'||tab==='quick'){if(r.body){setOvSel(r.item);setOvSeq(x=>x+1)}return}if(r.item===item._key)return;const x=retained.find(i=>i._key===r.item);if(x)openItem(x,tab)}}/></div>:tabs})()}
 {graphReturn&&tab!=='connections'&&<p className="graph-return" role="status"><span>从关联图打开的来源</span><button onClick={returnToGraph}>← 返回「{graphReturn.title}」{graphReturn.question?'':'的关联图'}</button><button className="text-button" onClick={()=>setGraphReturn(null)}>关闭</button></p>}
 </WorkspaceReaderHeader><ReaderFrame identity={[item._key,item._revision,tab,deep?.analysis_id,selection?.frameworkId,selection?.methodId,item._reader_summary].join(':')} sections={tab!=='connections'&&!!(savedRow||frameworkRow)} aside={item.kind==='book'&&activeBook&&BOOK_B?null:item.kind==='book'&&activeBook?<nav className="book-chapter-nav" aria-label="Book chapters"><small>本书章节</small><h3>{activeBook.title}</h3>{bookReadingChapters(activeBook).map(c=><button key={c.item} aria-current={c.item===item._key?'page':undefined} onClick={()=>openBook(c.item)} disabled={c.available===false}>{c.title}</button>)}</nav>:null}><div className={'reader-primary'+(item.kind!=='book'&&['preview','quick','source','transcript','deep'].includes(tab)?' rv-primary':'')}>{pruned?<section className="reader-document" aria-label="保留内容">
 {pruned.summary&&<>{item.retention.quick_from_previous_text&&<p className="reader-context">速览基于旧版原文</p>}<p className="quick-paragraph">{pruned.summary}</p></>}
 <p className="reader-context" role="status">{pruned.note}{' '}<OriginalLink url={pruned.url}/></p>
 {(tab==='preview'||tab==='quick')&&<InterestFeedback key={item._key} value={interest} onChoose={v=>action('feedback',null,v)} disabled={busy||!reliable} retraction={retracted?<span className="retract-reader-mark"><span>已退回</span><button disabled={retractionProps.disabled} onClick={retractionProps.onUndo}>撤销退回</button></span>:<RetractSource {...retractionProps}/>}/>}
 </section>:<><div className="persistent-podcast-source" hidden={tab!=='source'||item.kind!=='episode'}>{item.kind==='episode'&&<PodcastPublisher key={item._key+item._revision} item={item} seekRequest={podcastSeek} wrapDescription={atlasLadder?(hasShowNotesQuotes(atlasLadder)?d=><SourceNotes atlas={atlas} ladder={atlasLadder} open={notesOpen&&tab==='source'} onToggle={setNotesOpen} onOpenMap={openNotesMap} focus={null} shown>{d}</SourceNotes>:d=><><NotesHint onOpenMap={openNotesMap} pointer={hasAdoptedTranscript(item)?()=>{setTab('transcript');setNotesOpen(true)}:null}/>{d}</>):null}><ReaderLimit item={item} tab="source" jobs={data?.podcast_jobs||[]}/></PodcastPublisher>}</div>{!(tab==='source'&&item.kind==='episode')&&!(tab==='deep'&&item.kind==='episode'&&!deep&&!trialRecord)&&<ReaderLimit item={item} tab={tab} jobs={data?.podcast_jobs||[]} ladder={!!(ladder||atlasLadder)}/>}
 {item._reader_summary&&!['quick','preview'].includes(tab)?(readerError?<p role="alert">{readerError}</p>:<LoadingSkeleton kind="reader" label={item.kind==='book'?'正在读取章节…':'正在读取这份内容与保留分析…'}/>):NB&&tab==='deep'?<BookDutouNew key={item._key} book={activeBook} rows={bookRows} current={item._key} item={item} skeleton={bookSkel} record={trial?.records?.[item._key]||null} net2={net2} tagsFor={tagsForItem} csrf={data.csrf} onLocate={t=>{setBookTarget(t);setTab('source')}} onNet={openNet} onDone={()=>{setTrial(null);setBookTick(x=>x+1);reloadBookSkel()}}/>:NB&&(tab==='preview'||tab==='quick')?<BookOverviewNew book={activeBook} rows={bookRows} skeleton={bookSkel} reloadSkeleton={reloadBookSkel} net2={net2} csrf={data.csrf} sel={ovSel} scrollSeq={ovSeq} onSelect={setOvSel} onOpenChapter={r=>{const x=retained.find(i=>i._key===r.item);if(x)openItem(x,'deep')}} onOpenSource={r=>{const x=retained.find(i=>i._key===r.item);if(x)openItem(x,'source')}} onOpenNet={openNet}/>:NB&&tab==='source'?<BookSource toolbarExtra={!retracted&&!savedRow&&!frameworkRow&&item.book?.format==='pdf'?<ReaderDots net2={net2} itemKey={item._key}/>:null} key={item._key+':'+item._revision} book={activeBook} rows={bookRows} current={item._key} item={item} record={trial?.records?.[item._key]||null} net2={net2} csrf={data.csrf} target={bookTarget} onNavigate={openBook} onOverview={()=>openBookEdition(item.book.edition_sha256)} renderLinks={()=>frameworkLinks('chapter:'+item.id)} assessment={null}/>:bookMerged&&activeBook&&tab==='deep'?<><BookDutou key={activeBook.edition_sha256+':'+item._key} book={activeBook} items={retained} saved={saved} assessments={data.framework_knowledge?.assessments||[]} current={item._key}
 legacyDeep={<BookDeepB key={activeBook.edition_sha256} book={activeBook} items={retained} saved={saved} assessments={data.framework_knowledge?.assessments||[]} current={item._key} renderAnalysis={(a,i)=><ReasoningReading analysis={a} item={i} highlight=""/>}/>}
 legacyMethods={<BookFrameworksB book={activeBook} items={retained} saved={saved} assessments={data.framework_knowledge?.assessments||[]} savedFrameworks={frameworks} current={item._key} renderMethods={(a,i)=>isShared(a)?<SharedIntelligence analysis={a} item={i} methodsOnly nested saved={frameworks.filter(f=>f.parent_analysis_id===a.analysis_id&&!f._archived).map(f=>f.framework.id)}/>:null} onDeep={()=>setTab('deep')}/>}/>{deepTop&&<details className="deep-legacy rv-legacy"><summary>对照试生成的逐题回答（未采用）· 展开对照</summary>{deepTop}</details>}</>:item.kind==='book'&&BOOK_B&&activeBook&&tab==='deep'?<>{deepTop}{deepTop&&!trialRecord&&<h2 className="atlas-legacy-head">各章单独生成的读透（旧版）</h2>}{(legacy=>trialRecord?<details className="deep-legacy" open={legacyOpen} onToggle={e=>setLegacyOpen(e.currentTarget.open)}><summary>各章单独生成的读透（旧版）· 展开对照</summary>{legacy}</details>:legacy)(<BookDeepB key={activeBook.edition_sha256} book={activeBook} items={retained} saved={saved} assessments={data.framework_knowledge?.assessments||[]} current={item._key} renderAnalysis={(a,i)=><ReasoningReading analysis={a} item={i} highlight=""/>}/>)}</>:item.kind==='book'&&BOOK_B&&activeBook&&tab==='framework'&&!frameworkRow?<>{atlasLadder&&<p className="trio-note">这些方法来自单独生成的旧流程，与问题地图和「这篇的回答」不共用数据；它们的去留留待问题页（第三阶段）决定。</p>}<BookFrameworksB book={activeBook} items={retained} saved={saved} assessments={data.framework_knowledge?.assessments||[]} savedFrameworks={frameworks} current={item._key} renderMethods={(a,i)=>isShared(a)?<SharedIntelligence analysis={a} item={i} methodsOnly nested saved={frameworks.filter(f=>f.parent_analysis_id===a.analysis_id&&!f._archived).map(f=>f.framework.id)}/>:null} onDeep={()=>setTab('deep')}/></>:item.kind==='book'&&!['deep','framework','connections'].includes(tab)?(<>{atlasLadder&&<NotesHint onOpenMap={openNotesMap}/>}<BookChapter view="source" onView={setTab} item={item} csrf={data.csrf} book={bookMaps.find(b=>b.edition_sha256===item.book.edition_sha256)} onNavigate={openBook} onOverview={()=>openBookEdition(item.book.edition_sha256)} target={bookTarget} assessment={data.framework_knowledge?.assessments?.find(a=>a.framework.id==='chapter:'+item.id)} renderLinks={()=>frameworkLinks('chapter:'+item.id)}/></>):tab==='connections'&&atlasLadder?<div className="reader-document relation-reading">{atlasLadder?<AtlasView key={atlasLadder.slug} atlas={atlas} ladder={atlasLadder} graph={mechGraph} csrf={data.csrf} onAtlas={setAtlas} onOpenSource={openLadderSource} onError={setError} onAnswers={prod?(qid=>qid?openDeepNote(qid):setTab('deep')):openAnswers} onLocate={locateInOriginal} onDeep={trialRecord?qid=>(prod||v3Up.has(qid))&&(()=>openDeepNote(qid)):null} onMoves={prod&&trialRecord.moves?.length?openMoves:null} onSolution={prod&&trialRecord.solutions?.length?openSolution:null} focus={ladderFocus} onFocusDone={()=>setLadderFocus(null)}/>:<p role="status">这一项没有可显示的问题地图。</p>}</div>: (tab==='quick'||tab==='preview')?<InterestProvider itemKey={retracted||netRetractionPending?null:item._key} reloadKey={ydsKey}><ReadingOverview track={!retracted&&<WhereTrack item={item} net2={net2}/>} item={item} hasFocusQuestions={hasFocusQuestions} onOpenQuestion={mergedRead?openResearchQuestion:null} feedback={item.kind!=='book'&&<InterestFeedback key={item._key} value={interest} onChoose={v=>action('feedback',null,v)} disabled={busy||!reliable} retraction={retracted?<span className="retract-reader-mark"><span>已退回</span><button disabled={retractionProps.disabled} onClick={retractionProps.onUndo}>撤销退回</button></span>:<RetractSource {...retractionProps}/>}/>} netStrip={null} interest={!retracted&&<PointsDoc item={item} net2={net2} onOpenSource={openYdsSource} onNet={openNet} onLocate={item.kind!=='episode'||hasAdoptedTranscript(item)?p=>setNetTarget({kind:'point',key:item._key,quote:p.quote,n:p.n,at:Date.now()}):null}/>} focus={focusList.find(r=>r.item_key===item._key)||null} focusRecord={focusBrief?.record||null} pick={curated.some(p=>p.item._key===item._key)} recommendation={picks.find(p=>p.item._key===item._key)?.reason} onSource={()=>setTab('source')} onDeep={()=>setTab('deep')} pending={pendingPreview.get(item._key)||null}/></InterestProvider>:tab==='transcript'&&hasAdoptedTranscript(item)?<div className="original-reader">{mergedRead?<><InterestProvider itemKey={retracted||netRetractionPending?null:item._key} reloadKey={ydsKey}><EpisodeTimeline item={item} net2={net2} record={usableRecord(trialRecord)?trialRecord:null}/><SpeakerLegend item={item}/><OriginalLayers item={item} net2={net2} record={usableRecord(trialRecord)?trialRecord:null} look={look} focusReq={ptFocus} onLookDone={()=>{}}><PodcastTranscript key={item._key+item._revision} item={item} showAll targetSegment={anchor?.startsWith('transcript-')?anchor.slice(11):null} onSeek={ms=>{setPodcastSeek({item:item._key,ms,request:Date.now()});setTab('source');requestAnimationFrame(()=>document.querySelector('.reading-scroll')?.scrollTo(0,0))}}/></OriginalLayers></InterestProvider></>:<><SpeakerLegend item={item}/>{atlasLadder?<SourceNotes atlas={atlas} ladder={atlasLadder} open={notesOpen} onToggle={setNotesOpen} onOpenMap={openNotesMap} focus={notesFocus}><PodcastTranscript key={item._key+item._revision} item={item} showAll={notesOpen&&!!atlasLadder} targetSegment={anchor?.startsWith('transcript-')?anchor.slice(11):null} onSeek={ms=>{setPodcastSeek({item:item._key,ms,request:Date.now()});setTab('source');requestAnimationFrame(()=>document.querySelector('.reading-scroll')?.scrollTo(0,0))}}/></SourceNotes>:<PodcastTranscript key={item._key+item._revision} item={item} showAll={notesOpen&&!!atlasLadder} targetSegment={anchor?.startsWith('transcript-')?anchor.slice(11):null} onSeek={ms=>{setPodcastSeek({item:item._key,ms,request:Date.now()});setTab('source');requestAnimationFrame(()=>document.querySelector('.reading-scroll')?.scrollTo(0,0))}}/>}</>}</div>:tab==='source'?<div className="original-reader">{item.kind==='episode'?null:mergedRead?<InterestProvider itemKey={retracted||netRetractionPending?null:item._key} reloadKey={ydsKey}><OriginalLayers item={item} net2={net2} record={usableRecord(trialRecord)?trialRecord:null} look={look} focusReq={ptFocus}><Reader item={item} events={events} onFeedback={text=>action('feedback',null,text)} busy={busy} highlight={highlight} processing={data?.operational?{jobs:data.podcast_jobs,csrf:data.csrf}:null} targetSegment={anchor?.startsWith('transcript-')?anchor.slice(11):null}/></OriginalLayers></InterestProvider>:atlasLadder?<SourceNotes atlas={atlas} ladder={atlasLadder} open={notesOpen} onToggle={setNotesOpen} onOpenMap={openNotesMap} focus={notesFocus}><Reader item={item} events={events} onFeedback={text=>action('feedback',null,text)} busy={busy} highlight={highlight} processing={data?.operational?{jobs:data.podcast_jobs,csrf:data.csrf}:null} targetSegment={anchor?.startsWith('transcript-')?anchor.slice(11):null}/></SourceNotes>:<Reader item={item} events={events} onFeedback={text=>action('feedback',null,text)} busy={busy} highlight={highlight} processing={data?.operational?{jobs:data.podcast_jobs,csrf:data.csrf}:null} targetSegment={anchor?.startsWith('transcript-')?anchor.slice(11):null}/>}</div>:<div className="analysis-column">
 {askFor?.key===item._key&&tab==='deep'&&(deep||usableRecord(trialRecord))&&<DeepPanel kicker="读透 · 这一篇已经读透，但没有回答这个问题" heading="带着这个问题再读透">{deepRunForm()}</DeepPanel>}
 {item.kind==='book'&&tab==='deep'&&!NB&&<HistoricalBookResearch assessment={data.framework_knowledge?.assessments?.find(a=>a.framework.id==='chapter:'+item.id)} renderLinks={()=>frameworkLinks('chapter:'+item.id)}/>}
 {dutouNew?<>{deepProgress}<DutouView item={item} record={trialRecord} trial={trial} net2={net2} tagsFor={tagsForItem} onLook={lookInOriginal} onNet={openNet}/>{legacyFor('deep')}{deep&&!reviewVisible&&<details className="deep-legacy rv-legacy"><summary>旧版方法与「把方法用到我的问题」· 展开对照</summary>{legacyFor('framework')}</details>}</>:<> {tab==='deep'&&deepTop}{tab==='deep'&&deepTop&&deep&&!trialRecord&&<h2 className="atlas-legacy-head" data-reading-section="旧版读透">单独生成的读透（旧版）</h2>}
 {tab==='framework'&&<RecordMethods record={trialRecord} onMap={atlasLadder?qid=>openMapNode((v3Up.has(qid)?'U:':'D:')+qid):null} onDeepSection={openDeepSection}/>}{tab==='framework'&&atlasLadder&&!prod&&<p className="trio-note">这些方法来自单独生成的旧流程，与问题地图和「这篇的回答」不共用数据；它们的去留留待问题页（第三阶段）决定。</p>}
 {deepProgress}
 {legacyFor(tab)}{mergedRead&&tab==='deep'&&deep&&!trialRecord&&!reviewVisible&&<section className="rv-legacy" aria-label="方法"><h2 className="atlas-legacy-head" data-reading-section="方法">方法 · 可复用的框架</h2>{legacyFor('framework')}</section>}</>}
</div>}
 </>}</div>{!pruned&&<div className="reader-contextual" aria-label="阅读操作与来源详情">{(tab==='deep'||tab==='framework')&&(researchView?<details className="reader-analysis-controls"><summary>版本与导出</summary>{analysisControls}{recordRegenNode}</details>:<section className="reader-analysis-controls" aria-label="主动分析">{analysisControls}{recordRegenNode}</section>)}
 {deepFailure?.item===item._key&&deepFailureView}
 {!reviewVisible&&!NB&&!item._reader_summary&&<details className="reader-records"><summary>来源与技术记录</summary>{readerStatus}{(factsEntry||(researchView&&deep?.provider!=='agy-cli'))&&<details className="technical-record" open><summary>技术记录</summary>{factsEntry&&<FocusFacts entry={factsEntry} item={item}/>}{researchView&&deep?.provider!=='agy-cli'&&<>{(()=>{const rec=generationRecord(deep);return <>
  <p>{['AI 解读',rec.model&&('模型：'+humanModelName(rec.returned_model||rec.model)),rec.provider&&('通道：'+humanProvider(rec.provider)),rec.method_version&&('方式：'+humanContract(rec.method_version))].filter(Boolean).join(' · ')}</p>
  <p>{['状态：'+humanStatus(rec.status),rec.generated_at&&('生成于 '+humanTimestamp(rec.generated_at,{withYear:true})),humanUsage(rec.usage)].filter(Boolean).join(' · ')}</p>
  {deep.question&&<p>关注问题：{deep.question}</p>}
 </>})()}</>}</details>}</details>}
 
 </div>}
 </ReaderFrame></aside>):null;
 const overviewReader=activeBook&&!item?<aside className="workspace-reader context-reader"><WorkspaceReaderHeader item={{kind:'book',source:{name:activeBook.authors.join(', ')},book:activeBook}} title={activeBook.title} label="书 · 手动导入" page="资料库 / 书" onBack={()=>go('All Articles')} onFocus={()=>setFocus(!focus)} focused={focus} onClose={()=>{readerClosed.current=true;setBookEdition(null);setFocus(false)}}><nav className="reader-tabs reading-tabs" role="tablist" aria-label="阅读内容导航">{[['skeleton','全书骨架'],['source','原文'],...(BOOK_B?[['deep','读透']]:[['deep','读透'],['framework','方法']]),...(ATLAS&&atlas?.ladders?.['book:'+activeBook.edition_sha256]?[['connections','问题地图']]:[])].map(([v,n])=><button key={v} role="tab" aria-selected={v==='skeleton'} onClick={()=>v!=='skeleton'&&openBookTab(activeBook.edition_sha256,v)}>{n}</button>)}</nav></WorkspaceReaderHeader><ReaderFrame identity={'edition:'+activeBook.edition_sha256} ><div className="reader-primary"><BookOverview book={activeBook} csrf={data?.csrf} onOpen={openBook}/></div></ReaderFrame></aside>:null;
 // Persistent job progress is a compact chip beside Update; its details stay in Brief progress, never in a banner.
 const briefState=data?.refresh?.brief,briefCounts=briefState?.counts||{},briefTotal=(briefCounts.pending||0)+(briefCounts.running||0)+(briefCounts.done||0)+(briefCounts.failed||0);
 // Shown while processing, or when items are left to deal with; a finished update with nothing failed shows nothing.
 const pc=briefState?.pick_counts||{total:0,done:0,failed:0},screenTotal=briefTotal-pc.total;
 // Update status lives in the top-right channel, not the toolbar: one progress row updated in place while it runs, one
 // notice if items are left afterwards. Closing either keeps it closed for that job (this tab only).
 const briefKey=briefState?.id,seenRunning=useRef(null);
 useEffect(()=>{if(!briefState||!briefTotal||!briefKey)return;
  const closed=k=>{try{return sessionStorage.getItem('pi-toast:'+k)}catch{return null}},close=k=>()=>{try{sessionStorage.setItem('pi-toast:'+k,'1')}catch{}};
  const text='初筛 '+((briefCounts.done||0)-pc.done)+'/'+screenTotal+(pc.total?' · 精选速览 '+pc.done+'/'+pc.total:'');
  if(briefState.state==='processing'){seenRunning.current=briefKey;return} // 12-06: while it runs, only the toolbar button says so (「正在更新…」); no second progress card
  const left=(briefCounts.failed||0)+(briefCounts.pending||0);
  if(seenRunning.current===briefKey){seenRunning.current=null;dismissToast('brief-job');if(!left)toast('更新完成 · '+text,{kind:'success'})}
 },[briefKey,briefState?.state,briefCounts.done,briefCounts.failed,briefCounts.pending,pc.done]);
 // v2.2: what the old "上次更新有 N 条未完成" toast said, now a warm dot on the Update my brief button (message on hover). The dot opens the same progress details the toast's 详情 opened.
 const briefLeftCount=(briefCounts.failed||0)+(briefCounts.pending||0);
 const [briefPanel,setBriefPanel]=useState(false);
 const briefLeft=briefState&&briefTotal&&briefState.state!=='processing'&&briefLeftCount?{message:leftMessage(briefCounts),onView:makeViewHandler(setBriefPanel)}:null;
 // 不再提示: a local-file POST (no model, no refresh); the server then stops counting those tasks, so the line and panel clear on the next state read.
 async function dismissBriefFailures(){try{const r=await fetch('/api/brief-dismiss',{method:'POST',headers:{'Content-Type':'application/json','X-Workspace-CSRF':data.csrf},body:'{}'});if(!r.ok)throw Error((await r.json().catch(()=>({}))).error||'没能记下');setBriefPanel(false);await refresh()}catch(e){setError(e.message)}}
 const closeBriefPanel=useCallback(()=>setBriefPanel(false),[]);
 const briefPanelNode=briefPanel&&briefLeft?<BriefPanel refresh={data?.refresh} onRetry={()=>refreshNow('brief','',true)} onDismiss={dismissBriefFailures} onClose={closeBriefPanel}/>:null;
 // 网 -> Reader locate (S3). The target is dropped once handled, when another item opens, or after 20 s; nothing here calls a model.
 useEffect(()=>{if(netTarget&&(Date.now()-netTarget.at>20000||(item&&item._key!==netTarget.key)))setNetTarget(null)},[netTarget,item?._key]);
 useEffect(()=>{ // point -> 原文 (or the adopted transcript), at the paragraph holding its quote, quote highlighted by the Reader's own mark
  const t=netTarget;if(!t||t.kind!=='point'||!item||item._key!==t.key||item._reader_summary)return;
  setNetTarget(null);const loc=locateQuote(item,t.quote);if(!loc)return;if(t.n&&loc.kind==='transcript')setPtFocus({n:t.n,at:Date.now()});
  setHighlight(loc.term||'');
  if(loc.kind==='transcript'&&hasAdoptedTranscript(item)){setTab('transcript');setAnchor('transcript-'+loc.id)}else if(loc.kind==='source'){setTab('source');setAnchor('original-'+loc.id)}
 },[netTarget,item?._key,item?._revision,item?._reader_summary]);
 useEffect(()=>{ // answer -> Deep Dive, at the section whose note holds that question; waits for the reading record to render
  const t=netTarget;if(!t||t.kind!=='answer'||!item||item._key!==t.key||item._reader_summary||tab!=='deep')return;
  let tries=0;const timer=setInterval(()=>{tries++;const root=document.querySelector('.reader-scroll,.reading-scroll')||document;if(revealAnswer(root,t)||tries>40){clearInterval(timer);setNetTarget(null)}},150);
  return()=>clearInterval(timer);
 },[netTarget,item?._key,item?._reader_summary,tab,!!trialRecord]);
 useEffect(()=>{
  const t=netTarget;const record=trial?.records?.[item?._key];
  if(t?.kind!=='record_solution'||item?._key!==t.key||item._reader_summary||tab!=='deep'||!record)return;
  const i=recordSolutionIndex(record,t);setNetTarget(null);
  if(i>=0)setTrioTarget({sel:`.workspace-reader:not(.is-held) [data-solution="${i}"]`,n:Date.now()});
  else setError('这份读透已换版，原解法的位置无法确认。');
 },[netTarget,item?._key,item?._reader_summary,tab,trial]);
 useEffect(()=>{ // solution -> Frameworks, at that solution card (the existing data-solution scroll target)
  const t=netTarget;if(!t||t.kind!=='solution'||!item||item._key!==t.key||item._reader_summary||!(tab==='framework'||mergedRead&&tab==='deep')||!trialRecord)return;
  setNetTarget(null);const i=solutionIndex(trialRecord,t.solution);if(i>=0)openSolution(i);
 },[netTarget,item?._key,item?._reader_summary,tab,trialRecord]);
 const autoTarget=autoSelectAllowed({loaded:data,nav,hasSelection:selection,activeBook,readerClosed:readerClosed.current,search:location.search})?autoSelectTarget({nav,collection:collection==='archived'?(archivedSaved.length||!archivedFrameworks.length?'saved':'frameworks'):collection,libraryCollection,briefCollection,query,picks:curated,recent:recentItems,frameworks:collection==='archived'?archivedFrameworks:visibleFrameworks,saved:collection==='archived'?archivedSaved:visibleSaved,bookMaps,matches}):null; // also read by the Reader hold below
 // 12-11 (user): keep the previous Reader (dimmed, inert) instead of the empty state or a loading text while the next one is not ready.
 const pendingRead=!!item?._reader_summary&&!['quick','preview'].includes(tab),awaiting=!sourceReader&&!overviewReader&&!!autoTarget;
 if(sourceReader&&!pendingRead)lastReader.current=sourceReader;
 const holding=holdReader({pendingRead:!!sourceReader&&pendingRead,awaitingSelect:awaiting,hasPrevious:!!lastReader.current,failed:!!readerError});
 const shownReader=holding?React.cloneElement(lastReader.current,{inert:true,'aria-busy':true,className:(lastReader.current.props.className||'')+' is-held'}):sourceReader;
 useEffect(()=>{if(!data)return;const t=setTimeout(()=>{arriveFade.current=false},600);return()=>clearTimeout(t)},[!!data]);
 const showWizard=nav==='Daily Brief'&&shouldShowWizard({settings,data,retainedCount:retained.length,bookCount:bookMaps.length,agentTest:isAgentTest(),search:location.search});
 return <TrioContext.Provider value={trioValue}><div className={'studio editorial-app '+(focus?'focus-mode':'')}><Toasts/><WorkspaceRail page={nav==='My Insights'?'All Articles':nav} onNavigate={go} count={data?libraryTotal:null} favoriteCount={data?orderedFavorites.length:null} net={net2||null} newMids={latestRun?.new_questions||[]} latest={latestRun} focusKey={!retracted&&railOpened&&selection?.key?selection.key:null} focusKind={railOpened&&selection?.key?item?.kind||null:null} onPickQuestion={openNet} theme={theme} onTheme={setTheme}/><main className="workspace-main"><WorkspaceToolbar query={query} onQuery={v=>{setQuery(v);setFocus(false);if(nav!=='All Articles'&&nav!=='Questions'&&nav!=='Daily Brief'&&nav!=='Favorites'){clearBookReference();setNav('All Articles');setLibraryCollection('content');setType('all')}}} update={{disabled:!data||refreshStarting||data.refresh?.running||!reliable,running:refreshStarting||data?.refresh?.running,onClick:()=>{setBriefPanel(false);refreshNow('brief')},left:briefLeft,panel:briefPanelNode}}/>{showWizard?<FirstRunWizard data={data} settings={settings} onReload={async()=>{await loadSettings();await refresh()}} onDone={()=>{go('Daily Brief')}}/>:nav==='Questions'?(PI_NET==='v0'?<QuestionsPage csrf={data?.csrf} reloadKey={ydsKey} kindOf={ydsKind} onOpenSource={openYdsSource}/>:<NetPage favorites={favorites} netVersion={PI_NET} csrf={data?.csrf} reloadKey={ydsKey} pickOf={key=>{const entry=focusList.find(r=>r.item_key===key);return entry?{entry,item:retained.find(i=>i._key===key)||null}:null}} query={query} onClearQuery={()=>setQuery('')} onLibrarySearch={()=>{setFocus(false);clearBookReference();setNav('All Articles');setLibraryCollection('content');setType('all')}} latest={latestRun} coverOf={netCover} onOpenSource={openNetSource}/>):nav==='Settings'?<Settings data={data} settings={settings} initialPanel={settingsPanel} theme={theme} onTheme={setTheme} onModel={setProviderChoice} onReload={async()=>{await loadSettings();await refresh()}} onRefresh={refreshNow} focus={data?.focus_brief?<FocusDiagnostics fb={focusBrief} all={all} livePicks={picks} csrf={data?.csrf} onGenerated={()=>refresh()} onRecord={r=>setFocusRecord(r.selection_id)}/>:null}/>:<div className="workspace-grid" data-layout={focus||graphWide?'reader':'split'}>{collectionView}<CollectionDivider/>{shownReader||overviewReader||(!data&&!error?<section className="workspace-reader empty-reader" aria-label="Reading panel"><LoadingSkeleton kind="reader" label="正在读取资料"/></section>:<section className="workspace-reader empty-reader" aria-label="Reading panel"><CollectionEmpty title={!data?'正在读取资料':isFavorites&&!orderedFavorites.length?'还没有收藏':nav==='My Insights'&&collection==='confirmed'?'没有已确认判断':nav==='Daily Brief'&&briefCollection==='picks'&&!picks.length?(retained.length?'当前没有新内容':'还没有内容'):'选择左侧内容阅读'} text={error?'数据读取失败，请检查错误提示。':isFavorites&&!orderedFavorites.length?'在阅读页右上角点「收藏」，想留下的文章、播客和书都会留在这里，系统不会自动删除。':''}/></section>)}</div>}</main></div></TrioContext.Provider>;
}
function AnalysisBody({analysis,item,highlight}){
if(analysis.schema_version==='argument-v2')return <ArgumentV2 analysis={analysis} item={item} highlight={highlight}/>;
if(analysis.schema_version!=='argument-v1')return <SafeText text={analysis.text||''} highlight={highlight}/>;
const framework=analysis.transferable_framework;
return <div className="argument-reading reader-document"><p className="analysis-summary">{analysis.text}</p>{analysis.adequacy==='INSUFFICIENT'&&<p className="limitation">材料不足以重建新的可靠论证；保留最小结论，不补造机制。</p>}<section><h3>问题与作者主张</h3><p><b>核心问题：</b>{analysis.core_question}</p><p><b>作者主张：</b>{analysis.source_thesis}</p></section><section><h3>论证如何成立</h3><p className="argument-note">以下标签由模型提出，未独立核验；原文支持不等于事实验证。混合了推断的步骤仍需核对。</p><div className="argument-steps">{analysis.steps.map((step,i)=><article className="legacy-step" key={step.id}><div className="step-heading"><span>{i+1}</span><strong>{step.support_status==='SOURCE-SUPPORTED'?'模型标注：原文支持（待核对）':step.support_status==='AI-INFERRED'?'AI 推断':'尚未核实'}</strong></div><p><Highlight text={step.claim} term={highlight}/></p>{step.depends_on.length>0&&<p className="dependency">承接：{step.depends_on.map(id=>'第 '+id.replace('step','')+' 步').join('、')} → 当前判断</p>}{step.assumptions.length>0&&<div className="assumptions"><b>成立所需的假设</b><ul>{step.assumptions.map((a,j)=><li key={j}>{a}</li>)}</ul></div>}{step.evidence_ids.length>0&&<details className="step-evidence"><summary>核对原文依据 · {step.evidence_ids.length} 段</summary>{step.evidence_ids.map(id=>{const e=item.evidence.find(e=>e.id===id&&e.kind==='text');return e?<blockquote key={id}><small>原文段落 {id} · 字符 {e.locator.start}–{e.locator.end}</small><p>{Array.from(item.content.text).slice(e.locator.start,e.locator.end).join('')}</p></blockquote>:<p key={id}>此快照中的证据不可用，不能核实引用。</p>})}</details>}</article>)}</div></section><section><h3>竞争解释与区分条件</h3>{analysis.competing_explanations.map((r,i)=><article className="rival" key={i}><p><b>另一种解释：</b>{r.explanation}</p><p><b>不同预测：</b>{r.different_prediction}</p><p><b>需要的观察：</b>{r.evidence_needed}</p><p><b>当前取舍：</b>{r.judgment}</p></article>)}</section><section><h3>什么会使判断反转</h3><ul>{analysis.reversal_conditions.map((r,i)=><li key={i}>{r}</li>)}</ul></section><section id="framework-candidate"><h3>可迁移的方法</h3>{framework.status==='NONE'?<p>未提炼方法 · {framework.boundary||'没有足够增量提炼新方法。'}</p>:<><h4>{framework.name} · 待验证</h4><p>{framework.shared_structure}</p><ol>{framework.decision_steps.map((s,i)=><li key={i}>{s}</li>)}</ol><p><b>迁移边界：</b>{framework.boundary}</p><p><b>选择反转：</b>{framework.reversal}</p></>}</section></div>}
function OriginalLink({url}){const href=safeUrl(url);return href?<a href={href} target="_blank" rel="noreferrer">查看原始来源 ↗</a>:null}
function maintainAnchor(id){
 const root=document.querySelector('.workspace-reader:not(.is-held) .reading-scroll')||document.querySelector('.workspace-reader:not(.is-held)');
 if(!root)return;
 let frame,landed=false,observer,changes,timer;
 const locate=()=>{
  const el=document.getElementById(id);
  if(!el||!root.contains(el))return;
  const target=el.getBoundingClientRect(),box=root.getBoundingClientRect();
  if(!landed||target.top<box.top||target.top>=box.bottom||target.bottom<=box.top){
   el.scrollIntoView({block:'center',behavior:'instant'});
   landed=true;
  }
 };
 const schedule=()=>{cancelAnimationFrame(frame);frame=requestAnimationFrame(locate)};
 const stop=()=>{
  clearTimeout(timer);cancelAnimationFrame(frame);observer.disconnect();changes.disconnect();
  root.removeEventListener('load',schedule,true);root.removeEventListener('error',schedule,true);
  for(const name of ['wheel','touchstart','pointerdown','keydown'])root.removeEventListener(name,stop);
 };
 observer=new ResizeObserver(schedule);
 observer.observe(root.querySelector('.source-body,.transcript-paragraphs')||root);
 changes=new MutationObserver(schedule);
 changes.observe(root,{childList:true,subtree:true});
 root.addEventListener('load',schedule,true);root.addEventListener('error',schedule,true);
 for(const name of ['wheel','touchstart','pointerdown','keydown'])root.addEventListener(name,stop,{passive:true});
 timer=setTimeout(stop,15000);
 schedule();
 return stop;
}
function ArticleSourceStatus({item,quick,points,deep}){
 const analyses=[quick&&'已有速览',points>0&&'已提取点',deep&&'已读透'].filter(Boolean);
 const isAnalyzed=analyses.length>0;
const url=safeUrl(item.source.url),captured=humanTimestamp(item.source.captured_at,{withYear:true});return <>
  <section className="records-section" aria-label="来源"><h4>来源</h4>
   <p>{sourceLabel(item)} · {publishedDay(item.source.published_at)||'发布时间未提供'}{url&&<> · <OriginalLink url={url}/></>}</p>
   {item._article_reading?.title_kind==='SOURCE_EXCERPT'||item.title!==item._article_reading?.display_title?<p>来源原始标题：{item.title}</p>:null}
   {item.processing.is_fixture&&<p>公开测试样本，非个人真实收藏。</p>}
   {item._source_unavailable&&<p>原始导入目前不可用，正在展示保留的来源快照。</p>}
   {item._legacy_asr_warning&&<p>{humanMessage(item._legacy_asr_warning)}</p>}
  </section>
  <details className="technical-record" open><summary>技术记录</summary>
   <p>{readableStatus(item.access.status)} · {humanMessage(plainNote(item.access.reason))}</p>
   <section className="records-section" aria-label="导入"><h4>导入</h4><p>{captured?`采集于 ${captured} · `:''}处理状态：{isAnalyzed?analyses.join(' · '):{complete:'已完成',partial:'部分完成',pending:'待处理',failed:'未完成'}[item.processing.status]||'未记录'}</p>{item.source.capture_stats&&<p>{item.source.capture_stats}</p>}{[...new Set([...item.recommendation.reasons,...item.processing.limitations,item.recommendation.method].filter(v=>!isAnalyzed||!['QUICK_INSIGHT_PENDING','not analyzed; RSS ingestion only'].includes(v)).map(v=>humanMessage(plainNote(v))).filter(Boolean))].filter(v=>v!=='网页转为文字：保留段落，去掉脚本与样式。'&&v!=='图片与视频只保留了链接，没有下载。').map((v,i)=><p key={i}>{v}</p>)}</section>
  </details>
</>}
function Reader({item,events,onFeedback,busy,highlight,targetSegment,processing}){
 const audio=useRef(null),status=transcriptStatus(item),canPlayLocal=!!item.audio&&item._audio_available!==false;
 useEffect(()=>{if(targetSegment)document.getElementById('transcript-'+targetSegment)?.focus({preventScroll:true})},[targetSegment,item._key]);
 const feedback=events.filter(e=>(e.item===item._key||item._aliases?.includes(e.item))&&e.action==='feedback'&&['unread','reading','read','saved'].includes(e.text)).at(-1)?.text||'unread';
 const url=safeUrl(item.source.url);
 if(item.kind==='episode')return <PodcastPublisher item={item}/>;
 function seek(ms,id){if(audio.current){audio.current.currentTime=ms/1000;audio.current.play().catch(()=>{})}document.getElementById('transcript-'+id)?.scrollIntoView({behavior:'smooth',block:'center'})}
 return <>
  {item.podcast&&<div className="podcast-info">{item.podcast.cover_url&&<img alt={item.source.name+' 节目封面'} src={safeUrl(item.podcast.cover_url)}/>}<div><strong>{status.label}</strong><p>时长：{item.podcast.duration||'未提供'}</p>{!canPlayLocal&&item.podcast.audio_url&&<audio controls preload="none" src={safeUrl(item.podcast.audio_url)}/>}{item._audio_cleaned&&!canPlayLocal&&<p className="audio-cleaned-note">音频已在转录后清理，可重新下载</p>}</div></div>}
  {canPlayLocal&&<audio ref={audio} controls preload="metadata" src={'/api/audio/'+encodeURIComponent(item._key)}/>}
  <section className="content source-content" aria-label="原文内容">
   {item.kind==='episode'&&<><h2>{status.label}</h2>{item.podcast?.publisher&&<p>{item.podcast.publisher}</p>}{item.transcript?.tail_exclusion&&<p className="media-boundary">末尾 {((item.transcript.tail_exclusion.end_ms-item.transcript.tail_exclusion.start_ms)/1000).toFixed(2)} 秒已隔离：重复或越界 ASR 未进入证据。局部机器交叉检查通过，人工听校待办。</p>}</>}
   {item.transcript?item.transcript.segments.map(s=><div className="segment reader-document" key={s.id} id={'transcript-'+s.id} tabIndex={-1}><span id={'segment-'+s.start_ms}/><button onClick={()=>seek(s.start_ms,s.id)} aria-label={(canPlayLocal?'Seek to ':'定位文字 ')+time(s.start_ms)}>{time(s.start_ms)}–{time(s.end_ms)}</button><p><Highlight text={s.text} term={highlight}/></p></div>):<SourceBody item={item} highlight={highlight}/>}
  </section>
  {item.transcript&&<><p className="media-boundary">{status.state==='full'?'完整音频的机器转录，未逐字核实。引文匹配仅证明来自此转录，不证明发言、归属或事实正确。':'此转录未获完整证据资格，不能据此声称完整节目分析。'} {!canPlayLocal&&'当前仅支持时间戳文字定位。'}</p><details className="transcript-provenance"><summary>转录来源、覆盖与质量记录</summary><p>{humanMessage(item._transcript_status?.reason)}</p><p>覆盖状态：{humanCoverage(item.transcript.coverage)}{item.transcript.provenance?.transcribed_at&&` · 转录于 ${humanTimestamp(item.transcript.provenance.transcribed_at)}`}</p>{item.transcript.quality_report?.status&&<p>质量检查：{humanStatus(item.transcript.quality_report.status)}</p>}</details><details><summary>保留的节目简介 / Shownotes</summary><SourceBody item={item.description_source?{...item,...item.description_source}:item} highlight={highlight}/></details></>}
  <details className="source-reading-control"><summary>阅读状态 · {readableStatus(feedback)}</summary><label>阅读状态 <select aria-label="Reading status" value={feedback} disabled={busy} onChange={e=>onFeedback(e.target.value)}>{['unread','reading','read','saved'].map(v=><option key={v} value={v}>{readableStatus(v)}</option>)}</select></label></details>
 </>
}
function Review({item,candidate,setCandidate,events,onAction,busy,reliable=true}){const c=item.candidates?.find(x=>x.id===candidate);const state=reviewState(events,item._key,candidate);const[text,setText]=useState(state.text||c?.text||''),[challenge,setChallenge]=useState(state.challenge),[creating,setCreating]=useState(false);useEffect(()=>{setText(state.text||c?.text||'');setChallenge(state.challenge)},[candidate,item._revision]);const createAction=async(...args)=>{const result=await onAction(...args);if(result?.candidate){setCandidate(result.candidate);setCreating(false)}return result};if(!c)return <CreateInsight item={item} onAction={createAction} busy={busy}/>;const source=c._review_source||item;const evidence=source.evidence.filter(e=>c.evidence_ids.includes(e.id));return <><button className="new-candidate" disabled={busy} aria-expanded={creating} onClick={()=>setCreating(!creating)}>{creating?'关闭新增候选':'新增候选'}</button>{creating&&<CreateInsight item={item} onAction={createAction} busy={busy}/>}<div className="existing-review">{c._stale&&<p className="limitation">来源已更新；本次评审保留原始证据快照，阅读器显示最新导入。</p>}{item.candidates.length>1&&<select aria-label="Candidate claim" value={candidate||''} onChange={e=>setCandidate(e.target.value)}>{item.candidates.map((c,i)=><option value={c.id} key={c.id}>候选判断 {i+1}</option>)}</select>}<section><h3>1. 候选主张 <span className="review-status">{reliable?readableStatus(state.status):'历史不完整 · 当前状态未知'}</span></h3><textarea aria-label="Candidate claim text" className="claim" value={text} onChange={e=>setText(e.target.value)} rows="5"/></section><section><h3>2. 支撑证据</h3>{evidence.length?evidence.map(e=><div key={e.id}><button className="evidence-link" onClick={()=>{if(e.kind==='audio'&&!c._stale){const a=document.querySelector('audio');if(a){a.currentTime=e.locator.start_ms/1000;a.play().catch(()=>{})}document.getElementById('segment-'+e.locator.start_ms)?.scrollIntoView({behavior:'smooth'})}else document.querySelector('.content')?.scrollIntoView({behavior:'smooth'})}}>{e.kind==='audio'?'Timestamp '+time(e.locator.start_ms):'Text characters '+e.locator.start+'–'+e.locator.end}</button><blockquote>{e.kind==='text'?Array.from(source.content.text).slice(e.locator.start,e.locator.end).join(''):source.transcript?.segments.find(s=>s.id===e.locator.segment_id)?.text}</blockquote></div>):<p>尚无可用证据。</p>}</section><section><h3>3. 反对理由与局限</h3><div className="box">{[...c.counterarguments,...c.limitations].map((x,i)=><p key={i}>{x}</p>)}{!c.counterarguments.length&&!c.limitations.length&&<p>来源未提供反对理由，你可以在下方记录质疑。</p>}</div></section><section><h3>4. 你的质疑</h3><textarea aria-label="Your challenge" placeholder="记录你的思考、问题，或其他可能的解释…" rows="4" value={challenge} maxLength={10000} onChange={e=>setChallenge(e.target.value)}/><button className="text-button" disabled={busy||!challenge.trim()} onClick={()=>onAction('challenge',c.id,challenge)}>保存质疑</button></section><div className="actions"><button disabled={busy||!text.trim()} onClick={()=>onAction('revise',c.id,text)}>保存修订</button><button className="primary" disabled={busy||!evidence.length||text!==(state.text||c.text)} title="请先保存修订，再确认收录" onClick={()=>onAction('confirm',c.id,'')}>确认收录</button><button disabled={busy} onClick={()=>onAction('reject',c.id,'')}>拒绝</button></div>{reliable&&state.status==='confirmed'&&<button className="export" disabled={busy} onClick={()=>onAction('export',c.id,'')}>导出 Markdown</button>}{state.history.length>0&&<><button className="text-button" disabled={busy} onClick={()=>onAction('reopen',c.id,'')}>重新评审</button><details className="history"><summary>历史记录 ({state.history.length})</summary>{state.history.map(e=><div key={e.version}><b>第 {e.version} 版 · {{revise:'修订',confirm:'你已确认',reject:'已拒绝',challenge:'记录质疑',reopen:'重新评审'}[e.action]||e.action}</b><small>{humanTimestamp(e.at,{withYear:true})}</small><p>{e.text||'明确的用户操作'}</p></div>)}</details></>}</div></>}
function CreateInsight({item,onAction,busy}){
const[text,setText]=useState(''),[refs,setRefs]=useState([]),[query,setQuery]=useState(''),[page,setPage]=useState(0);
const choices=useMemo(()=>evidenceIndex(item),[item]);const result=useMemo(()=>evidencePage(choices,query,page),[choices,query,page]);
return <section className="create-insight"><h3>创建自己的候选洞见</h3><p className="intro">写下自己的判断，从完整来源中搜索并选择证据。创建后仍需单独评审和确认。</p><textarea aria-label="New candidate claim" value={text} onChange={e=>setText(e.target.value)} rows="5" placeholder="你从这份来源中得到了什么判断？"/><label className="evidence-search">查找证据<input type="search" aria-label="Search source evidence" placeholder="搜索逐字稿、原文或时间戳，如 45:30" value={query} onChange={e=>{setQuery(e.target.value);setPage(0)}}/></label><p className="evidence-count">{result.total} 条匹配 · 已选 {refs.length} 条</p>{refs.length>0&&<details className="chosen-evidence"><summary>查看已选证据</summary>{choices.filter(e=>refs.includes(e.id)).map(e=><div key={e.id}><span>{e.label} · {e.text}</span><button className="text-button" disabled={busy} onClick={()=>setRefs(refs.filter(id=>id!==e.id))}>移除</button></div>)}</details>}{result.choices.map(e=><label className="evidence-choice" key={e.id}><input type="checkbox" disabled={busy} checked={refs.includes(e.id)} onChange={ev=>setRefs(ev.target.checked?[...refs,e.id]:refs.filter(r=>r!==e.id))}/><span><b>{e.label}</b>{e.text}</span></label>)}{result.total===0&&item.evidence.length>0&&<p className="muted">没有匹配的证据，试试其他原文关键词或时间戳。</p>}{result.pages>1&&<div className="evidence-pages"><button disabled={busy||result.page===0} onClick={()=>setPage(result.page-1)}>上一页</button><span>{result.page+1} / {result.pages}</span><button disabled={busy||result.page+1===result.pages} onClick={()=>setPage(result.page+1)}>下一页</button></div>}{!item.evidence.length&&<p className="limitation">此来源尚无可用证据，暂时不能创建可评审的主张。</p>}<button className="primary" disabled={busy||!text.trim()||!refs.length} onClick={()=>onAction('create',null,text,{evidence_ids:refs})}>创建候选</button></section>}
export {ArticleSourceStatus,ReadingStatus,DeepProgress,ArgumentV2,Atomic,ReaderLimit};
if(typeof document!=='undefined'&&document.getElementById('root'))createRoot(document.getElementById('root')).render(<App/>);
