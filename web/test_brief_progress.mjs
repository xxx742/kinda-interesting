// Update my brief: the 查看 control only opens the progress panel; the reasons are plain Chinese; the retry lives only inside the panel.
import test from 'node:test';import assert from 'node:assert/strict';import {readFileSync} from 'node:fs';
import {leftMessage,failureReason,keptLine,retryLabel,makeViewHandler,briefHeadline} from './src/brief-progress.js';
const src=f=>readFileSync(new URL('./src/'+f,import.meta.url),'utf8');
test('the line under the button counts failed + pending, and is empty when nothing is left',()=>{
 assert.equal(leftMessage({failed:1,pending:2,done:9}),'上次更新：3 条未完成');assert.equal(leftMessage({done:9}),'');assert.equal(leftMessage(undefined),'');
});
test('failure reasons are plain Chinese: the 220-character ceiling says what was rejected and what was kept',()=>{
 assert.equal(failureReason({reason:'Chinese Quick exceeds 220 character ceiling',error_class:'VALIDATION'}),'速览超过 220 字上限，被拒收；同一批其他结果已保留');
 assert.equal(failureReason({reason:'Chinese Quick exceeds 250 character ceiling',error_class:'VALIDATION'}),'速览超过 250 字上限，被拒收；同一批其他结果已保留');
 assert.match(failureReason({reason:'<urlopen error [Errno 61]>'}),/请求没有发出/);
 assert.match(failureReason({reason:'something new',error_class:'VALIDATION'}),/没有通过校验/);
 assert.match(failureReason({}),/未完成/);
 assert.equal(keptLine({done:9,reused:2}),'已保留：已完成 9 条（其中复用 2 条）；失败的条目没有写入，不影响已完成的。');
 assert.equal(retryLabel(2),'重试失败的 2 条（会调用模型）');
 for(const t of [failureReason({reason:'Chinese Quick exceeds 220 character ceiling'}),keptLine({done:1}),retryLabel(1)])assert.ok(!/\b[A-Z]{3,}\b|\bM\d\d\b/.test(t.replace('Token','')),t);
});
test('查看 opens the panel and never calls refresh',()=>{
 let opened=null,refreshed=0;const refresh=()=>{refreshed++};void refresh;
 makeViewHandler(v=>{opened=v})();
 assert.equal(opened,true);assert.equal(refreshed,0);
 assert.equal(makeViewHandler.length,1,'the handler factory takes only the open setter; refresh is not reachable from it');
});
test('structure: 查看 is its own button, wired only to the panel; the retry is inside the panel; no dot or hover tooltip remains',()=>{
 const shell=src('workspace-shell.jsx'),main=src('main.jsx'),css=src('viz.css'),prog=src('refresh-status.jsx');
 assert.match(shell,/className="brief-left-open"[^>]*onClick=\{update\.left\.onView\}/);
 assert.match(shell,/className="brief-update"[^>]*onClick=\{update\.onClick\}/);
 assert.doesNotMatch(shell,/brief-tip|className="brief-left"/);assert.doesNotMatch(css,/\.brief-tip|\.brief-left\b[^-]/);
 assert.match(main,/onView:makeViewHandler\(setBriefPanel\)/);
 assert.doesNotMatch(main.slice(main.indexOf('const briefLeft=')),/^[^\n]*onView:[^\n]*refreshNow/);
 assert.match(main,/<BriefPanel [^>]*onRetry=\{\(\)=>refreshNow\('brief','',true\)\}/);
 assert.doesNotMatch(main,/<details className="collection-secondary"><summary>关于这个列表<\/summary>[^]*<BriefProgress/);
 assert.match(prog,/retryLabel\(canRetry\.length\)/);assert.match(prog,/Escape/);
});
test('12-07 不再提示: never reaches refresh; retry hides when capped; the waiting line drops 来自 0 篇',async()=>{
 const m=await import('./src/brief-progress.js');
 let dismissed=0,refreshed=0;const refresh=()=>{refreshed++};void refresh;
 m.makeDismissHandler(()=>{dismissed++})();assert.equal(dismissed,1);assert.equal(refreshed,0);assert.equal(m.makeDismissHandler.length,1);
 assert.equal(m.dismissLabel,'不再提示');
 assert.equal(m.retryable({attempts:1}),true);assert.equal(m.retryable({attempts:2}),false);assert.equal(m.cappedLine,'已重试 2 次仍未通过，不再自动重发');
 assert.equal(m.waitingLine(5,0,'上次更新没做完'),'5 个新点等着挂进网：上次更新没做完');
 assert.equal(m.waitingLine(5,3,'x'),'5 个新点（来自 3 篇）等着挂进网：x');
 assert.equal(m.leftMessage({failed:0,pending:0,done:9,dismissed:1}),'');
 const prog=src('refresh-status.jsx'),main=src('main.jsx');
 assert.match(prog,/makeDismissHandler\(onDismiss\)/);assert.match(prog,/canRetry\.length>0/);
 assert.match(main,/onDismiss=\{dismissBriefFailures\}/);
 assert.doesNotMatch(main.slice(main.indexOf('async function dismissBriefFailures'),main.indexOf('const closeBriefPanel')),/refreshNow/);
});
test('briefHeadline leads with readable picks, reports incomplete count, and handles 0-pick PARTIAL / RUNNING / SUCCESS',()=>{
 assert.equal(briefHeadline({status:'RUNNING',published_picks:4,counts:{failed:1,pending:2}}),'处理中');
 assert.equal(briefHeadline({status:'PARTIAL',published_picks:6,counts:{failed:1,pending:0}}),'今日精选可读 6 篇 · 另有 1 项未完成');
 assert.equal(briefHeadline({status:'PARTIAL',published_picks:6,counts:{failed:0,pending:0}}),'今日精选可读 6 篇');
 assert.equal(briefHeadline({status:'PARTIAL',published_picks:0,counts:{failed:1,pending:0}}),'这次更新没有产出新精选');
 assert.equal(briefHeadline({status:'SUCCESS',published_picks:0,counts:{failed:0,pending:0}}),'简报已就绪');
 assert.equal(briefHeadline({status:'SUCCESS',published_picks:5,counts:{failed:0,pending:0}}),'今日精选可读 5 篇');
 const prog=src('refresh-status.jsx');
 assert.match(prog,/briefHeadline\(job\)/);
 assert.match(prog,/今日精选可读 \{job\.published_picks\} 篇/);
});
