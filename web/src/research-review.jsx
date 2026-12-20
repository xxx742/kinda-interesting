import React,{createContext,useContext,useEffect,useState} from 'react';
import DeepV2Reading from './deep-v2.jsx';
import {humanSupportStatus,humanStatus,humanUsage,humanMessage} from './plain-codes.js';

const Sources=createContext(null);
const time=ms=>`${Math.floor(ms/60000).toString().padStart(2,'0')}:${Math.floor(ms/1000%60).toString().padStart(2,'0')}`;
const origin={SOURCE_DERIVED:'来源方法整理',AI_ADAPTED:'AI 适配 · 待验证',AI_PROPOSED:'AI 新提出 · 待验证'};

function ReviewReferences({refs=[]}){
 const entries=useContext(Sources),aliases=Object.keys(entries);
 if(!refs.length)return null;
 return <details className="step-evidence review-references"><summary>来源依据（{refs.length} 处范围）</summary>{refs.map((r,i)=>{
  const a=entries[r.span_id],b=entries[r.end_span_id||r.span_id];
  const keys=aliases.slice(aliases.indexOf(r.span_id),aliases.indexOf(r.end_span_id||r.span_id)+1);
  return <blockquote key={i}><small>{time(a.start_ms)}–{time(b.end_ms)} · ASR 待核对</small><p>{keys.map(k=>entries[k].quote).join('\n')}</p><button className="evidence-link" onClick={()=>window.dispatchEvent(new CustomEvent('transcript-navigate',{detail:{segmentId:a.segment_id}}))}>定位转录片段 →</button></blockquote>;
 })}</details>;
}

function ReviewAtom({atom}){
 return <div className={'atomic '+atom.support_status.toLowerCase()} data-review-atom><small>{humanSupportStatus(atom.support_status)} · 模型原标签</small><p>{atom.text}</p><ReviewReferences refs={atom.evidence}/></div>;
}

function ResearchMap({map}){
 return <details className="review-map"><summary>阶段 1 · 研究地图 · {map.topics.length} 个主题 / {map.methods.length} 个方法线索</summary><h2>{map.title}</h2>{map.topics.map(t=><section className="review-map-topic" key={t.id}><h3>{t.title}</h3><p>{t.claim}</p><ReviewReferences refs={t.anchors}/>{t.cases.length>0&&<><h4>案例与过程线索</h4>{t.cases.map((c,i)=><div key={i}><p>{c.lead}</p><ReviewReferences refs={c.anchors}/></div>)}</>}<h4>待澄清问题</h4><ul>{t.questions.map((q,i)=><li key={i}>{q}</li>)}</ul></section>)}<h2>阶段 1 · 方法候选索引</h2>{map.methods.map(m=><section className="review-map-method" key={m.id}><small>{origin[m.origin_type]}</small><h3>{m.name}</h3><p>{m.basis}</p><ReviewReferences refs={m.anchors}/><p>{m.adaptation}</p></section>)}<h2>阶段 1 · 来源不确定性</h2>{map.uncertainties.map((u,i)=><section key={i}><p>{u.issue}</p><ReviewReferences refs={u.anchors}/></section>)}</details>;
}

function ReviewMethods({methods}){
 return <section id="review-methods" className="method-candidates"><h2>阶段 2 · 全部七个方法候选</h2><p>归属与正文均为模型原输出。机制按原来的单个命题对象展示，未转为有效 Deep；此处不提供保存或发布。</p>{methods.map(m=><article className="method-candidate review-method" key={m.id}><small>{origin[m.origin_type]}</small><h3>{m.name}</h3><ReviewAtom atom={m.description}/><h4>核心机制</h4><ReviewAtom atom={m.mechanism}/>{m.procedure.length>0&&<><h4>操作步骤或运作关系</h4><ol>{m.procedure.map((a,i)=><li key={i}><ReviewAtom atom={a}/></li>)}</ol></>}<h4>适用条件</h4>{m.conditions.map((a,i)=><ReviewAtom atom={a} key={i}/>)}<h4>局限</h4>{m.limits.map((a,i)=><ReviewAtom atom={a} key={i}/>)}<h4>方法整体来源</h4><ReviewReferences refs={m.evidence}/><h4>超出来源的适配说明</h4><p>{m.adaptation}</p></article>)}</section>;
}

export default function ResearchReview({item}){
 const [value,setValue]=useState(null),[error,setError]=useState('');
 useEffect(()=>{
  const controller=new AbortController();setValue(null);setError('');
  fetch('/api/research-review/e255-two-stage?source_revision='+encodeURIComponent(item._revision),{signal:controller.signal}).then(async r=>{const v=await r.json();if(!r.ok)throw Error(v.error||'草稿暂不可用');return v}).then(setValue).catch(e=>{if(e.name!=='AbortError')setError(e.message)});
  return()=>controller.abort();
 },[item._revision]);
 if(error)return <p role="alert">未采用草稿暂不可用：{error}。没有启动生成。</p>;
 if(!value)return <p role="status">正在读取既有研究草稿…</p>;
 return <Sources.Provider value={value.aliases}><article className="research-review reader-document" aria-label="未采用研究草稿">
  <aside className="review-notice" role="note"><h2>未采用研究草稿 · 只读</h2><p>模型已完整返回，但七个方法的机制字段是对象，契约要求数组，校验失败。下方展示既有输出全文；没有重新生成、修复、采用或保存为有效 Deep。</p><p>来源 / AI 推断 / 未核实标签保留模型原值，部分标签有误；引用能定位机器稿，不证明音频准确或主张成立。</p></aside>
  <nav className="review-contents" aria-label="草稿阅读导航"><a href="#review-synthesis">Stage 2 研究正文</a><a href="#review-methods">全部七个方法</a><a href="#review-local-notes">本地审阅意见</a></nav>
  <ResearchMap map={value.stage1}/>
  <section id="review-synthesis"><h2>Stage 2 · 研究正文</h2><DeepV2Reading analysis={value.stage2} item={item} Atom={ReviewAtom} reviewOnly/></section>
  <ReviewMethods methods={value.stage2.method_candidates}/>
  <section id="review-local-notes" className="review-local-notes"><h2>本地审阅意见 · 不属于模型原文</h2>{value.review_notes.map((n,i)=><p key={i}>{n}</p>)}</section>
  <details className="review-run-details"><summary>原始运行与结构校验记录</summary>{value.receipts.map((r,i)=><p key={r.run||i}>第 {i+1} 步 · {humanStatus(r.status)}{humanUsage(r.usage)?' · '+humanUsage(r.usage):''}{r.latency_seconds!=null?` · ${r.latency_seconds} 秒`:''}</p>)}<ul>{value.validation_errors.map((e,i)=><li key={i}>{humanMessage(e.message||'结构校验要求字段类型不一致')}（期望：{e.expected}，实际：{e.returned}）</li>)}</ul><a href={value.source_url} target="_blank" rel="noreferrer">发布方原始页面 ↗</a></details>
 </article></Sources.Provider>;
}
