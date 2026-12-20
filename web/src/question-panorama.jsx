// S1 (2026-11-29): the question panorama — one standing question, every source's answer side by side. Read only:
// nothing here posts or calls a model. Sources open in their own Reader via the callbacks the app already has.
import React from 'react';
import {groupByAnchor,standingList,sourceCount,verdictLabel,stanceOf,promotedNote,excludedNote,answersOf,textOf,quoteKind,canLocate,VERIFIED,anchorText} from './question-panorama.js';

const ORIGIN={APPROVED_DEFAULT:'常驻问题 · 已批准的默认问题',PROMOTED:'常驻问题 · 自动升格',STANDING:'常驻问题'};

// My Insights → 问题: standing questions under the anchor they serve.
export function StandingList({atlas,selectedId,onOpen}){
 if(!atlas)return <p role="status">正在读取常驻问题…</p>;
 if(!standingList(atlas).length)return <p className="collection-note">还没有常驻问题。</p>;
 return <>{groupByAnchor(atlas).map(g=><section key={g.anchor||'rest'} className="pano-group" data-anchor-group={g.anchor||'rest'} aria-label={g.anchor?'上位问题 '+g.anchor:'其他常驻问题'}>
  <h3 className="pano-group-head"><small>{g.anchor?'核心研究方向':'未归入核心方向'}</small>{g.text}</h3>
  {g.items.map(e=><button type="button" key={e.id} className={'collection-card question-card origin-induced'+(selectedId===e.id?' is-selected':'')} onClick={()=>onOpen(e.id)}><span>
   <small className="question-origin">{ORIGIN[e.origin]||ORIGIN.STANDING}</small><h3>{e.text}</h3>
   <small className="question-counts">{sourceCount(e)} 篇在回答{verdictLabel(e)?' · '+verdictLabel(e)+'（AI 解读）':''}</small></span></button>)}</section>)}</>;
}

function Answer({a,entry,kind,onLocate,sk}){
 const q=textOf(a.quote),alt=a.alternative,rev=a.reversal;
 return <div className="pano-answer">
  {a.question&&a.question!==entry.text&&<small className="pano-member">它写的问题：{a.question}</small>}
  <p>{textOf(a.answer)}</p>
  {q&&<blockquote><small>{quoteKind(kind)}</small>{q}</blockquote>}
  {q&&canLocate(kind)&&a.qid&&<button type="button" className="lg-link" onClick={()=>onLocate(sk,a.qid)}>在原文中定位 →</button>}
  {(alt||rev)&&<details className="pano-fold"><summary>另一种解释与推翻条件</summary>{alt&&<p><b>另一种解释：</b>{alt}</p>}{rev&&<p><b>什么会推翻它：</b>{rev}</p>}</details>}
 </div>;
}

export function Panorama({entry,atlas,onOpenSource,onLocate}){
 const c=entry.compare,vl=verdictLabel(entry),titleOf=k=>entry.sources.find(s=>s.key===k)?.title||k;
 const anchors=(entry.anchors||[]).filter(id=>anchorText(atlas,id));
 return <article className="pano reader-document" aria-label="问题全景">
  <p className="pano-lead">{ORIGIN[entry.origin]||ORIGIN.STANDING} · {sourceCount(entry)} 篇来源在回答{promotedNote(entry)&&<> · {promotedNote(entry)}</>}</p>
  {anchors.length>0&&<p className="lg-muted pano-anchors">上位问题：{anchors.map(id=>anchorText(atlas,id)).join('；')}</p>}
  {vl&&<section className="pano-compare" aria-label="来源之间的比较"><small className="lg-kicker">来源之间 · {vl} · AI 解读</small>
   {c.why&&<p>{c.why}</p>}
   {Array.isArray(c.sources)&&c.sources.map(k=>stanceOf(entry,k)?<p key={k} className="pano-stance"><b>《{titleOf(k)}》</b>{stanceOf(entry,k)}</p>:null)}</section>}
  {!entry.sources.length&&<p className="lg-muted">还没有通过核验的回答。</p>}
  {entry.sources.map(s=><section key={s.key} className="pano-source" data-pano-source={s.key}>
   <small className="lg-kicker">{s.kind_label}{s.generated_at?' · '+s.generated_at.slice(0,10):''} · 回答为 AI 解读</small>
   <h3><button type="button" className="text-button pano-title" title="在 Reader 中打开这篇的读透笔记" onClick={()=>onOpenSource(s.key,answersOf(s)[0]?.qid)}>《{s.title}》 →</button></h3>
   {answersOf(s).map((a,i)=><Answer key={i} a={a} entry={entry} kind={s.kind_label} sk={s.key} onLocate={onLocate}/>)}</section>)}
  {entry.excluded>0&&<p className="lg-muted pano-excluded" role="note">{excludedNote(entry.excluded)}</p>}
 </article>;
}
