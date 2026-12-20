import React,{useState} from 'react';
import {DocBlock,StatusTag} from './viz.jsx';
import {focusStatusView} from './focus-hold.js';
import AnimDots from './anim-dots.jsx';
import {humanTimestamp,humanMessage} from './plain-codes.js';

// M-C preview: a stored, code-checked Focus selection for the published snapshot. Reading it
// never calls a model. Facts come from the system; learn / links / notes are AI text.
export const ROLE={PRIORITY:'优先阅读',EXPLORATION:'探索 · 意外发现',BACKGROUND:'背景略读',TRANSCRIBE_FIRST:'先转录',OTHER:'其他值得读'};
const BASIS={GENERIC:'通用质量入选',FOCUS_RESCUE:'关注救回',BACKFILL:'不足 6 条时补足',CAP_BACKFILL:'精选补位',TRANSCRIBE_FIRST:'先转录位'};
const RELATION={ADVANCES:'推进',CHALLENGES:'挑战',OPENS:'开启'};
const STATUS={USER_CONFIRMED:'你已确认',AI_INFERRED:'AI 推断',AI_PROPOSED:'AI 提议'};
// Available material, from the record's own facts: no verdict about whether to run anything.
// The screening note says what the recommendation read, not what was saved. It stays quiet, as metadata; every other
// flag is a real limit on the judgement and keeps its visible notice.
const EXCERPT=/^AI 只读了开头约 (\d+) 字/;
export function excerptNote(flags=[]){const hit=flags.map(t=>t.match(EXCERPT)).find(Boolean);return hit?`推荐与初筛只读开头约 ${hit[1]} 字`:''}
export function materialNote(f){
 if(f.coverage==='ASR_TRANSCRIPT_UNREVIEWED')return ['机器转录',f.duration].filter(Boolean).join(' · ');
 if(f.coverage==='DESCRIPTION_ONLY')return ['仅发布方简介',f.description_chars?f.description_chars.toLocaleString()+' 字':'',f.duration].filter(Boolean).join(' · ');
 const name=f.coverage==='FULL_TEXT'?'全文':'RSS 正文';
 return f.text_chars?name+' '+f.text_chars.toLocaleString()+' 字':name;
}
const ACTION={ADD_GENERIC:'通用入选',ADD_RESCUE:'救回',DISPLACED:'让位',RESCUE_REFUSED:'拒绝救回',ADD_BACKFILL:'补足',BACKFILL:'补足',SOURCE_CAP:'来源上限',DIRECTION_CAP:'方向上限',QUESTION_CAP:'问题上限',TRANSCRIBE_CAP:'先转录上限',BACKGROUND_CAP:'背景上限',NOT_QUALIFIED:'未达质量门槛',LINK_DROPPED:'删除无据关联',IGNORED:'忽略',OVER_TARGET:'已满',ROLE_CAP:'探索位上限',ADD_TRANSCRIBE_FIRST:'先转录位',TRANSCRIBE_NO_ROOM:'先转录位无空位',TRANSCRIBE_CAP_RELAXED:'先转录上限放宽'};

// Readers see the full question or lead; the internal id stays in the tooltip, log and metadata.
const KIND=id=>id==='NEW_LEAD'?'新线索':/^L\d/.test(id)?'研究线索':'研究问题';
// 12-06 r4: the question is plain bold text (no box, no button look); what used to be the question button is the underlined link on its own line below.
const LinkText=({l})=><span className="focus-link-text">{RELATION[l.relation]}{KIND(l.target)}：{l.text||'（未命名）'}</span>;
// ③ (12-06): a research question always leads somewhere: this source's 读透 (its row when the reading answers it, else the start card with the
// question prefilled). onOpen is a handler (link) => void; it only opens the tab and never starts a run. Leads keep their plain text.
export const QUESTION_GO='带着这个问题读透 →';
const canGo=(l,onOpen)=>KIND(l.target)==='研究问题'&&typeof onOpen==='function';

export function focusRows(fb){const s=fb?.record?.selection;return s?[...s.top,...s.additional]:[]}
const ORIGIN={MODEL_RUN:'模型判断',REPLAY_V02A_OUTPUT:'v0.2a 输出回放',CARRIED_FORWARD:'沿用上次选择'};

