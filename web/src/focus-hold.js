// 12-07 r4: the Daily Brief never asks the user to choose during or after an Update.
// While an Update runs, 精选 keeps showing the selection it already showed; the moment the job has ended and the new snapshot
// has its own selection, the list switches to it by itself. Pure helpers, so the transition is testable without a browser.

// shown: the selection record the list showed last (or null); rec: the selection of the current snapshot (null while it has none,
// or while it still carries the previous snapshot's); running: an Update is in progress.
// Returns the record to show and whether it is the held previous one.
export function focusHold({shown,rec,running}){
 if(!rec)return {show:shown||null,holding:Boolean(shown)};
 if(!shown||rec.selection_id===shown.selection_id)return {show:rec,holding:false};
 return running?{show:shown,holding:true}:{show:rec,holding:false};
}

export const RUNNING_LINE='正在更新，新的推荐好了会自动换上';  // 12-17: drawn with moving dots (busy), not a full stop

// What the status strip above 精选 says. kind 'retry' is the only one that carries a button (a failed selection calls a model, so
// it stays an explicit click). Nothing here ever asks the user to generate, continue or choose.
export function focusStatusView({fb,running,hasPicks,hasFallback}){
 if(!fb?.active)return {kind:'none'};
 // 12-17 (user): during an Update this strip says nothing; RUNNING_LINE is the band's caption above (today-band), not a box in the list.
 if(running)return {kind:'none'};
 const state=fb.state;
 if(fb.current===false||state==='READY'||state==='RUNNING')return {kind:'none'};
 const g=fb.generation,kept=hasPicks?'下面仍是上一次的精选。':hasFallback?'下面是规则排序的备用结果，不是 Focus 推荐。':'';
 if(state==='FAILED'){
  const why=g?.interrupted?'上次研究关注选择被中断，结果未知。':`研究关注选择没有成功${g?.last_error?'：'+String(g.last_error).slice(0,80):''}。`;
  return {kind:'retry',text:why+kept,button:g?.allowed?'重试 · 再用 1 次调用':null};
 }
 if(state==='BUDGET_EXHAUSTED')return {kind:'quiet',text:`今日研究关注调用额度已用完（${g?.calls_used}/${g?.budget}）；${kept||'下次更新时会再试。'}`};
 return {kind:'quiet',text:'这个快照的研究关注推荐还没有生成；下次更新时会自动继续。'+kept};
}
