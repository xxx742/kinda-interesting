import React from 'react';
import {editorialQuick,sourcePreview,plainPreview,quickBasis,screeningBoundary,overviewLead} from './library.js';
import {StatusTag} from './viz.jsx';
import {humanMessage} from './plain-codes.js';
import {FocusReason} from './focus-brief.jsx';
import {NetDirection} from './net-strip.jsx';

const READER_QUICK='daily-brief-reader-v4';
export default function ReadingOverview({item,pick=false,recommendation='',focus=null,focusRecord=null,hasFocusQuestions=true,onSource,onDeep,pending=null,feedback=null,onOpenQuestion=null,questions=null,interest=null,netStrip=null,track=null}){
 const view=pick||focus?editorialQuick(item,focus?'':recommendation):sourcePreview(item),q=item._quick;
 // A current Reader Quick is the overview itself; older Quick formats stay folded as history.
 const rq=item._reader_quick?.status==='SUCCESS'&&item._reader_quick.method_version===READER_QUICK&&!item._quick_source_stale?item._reader_quick:null;
 const historical=q?.status==='SUCCESS'&&q!==rq&&q.method_version!==READER_QUICK;
 // 速览 lead (frame ②): an AI 速览 or an honest "还没有"; the opening of the article never stands in for it.
 const lead=overviewLead(item,rq);
 const waiting=lead.kind==='none'&&!!pending;
 const body=waiting?<p className="preview-pending" role="status">速览生成中…</p>
  :lead.kind==='quick'?<><p className="ov-tags"><span title={lead.title}><StatusTag ai>AI 速览</StatusTag></span>{lead.stale&&<span title="正文重新抓取后版本变了；这是按上一版正文生成的速览，没有重新调用模型。"><StatusTag>依据上一版正文</StatusTag></span>}</p><p className="quick-paragraph" title={lead.title}>{lead.text}</p></>
  :lead.episode?<p className="ov-none">这一集还没有 AI 速览；发布方的介绍在「节目简介」里。</p>
  :<><p className="ov-none">还没有 AI 速览</p>{(lead.late||lead.note)&&<p className="ov-none-why">{lead.note||'这一篇抓到时已发布超过 48 小时，初筛没有覆盖。'}</p>}</>;
 const reason=focus?<FocusReason entry={focus} item={item} record={focusRecord} hasFocusQuestions={hasFocusQuestions} onOpenQuestion={onOpenQuestion} afterOpens={React.isValidElement(netStrip)?<NetDirection net={netStrip.props.net} itemKey={netStrip.props.itemKey}/>:null}/>:pick&&!view.reason&&pending?<section className="reading-recommendation" aria-label="为何推荐"><h3>为何推荐</h3><p className="preview-pending">推荐原因生成中…</p></section>:pick&&view.reason?<section className="reading-recommendation" aria-label="为何推荐"><h3>为何推荐</h3><p>{view.reason}</p></section>:null;
 const untranscribed=item.kind==='episode'&&!item._transcript_status?.valid&&!item.transcript;
 // 12-06 r3 · row 1: the lead with its actions under it, and (only when the article has points) the position card on the right.
 // Row 2 spans the block: 为何推荐 and 有意思在哪 side by side (stacked when the block is narrow; see reader-viz.css). Without a right card
 // the lead column takes the whole block.
 return <section className="reading-overview reader-document" aria-label="速览">
  <div className={'rv-main'+(track?'':' is-full')}>
  {React.isValidElement(netStrip)?React.cloneElement(netStrip,{item,onSource,onDeep}):netStrip}
  {body}
  <div className="overview-actions"><button onClick={onSource}>{item.kind==='episode'?'阅读发布方简介':'阅读原文'}</button><button onClick={onDeep}>{untranscribed?'先转录，再读透':'读透 →'}</button>{untranscribed&&<span className="ov-transcribe-note">这一集只有发布方简介 · 在本机转录，不花 Token</span>}{feedback}</div>
  {questions}
  {historical&&<details className="historical-quick"><summary>查看保留的历史 Quick（原格式）</summary><p>仅复用既有字段，未重新生成或改写历史分析。</p><p>{q.quick_insight}</p>{q.reasoning?.map((text,n)=><p key={n}>{text}</p>)}{q.reason&&<p>{q.reason}</p>}</details>}
  </div>
  {track&&<aside className="rv-side" aria-label="这一篇的点在全文的哪里">{track}</aside>}
  <div className="rv-row2">{reason}{interest}</div>
 </section>;
}

// 速览依据 inside the single 来源与处理记录 disclosure: what the overview was made from, each boundary said once.
// Notes that repeat one another in other words (screening and Quick often do) are dropped by character overlap.
const bigrams=t=>{const c=[...String(t).replace(/[\s，。；：、“”（）·]/g,'')],out=new Set();for(let i=0;i<c.length-1;i++)out.add(c[i]+c[i+1]);return out};
const same=(a,b)=>{const x=bigrams(a),y=bigrams(b);let n=0;for(const g of x)if(y.has(g))n++;return n/Math.max(1,Math.min(x.size,y.size))>=0.5};
const distinct=list=>list.filter(Boolean).reduce((out,t)=>out.some(o=>same(o,t))?out:[...out,t],[]);
export function ReaderOverviewStatus({item}){
 const q=item._quick,rq=item._reader_quick?.status==='SUCCESS'?item._reader_quick:null;
 const displayBoundary=t=>{
  const message=humanMessage(t);
  return item.kind==='episode'&&message?message.replace(/尚未转录|未转录(?:[/／]未听音频)?|没有转录/g,'未读转录'):message;
 };
 const lines=distinct([rq?.boundary,!rq&&item._preview?.boundary,!rq&&q?.boundary,item._article_reading?.boundary,item._quick_source_stale&&'历史 Quick 对应旧来源版本，默认预览未使用它。'].map(displayBoundary));
 const screen=item._screening&&distinct([...lines,displayBoundary(screeningBoundary(item._screening.boundary,item))]).slice(lines.length);
 return <section className="records-section" aria-label="速览依据"><h4>速览依据</h4>
  {rq&&<p>AI 速览依据：{quickBasis(item,rq)}。</p>}
  {lines.map((t,i)=><p key={i}>{t}</p>)}
  {item._article_reading?.title_kind==='SOURCE_EXCERPT'&&<p>原始来源标题（异常，保留溯源）：{item._article_reading.original_title}</p>}
  {item._screening&&<><h4>初筛记录</h4><p>{humanMessage(item._screening.attention_value)}</p>{screen.map((t,i)=><p key={i}>{t}</p>)}</>}
 </section>;
}
