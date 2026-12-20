import React,{useState,useEffect} from 'react';
// Local assembly only: a saved method plus evidence from its own source, packaged for the
// reader to take elsewhere. Nothing here asks a model about the user's question.
export default function ApplyKnowledge({nodes=[],csrf,emptyHint='',onExplore=null}){
 const[open,setOpen]=useState(false),[id,setId]=useState(''),[question,setQuestion]=useState(''),[preview,setPreview]=useState(null),[result,setResult]=useState(null),[error,setError]=useState(''),[busy,setBusy]=useState(false),[copied,setCopied]=useState(false);
 const node=nodes.find(n=>n.id===id)||nodes[0];
 useEffect(()=>{setPreview(null);setResult(null);setError('');setCopied(false)},[node?.id,node?.version,node?.source_revision,question]);
 async function assemble(generate=false){if(!node)return;setBusy(true);setError('');setCopied(false);try{const ref={id:node.id,version:node.version,source_revision:node.source_revision,item:node.item};const r=await fetch('/api/application-context'+(generate?'':'?'+new URLSearchParams(ref)),generate?{method:'POST',headers:{'Content-Type':'application/json','X-Workspace-CSRF':csrf},body:JSON.stringify({...ref,question})}:{cache:'no-store'});const out=await r.json();if(!r.ok)throw Error(out.error||'Context unavailable');setPreview(out);if(generate)setResult(out)}catch(e){setError(e.message);setResult(null)}finally{setBusy(false)}}
 if(!nodes.length)return emptyHint?<p className="reader-context apply-knowledge-empty">把方法用到我的问题：{emptyHint}</p>:null;
 return <section className="apply-knowledge" aria-label="Apply to a problem"><button aria-expanded={open} onClick={()=>setOpen(!open)}>把方法用到我的问题 · 打包材料，不调用 AI</button>{open&&<>
  <div className="apply-modes">
   <p><b>这里做什么：</b>把一个已保存的方法和它原来源中的证据打包成一段文字，供你自己思考或粘贴给你选择的 AI。有点意思 不会研究你的问题，也不会给出答案。</p>
   <p><b>想让 AI 直接研究你的问题？</b>用“读透 → 探索我的问题”：会针对本篇来源调用一次模型，产出新的分析。{onExplore&&<button className="apply-explore" disabled={!question.trim()} onClick={()=>onExplore(question.trim())}>带着下面的问题去“探索我的问题”</button>}</p>
  </div>
  <ol className="apply-steps">
   <li><label>1 · 选择方法<small>只列出本篇来源中的方法；证据也只来自这一篇。</small><select aria-label="Application Framework" value={node?.id||''} disabled={busy} onChange={e=>setId(e.target.value)}>{nodes.map(n=><option key={n.id} value={n.id}>{n.name} · {n.test_artifact?'测试写入（非你的保存）':n.state==='SAVED'?'已保存':'候选（未采用）'}</option>)}</select></label></li>
   <li><label>2 · 写下你要用它检查的问题<small>问题只会写进材料包的开头，说明你想用这个方法看什么；本地不会分析它。</small><textarea aria-label="Your problem" value={question} maxLength={4000} disabled={busy} onChange={e=>setQuestion(e.target.value)} placeholder="例如：我们团队要不要让 Agent 直接改库存？已知事实…缺什么证据…"/></label></li>
   <li><span className="apply-step-label">3 · 先看会打包什么</span><button disabled={busy} onClick={()=>assemble()}>预览方法与原文证据</button></li>
  </ol>
  {preview&&<div className="apply-preview"><h3>方法卡 · 来自原来源，不是对你问题的回答</h3><p><b>方法回答的问题：</b>{preview.card.question}</p><p><b>何时使用：</b>{preview.card.trigger}</p><p><b>需要你提供的事实：</b></p><ul>{preview.card.inputs.map((s,i)=><li key={i}>{s}</li>)}</ul><p><b>用它能得到：</b>{preview.card.expected_output}</p><p><b>边界：</b>{preview.card.boundary}</p><small>{preview.card.derivation}</small><details><summary>方法原文解释与选定证据（{preview.evidence.length}）</summary><pre className="context-preview">{preview.explanation}</pre><p>{preview.evidence_scope}</p>{preview.evidence.map((e,i)=><blockquote key={i}>{e.quote}<small className="evidence-locator">原文段落</small></blockquote>)}<a href={preview.reference}>在 有点意思 恢复来源版本</a></details>
   <p className="apply-step-label">4 · 生成材料包</p><button disabled={busy||!question.trim()||!csrf} onClick={()=>assemble(true)}>生成可复制材料包</button>{!question.trim()&&<small>先写下第 2 步的问题。</small>}</div>}
  {result&&<div className="apply-result"><h3>材料包 · Context Package（尚未发送给任何 AI）</h3><p className="reader-context">内容 = 你的问题 + 上面的方法卡 + 原文证据。它还没有回答你的问题；复制后由你决定交给谁分析。</p><textarea aria-label="Context Package" className="context-package" readOnly value={result.context_package} onFocus={e=>e.target.select()}/><button onClick={async()=>{try{await navigator.clipboard.writeText(result.context_package);setCopied(true)}catch{setError('剪贴板不可用；请选中上方文本手动复制。')}}}>复制材料包</button>{copied&&<p role="status">已复制；尚未发送到任何外部 AI。</p>}<small>粘贴到你选择的 AI 后，仍需审查它的推断与适用性。</small></div>}
  {busy&&<p role="status">正在校验本地版本和证据…</p>}{error&&<p role="alert">{error}</p>}</>}</section>
}
