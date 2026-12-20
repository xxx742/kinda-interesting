import React from 'react';
import MethodCard,{lensAsMethod,overlapNotes} from './method-card.jsx';

// Deep Reader v2 preview: synthesis, argument-v2 depth, evidence audit, then
// source lenses kept apart from AI framework candidates. Nothing here confirms claims.
const confidence={HIGH:'把握：高',MEDIUM:'把握：中等',LOW:'把握：低',UNDETERMINED:'把握：无法判断'};
const continuation={WORTH_DEEPER:'值得继续深入',SUFFICIENT_HERE:'读到这里已足够',NOT_WORTH:'不值得进一步分析'};
const followup={INVESTIGATE_EXTERNALLY:'值得到来源之外调查',NOT_NEEDED:'不需要进一步调查',UNCLEAR:'尚不确定'};
const origin={USER_ENTERED:'你的问题',RF_SUGGESTED:'研究关注建议问题',AI_FRAMED:'AI 从来源提炼'};

// Consecutive claims with the same status show the label once, reducing repetition.
function Claims({atoms,item,Atom,highlight}){return atoms.map((x,n)=><Atom key={n} atom={x} item={item} highlight={highlight} hideLabel={n>0&&atoms[n-1].support_status===x.support_status}/>)}

export function LensView({lens,testArtifact}){return <MethodCard m={lens.dimensions&&!lens.framework_type?{...lensAsMethod(lens,0),id:lens.id||'lens:0'}:lens} index={0} testArtifact={testArtifact} saveState={testArtifact?'已由测试写入':'已保存'}/>}

function Synthesis({a,item,Atom,highlight}){
 const s=a.synthesis;
 return <>
  {s.answer&&<section className="deep-v2-answer"><small>直接回答 · {confidence[s.answer.confidence]}</small><p className="central-claim">{s.answer.verdict}</p><p className="deep-v2-change"><b>什么会改变这个判断：</b>{s.answer.what_would_change}</p></section>}
  <section className="deep-v2-synthesis"><small>概念综合 · 绑定本来源</small><h3 className="research-title">{s.headline}</h3><Claims atoms={s.body} item={item} Atom={Atom} highlight={highlight}/></section>
  <section className="deep-v2-reach"><div><h4>来源能证明</h4><Claims atoms={s.evidence_reach.establishes} item={item} Atom={Atom}/></div><div><h4>来源不能证明</h4><ul>{s.evidence_reach.does_not_establish.map((t,i)=><li key={i}>{t}</li>)}</ul></div></section>
 </>;
}

