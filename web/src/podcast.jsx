import React,{useEffect,useMemo,useRef,useState} from 'react';
import {sourceLabel,publishedDay,displayTitle} from './library.js';
import {transcriptionState,ASR_MAX_MINUTES} from './deep-workflow.js';
import {splitShowNotes} from './shownotes.js';
import {speakerNames,speakerSlot,sharePct,groupTurns,UNSURE} from './speakers.js';
import {humanStatus,humanCoverage,humanTimestamp,humanMessage} from './plain-codes.js';
const noteBlock=(b,n)=>b.type==='heading'?<h3 key={n} className="shownotes-heading">{b.text}</h3>:b.type==='time'?<p key={n} className="shownotes-time"><span className="shownotes-stamp">{b.stamp}</span> {b.text}</p>:<p key={n}>{b.text}</p>;
const stamp=ms=>`${Math.floor(ms/60000).toString().padStart(2,'0')}:${Math.floor(ms/1000%60).toString().padStart(2,'0')}`;
export function EpisodeIdentity({item}){
 const [failedUrl,setFailedUrl]=useState(null);
 const url=item._podcast_artwork;
 const platform=item.source.system==='Xiaoyuzhou'?'小宇宙':item.source.system==='PublisherRSS'?'发布方 RSS':item.source.system;
 return <section className="episode-identity" aria-label="节目身份">
  <h1>{displayTitle(item.title,item.source.name)}</h1>
  <figure className="podcast-media-identity">
   {url&&failedUrl!==url?<img key={url} className="podcast-artwork" src={url} alt={sourceLabel(item)+' 节目封面'} referrerPolicy="no-referrer" onError={()=>setFailedUrl(url)}/>:<div className="podcast-artwork-fallback" role="img" aria-label="节目封面暂不可用">播客</div>}
   <figcaption><strong>{sourceLabel(item)}</strong><p>{platform} · {publishedDay(item.source.published_at)||'日期未提供'} · {item.podcast?.duration||'时长未提供'}</p></figcaption>
  </figure>
 </section>
}
function PodcastCredits({item}){const p=item.podcast||{};return <details className="podcast-credits"><summary>节目资料</summary><p>节目：{sourceLabel(item)}</p><p>来源平台／渠道：{item.source.system==='Xiaoyuzhou'?'小宇宙':item.source.system==='PublisherRSS'?'发布方 RSS':item.source.name}</p>{p.publisher_name&&<p>出品：{p.publisher_name}</p>}{p.hosts?.length>0&&<p>主持：{p.hosts.join('、')}</p>}{p.guests?.length>0&&<p>嘉宾：{p.guests.join('、')}</p>}<p>节目资料来自发布方，未据此推断录音说话人。</p></details>}
export function PublisherDescription({item}){const text=item.description_source?.content?.text||item.podcast?.description||(!item.transcript?item.content.text:'');const {intro,notes}=splitShowNotes(text);return <div className="publisher-material"><section className="publisher-description reader-document" aria-label="发布方简介原文"><div className="document-kicker">发布方简介 · 原文</div>{intro.length?intro.map(noteBlock):<p>没有保存发布方简介；生成的 Quick 不替代原始简介。</p>}</section>{notes.length>0&&<details className="publisher-shownotes"><summary>发布方 Shownotes · 原文</summary>{notes.map(noteBlock)}</details>}</div>}

