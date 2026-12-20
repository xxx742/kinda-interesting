// 有点意思: pure helpers for the cards band, the 问题 page and 问题深入. No fetch, no React.
import {capCopy,isCapReason} from './cap-copy.js';
export const DEEP_PARTS=['conditions','divergences','answered','missing'];
export const DEEP_LABEL={conditions:'条件对照',divergences:'分歧',answered:'回答到哪一步',missing:'还缺什么'};
export const GRADE_LEGEND='作者证明 = 作者给出证据；作者解释 = 作者的看法，未经证明';
export const DEEP_BUTTON='放在一起想深（约 6 万 Token，约 1–2 分钟）';

// Fallback for payloads saved before the server returned a source-aware short title.
export function shortTitle(title){
 let t=String(title||'').trim();
 t=(t.split(/[：:｜|，,？?！!（(]/)[0]||'').trim()||t;
 const c=[...t];return c.length<=16?t:c.slice(0,15).join('')+'…';
}

// The progress line while a 问题深入 job runs: three separate model calls.
export function progressNote(job){
 if(!job||job.state==='IDLE')return '';
 if(job.state==='RUNNING')return {counter:'正在找反例（1/3）',deep:'正在写对照（2/3）',vcheck:'正在逐句核验（3/3）'}[job.step]||'正在准备…';
 if(job.state==='FAILED')return '没有生成'+(job.failed_step?'（卡在 '+({counter:'找反例',deep:'写对照',vcheck:'核验'}[job.failed_step]||job.failed_step)+'）':'')+'：'+(job.error||'未知原因')+'；不会自动重试。';
 return '';
}

export function parisTime(iso){
 if(!iso)return '';
 const d=new Date(iso);if(Number.isNaN(d.getTime()))return '';
 return d.toLocaleString('zh-CN',{hour12:false,month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit'});
}

// Left list: qualified mechanisms in server order; growing ones are separate. "本周 +N" only when N>0.
export const weekLabel=n=>n>0?'本周 +'+n:'';
export function defaultMid(net){return net?.qualified?.[0]?.mid||net?.growing?.[0]?.mid||null}
export function findMechanism(net,mid){return [...(net?.qualified||[]),...(net?.growing||[])].find(m=>m.mid===mid)||null}

// A pick-card line: the card's own sentence, clipped for one line by CSS, never by cutting characters here.
/** 12-02 plan / 12-07: 有意思在哪 lists only points judged 有意思; any other tier stays out of it. A point with no tier (older payload) is kept.
 *  12-10 (user, D1 = keep): a point that sits in a net question (in_net, set by the server) is shown whatever its old tier. */
export const interestingPoints=points=>(points||[]).filter(p=>p&&(!p.tier||p.tier==='有意思'||p.tier==='常识可用'||p.in_net));  // 12-10 (user): the retired 常识可用 tier is shown
export const pickLine=card=>interestingPoints(card?.points)[0]?.this_source||'';
export const hasPoints=card=>!!card&&interestingPoints(card.points).length>0;

// Only cards with a present, non-empty text may be shown; the band is hidden entirely otherwise.
export const bandCards=cards=>(Array.isArray(cards)?cards:[]).filter(c=>c&&c.this_source&&c.quote&&c.title).slice(0,3);
export const quoteLabel=kind=>kind==='episode'?'转录（机器）':'原文';

// Settings: only whole non-negative Token numbers are sent.
export function capValue(text){
 const t=String(text).trim();
 if(!/^\d{1,9}$/.test(t))return null;
 return Number(t);
}

// 今日 top card (12-06 r4): one card in the 资料库 visual language. Tabs 精选 / 最近发布 on top, then 「网今天长了什么」 with the 去向条. Every number comes from
// GET /api/youdianyisi/today-band (stored files only); nothing here fetches or calls a model.
export const BAND_TITLE='网今天长了什么';
import {RUNNING_LINE} from './focus-hold.js';
export const BRIEF_TAB_LABEL={picks:'精选',recent:'最近发布'};
export const bandGrew=b=>!!b&&b.counts.new_questions>0;
// The band is drawn every day (a day without a run shows zeros, never an earlier day's data), unless the 有点意思 switches are not both off.
export const bandShown=b=>!!b&&b.available===true&&b.enabled!==false&&!!b.counts;
const waitingOf=b=>({points:Math.max(0,+(b?.waiting?.points)||0),articles:Math.max(0,+(b?.waiting?.articles)||0),reason:b?.waiting?.reason||null});
// One entry per destination, in the fixed order of the bar. n = points; rest = points that have a card but were not attached yet (dashed, not clickable).
export const BAND_DEST=[['new','长出新问题','is-bridge'],['attached','挂进已有问题','is-linked'],['pool','留在池里','is-pool']];
export function bandSegments(b){
 const rows=b?.new_list||[],w=waitingOf(b);
 const segs=BAND_DEST.map(([id,label,cls])=>({id,label,cls,n:rows.filter(r=>r.dest===id).length}));
 return [...segs,{id:'rest',label:'等着挂进网',cls:'is-rest',n:w.points}];
}
// Nothing grew today (no new point, nothing waiting): the caption says so and there is no bar.
export const bandQuiet=b=>!b||((+b.counts?.new_points||0)===0&&waitingOf(b).points===0&&!(b.new_list||[]).length);
// 12-11 (user): the band follows the latest Update (b.since), not the calendar day; the caption names that Update's local time.
const PARIS_MD=new Intl.DateTimeFormat('zh-CN',{month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',hour12:false});
export const updateStamp=iso=>{const t=Date.parse(iso||'');if(!Number.isFinite(t))return '';const p=Object.fromEntries(PARIS_MD.formatToParts(new Date(t)).map(x=>[x.type,x.value]));return `${p.month}-${p.day} ${p.hour}:${p.minute}`};
// 12-17 (user): while the Update's cards and attach still run in the background, the band never says 0 / 没长出新东西; it says 正在长 with moving dots.
export const bandGrowing=b=>!!b?.growing;
// 12-17 (user): while the Update itself runs, the caption is the running line (the band's time would already be this Update's, not the last one).
export const bandCaption=(b,running=false)=>{const at=b?.since?updateStamp(b.since):'';
 if(running)return {lead:RUNNING_LINE,rest:'',dots:true};
 if(bandGrowing(b))return {lead:'今日网正在长',rest:'',dots:true};
 if(!at)return bandQuiet(b)?{lead:'网今天没有长出新东西',rest:''}:{lead:BAND_TITLE,rest:` · +${b.counts.new_points} 新点 · ${b.counts.new_questions} 新问题`};
 return bandQuiet(b)?{lead:'上次更新今日没长出新东西',rest:` · ${at}`}:{lead:'上次更新今日网长了什么',rest:` · ${at}`}};  // 12-11 (user): headline keeps only the Update's time; the counts are in the bar and legend below
export function bandWaitNote(b){
 const w=waitingOf(b);if(!w.points)return '';
 return `另有 ${w.points} 个新点${w.articles>0?`（来自 ${w.articles} 篇）`:''}这次没挂进网：${isCapReason(w.reason)?capCopy(w.reason):'上次更新没做完'}，下次更新时接着挂。`;
}
// Which group is open: the user's click wins (clicking the open one closes it); until then 长出新问题 when there is one.
export const bandDefaultGroup=b=>bandSegments(b).find(s=>s.id==='new'&&s.n>0)?'new':null;
export const bandToggleGroup=(current,id)=>current===id?'':id;
export const bandOpenGroup=(choice,b)=>choice===null||choice===undefined?bandDefaultGroup(b):choice;
// New-question group: per question (only the first one has its sentence and dots in the payload), its points.
export function bandNewQuestions(b){
 const rows=(b?.new_list||[]).filter(r=>r.dest==='new'),q=b?.new_question,order=[];
 for(const r of rows)if(!order.includes(r.mid))order.push(r.mid);
 return order.map(mid=>{const own=q&&q.mid===mid?q:null,dots=own?.dots||[];
  return {mid,name:own?.name||rows.find(r=>r.mid===mid)?.question_name||'',question:own?.question||'',dots,today:dots.filter(d=>d.new).length,before:dots.filter(d=>!d.new).length,points:rows.filter(r=>r.mid===mid)}});
}
export function bandAttachedGroups(b){
 const by=Object.fromEntries((b?.new_list||[]).map(r=>[r.pid,r]));
 return (b?.attached_groups||[]).map(g=>({mid:g.mid,name:g.name,points:g.pids.map(p=>by[p]).filter(Boolean)})).filter(g=>g.points.length);
}

// 12-07: an episode that is simply not in the 网 (no point, nothing waiting, nothing in the pool) gets no caption under the thumbnail.
export const hideRailCaption=(kind,info)=>kind==='episode'&&info?.points!==0&&!(info?.pool||0)&&!(info?.waiting||0);
