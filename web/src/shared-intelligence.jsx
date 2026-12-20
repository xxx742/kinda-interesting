import React,{useContext} from 'react';
import {TrioContext} from './trio-context.js';
import {Sources} from './editorial-deep.jsx';
import MethodCard,{overlapNotes} from './method-card.jsx';

// 4394 reading trio: the way back from a section, explanation or method to the question it answers on the map.
const short=t=>t.length>30?t.slice(0,30)+'…':t;
function TrioChips({list,onNode}){
 if(!list?.length)return null;
 return <p className="trio-chip-row">{list.map(c=><button type="button" key={c.ladder+c.node} className="trio-chip" onClick={()=>onNode(c)}>关联图 · {c.type==='up'?'它在回答':'它打开的问题'}「{short(c.text)}」</button>)}</p>;
}

// `nested`: shown under a chapter heading (book B), so group titles drop out of the page outline.
function MethodGroups({a,onSave,saved,onlyId,arrivedId,renderLinks,renderLinkEntry,testArtifacts={},nested=false}){
 const trio=useContext(TrioContext),chips=trio?.chips?.[a.analysis_id];
 const shown=a.methods.filter(m=>!onlyId||m.id===onlyId),overlaps=overlapNotes(a.methods);
 const card=(m,i)=><div key={m.id} data-trio-method={a.analysis_id+':'+m.id}><TrioChips list={chips?.methods[m.id]} onNode={trio?.onNode}/><MethodCard m={m} index={i} arrived={m.id===arrivedId} overlaps={onlyId?[]:overlaps[m.id]||[]} testArtifact={testArtifacts[m.id]} saveState={saved.includes(m.id)?(testArtifacts[m.id]?'已由测试写入':'已保存'):null} onSave={onSave&&(()=>onSave(m.id))} linkEntry={renderLinkEntry?.(m)} links={renderLinks?.(m)}/></div>;
 if(onlyId)return shown.map(m=>card(m,a.methods.indexOf(m)));
 const source=shown.filter(m=>m.origin_type==='SOURCE_DERIVED'),ai=shown.filter(m=>m.origin_type!=='SOURCE_DERIVED');
 return <>
  {!shown.length&&<p>本篇没有独立的方法候选。</p>}
  {chips&&Object.keys(chips.methods).length>0&&<p className="trio-note">标了「关联图」的方法，对应关联图里这篇在回答的问题；点它回到那个问题。</p>}
  {source.length>0&&<section className="method-group"><h2 data-toc={nested?undefined:'1'}>基于来源的方法 · {source.length}</h2><p className="reader-context">AI 依据原文整理的结构；作者未必明确提出或命名。</p>{source.map((m,i)=>card(m,i))}</section>}
  {ai.length>0&&<section className="method-group"><h2 data-toc={nested?undefined:'1'}>可复用框架候选 · {ai.length}</h2><p className="reader-context">AI 改编或新提议，超出原文表述。</p>{ai.map((m,i)=>card(m,source.length+i))}</section>}
 </>;
}

const CONFIDENCE={HIGH:'较高',MEDIUM:'中等',LOW:'较低',UNDETERMINED:'无法判断'};
const COVERAGE={DIRECT:'来源直接讨论',PARTIAL:'来源只能部分推出',INSUFFICIENT:'来源未涉及'};
// The asked question and its direct answer, ahead of the full research. Absent on open research and on v1 records.
function QuestionAnswer({question,answer,item}){
 return <section className="research-answer">
  <small>研究问题</small><h3>{question}</h3>
  <p className="primary-answer">{answer.verdict}</p>
  <p>{answer.reasoning}</p>
  <p className="answer-meta">{COVERAGE[answer.source_coverage]} · 把握{CONFIDENCE[answer.confidence]}</p>
  <p><b>什么会改变这个回答：</b>{answer.what_would_change}</p>
  {answer.evidence.length>0&&<Sources anchors={[{label:'回答依据',evidence:answer.evidence}]} item={item}/>}
 </section>;
}

export default function SharedIntelligence({analysis:a,item,methodsOnly=false,nested=false,onSave,saved=[],onlyId=null,arrivedId=null,renderLinks,renderLinkEntry,testArtifacts}){
 const valid=a.status==='SUCCESS',trio=useContext(TrioContext),chips=trio?.chips?.[a.analysis_id];
 const refs=id=>{const anchors=(a.anchors||[]).filter(x=>x.paragraph_ids.at(-1)===id);return anchors.length?<Sources anchors={anchors} item={item}/>:null};
 if(!valid)return <article className="reader-document"><p role="alert">未采用的模型原稿 · 只读，不可保存或确认</p><p>{a.diagnostic}</p><pre style={{whiteSpace:'pre-wrap',overflowWrap:'anywhere'}}>{a.raw_output_text}</pre></article>;
 return <article className={methodsOnly?"reader-document framework-reading shared-frameworks":"reader-document editorial-deep"} aria-label={methodsOnly?'共享研究方法候选':'共享深度研究候选'}>
 {!methodsOnly?<><section className="reading-depth research-orientation" data-reading-section="即时理解"><h2>01 · 即时理解</h2>{a.answer&&a.research_question?.text&&<QuestionAnswer question={a.research_question.text} answer={a.answer} item={item}/>}{a.title!==item.title&&<h3 className="research-title">{a.title}</h3>}<div className="primary-interpretation"><small>核心判断</small><p>{a.text}</p></div>{refs('lead')}<section className="incremental-understanding"><h3>理解增量</h3><p>{a.understanding_gains}</p></section></section><section className="reading-depth" data-reading-section="主要论证"><h2>02 · 主要论证</h2>{chips&&<p className="trio-note">标了「关联图」的小节，回答的是关联图里的那个问题；点它回到图中。</p>}{a.sections.map((section,n)=><section key={n} data-trio-section={a.analysis_id+':'+n}><h3>{section.heading}</h3><TrioChips list={chips?.sections[n]} onNode={trio?.onNode}/>{section.paragraphs.map(p=><React.Fragment key={p.id}><p>{p.text}</p>{refs(p.id)}</React.Fragment>)}</section>)}</section><section className="reading-depth critical-review" data-reading-section="批判审阅"><h2>03 · 批判审阅</h2>{a.alternatives.map((x,n)=><section key={n} data-trio-alt={a.analysis_id+':'+n}><h3>{x.heading}</h3><TrioChips list={chips?.alternatives[n]} onNode={trio?.onNode}/><p>{x.text}</p>{x.distinguishing_evidence&&<p><b>如何区分：</b>{x.distinguishing_evidence}</p>}</section>)}{a.reversal_conditions?.length>0&&<section className="reversal-conditions"><h3>改变判断的条件</h3><dl>{a.reversal_conditions.map((c,n)=><React.Fragment key={n}><dt>{c.condition}</dt><dd>{c.effect}</dd></React.Fragment>)}</dl></section>}<details className="reader-footnote"><summary>来源与解释局限</summary><p>{a.boundary}</p></details></section></>:<MethodGroups a={a} nested={nested} onSave={onSave} saved={saved} onlyId={onlyId} arrivedId={arrivedId} renderLinks={renderLinks} renderLinkEntry={renderLinkEntry} testArtifacts={testArtifacts}/>}
 {methodsOnly&&<p className="reader-context">来源边界：{a.boundary}</p>}
 </article>;
}