function PodcastQuickEvidence({item}){const refs=item._quick?.evidence?.filter(r=>r.quote)||[];if(!refs.length)return null;return <details className="quick-boundary"><summary>核对 Quick 的 ASR 选段依据 · {refs.length} 处</summary>{refs.map((r,n)=>{const e=item.evidence.find(e=>e.id===r.id);return <blockquote key={n}><p>{r.quote}</p><button className="evidence-link" onClick={()=>window.dispatchEvent(new CustomEvent('transcript-navigate',{detail:{segmentId:e?.locator.segment_id}}))}>{stamp(e?.locator.start_ms||0)} · 定位原始片段</button></blockquote>})}</details>}
export function PodcastOverview({item,onTranscript}){return <><PodcastQuickEvidence item={item}/>{item.transcript&&<button className="text-button" onClick={onTranscript}>查看可展开的时间戳转录 →</button>}</>}
// 12-08: one quiet line above the transcript: what the text is, then (when there are speakers) who they are. Always renders the machine-transcript label.
export function SpeakerLegend({item}){
 const sp=item._speakers,segs=item.transcript?.segments||[],has=!!sp?.speakers?.length&&sp.codes?.length===segs.length,names=has?speakerNames(sp.speakers):{};
 return <div className="spk-legend" aria-label="转录说明"><span className="spk-lead">机器转录</span>{has&&sp.speakers.map((s,i)=><span className="spk-item" key={s.key}><span className="spk-lead" aria-hidden="true">·</span><span className={'spk-dot spk-c'+(i%5)} aria-hidden="true"/><span>{names[s.key]}</span><span className="spk-share">{sharePct(s)}</span></span>)}</div>;
}
export function PodcastTranscript({item,targetSegment,onSeek,showAll=false}){
 const [open,setOpen]=useState(true),[limit,setLimit]=useState(16);
 const segs=item.transcript?.segments||[];
 const sp=item._speakers?.codes?.length===segs.length?item._speakers:null,names=useMemo(()=>speakerNames(sp?.speakers),[sp]);
 const paragraphs=useMemo(()=>item._paragraphs||segs.map((s,n)=>({id:'para-'+s.id,start_index:n,end_index:n+1,start_ms:s.start_ms,end_ms:s.end_ms})),[item._paragraphs,item.transcript]);
 // R1 U-2: question notes need every paragraph rendered to sit beside the words they were drawn from.
 // Collapsing the notes puts the transcript back to as many paragraphs as it showed before.
 const shownBefore=useRef(null);
 useEffect(()=>{if(showAll){setOpen(true);setLimit(n=>{if(shownBefore.current===null)shownBefore.current=n;return Math.max(n,paragraphs.length)})}else if(shownBefore.current!==null){setLimit(shownBefore.current);shownBefore.current=null}},[showAll,paragraphs.length]);
 const valid=!!item._transcript_status?.valid,canPlay=!!item.audio&&item._audio_available!==false,hasAudioSource=canPlay||Boolean(item.podcast?.audio_url);
 useEffect(()=>{if(!targetSegment)return;const index=segs.findIndex(s=>s.id===targetSegment);const n=paragraphs.findIndex(p=>p.start_index<=index&&p.end_index>index);if(n<0)return;setOpen(true);setLimit(v=>Math.max(v,n+1));const t=setTimeout(()=>{const el=document.getElementById('transcript-'+targetSegment);el?.scrollIntoView({block:'center'});el?.focus({preventScroll:true})},160);return()=>clearTimeout(t)},[targetSegment,item._revision]);
 function seek(ms){if(hasAudioSource)onSeek?.(ms)}
 return <div className="podcast-reading">
 {item._audio_cleaned&&!canPlay&&<p className="audio-cleaned-note">{item.podcast?.audio_url?'音频已在转录后清理，可重新下载':'音频已在转录后清理'}</p>}
 {segs.length>0&&<>{open&&<section className="transcript-paragraphs reader-document" aria-label="段落转录">{paragraphs.slice(0,limit).map(p=>{const originals=segs.slice(p.start_index,p.end_index);const hasTarget=!!targetSegment&&originals.some(s=>s.id===targetSegment);return <article className={'transcript-paragraph'+(hasTarget?' has-target':'')} key={p.id} id={p.id}><div className="transcript-meta"><button className="transcript-time" aria-label={'Seek to '+stamp(p.start_ms)} onClick={()=>seek(p.start_ms)}>{stamp(p.start_ms)}<span aria-hidden="true">–{stamp(p.end_ms)}</span></button></div>{/* Presentation only: the paragraph is its original ASR segments, verbatim and in order, each keeping its stable ID as an anchor. */}<p>{groupTurns(originals,sp?.codes,p.start_index).map((turn,n)=><span key={n} className={sp?'spk-turn':undefined}>{sp&&<span className={'spk-label'+(turn.key===null?' is-unsure':'')}><span className={'spk-dot'+(turn.key===null?' is-unsure':' spk-c'+speakerSlot(sp.speakers,turn.key))} aria-hidden="true"/>{turn.key===null?UNSURE:names[turn.key]}</span>}<span className={sp?'spk-body':undefined}>{turn.segments.map((s,i)=><React.Fragment key={s.id}>{i>0&&' '}<span id={'transcript-'+s.id} className={'transcript-segment'+(s.id===targetSegment?' is-target':'')} tabIndex={s.id===targetSegment?-1:undefined} aria-current={s.id===targetSegment?'location':undefined}>{s.text}</span></React.Fragment>)}</span></span>)}</p></article>})}{limit<paragraphs.length&&<button onClick={()=>setLimit(limit+16)}>继续显示段落</button>}</section>}<button className="transcript-toggle" aria-expanded={open} onClick={()=>setOpen(!open)}>{open?'收起完整转录':`展开完整转录（${paragraphs.length} 段）`}</button></>}
 </div>

}

