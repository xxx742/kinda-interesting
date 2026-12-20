import React,{useEffect,useRef} from 'react';
import {capCopy} from './cap-copy.js';
import {failureReason,keptLine,retryLabel,retryable,cappedLine,dismissLabel,makeDismissHandler,waitingLine,briefHeadline} from './brief-progress.js';
import {humanStatus,humanStage,humanModelName,humanExclusion,humanMessage} from './plain-codes.js';
const stamp=v=>v?new Date(v).toLocaleString('zh-CN',{hour12:false}):'尚未重算';
// Progress of the last update. Each failure is shown by what actually happened (plain Chinese, brief-progress.js), so a request that never
// left is not reported as a model error. The retry control is the only thing here that can call a model, and only on an explicit click.
export default function BriefProgress({refresh,compact=false,onRetry=null,onDismiss=null}){
 const job=refresh?.brief;if(!job)return <p className="brief-status-empty">尚未运行简报处理；纯同步不会生成速览。</p>;
 const failed=(job.tasks||[]).filter(t=>t.status==='FAILED'),canRetry=failed.filter(retryable),capped=failed.length-canRetry.length,c=job.counts||{},sourceIssues=(job.sources||[]).filter(s=>!['SUCCESS','SUCCESS_NO_NEW_ITEMS','SUCCESS_WITH_NEW_ITEMS'].includes(s.status)).length;
 return <details open={compact?undefined:true} className="brief-progress" aria-label="Brief processing progress" aria-live="polite"><summary className="brief-status-line"><strong>{briefHeadline(job)}</strong><span> · 待办 {c.pending||0} · 已完成 {c.done||0} · 失败 {c.failed||0}{sourceIssues>0&&' · 来源异常 '+sourceIssues} · 查看诊断</span></summary>{job.stage&&<p>{humanStage(job.stage)}</p>}{job.youdianyisi?.label&&<p className="brief-youdianyisi">{job.youdianyisi.label}</p>}<div className="brief-counts">待办 {c.pending||0} · 运行 {c.running||0} · 完成 {c.done||0}（复用 {c.reused||0}）· 跳过 {c.skipped||0} · 失败 {c.failed||0}</div><small>更新于 {stamp(job.updated_at)}</small><p>推荐最近重算：{stamp(job.recommendation_updated_at)} · 已发布 {job.published_items||0} 条已处理内容 / {job.published_picks||0} 条推荐{job.recommendations_recomputed===0?' · 本次尚无新的推荐重算':''}</p>{job.status==='INTERRUPTED'&&<p>服务曾中断。点击「更新今日简报」继续未发出的任务；已预约但结果未知的请求需要单独检查。</p>}{job.status==='WAITING'&&<p>还有待办。点击同一个「更新今日简报」继续，已完成条目会复用；失败请求不会自动重发。</p>}{failed.length>0&&<div className="brief-failed"><p><b>{failed.length} 篇初筛失败，未进入今日推荐</b>（仍在「最近发布」中）</p><ul>{failed.map(t=><li key={t.id}><b>{t.title}</b> · {t.source}<span className="brief-why">{humanMessage(failureReason(t))}{t.failed_config?.model?' · '+humanModelName(t.failed_config.model):''}</span></li>)}</ul><p className="brief-kept">{keptLine(c)}</p>{capped>0&&<p className="brief-capped">{cappedLine}{canRetry.length>0?`（${capped} 条）`:''}</p>}{(onRetry&&canRetry.length>0||onDismiss)&&<div className="brief-failed-actions">{onRetry&&canRetry.length>0&&<button type="button" onClick={onRetry}>{retryLabel(canRetry.length)}</button>}{onDismiss&&<button type="button" className="brief-dismiss" onClick={makeDismissHandler(onDismiss)}>{dismissLabel}</button>}</div>}</div>}<details><summary>查看来源与任务记录</summary>{(job.sources||[]).map((s,i)=><p key={'s'+i}>{s.name} · {humanStatus(s.status)}{s.http_status?' · HTTP '+s.http_status:''}{s.message?' · '+humanMessage(s.message):''}</p>)}{job.failures?.map((f,i)=><p key={'f'+i}>{f.resolved_at?'历史诊断（当前无相关待办） · ':''}{humanStage(f.stage)}{f.message?' · '+humanMessage(f.message):''}</p>)}{job.tasks?.map(t=><p key={t.id}>{t.title} · {humanStage(t.stage)} · {humanStatus(t.status)}{t.reused?' · 缓存复用':''}{t.reason?' · '+humanMessage(t.reason):''}</p>)}{!compact&&<p>排除原因：{Object.entries(job.excluded||{}).map(([k,v])=>humanExclusion(k)+' '+v).join('；')||'无'}</p>}</details></details>
}

