import React,{useState,useEffect,useRef} from 'react';
import './youdianyisi.css';
import {logView} from './view-log.js';
import {getJSON,useJSON,AiTag} from './youdianyisi.jsx';
import {DEEP_LABEL,GRADE_LEGEND,DEEP_BUTTON,weekLabel,defaultMid,findMechanism,progressNote,parisTime,shortTitle} from './youdianyisi.js';
// 有点意思 · 问题: the mechanism question net. Opening the page, selecting a question and showing a stored 问题深入 never call a model;
// nothing here calls a model (想深 removed 12-11).
const ROLE={'例证':'','限定':'限定','反例':'反例'};

function Member({m,onOpenSource,kindOf}){
 return <article className="yds-member">
  <div className="yds-tags"><span className="yds-grade" data-grade={m.support_grade}>{m.support_grade}</span>{ROLE[m.role]&&<span className="yds-role">{ROLE[m.role]}</span>}{m.is_new&&<span className="yds-new">新</span>}{m.origin==='RESEARCH_IMPORT'&&<span className="yds-import">研究导入</span>}</div>
  <p className="yds-text">{m.text}</p>
  {m.condition&&<p className="yds-cond">条件：{m.condition}</p>}
  <blockquote className="yds-quote"><small>{kindOf?.(m.key)==='episode'?'转录（机器）':'原文'}</small>{m.quote}</blockquote>
  <button className="yds-source" onClick={()=>onOpenSource(m.key)}>{m.title} →</button>
 </article>;
}

function Sources({list,onOpenSource}){
 return <span className="yds-srcs">{list.map(s=><button key={s.pid} className={s.counter?'yds-ctr':''} title={s.title} onClick={()=>onOpenSource(s.key)}>{s.counter?'反例 · ':''}《{s.short_title??shortTitle(s.title)}》</button>)}</span>;
}

// 12-11 (user): 想深 removed from every page; its 3 stored results are in private-data/backups/2026-12-11-deep.
export default function QuestionsPage({csrf,onOpenSource,reloadKey,kindOf}){
 const {data:net,error}=useJSON('/api/youdianyisi/net',[reloadKey]);
 const [mid,setMid]=useState(null);
 const sel=findMechanism(net,mid||defaultMid(net));
 useEffect(()=>{if(sel)logView('question',sel.mid)},[sel?.mid]);
 if(error)return <section className="yds-empty" aria-label="问题" role="alert"><h2>读取失败</h2><p>{error}</p></section>;
 if(!net)return <section className="yds-empty" aria-label="问题" role="status"><p>正在读取…</p></section>;
 if(!net.qualified.length&&!net.growing.length)return <section className="yds-empty" aria-label="问题"><h2>问题网正在建立</h2><p>这里会放跨来源连起来的机制问题：每个问题下是各篇文章里的实例，附原文。现在还没有可显示的内容。</p></section>;
 const item=m=><button key={m.mid} className="yds-qitem" aria-current={sel?.mid===m.mid} onClick={()=>setMid(m.mid)}>
  <strong>{m.question}</strong><small>{m.n_sources} 篇 · {m.n_members} 个实例{m.new_week>0&&<> · <span className="yds-week">{weekLabel(m.new_week)}</span></>}{m.type&&' · '+m.type}</small></button>;
 return <section className="yds-questions" aria-label="问题">
  <nav className="yds-qlist" aria-label="问题列表">
   <h1>问题</h1><p>跨来源连起来的机制问题 · AI 解读</p>
   {net.qualified.map(item)}
   {net.growing.length>0&&<details className="yds-growing"><summary>还在长的 · {net.growing.length}</summary>{net.growing.map(item)}</details>}
  </nav>
  <div className="yds-qdetail">{sel&&<div key={sel.mid}>
   <h2>{sel.question}</h2>
   <p className="yds-sentence">{sel.sentence}</p>
   <p className="yds-legend"><AiTag/>{GRADE_LEGEND}</p>
   {sel.domains.map(d=><section className="yds-domain" key={d.domain}><h3>{d.domain}</h3>{d.members.map(m=><Member key={m.pid} m={m} onOpenSource={onOpenSource} kindOf={kindOf}/>)}</section>)}
  </div>}</div>
 </section>;
}