// One episode's transcription job. Submitting only ever happens from an explicit click; polling never resubmits.
export function usePodcastJob(item,jobs,csrf){
 const initial=()=>[...jobs].filter(j=>j.item===item._key).sort((a,b)=>(b.started_at||'').localeCompare(a.started_at||''))[0];
 const[job,setJob]=useState(initial),[error,setError]=useState(''),[submitting,setSubmitting]=useState(false);
 useEffect(()=>{setJob(initial());setError('')},[item._key,item._revision]);
 useEffect(()=>{if(!job?.id||job.status!=='RUNNING')return;let cancelled=false;const timer=setInterval(async()=>{try{const r=await fetch('/api/podcast-job/'+job.id);if(!r.ok)throw Error('无法读取任务进度');const next=await r.json();if(cancelled)return;setJob(next);if(next.status==='ADOPTED')window.dispatchEvent(new Event('podcast-adopted'))}catch{if(!cancelled)setError('进度连接暂不可用；不会自动重发。')}},2000);return()=>{cancelled=true;clearInterval(timer)}},[job?.id,job?.status]);
 async function start(retry=false){if(submitting||!csrf)return;setSubmitting(true);setError('');try{const r=await fetch('/api/podcast-process',{method:'POST',headers:{'Content-Type':'application/json','X-Workspace-CSRF':csrf},body:JSON.stringify({item:item._key,source_revision:item._revision,retry})});const out=await r.json();if(!r.ok)throw Error(out.error);setJob(out);if(out.status==='ADOPTED')window.dispatchEvent(new Event('podcast-adopted'))}catch(e){setError(e.message)}finally{setSubmitting(false)}}
 return {job,error,submitting,start};
}

const GATE_COPY={PENDING:'转录完成并通过机器检查后，可以在这里开始读透。',
 FAILED:'转录没有完成，暂时不能读透。'};