// The panel behind 「上次更新：N 条未完成 · 查看」: a popover under the Update button, closed by ×, Esc or a click outside it. It does not depend on any
// other disclosure being open. Opening it reads stored state only; the one model-calling control inside is the retry button.
export function BriefPanel({refresh,onRetry,onDismiss=null,onClose}){
 const ref=useRef(null);
 useEffect(()=>{
  const key=e=>{if(e.key==='Escape')onClose()};
  const away=e=>{if(ref.current&&!ref.current.contains(e.target)&&!e.target.closest?.('.brief-update-wrap'))onClose()};
  document.addEventListener('keydown',key);document.addEventListener('mousedown',away);
  return()=>{document.removeEventListener('keydown',key);document.removeEventListener('mousedown',away)};
 },[onClose]);
 return <section ref={ref} className="brief-panel" role="dialog" aria-label="上次更新的情况"><header><h2>上次更新的情况</h2><button type="button" className="brief-panel-close" aria-label="关闭" onClick={onClose}>×</button></header>
  <BriefSummary refresh={refresh} onRetry={onRetry} onDismiss={onDismiss}/></section>;
}

// The popover body: what the reader needs to know, in plain Chinese, without job counters, model ids or stage codes.
const SOURCE_OK=['SUCCESS','SUCCESS_NO_NEW_ITEMS','SUCCESS_WITH_NEW_ITEMS'];
export function BriefSummary({refresh,onRetry,onDismiss=null}){
 const job=refresh?.brief;if(!job)return <p className="brief-status-empty">还没有更新记录。</p>;
 const failed=(job.tasks||[]).filter(t=>t.status==='FAILED'),canRetry=failed.filter(retryable),capped=failed.length-canRetry.length,c=job.counts||{},yd=job.youdianyisi,att=yd?.attach;
 const waiting=att?.status==='PENDING'?(att.new_points||0):0,cap=/cap/.test((att?.reason||'')+(yd?.reason||''));
 const badSources=(job.sources||[]).filter(s=>!SOURCE_OK.includes(s.status));
 return <div className="brief-summary">
  <p className="brief-when">{stamp(job.updated_at||job.started_at)}更新{job.new_items?` · 新进来 ${job.new_items} 篇`:''}</p>
  {(job.published_picks||0)>0&&<p className="brief-picks">今日精选可读 {job.published_picks} 篇</p>}
  {failed.length>0&&<div className="brief-failed"><p><b>{failed.length} 篇没有生成速览</b>，所以没进今日推荐（仍在「最近发布」里）</p><ul>{failed.map(t=><li key={t.id}><b>{t.title}</b>{t.source?' · '+t.source:''}<span className="brief-why">{failureReason(t)}</span></li>)}</ul><p className="brief-kept">{keptLine(c)}</p>{capped>0&&<p className="brief-capped">{cappedLine}{canRetry.length>0?`（${capped} 条）`:''}</p>}{(onRetry&&canRetry.length>0||onDismiss)&&<div className="brief-failed-actions">{onRetry&&canRetry.length>0&&<button type="button" onClick={onRetry}>{retryLabel(canRetry.length)}</button>}{onDismiss&&<button type="button" className="brief-dismiss" onClick={makeDismissHandler(onDismiss)}>{dismissLabel}</button>}</div>}</div>}
  {waiting>0&&<p className="brief-wait">{waitingLine(waiting,att?.new_articles||0,(cap?capCopy(att?.reason||yd?.reason):'上次更新没做完')+'，下次更新时接着挂。')}</p>}
  {badSources.length>0&&<p className="brief-sources">这次没取到内容的来源：{badSources.map(s=>s.name).join('、')}。下次更新会再试。</p>}
 </div>;
}
