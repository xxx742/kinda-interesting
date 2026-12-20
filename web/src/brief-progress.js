// Update my brief · what the last update left undone (12-06 r4). Pure helpers, no fetch, no React: the text under the Update button, the plain-Chinese
// reasons shown in the progress panel, and the 查看 handler. 查看 only opens the panel; it must never start a refresh (guarded by test_brief_progress.mjs).

/** "上次更新：N 条未完成" (+ 失败 count): the small always-visible line under the Update button; '' when nothing is left. */
export function leftMessage(counts={}){
 const n=(counts.failed||0)+(counts.pending||0);
 return n?'上次更新：'+n+' 条未完成':'';
}

// Raw validation / transport diagnostics -> what happened, in plain Chinese. The first match wins; an unknown reason is shown as 未完成 + the raw text is kept in the details.
const REASONS=[
 [/exceeds (\d+) character ceiling/i,m=>`速览超过 ${m[1]} 字上限，被拒收；同一批其他结果已保留`],
 [/Quick paragraph length invalid/i,'速览长度不合格，被拒收；同一批其他结果已保留'],
 [/one reader paragraph/i,'速览不是一段连续的话（出现了分行或列表），被拒收；同一批其他结果已保留'],
 [/concise budget/i,'推荐理由太长，被拒收；同一批其他结果已保留'],
 [/reasoning chapters/i,'速览里多出了分章推理，被拒收；同一批其他结果已保留'],
 [/(Specific recommendation reason missing|Generic recommendation reason|must be separate|include its specific recommendation reason)/i,'推荐理由不够具体或与速览重复，被拒收；同一批其他结果已保留'],
 [/identity|mismatch|hash/i,'结果与来源版本对不上，被拒收；同一批其他结果已保留'],
 [/urlopen error|Connection reset|请求未送达/i,'没能连上模型服务，请求没有发出，没有计费；稍后可重试'],
 [/timeout|超时/i,'模型响应超时；稍后可重试'],
 [/HTTP \d+/i,'模型服务返回了错误；稍后可重试'],
 [/结果未保存|无效缓存/,'模型没有给出可保存的结果；同一批其他结果已保留'],
];
const CLASS_REASON={TRANSPORT_PRE_SEND:'没能连上模型服务，请求没有发出，没有计费；稍后可重试',TIMEOUT_AFTER_SEND:'请求发出后超时；稍后可重试',VALIDATION:'模型输出没有通过校验，被拒收；同一批其他结果已保留'};
export function failureReason(task={}){
 const raw=String(task.reason||'');
 for(const [re,text] of REASONS){const m=raw.match(re);if(m)return typeof text==='function'?text(m):text;}
 return CLASS_REASON[task.error_class]||'未完成；已完成的结果不受影响';
}
/** What the update kept: the finished items are in place; only the failed ones were not written. */
export const keptLine=(counts={})=>`已保留：已完成 ${counts.done||0} 条${counts.reused?`（其中复用 ${counts.reused} 条）`:''}；失败的条目没有写入，不影响已完成的。`;
export const retryLabel=n=>`重试失败的 ${n} 条（会调用模型）`;

/** The 查看 handler. It takes only the panel's open setter: it has no way to reach the refresh function, so it can never start an update. */
export const makeViewHandler=setOpen=>()=>setOpen(true);

// 12-07: 不再提示 and the retry cap. The server stops counting dismissed tasks (brief_dismissed.py), so leftMessage and the failed block need no extra filtering.
/** The cap is the refresh job's own (a failed task is resent only while attempts < 2); this only tells the reader the truth about it. */
export const RETRY_CAP=2;
export const retryable=t=>(t?.attempts||0)<RETRY_CAP;
export const cappedLine=`已重试 ${RETRY_CAP} 次仍未通过，不再自动重发`;
export const dismissLabel='不再提示';
/** 不再提示 handler: takes only the dismiss function (a local-file POST). The refresh function is not reachable from it, so it can never call a model. */
export const makeDismissHandler=dismiss=>()=>dismiss();
/** "N 个新点（来自 M 篇）等着挂进网": the 来自 part is dropped when M is 0. */
export const waitingLine=(points,from,why)=>`${points} 个新点${from>0?`（来自 ${from} 篇）`:''}等着挂进网：${why}`;

/** Settings BriefProgress headline: lead with how many picks are readable today; only warn about unfinished/empty picks when relevant. */
export function briefHeadline(job={}){
 if(job.status==='RUNNING')return '处理中';
 const picks=job.published_picks||0,c=job.counts||{};
 const failedCount=typeof c.failed==='number'?c.failed:(job.tasks||[]).filter(t=>t.status==='FAILED').length;
 const incomplete=failedCount+(c.pending||0);
 if(picks>0)return `今日精选可读 ${picks} 篇`+(incomplete>0?` · 另有 ${incomplete} 项未完成`:'');
 return job.status==='SUCCESS'?'简报已就绪':'这次更新没有产出新精选';
}
