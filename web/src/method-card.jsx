import React,{useState} from 'react';

// One card for every source-grounded method or lens. Hierarchy follows the saved
// framework reader (FrameworkPresentation): identity → central question → structured
// mechanism / conditions / steps → scope and evidence status → collapsed detail.
// Model text is shown as written; detected inconsistencies are disclosed, never corrected.
export const ORIGIN={
 SOURCE_DERIVED:['基于来源的 AI 重构','结构由 AI 依据原文整理；作者未必明确提出或命名此框架'],
 AI_ADAPTED:['AI 改编','AI 把来源中分散的条件重组为新的检查结构，超出原文表述'],
 AI_PROPOSED:['AI 新提议','受来源启发、未经验证的新结构'],
};
const NUMERAL={'两':2,'二':2,'三':3,'四':4,'五':5,'六':6};

export function consistencyNotes(m){
 const notes=[];const hit=m.name.match(/([两二三四五六])(层|类|个|步|项|种|重|维|条)/);
 const parts=m.framework_type==='OPERATIONAL'?m.steps.length:m.dimensions.length;
 if(hit&&parts&&NUMERAL[hit[1]]!==parts)notes.push(`名称称“${hit[0]}”，但实际列出 ${parts} 项。保留模型原文，未修改。`);
 return notes;
}
function grams(m){
 const text=(m.framework_type==='OPERATIONAL'?[...m.inputs,...m.steps.map(s=>s.action)]:m.dimensions.map(d=>d.name+d.meaning)).join('')+(m.use||'');
 const out=new Set();for(let i=0;i<text.length-1;i++)out.add(text.slice(i,i+2));return out;
}
// Lexical overlap only flags pairs worth reading side by side; it is not a semantic verdict.
export function overlapNotes(methods){
 const g=methods.map(grams),notes={};
 methods.forEach((a,i)=>methods.forEach((b,j)=>{if(j<=i)return;const inter=[...g[i]].filter(x=>g[j].has(x)).length,score=inter/Math.min(g[i].size,g[j].size||1);if(score>=0.2){(notes[a.id]||=[]).push(b.name);(notes[b.id]||=[]).push(a.name)}}));
 return notes;
}

function Evidence({refs,label='来源依据'}){
 if(!refs?.length)return null;
 return <details className="method-detail"><summary>{label}（{refs.length}）</summary>{refs.map((r,i)=><blockquote key={i}><small className="evidence-locator">原文引文</small><p>{r.quote}</p>{(r.id||r.paragraph_id)&&<button className="evidence-link" onClick={()=>window.dispatchEvent(new CustomEvent('article-navigate',{detail:{evidenceId:r.id||r.paragraph_id,quote:r.quote}}))}>定位原文段落 →</button>}</blockquote>)}</details>;
}

function Structure({m,names}){
 if(m.framework_type==='OPERATIONAL')return <section className="method-structure"><h4 className="method-structure-label">操作步骤</h4><ol className="method-steps">{m.steps.map((s,i)=><li key={i}><h5>{s.action}</h5><p>{s.choice}</p></li>)}</ol></section>;
 return <>
  {m.relations?.length>0?<section className="mechanism-overview method-mechanism"><h4 className="method-structure-label">机制</h4><ol>{m.relations.map((r,i)=><li key={i}><strong>{names.get(r.from_dimension)||r.from_dimension}</strong><span>→</span><strong>{names.get(r.to_dimension)||r.to_dimension}</strong><p>{r.mechanism}</p></li>)}</ol></section>
   :m.dimensions?.length>0&&<section className="method-structure"><h4 className="method-structure-label">关键维度</h4><p className="method-dimension-names">{m.dimensions.map(d=>d.name).join(' · ')}</p></section>}
  {m.branches?.length>0&&<section className="method-structure"><h4 className="method-structure-label">不同条件下的结果</h4><div className="decision-branches">{m.branches.map((b,i)=><article key={i}><span>条件 {i+1}</span><h4>{b.condition}</h4><p>{b.outcome}</p></article>)}</div></section>}
 </>;
}

