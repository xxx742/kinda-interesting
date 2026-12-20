import React,{useEffect,useRef,useState} from 'react';
export {researchGraph} from './net-research.js';

export function ResearchQuestion({q,materials,onOpen,onBack}){
 return <div className="net-panel-in"><button className="net-back" onClick={onBack}>← 问题目录</button>
 <div className="net-kline">研究候选 · {q.type}</div><h2 className="net-qname">「{q.name}」</h2>
 <p className="net-qsent">{q.question}</p><p>{q.sentence}</p><div className="net-pc"><b>会看到什么</b><p>{q.predicts}</p><b>什么情况下不一样</b><p>{q.distinguishing}</p></div>
 <p className="net-muted">引文已逐字核对；跨篇解释尚未成立，不参与日常挂接。</p>
 <div className="net-relh">来自 {new Set(q.members.map(m=>m.work_key)).size} 篇独立作品</div>
 {materials.map(m=><article key={m.uid} className="net-pc"><b>{m.title}</b><p className="net-muted">{m.role} · {m.domain}</p><p>{m.condition}</p>
 <blockquote>{m.quote}</blockquote><button className="net-btn" onClick={()=>onOpen(m)}>打开原文，定位到引文</button></article>)}</div>;
}

export function ResearchOriginal({material:m,onBack}){
 const [state,set]=useState(null),mark=useRef(null);
 useEffect(()=>{const abort=new AbortController();set(null);
  fetch('/api/youdianyisi/research-original?'+new URLSearchParams({mid:m.mid,pid:m.id}),{signal:abort.signal})
   .then(async r=>{const v=await r.json();if(!r.ok)throw Error(v.error||'原文读取失败');return v}).then(set)
   .catch(e=>{if(!abort.signal.aborted)set({error:e.message})});return ()=>abort.abort();
 },[m.mid,m.id]);
 useEffect(()=>{if(state&&!state.error)mark.current?.scrollIntoView({block:'center'})},[state]);
 return <section className="net-panel-in net-research-original" aria-label="研究材料原文"><div className="net-original-nav"><button className="net-back" onClick={onBack}>← 回到「{m.question}」的来源</button></div>
 <div className="net-kline">研究候选 · 已存原文</div><h2>{m.title}</h2>
 {!state?<p>正在读取原文…</p>:state.error?<p role="alert">{state.error}</p>:<div className="net-original-body">{state.before}<mark ref={mark}>{state.quote}</mark>{state.after}</div>}</section>;
}