// 12-06 r3: 为何推荐 keeps only what helps the choice (能学到什么 / 推进或挑战的问题). The source facts and the content limits go to the
// 来源与处理记录 fold (focusFacts / FocusFacts), so the 速览 stays about the article, not its processing.
// 12-09 (user approved): 能学到什么 prefers the one written from the full text with the pick's Quick (item._reader_quick.learn);
// older picks without it keep the selection call's learn, which only saw the opening ~600 characters.
// 12-19 r6: a fresh Quick may leave learn empty on purpose (no transferable mechanism, or a podcast with show notes only);
// then the row is hidden rather than filled with the selection call's older sentence.
export function learnFor(entry,item){const q=item?._reader_quick,fresh=q?.status==='SUCCESS'&&!item._quick_source_stale&&typeof q.learn==='string';if(fresh&&q.learn.trim())return q.learn;if(fresh&&q.learn_rev&&q.learn_rev>='r6')return '';return entry?.learn||''}
export function isLearnFromQuick(item){const q=item?._reader_quick;return Boolean(q?.status==='SUCCESS'&&!item._quick_source_stale&&typeof q.learn==='string'&&q.learn.trim())}
export function didFocusReadText(entry,record=null){const ex=record?.pool?.excerpt_chars??record?.excerpt_chars;if(typeof ex==='number')return ex>0;return Boolean((entry?.fact_flags||[]).some(t=>EXCERPT.test(t)))}
const UNREAD_TEXT_NOTE='依据标题与初筛判断，具体内容以原文为准';
// 12-10 E1: 先转录 is the pick-time role; once the episode has an adopted transcript it no longer describes the item, so the tag is dropped.
export function FocusReason({entry,item=null,record=null,onOpenQuestion=null,afterOpens=null,hasFocusQuestions=true}){
 const opensAt=entry.focus_links.findIndex(l=>l.relation==='OPENS'&&KIND(l.target)==='研究问题');
 const readText=didFocusReadText(entry,record),quickLearn=isLearnFromQuick(item);
 const learn=learnFor(entry,item);
 const rows=learn?[{label:'能学到什么',children:<><p>{learn}</p>{!readText&&!quickLearn&&<p className="rv-why-facts">{UNREAD_TEXT_NOTE}</p>}</>}]:[];
 if(hasFocusQuestions&&entry.focus_links.length>0)rows.push({label:'推进或挑战的问题',children:<><ul>{entry.focus_links.map((l,i)=><li key={i}><b><LinkText l={l}/></b>{l.status==='USER_CONFIRMED'&&<small>（{STATUS[l.status]}）</small>}<span>{l.justification}</span>{canGo(l,onOpenQuestion)&&<div className="rv-go"><button type="button" className="vz-link rv-locate" onClick={()=>onOpenQuestion(l)}>{QUESTION_GO}</button></div>}{i===opensAt&&afterOpens}</li>)}</ul>{!readText&&<p className="rv-why-facts">{UNREAD_TEXT_NOTE}</p>}</>});
 if(!rows.length)return null;
 return <section className="rv-why focus-reason" aria-label="为何推荐">
  <DocBlock title={<span data-reading-section="为何推荐">为何推荐</span>} tag={ROLE[entry.role]&&!(entry.role==='TRANSCRIBE_FIRST'&&item?._transcript_status?.valid)?<StatusTag>{ROLE[entry.role]}</StatusTag>:null} rows={rows}/>
 </section>;
}

/** 来源事实 / 内容局限 of one Focus entry, from the record's own facts: [{label, lines}] plus the one-line material note. */
export function focusFacts(entry,item){
 const f=entry.facts;
 const display=t=>humanMessage(t.replace(/仅有发布方简介，未转录[：:]?/,'依据节目简介。'));
 const translate=f.coverage==='DESCRIPTION_ONLY'&&(item?.transcript||item?._transcript_status?.valid)?display:humanMessage;
 const rows=[{label:'来源事实',lines:[...f.limitations.filter(t=>!t.startsWith('已保存 RSS 正文')).map(translate).filter(Boolean),f.source_name+' · '+(f.published_at||'').slice(0,10)+' · '+(f.window==='PODCAST_21_DAYS'?'播客 21 天窗口':'文章 48 小时窗口')]}];
 if(entry.limitation_note)rows.push({label:'内容局限',lines:[humanMessage(entry.limitation_note)]});
 const line=[(f.coverage==='RSS_TEXT_SAVED'||f.coverage==='FULL_TEXT')?'已保存 '+materialNote(f):materialNote(f),excerptNote(entry.fact_flags)].filter(Boolean).join(' · ');
 return {rows,line};
}
export function FocusFacts({entry,item}){
 const {rows,line}=focusFacts(entry,item);
 return <section className="records-section rv-facts" aria-label="这一篇的来源"><h4>这一篇的来源</h4>
  {rows.map(r=><div className="rv-fact" key={r.label}><b>{r.label}</b>{r.lines.map((t,i)=><p key={i}>{t}</p>)}</div>)}
  {line&&<p className="rv-why-facts">{line}</p>}
 </section>;
}