export default function DeepReaderV2({analysis:a,item,Atom,highlight}){
 const q=a.research_question||{};
 return <article className="reasoning-reading reader-document deep-reader-v2">
  <div className="review-state">Deep v2 · {a.mode==='QUESTION_LED'?'问题引导':'来源引导'} · AI 分析</div>
  <section className="reading-depth research-orientation" data-reading-section="核心理解"><h2>01 · 核心理解</h2>
   <div className="research-question"><small>{q.text?origin[q.origin]:origin.AI_FRAMED}</small><p>{q.text||a.core_question}</p></div>
   {!a.synthesis.answer&&a.text&&<section className="deep-v2-answer"><small>核心判断</small><p className="central-claim">{a.text}</p></section>}
   <Synthesis a={a} item={item} Atom={Atom} highlight={highlight}/>
  </section>
  <section className="reading-depth" data-reading-section="主要论证"><h2>02 · 主要论证</h2>
   {a.adequacy==='INSUFFICIENT'?<p className="reader-context">来源证据不足以形成因果论证链；以下只保留作者主张与证据边界。</p>:a.steps.map((step,i)=><section className="reasoning-chapter" id={'analysis-'+step.id} key={step.id}><h3>论证 {i+1}</h3><Claims atoms={step.parts} item={item} Atom={Atom} highlight={highlight}/>{step.assumptions.length>0&&<details><summary>这一步的成立条件</summary><Claims atoms={step.assumptions} item={item} Atom={Atom}/></details>}</section>)}
  </section>
  <section className="reading-depth" data-reading-section="证据审计"><h2>03 · 证据审计</h2>
   <section><h3>支持的证据</h3><Claims atoms={a.evidence_audit.supporting} item={item} Atom={Atom}/></section>
   <section><h3>反面或缺失的证据</h3><Claims atoms={a.evidence_audit.missing_or_contrary} item={item} Atom={Atom}/></section>
   {a.evidence_audit.evidence_needed.length>0&&<section><h3>还需要什么证据</h3><ul>{a.evidence_audit.evidence_needed.map((t,i)=><li key={i}>{t}</li>)}</ul></section>}
  </section>
  <section className="reading-depth critical-review" data-reading-section="批判审阅"><h2>04 · 批判审阅</h2>
   {a.key_assumptions.length>0&&<section><h3>关键假设</h3><Claims atoms={a.key_assumptions} item={item} Atom={Atom}/></section>}
   {a.competing_explanations.length>0&&<section><h3>竞争解释</h3>{a.competing_explanations.map((r,n)=><section key={n}><Claims atoms={r.parts} item={item} Atom={Atom}/><p><b>可区分预测：</b>{r.different_prediction}</p><p><b>需要观察：</b>{r.evidence_needed}</p><p><b>取舍：</b>{r.judgment}</p></section>)}</section>}
   {a.reversal_conditions.length>0&&<section><h3>反证与逆转条件</h3><Claims atoms={a.reversal_conditions} item={item} Atom={Atom}/></section>}
   <details className="reader-footnote"><summary>来源与解释局限</summary><p>{a.boundary}</p></details>
  </section>
  <section className="reading-depth" data-reading-section="延伸"><h2>05 · 延伸</h2>
   {a.theory_links.length>0&&<section><h3>已有理论</h3>{a.theory_links.map((t,i)=><p key={i}><b>{t.name}</b> <small>{t.attribution==='AUTHOR_CITED'?'作者提及':'AI 引入 · 非来源引用'}</small><br/>{t.relevance}<br/><small>局限：{t.limits}</small></p>)}</section>}
   {a.next_questions.length>0&&<section><h3>值得追问</h3><ul>{a.next_questions.map((t,i)=><li key={i}>{t}</li>)}</ul></section>}
   <p className="deep-v2-continuation"><b>本来源 · {continuation[a.continuation.verdict]}</b>：{a.continuation.reason}</p>
   {a.research_followup?<p className="deep-v2-continuation"><b>背后的问题 · {followup[a.research_followup.verdict]}</b>：{a.research_followup.reason}</p>:<p className="reader-context">此版本（r{a.guidance_revision||'2.0'}）把“这篇来源”和“背后的问题”合并判断；r2.2 起分开给出。</p>}
  </section>
  <details className="source-reconstruction"><summary>核对作者主张与完整来源观察</summary><h4>作者主张</h4>{a.source_thesis&&<p>{a.source_thesis}</p>}<Claims atoms={a.source_thesis_parts} item={item} Atom={Atom}/><h4>来源观察</h4><Claims atoms={a.observations} item={item} Atom={Atom}/></details>
 </article>;
}

export function V2Methods({analysis:a,item,Atom,FrameworkPresentation,onSave,saved=[],testArtifacts={}}){
 const f=a.transferable_framework,lenses=a.lenses.map(lensAsMethod),overlaps=overlapNotes(lenses);
 return <div className="framework-reading reader-document deep-reader-v2-methods">
  <section className="method-group"><h2 data-toc="1">基于来源的方法 · {lenses.length}</h2><p className="reader-context">AI 依据原文整理的结构；作者未必明确提出或命名。</p>
   {a.normalizations?.length>0&&<p className="method-flag">结构修正：删除了 {a.normalizations.length} 条端点未声明的关系，其余内容未改写；原稿保留在运行记录中。</p>}
   {a.recovered_offline&&<p className="reader-context">此版本在契约修复后由已计费原稿离线采用，未新增模型调用。</p>}
   {lenses.length?lenses.map((m,i)=><MethodCard key={m.id} m={m} index={i} overlaps={overlaps[m.id]||[]} testArtifact={testArtifacts[m.id]} saveState={saved.includes(m.id)?(testArtifacts[m.id]?'已由测试写入':'已保存'):null} onSave={onSave&&(()=>onSave(m.id))}/>):<p className="reader-context">来源没有可单独重构的分析结构。</p>}
  </section>
  <section className="method-group"><h2 data-toc="1">可复用框架候选</h2>
   {f.status==='PROPOSED'&&<div className="deep-v2-provenance"><small>{f.origin==='AI_ADAPTED'?'AI 改编作者结构':'AI 新提议'} · 未采用</small><p><b>作者已有：</b>{f.author_already_has}</p><p><b>AI 增加：</b>{f.ai_adds}</p>{onSave&&<button disabled={saved.includes('framework')} onClick={()=>onSave('framework')}>{saved.includes('framework')?'已保存':'保存此框架候选'}</button>}</div>}
   <FrameworkPresentation framework={f} item={item}/>
  </section>
 </div>;
}