const PARIS=new Intl.DateTimeFormat('zh-CN',{hour:'2-digit',minute:'2-digit',hour12:false});
// ⑤ (12-06): the three steps on one line: 节目简介 → 转录（本机，0 Token）→ 读透（调用模型）. Done = accent top border, current = accent + bold, later = line colour.
// Every step needs its own click; nothing runs on from one step to the next.
export function PodcastSteps({item,read=false}){
 const done=[true,!!item._transcript_status?.valid,!!read],cur=done.findIndex(d=>!d);
 return <ol className="pc-steps" aria-label="从简介到读透的三步">{['① 节目简介','② 转录','③ 读透'].map((t,i)=><li key={i} className={i===cur?'now':done[i]?'done':''} aria-current={i===cur?'step':undefined}>{t}</li>)}</ol>;
}
// 12-09 (user): once whisper reports its own percentage the sliding bar becomes a real progress bar. It starts at the
// sliding bar's width (34%) rather than 0 and fills to 100%; before whisper starts (download, decoding) it keeps sliding.
const BAR_START=34;
function TranscribeBar({pct}){
 if(!Number.isFinite(pct))return <div className="dv-prog" role="progressbar" aria-label="本机转录进行中"><i/></div>;
 const v=Math.max(0,Math.min(100,pct));
 return <div className="dv-prog is-real" role="progressbar" aria-label="本机转录进度" aria-valuemin={0} aria-valuemax={100} aria-valuenow={v}><i style={{width:(BAR_START+(100-BAR_START)*v/100)+'%'}}/></div>;
}
// 读透 prerequisite for an episode without a usable transcript: real status first, one explicit action.
export function PodcastDeepGate({item,jobs=[],csrf}){
 const {job,error,submitting,start}=usePodcastJob(item,jobs,csrf);
 const s=transcriptionState(item,job,{operational:!!csrf});
 const intake=''; // 12-11 (user): engineering notes removed from this panel
 const running=s.state==='PENDING'&&job?.status==='RUNNING',plain=s.state==='DESCRIPTION_ONLY';
 const dur=item.podcast?.duration;
 const started=job?.started_at&&Number.isFinite(Date.parse(job.started_at))?PARIS.format(new Date(job.started_at)):'';
 return <section className={'deep-start-panel dv-start podcast-gate is-'+s.state.toLowerCase()} aria-label="转录后再读透">
  <h3>{running?'正在本机转录':plain?'先转录，再读透':s.label}</h3>
  {running?<><TranscribeBar pct={job.asr_progress}/><p className="dv-note" role="status">{job.phase||'处理中'}{Number.isFinite(job.asr_progress)?' · 已转录 '+job.asr_progress+'%':''}{started?' · '+started+' 开始':''} · 可以先离开，回来时这里会更新。</p></>
  :<p className="dv-lead">{plain?'这一集只有发布方简介'+(dur?'（'+dur+'）':'')+'。读透需要完整内容，先转录。':s.state==='BLOCKED'?s.detail:GATE_COPY[s.state]||GATE_COPY.FAILED}</p>}
  {!running&&!plain&&s.state!=='BLOCKED'&&s.detail&&<p className="deep-start-detail">{s.detail}</p>}
  {plain&&s.detail&&<p className="deep-start-detail">{s.detail}</p>}
  {intake&&s.state!=='BLOCKED'&&<p className="deep-start-detail">{intake}</p>}
  {s.action&&<button className="deep-primary" disabled={submitting||running} onClick={()=>start(s.action==='retry')}>{submitting?'正在提交…':s.action==='retry'?'继续转录':'获取转录'}</button>}
  {!running&&<p className="dv-cost">{'在本机转录，不花 Token；节目越长越慢。'}</p>}
  {error&&<p role="alert">{error}</p>}
 </section>;
}

export function PodcastProcessing({item,jobs=[],csrf}){
 const {job,error,submitting,start}=usePodcastJob(item,jobs,csrf);
 const valid=!!item._transcript_status?.valid;
 const jobSec=job?.local_compute_seconds??job?.provenance?.processing_seconds;
 const jobDur=jobSec!=null?(Math.round(jobSec)>=60?`约 ${Math.max(1,Math.round(jobSec/60))} 分钟`:`${Math.round(jobSec)} 秒`):'';
 return <section className="podcast-processing">{!valid&&<><p>仅处理这一集：按需下载，使用本机语音转文字模型，机器检查通过后追加采用。最长{ASR_MAX_MINUTES}分钟、500 MB；不会自动生成读透。</p><button disabled={submitting||job?.status==='RUNNING'} onClick={()=>start(!!job&&job.status!=='BUSY')}>{submitting?'正在提交…':job?.status==='RUNNING'?'正在处理这一集…':['ERROR','INTERRUPTED','DRAFT_READY'].includes(job?.status)?'重试 / 继续（优先复用已有产物）':job?.status==='BUSY'?'重新检查本机是否空闲':'按需获取 / 本机转录这一集'}</button></>}{job&&<div role={!valid&&['ERROR','INTERRUPTED','DRAFT_READY'].includes(job.status)?'alert':'status'}><p>{valid&&['ERROR','INTERRUPTED','DRAFT_READY'].includes(job.status)?'最近一次重新处理没有完成，已有转录不受影响：':''}{humanMessage(job.phase)}</p><small>本机转录不消耗模型额度；失败不自动重跑。</small>{job.provenance&&<p>本机语音转文字{jobDur?' · '+jobDur:''}</p>}{job.quality&&<p>检查结果：{humanStatus(job.quality.status)} · 只检查结构与来源对应，不检查内容是否准确。</p>}{job.sample_assessment&&<p className="media-boundary">{job.sample_assessment.summary}</p>}{job.preview_segments?.length>0&&!valid&&<details><summary>查看保留的转录片段（机器稿）</summary>{job.preview_segments.map(s=><p key={s.id}><small>{stamp(s.start_ms)}–{stamp(s.end_ms)}</small><br/>{s.text}</p>)}</details>}</div>}{error&&<p role="alert">{error}</p>}</section>
}