// The only path that spends a call: an explicit click, bound to the published snapshot it names.
function Generate({fb,csrf,onGenerated}){
 const g=fb?.generation,[busy,setBusy]=useState(false),[result,setResult]=useState(null);
 if(!g||!fb.publication_key)return null;
 async function run(retry){
  setBusy(true);setResult(null);
  try{const r=await fetch('/api/focus-generate',{method:'POST',headers:{'Content-Type':'application/json','X-Workspace-CSRF':csrf},body:JSON.stringify({publication_key:fb.publication_key,retry})});const out=await r.json();if(!r.ok)throw Error(out.error);setResult(out);if(out.status==='SUCCESS')onGenerated?.()}
  catch(e){setResult({status:'REFUSED',message:e.message})}finally{setBusy(false)}
 }
 return <div className="focus-generate">
  <p>为当前已发布快照（{humanTimestamp(fb.snapshot_generated_at,{withYear:true})||'最新'}）生成 Focus：1 次 ChatGPT 订阅调用（约 4 万输入 tokens），失败不自动重试。今日已用 {g.calls_used}/{g.budget} 次。</p>
  {g.last_error&&<p className="method-flag">此快照上次调用未成功：{g.last_error}</p>}
  {g.allowed?<button disabled={busy} onClick={()=>run(g.needs_retry_confirmation)}>{busy?'正在生成…（约 30 秒，请勿重复点击）':g.needs_retry_confirmation?'再试一次 · 再消耗 1 次调用':'生成 Focus · 1 次订阅调用'}</button>:<p className="collection-note">{g.has_selection?'此快照已有 Focus 选择。':'今日调用额度已用完；不会发出请求。'}</p>}
  {result&&<p role="status">{result.status==='SUCCESS'?`已生成 ${result.count} 条；输入 ${result.usage?.input_tokens} / 输出 ${result.usage?.output_tokens} tokens。`:result.message}</p>}
 </div>;
}

// Shown above 精选. During an Update it is one quiet line; afterwards only a failed selection offers a button (an explicit retry,
// because it calls a model). Nothing here asks the user to generate, continue or choose. Reading this never calls a model.
export function FocusStatus({fb,csrf,onGenerated,running,hasPicks,hasFallback}){
 const[busy,setBusy]=useState(false),[message,setMessage]=useState('');
 const view=focusStatusView({fb,running,hasPicks,hasFallback});
 if(view.kind==='none')return null;
 async function run(){
  setBusy(true);setMessage('');
  try{const r=await fetch('/api/focus-generate',{method:'POST',headers:{'Content-Type':'application/json','X-Workspace-CSRF':csrf},body:JSON.stringify({publication_key:fb.publication_key,retry:!!fb.generation?.needs_retry_confirmation})});const out=await r.json();if(!r.ok)throw Error(out.error);if(out.status==='SUCCESS')onGenerated?.();else setMessage(out.message)}
  catch(e){setMessage(e.message)}finally{setBusy(false)}
 }
 return <div className={'focus-status is-'+view.kind} role="status">
  <p>{view.kind==='retry'?<b>{view.text}</b>:view.text}{view.busy&&<AnimDots/>}</p>
  {view.button&&<button disabled={busy} onClick={run}>{busy?'正在生成…（约 30 秒）':view.button}</button>}
  {message&&<small>{message}</small>}
 </div>;
}