function Details({m}){
 const op=m.framework_type==='OPERATIONAL',signals=m.observations&&(m.observations.supports?.length||m.observations.weakens?.length);
 const label=op?'输入、机制与判断标准':'维度'+(signals?'与检验信号':'说明');
 return <details className="method-detail method-more"><summary data-toc="3" data-toc-label={`${m.name} · ${op?'判断标准':'维度'}`}>{label}</summary>
  {op?<>
   <h4>所需输入</h4><ul>{m.inputs.map((t,i)=><li key={i}>{t}</li>)}</ul>
   {m.mechanism&&<><h4>为何有效</h4><p>{m.mechanism}</p></>}
   {m.criteria&&<><h4>判断标准</h4><p><b>成功：</b>{m.criteria.success}</p><p><b>失败或升级：</b>{m.criteria.failure_or_escalation}</p></>}
  </>:<>
   <div className="dimension-list">{m.dimensions.map(d=><article key={d.id}><h4>{d.name}</h4><p className="dimension-context">{d.meaning}</p></article>)}</div>
   {signals>0&&<><h4>检验信号</h4>{m.observations.supports?.length>0&&<p><b>支持：</b>{m.observations.supports.join('；')}</p>}{m.observations.weakens?.length>0&&<p><b>削弱：</b>{m.observations.weakens.join('；')}</p>}</>}
  </>}
 </details>;
}

export default function MethodCard({m,index,arrived=false,overlaps=[],testArtifact=null,saveState=null,onSave,linkEntry,links}){
 const [label,description]=ORIGIN[m.origin_type]||[m.origin_type,''];
 const [linksOpen,setLinksOpen]=useState(false);
 const names=new Map((m.dimensions||[]).map(d=>[d.id,d.name]));
 const flags=[...consistencyNotes(m),...(overlaps.length?[`与“${overlaps.join('”“')}”内容相近，可能重复；请对照阅读。`]:[])];
 const scope=m.applies_within||m.limits,evidence=m.evidence?.length||0;
 return <article className={'method-card'+(arrived?' is-arrived':'')} data-framework-id={m.id} id={'method-'+index}>
  <header>
   <small className="method-kicker">方法 {index+1} · {m.framework_type==='OPERATIONAL'?'操作步骤':'解释机制'}</small>
   <h3 data-toc="2">{m.name}</h3>
   <p className="method-meta"><span className={'origin-chip origin-'+(m.origin_type||'').toLowerCase()} title={description}>{label}</span>{testArtifact?<span className="test-chip" title={testArtifact.reason}>测试写入 · Agent 工程验证 · 非你的保存</span>:saveState&&<span>{saveState}</span>}</p>
  </header>
  {m.question&&<p className="method-question">{m.question}</p>}
  {m.use&&<p className="method-use">{m.use}</p>}
  <Structure m={m} names={names}/>
  {(scope||evidence>0)&&<dl className="method-scope">
   {m.applies_within&&<><dt>适用范围</dt><dd>{m.applies_within}</dd></>}
   {m.limits&&<><dt>局限</dt><dd>{m.limits}</dd></>}
   <dt>证据状态</dt><dd>{evidence?`${evidence} 处原文依据 · 来源陈述未独立核实`:'未单列原文依据'}</dd>
  </dl>}
  {flags.map((f,i)=><p className="method-flag" key={i}>{f}</p>)}
  <Details m={m}/>
  <Evidence refs={m.evidence}/>
  {m.origin_type!=='SOURCE_DERIVED'&&m.adaptation&&<details className="method-detail"><summary>AI 添加了什么</summary><p>{m.adaptation}</p></details>}
  {(onSave||linkEntry)&&<div className="method-actions">{onSave&&<button disabled={!!saveState} onClick={onSave}>{saveState||'保存此方法'}</button>}{linkEntry&&React.cloneElement(linkEntry,{open:linksOpen,onToggle:()=>setLinksOpen(v=>!v)})}</div>}
  {linksOpen&&links}
 </article>;
}

// Lens records from Deep v2 share the explanatory shape; adapt without inventing fields.
export function lensAsMethod(lens,i){return {id:'lens:'+i,name:lens.name,question:lens.question,origin_type:'SOURCE_DERIVED',framework_type:'EXPLANATORY',dimensions:lens.dimensions,relations:lens.relations,applies_within:lens.applies_within,evidence:lens.evidence,use:'',limits:''}}