// wrapDescription (R1c): lets the Reader put the question-notes hint, or margin notes, around the show notes, below the player.
export function PodcastPublisher({item,seekRequest,children,wrapDescription=null}){
 const audio=useRef(null),pending=useRef(null),canPlay=!!item.audio&&item._audio_available!==false;
 function applySeek(){const a=audio.current;if(!a||pending.current===null)return;a.currentTime=pending.current/1000;pending.current=null;a.play().catch(()=>{})}
 useEffect(()=>{if(seekRequest?.item!==item._key||!audio.current)return;pending.current=seekRequest.ms;if(audio.current.readyState>=1)applySeek();else audio.current.load()},[seekRequest?.request,item._key]);
 useEffect(()=>{const player=audio.current;return()=>player?.pause()},[]);
 const source=canPlay?'/api/audio/'+encodeURIComponent(item._key):item.podcast?.audio_url;
 return <div className="podcast-publisher"><section className="publisher-audio" aria-label="节目音频">{source?<audio ref={audio} onLoadedMetadata={applySeek} controls preload={canPlay?'metadata':'none'} src={source}/>:<p>{item._audio_cleaned?'音频已在转录后清理':'没有可播放的音频来源。'}</p>}{item._audio_cleaned&&!canPlay&&source&&<p className="audio-cleaned-note">音频已在转录后清理，可重新下载</p>}</section>{children}{wrapDescription?wrapDescription(<PublisherDescription item={item}/>):<PublisherDescription item={item}/>}<PodcastCredits item={item}/></div>;
}

// Inside the single 来源与处理记录 disclosure: source, then transcription; raw provenance stays in 技术记录.
export function PodcastReaderStatus({item,jobs=[],csrf}){
 const job=[...jobs].filter(j=>j.item===item._key&&(!j.adopted_revision||j.adopted_revision===item._revision)).sort((a,b)=>(b.started_at||'').localeCompare(a.started_at||''))[0];
 const asr=item.transcript?.provenance,cov=item.transcript?.quality_report||asr?.machine_quality?.coverage;
 const when=humanTimestamp(asr?.processed_at||asr?.completed_at);
 const ratio=cov?.coverage_ratio!=null?(cov.coverage_ratio*100).toFixed(1)+'%':'';
 const checkStatus=asr?.machine_quality?.status||item.transcript?.quality_report?.status;
 const scope=asr?.quality_screening_scope||asr?.machine_quality?.scope||item.transcript?.verification_status;
 const valid=!!item._transcript_status?.valid;
 const sec=asr?.processing_seconds!=null?Math.round(asr.processing_seconds):null;
 const durText=sec==null?'':sec>=60?`本机处理约 ${Math.max(1,Math.round(sec/60))} 分钟`:`本机处理 ${sec} 秒`;
 const hasTech=!!(valid||asr||item.transcript?.quality_report);
 return <div className="podcast-reader-status">
 <section className="records-section" aria-label="来源"><h4>来源</h4><p>{item.source.name} · 发布方 RSS</p></section>
 {csrf&&<section className="records-section" aria-label="转录"><h4>转录 · {valid?'可用':transcriptionState(item,job,{operational:true}).label}</h4><PodcastProcessing item={item} jobs={jobs} csrf={csrf}/></section>}
 {hasTech&&<details className="technical-record" open><summary>技术记录</summary>{valid&&<p>已缓存 · 本机语音转文字<br/>{item.transcript.segments.length} 个片段{durText?' · '+durText:''} · 转录本身不消耗模型额度。<br/>{item.transcript.verification_status==='MACHINE_CHECKED_NOT_WORD_VERIFIED'?'结构检查通过；逐字准确率与说话人归属未经人工听校。':'机器稿未逐字听校；保留历史质量与来源记录。'}</p>}{when&&<p>生成于 {when}</p>}<p>{['本机语音转文字',humanCoverage(item.transcript?.coverage),ratio?'覆盖率 '+ratio:''].filter(Boolean).join(' · ')}</p>{(checkStatus||scope)&&<p>{['结构检查：'+humanStatus(checkStatus),humanCoverage(scope)].filter(Boolean).join(' · ')}</p>}</details>}
 </div>;
}