// Diagnostics only (Settings → Data & Refresh): provenance, comparison, records, log and the explicit
// generation control. The Daily Brief list itself shows ordinary cards; the Reader keeps "为何推荐".
export default function FocusDiagnostics({fb,all,livePicks,onRecord,csrf,onGenerated}){
 const r=fb?.record;
 if(!r)return <><p>{fb?.active===false?'没有启用的研究关注；今日精选使用规则排序（最多 4 条）。':'当前快照还没有精选推荐；今日精选暂时显示备用规则排序（最多 4 条）。'}{fb?.refresh}</p><Generate fb={fb} csrf={csrf} onGenerated={onGenerated}/></>;
 const s=r.selection,rows=focusRows(fb),title=k=>all.find(i=>i._key===k)?.title||k;
 const question=id=>[...(fb.research_focus?.questions||[]),...(fb.research_focus?.leads||[])].find(q=>q.id===id)?.text;
 const chosen=new Set(rows.map(x=>x.item_key)),base=r.baseline_as_of||[];
 const kept=base.filter(k=>chosen.has(k)),dropped=base.filter(k=>!chosen.has(k)),added=rows.filter(x=>!base.includes(x.item_key));
 return <div className="focus-diagnostics">
  <div className="focus-context"><p><b>{r.origin.prospective?'前瞻':'回顾性'}</b> · 以 {humanTimestamp(r.as_of,{withYear:true})||r.as_of.slice(0,16).replace('T',' ')} 的已发布快照为准（{r.pool.count} 条合格候选{s.not_assessed?`，${s.not_assessed.length} 条模型未评估`:''}）· 研究关注基线（试点）· 未使用兴趣标记。</p>
   <p>{r.origin.kind==='MODEL_RUN'?`模型判断 1 次订阅调用（输入 ${r.usage?.input_tokens??'?'}、输出 ${r.usage?.output_tokens??'?'} tokens）；入选、救回与上限由程序执行。`:humanMessage(r.origin.note)}</p></div>
  {fb.records?.length>1&&<label className="focus-records">选择记录<select aria-label="Focus selection record" value={r.selection_id} onChange={e=>onRecord(fb.records.find(x=>x.selection_id===e.target.value))}>{fb.records.map(x=>{const run=fb.records.filter(y=>y.origin.kind==='MODEL_RUN').reverse().indexOf(x);const when=humanTimestamp(x.as_of||x.generated_at);return <option key={x.selection_id} value={x.selection_id}>{ORIGIN[x.origin.kind]||x.origin.kind}{run>=0?' · 调用 '+(run+1)+(when?' · '+when:''):''} · {x.selection.count} 条 · 救回 {x.selection.rescues}</option>})}</select><small>同一快照、同一设定下的不同调用可能给出不同判断；规则检查对每条记录都成立。</small></label>}
  <details className="focus-log"><summary>入选 · {rows.length} 条（Daily Brief 按此顺序显示）</summary><ol>{rows.map(e=><li key={e.item_key}>{e.facts.title} <small>· {ROLE[e.role]} · {BASIS[e.basis]||e.basis}{e.focus_links.length>0&&<> · {e.focus_links.map(l=>RELATION[l.relation]+'「'+(question(l.target)||l.text||KIND(l.target))+'」').join('，')}</>}</small></li>)}</ol></details>
  <details className="focus-compare"><summary>与备用规则排序对照（同一时点：保留 {kept.length} · 新增 {added.length} · 未入选 {dropped.length}）</summary>
   <ul>{base.map(k=><li key={k}>{chosen.has(k)?'✓ 保留':'— 未入选'} · {title(k)}</li>)}</ul>
   <p>当前备用排序按此刻时间窗口计算（{livePicks.length} 条），与上面同时点结果可能不同。</p></details>
  <details className="focus-log"><summary>选择记录 · {s.rescues} 次救回 · {s.log.length} 步</summary><ol>{s.log.map((x,i)=><li key={i}><b>{ACTION[x.action]||x.action}</b> {x.title}<br/><small>{humanMessage(x.reason)}{x.target&&question(x.target)&&<> · {question(x.target)}</>}</small></li>)}</ol></details>
  {fb.research_focus&&<details className="focus-log"><summary>研究关注 · {fb.research_focus.version_status==='PILOT_BASELINE'?'试点基线':'已确认版本'}</summary><p>{typeof fb.research_focus.provenance==='string'?(fb.research_focus.provenance==='USER_EDIT'?'用户在设置中更新了研究关注':'用户编辑'):humanMessage(fb.research_focus.provenance?.user_decision)}</p><ul>{fb.research_focus.questions.filter(q=>!q.archived).map(q=><li key={q.id}><small>研究问题</small> {q.text} <small>{STATUS[q.status]}</small></li>)}{fb.research_focus.leads.map(l=><li key={l.id}><small>研究线索</small> {l.text} <small>{STATUS[l.status]}</small></li>)}</ul><small>待处理的更新提议：{fb.research_focus.proposals.length} 条；确认需要你单独决定，本页不提供确认入口。</small></details>}
 </div>;
}
