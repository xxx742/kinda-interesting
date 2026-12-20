import {InspectorDivider} from './workspace-shell.jsx';
import {toast} from './toast.jsx';
import React,{useEffect,useLayoutEffect,useMemo,useRef,useState} from 'react';
import {contextGraph,proposeQuestions,layoutGraph,neighbourhood,nodeKind,wrapLabel,packLabels,zoomView,userSaved,mechanismLabel as mechanism,canonicalIds,scopeLeads} from './relation-graph.js';
import {humanModelName,humanProvider,humanStatus,humanContract,humanMessage} from './plain-codes.js';

const TYPE={COMPONENT_OF:'组成部分',DEEPENS:'深化',RELATED_BY_ANALOGY:'类比',CONTRASTS_WITH:'对照',OVERLAPS_WITH:'重叠'};
const DISP={RECOMMENDED:'质量评审：推荐',EXPLORATORY:'探索性候选（未经质量评审推荐）',NOT_RECOMMENDED:'质量评审：不建议建立'};
const KIND={SAVED:'已收藏框架',METHOD:'来源方法 · AI 候选',CHAPTER:'书籍章节'};
const SHORT_KIND={SAVED:'已收藏框架',METHOD:'方法候选',CHAPTER:'原书章节'};
const SYMMETRIC=['RELATED_BY_ANALOGY','OVERLAPS_WITH','CONTRASTS_WITH'];
const VERDICT={VALID:['有意义的关系','ok'],UNSUPPORTED:['认为有关，但原文引用不足 · 不能保存','no'],NO_MEANINGFUL_RELATIONSHIP:['没有实质关系','ai'],UNCERTAIN:['不确定','ai']};
const LEAD_LABEL={VALID:'AI：有意义',UNSUPPORTED:'AI：引用不足',NO_MEANINGFUL_RELATIONSHIP:'AI：无实质关系',UNCERTAIN:'AI：不确定'};
const DISP_SHORT={RECOMMENDED:'质量评审推荐',EXPLORATORY:'探索性',NOT_RECOMMENDED:'不建议建立'};
const state=n=>n.saved_framework_id?(n.user_confirmed?'已收藏 · 你已确认':'已收藏'):n.kind==='BOOK_CHAPTER'?'来源原文':'AI 候选 · 未保存';
const firstSentence=t=>(t||'').split(/(?<=[。；])/)[0];
const clip=(t,n)=>!t?'':t.length>n?t.slice(0,n-1)+'…':t;
const when=t=>{if(!t)return '';const d=new Date(t),p=n=>String(n).padStart(2,'0');return `${d.getFullYear()}-${p(d.getMonth()+1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`};

const MEMORY=new Map();

// Connections: one stable local network around an anchor, with an in-place Inspector. Shared by Reader and My Insights.
// Selecting never moves anything; only "从这里探索" changes the context, and it can always be undone.
export function RelationGraphView({knowledge,rf,anchor,centers=[],onCenter,describe,detail=()=>null,onOpen,legacyList,item,csrf,initialSelected=null,listHidden,onToggleList,onChanged}){
 // Selection, panel and lead visibility survive a remount (a knowledge reload after saving briefly unmounts the view).
 const kept=MEMORY.get(item)||{};
 const[explore,setExplore]=useState(null),[selected,setSelected]=useState(kept.selected??initialSelected),[showQuestion,setShowQuestion]=useState(true),[expand,setExpand]=useState(false),[showCandidates,setShowCandidates]=useState(kept.showCandidates??null);
 const[pane,setPane]=useState(kept.pane||'view'),[preset,setPreset]=useState(null),[showOther,setShowOther]=useState(false);
 useEffect(()=>{if(item)MEMORY.set(item,{selected,showCandidates,pane})},[item,selected,showCandidates,pane]);
 const discovery=useDiscovery(item,csrf,onChanged);
 const center=explore?{id:explore,basis:'EXPLORE'}:anchor;
 // A lead leaves the graph once its comparison was decided: saved ones return as stored relationships, rejected ones stay in the history.
 const results=useMemo(()=>latestResults(discovery.data),[discovery.data]);
 // Leads are preliminary: drawn by default only where there is no stored network yet; otherwise one click away.
 const hasStored=useMemo(()=>(knowledge?.relationships||[]).some(r=>r.binding_valid&&r.quality?.disposition==='RECOMMENDED'&&(r.a.id===anchor?.id||r.b.id===anchor?.id)),[knowledge,anchor?.id]);
 const leadsShown=showCandidates??!hasStored;
 // The centre is a lens: leads that touch it are direct; the page's other leads stay apart and are drawn only on request.
 const canon=useMemo(()=>canonicalIds(knowledge),[knowledge]);
 const scoped=useMemo(()=>scopeLeads((discovery.data?.latest?.candidates||[]).filter(c=>c.binding_valid&&!results[c.id]?.review),center?.id,canon),[discovery.data,results,center?.id,canon]);
 const candidates=useMemo(()=>leadsShown&&!explore?[...scoped.direct,...(showOther?scoped.other:[])]:[],[leadsShown,explore,scoped,showOther]);
 // Switching the centre keeps this view mounted (no reload); an exploration or selection of the previous centre ends.
 const lastAnchor=useRef(anchor?.id);
 useEffect(()=>{if(lastAnchor.current===anchor?.id)return;lastAnchor.current=anchor?.id;setExplore(null);setSelected(null)},[anchor?.id]);
 const graph=useMemo(()=>contextGraph(knowledge,{anchor:center?.id,expand,candidates}),[knowledge,center?.id,expand,candidates]);
 const questions=useMemo(()=>showQuestion?proposeQuestions(rf,graph,n=>describe(n.item)?.title||''):[],[rf,graph,showQuestion]);
 const layout=useMemo(()=>layoutGraph(graph,questions,describe),[graph,questions]);
 const keep=neighbourhood(graph,questions,selected);
 const problems=Object.fromEntries((knowledge?.assessments||[]).map(a=>[a.framework.id,a.problem]));
 const nodeById=Object.fromEntries((knowledge?.nodes||[]).map(n=>[n.id,{...n,problem:problems[n.id]}]));
 const name=id=>nodeById[id]?.kind==='BOOK_CHAPTER'?chapterTitle(nodeById[id],describe):nodeById[id]?.name;
 // Picking anything in the graph or in a list shows it in the 查看 panel.
 const show=id=>{setSelected(id);setPane('view')};
 const pick=id=>{setPane('view');setSelected(s=>s===id?null:id)};
 const compareLead=id=>{setPreset(id);setPane('discover')};
 const pending=Object.values(results).filter(r=>!r.review).length;
 const counts={rec:graph.relations.filter(r=>r.disposition==='RECOMMENDED').length,other:graph.relations.filter(r=>r.disposition!=='RECOMMENDED').length};
 const tools=<div className="relation-graph-toolbar">
  <span className="rg-context">{explore?<>正在从「{name(explore)}」探索 · <button className="text-button" onClick={()=>{setExplore(null);setSelected(initialSelected)}}>← 返回原始关联</button></>:center?<>中心：{centers.length>1&&onCenter&&centers.some(c=>c.id===center.id)?<select className="rg-center-select" aria-label="选择作为中心的框架或来源方法" value={center.id} onChange={e=>onCenter(e.target.value)}>{centers.map(c=><option key={c.id} value={c.id}>{c.name}{c.saved_framework_id?'':' · 未保存方法'}</option>)}</select>:<b>{name(center.id)}</b>} · {center.basis==='SAVED'?'已收藏框架 · 这个框架与其他框架的已存关系':center.basis==='METHOD'?'来源方法 · 未保存，选作中心不会保存':'本页主要来源方法（未保存）'}</>:'本页没有可作为中心的知识对象'}</span>
  {graph.anchor&&<span className="rg-controls">
   <span>已存关系 {graph.relations.length}（推荐 {counts.rec} · 其他 {counts.other}）</span>
   <label><input type="checkbox" checked={showQuestion} onChange={e=>setShowQuestion(e.target.checked)}/> AI 提议的问题</label>
   {(graph.hidden.second>0||expand)&&<button className="text-button" onClick={()=>setExpand(x=>!x)}>{expand?'收起二级关联':`展开二级关联（${graph.hidden.second}）`}</button>}
  </span>}
  {/* 收起列表 duplicated the global 专注阅读 (same layout on this tab), so the graph relies on 专注阅读. */}
 </div>;
 const strip=<DiscoveryStrip discovery={discovery} nodeById={nodeById} show={leadsShown} onShow={setShowCandidates} pending={pending} onDiscover={()=>setPane('discover')} exploring={!!explore} scoped={scoped} showOther={showOther} onShowOther={setShowOther} preDirect={(discovery.data?.preliminary?.pairs||[]).filter(p=>canon(p.a)===center?.id||canon(p.b)===center?.id).length}/>;
 if(!center||!graph.anchor)return <section className="relation-graph-view">{tools}<div className="relation-graph-empty"><h3>还不能显示关联</h3><p>这条内容还没有已收藏框架或来源方法。关系只来自已存记录或你主动发起的寻找，不会自动生成。</p>{legacyList}</div></section>;
 const panes=[['view','查看'],['discover','发现关联'],['record','记录']];
 return <section className="relation-graph-view" aria-label="局部知识图谱">
  {tools}{strip}
  <div className="relation-graph-body">
   <div className="relation-graph-canvas">
    <Canvas layout={layout} resetKey={center.id+'|'+expand}>
     {layout.labels.map((l,i)=><text key={i} x={l.x} y={l.y} textAnchor="middle" className="rg-heading">{l.text}</text>)}
     {layout.edges.map(e=><Edge key={e.id} e={e} keep={keep} selected={selected} onPick={pick} lead={e.candidate&&results[e.candidate.record]}/>)}
     {questions.map(q=><Box key={q.id} id={q.id} p={layout.P[q.id]} cls="question" lines={wrapLabel(q.text,20,1)} sub="AI 提议的问题 · 不保存" keep={keep} selected={selected} onPick={pick}/>)}
     {graph.nodes.map(n=>n.id===graph.anchor?<Anchor key={n.id} n={n} p={layout.P[n.id]} basis={center.basis} source={describe(n.item)} dims={n.dimension_names?.length?n.dimension_names:detail(n.id)?.dimensions||[]} keep={keep} selected={selected} onPick={pick}/>:<Box key={n.id} id={n.id} p={layout.P[n.id]} cls={'node kind-'+nodeKind(n)+(n.hop==='candidate'?' is-candidate':'')} lines={nodeLines(n,describe)} sub={nodeSub(n,describe)} keep={keep} selected={selected} onPick={pick}/>)}
     {graph.evidence.map(g=><Box key={g.id} id={g.id} p={layout.P[g.id]} cls={'evidence role-'+g.role} lines={[evidenceTitle(g,describe)]} sub={(g.role==='challenge'?'挑战 · ':'支持 · ')+g.items.length+' 段'+(describe(g.item)?.asr?'机器转录':'原文')} keep={keep} selected={selected} onPick={pick}/>)}
    </Canvas>
    <p className="relation-graph-legend"><span><i className="l-rec"/>质量评审推荐</span><span><i className="l-saved"/>你保存的</span><span><i className="l-exp"/>探索性候选</span><span><i className="l-cand"/>线索 · 文字比对</span><span><i className="l-ai"/>AI 提议 · 不保存</span></p>
   </div>
   <InspectorDivider/>
   <aside className="relation-inspector" aria-live="polite"><div className="relation-inspector-frame">
    <div className="rg-panes" role="tablist" aria-label="关联面板">{panes.map(([k,t])=><button key={k} role="tab" aria-selected={pane===k} className={pane===k?'is-active':''} onClick={()=>setPane(k)}>{t}{k==='discover'&&pending>0&&<span className="rg-badge">{pending}</span>}</button>)}</div>
    <div className="relation-inspector-scroll">
     {pane==='discover'?<DiscoverPane key={(preset||'all')+'|'+center.id} preset={preset} discovery={discovery} results={results} name={name} describe={describe} nodeById={nodeById} scoped={scoped} centre={name(center.id)}/>
     :pane==='record'?<RecordPane discovery={discovery} graph={graph} name={name} onShow={show} legacyList={legacyList}/>
     :<Inspector graph={graph} questions={questions} selected={selected} nodeById={nodeById} name={name} describe={describe} onPick={show} onOpen={onOpen} onExplore={id=>{setExplore(id);setSelected(id)}} exploring={explore} discovery={discovery} results={results} onCompare={compareLead}/>}
    </div>
   </div></aside>
  </div>
 </section>;
}

// The newest comparison of each lead, with its review decision.
function latestResults(data){const out={};for(const run of data?.semantic||[])for(const r of run.results)out[r.candidate_id]={...r,run};return out}

function useDiscovery(item,csrf,onChanged){
 const[data,setData]=useState(null),[busy,setBusy]=useState(''),[error,setError]=useState('');
 useEffect(()=>{setData(null);setError('');if(!item)return;let live=true;fetch('/api/connections?item='+encodeURIComponent(item)).then(r=>r.json()).then(d=>{if(live)d.error?setError(d.error):setData(d)}).catch(e=>live&&setError(String(e)));return()=>{live=false}},[item]);
 async function run(kind,body={}){setBusy(kind);setError('');try{const r=await fetch('/api/connections/'+kind,{method:'POST',headers:{'Content-Type':'application/json','X-Workspace-CSRF':csrf},body:JSON.stringify({item,...body})});const d=await r.json();if(!r.ok||d.error)throw Error(d.error||r.statusText);setData(d);if(kind==='review'){toast(body.decision==='SAVE'?'已保存关联':'已记录为不采纳');if(body.decision==='SAVE')onChanged?.()}}catch(e){setError(e.message)}finally{setBusy('')}}
 return {item,data,busy,error,find:()=>run('find'),refresh:()=>run('refresh'),compare:ids=>run('semantic',{candidates:ids}),review:(run_id,pair_id,decision)=>run('review',{run_id,pair_id,decision}),revalidate:run_id=>run('revalidate',{run_id})};
}

// One quiet line above the graph: what exists, what waits for review, and the result of the last action.
function DiscoveryStrip({discovery,nodeById,show,onShow,pending,onDiscover,exploring,scoped,showOther,onShowOther,preDirect}){
 const{data,error}=discovery;if(!discovery.item)return null;
 const pre=data?.preliminary,latest=data?.latest,stale=latest?.candidates.filter(c=>!c.binding_valid).length||0,outcome=data?.outcome;
 return <div className="rg-discovery" aria-live="polite">
  {!data&&!error?<span>正在读取已有的寻找记录…</span>:<>
   <span>{latest?<>本中心线索 <b>{scoped.direct.length}</b> 条{stale?`（本篇 ${stale} 条已失效）`:''} · 文字比对，不是已确立的关系</>:pre?.pairs.length?<>与本中心可能相关的已有对象 <b>{preDirect}</b> 个（本篇共 {pre.pairs.length}） · 尚未寻找</>:'没有发现明显重合的已有知识'}</span>
   {latest&&scoped.other.length>0&&<label title="这些线索的两端都不是当前中心"><input type="checkbox" checked={showOther} disabled={exploring||!show} onChange={e=>onShowOther(e.target.checked)}/> 显示本篇其他框架的线索（{scoped.other.length}）</label>}
   {pending>0&&<button className="text-button" onClick={onDiscover}>待审阅 {pending} →</button>}
   {latest&&<label><input type="checkbox" checked={show} disabled={exploring} onChange={e=>onShow(e.target.checked)}/> 在图中显示线索</label>}
  </>}
  {outcome&&<span className={'rg-outcome'+(outcome.changed?'':' is-quiet')}>{outcome.changed?outcomeText(outcome):outcome.message}</span>}
  {error&&<span role="alert" className="rg-error">{error}</span>}
 </div>;
}
function outcomeText(o){const d=o.diff;if(o.kind==='SEMANTIC')return o.provider==='fixture'?'测试夹具比较完成（不是模型结果）。':'比较完成，请在“发现关联”中审阅。';if(o.kind==='REVALIDATE')return '已按修正后的引用校验重新核对，未调用模型。';if(o.kind==='REVIEW')return o.decision==='SAVE'?'已保存为关系。':'已记录为不采纳。';if(!d)return '已记录本次寻找。';return o.kind==='REFRESH'?`核对完成：重新绑定 ${d.rebound.length} · 失效 ${d.stale.length} · 已存关系变化 ${(d.stored_changed||[]).length}`:`寻找完成：新增 ${d.added.length} · 不变 ${d.unchanged.length} · 不再出现 ${d.dropped.length}`}

// Pan (drag or two-finger scroll), zoom (buttons or pinch / ⌘-scroll), Fit to View, Reset View. No node dragging.
// Fitting never enlarges the graph beyond MAX_SCALE screen pixels per layout unit: on a large display the type keeps its
// approved size and the extra room stays empty. Manual zoom can still go further.
const MAX_SCALE=0.85;
const atMost=(v,size)=>{if(!size)return v;const w=Math.max(v.w,size.w/MAX_SCALE),h=Math.max(v.h,size.h/MAX_SCALE);return {x:v.x-(w-v.w)/2,y:v.y-(h-v.h)/2,w,h}};
export function Canvas({layout,resetKey,children}){
 const ref=useRef(null),drag=useRef(null);
 const[size,setSize]=useState(null);
 useLayoutEffect(()=>{const el=ref.current;if(!el)return;const measure=()=>{const r=el.getBoundingClientRect();setSize(s=>s&&Math.abs(s.w-r.width)<2&&Math.abs(s.h-r.height)<2?s:{w:r.width,h:r.height})};measure();const ro=new ResizeObserver(measure);ro.observe(el);return()=>ro.disconnect()},[]);
 const core=useMemo(()=>atMost(layout.core,size),[layout.core,size]),fit=useMemo(()=>atMost(layout.bounds,size),[layout.bounds,size]);
 const[view,setView]=useState(core),[height,setHeight]=useState(null),stage=useRef(null);
 // The stage fills the reader area down to its bottom edge (the legend below it included), so the page itself never
 // scrolls on this tab. Re-measured after every render (list toggles and discovery messages move it), applied on change.
 useLayoutEffect(()=>{const el=stage.current;if(!el)return;const t=el.getBoundingClientRect().top,sc=el.closest('.reading-scroll'),legend=el.parentElement.querySelector('.relation-graph-legend');
  const bottom=sc?sc.getBoundingClientRect().bottom-parseFloat(getComputedStyle(sc).paddingBottom||0):window.innerHeight-24;
  const h=Math.max(320,Math.floor(bottom-t-(legend?legend.offsetHeight+14:0)));if(Math.abs(h-(height||0))>2)setHeight(h)});
 useEffect(()=>{const fit=()=>setHeight(null);window.addEventListener('resize',fit);return()=>window.removeEventListener('resize',fit)},[]);
 useEffect(()=>{setView(core)},[resetKey,core.x,core.y,core.w,core.h]);
 const unit=()=>{const r=ref.current?.getBoundingClientRect();return r?Math.max(view.w/r.width,view.h/r.height):1};
 useEffect(()=>{const el=ref.current;if(!el)return;const wheel=e=>{e.preventDefault();const r=el.getBoundingClientRect(),u=Math.max(view.w/r.width,view.h/r.height);
  if(e.ctrlKey||e.metaKey){const at={x:view.x+(e.clientX-r.left-(r.width-view.w/u)/2)*u,y:view.y+(e.clientY-r.top-(r.height-view.h/u)/2)*u};setView(zoomView(view,fit,Math.exp(-e.deltaY/200),at))}
  else setView({...view,x:view.x+e.deltaX*u,y:view.y+e.deltaY*u})};
  el.addEventListener('wheel',wheel,{passive:false});return()=>el.removeEventListener('wheel',wheel)},[view,fit]);
 const down=e=>{if(e.target.closest('.rg-box,.rg-edge'))return;drag.current={x:e.clientX,y:e.clientY,view};e.currentTarget.setPointerCapture(e.pointerId)};
 const move=e=>{const d=drag.current;if(!d)return;const u=unit();setView({...d.view,x:d.view.x-(e.clientX-d.x)*u,y:d.view.y-(e.clientY-d.y)*u})};
 const up=()=>{drag.current=null};
 const zoom=f=>setView(zoomView(view,fit,f));
 return <div className="rg-stage" ref={stage} style={height?{height}:undefined}>
  <svg ref={ref} viewBox={`${view.x} ${view.y} ${view.w} ${view.h}`} preserveAspectRatio="xMidYMid meet" role="img" aria-label="关联图" onPointerDown={down} onPointerMove={move} onPointerUp={up} onPointerCancel={up} className={drag.current?'is-panning':''}>
   <defs><marker id="rg-arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" className="rg-arrow"/></marker></defs>
   {children}
  </svg>
  <div className="rg-zoom" role="toolbar" aria-label="视图">
   <button onClick={()=>zoom(1.25)} aria-label="放大">＋</button><button onClick={()=>zoom(0.8)} aria-label="缩小">－</button>
   <button onClick={()=>setView(fit)}>适配视图</button><button onClick={()=>setView(core)}>重置视图</button>
  </div>
 </div>;
}

export function Box({id,p,cls,lines,sub,keep,selected,onPick}){
 if(!p)return null;const x=p.x-p.w/2,y=p.y-p.h/2,block=lines.length*16+(sub?15:0),top=p.y-block/2+12;
 return <g className={'rg-box '+cls+(selected===id?' is-selected':'')+(keep&&!keep.has(id)?' is-dim':'')} tabIndex="0" role="button" aria-label={lines.join('')} onClick={()=>onPick(id)} onKeyDown={e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();onPick(id)}}}>
  <rect x={x} y={y} width={p.w} height={p.h} rx="8"/>
  {lines.map((l,i)=><text key={i} x={p.x} y={top+i*16} textAnchor="middle" className="rg-title">{l}</text>)}
  {sub&&<text x={p.x} y={top+(lines.length-1)*16+16} textAnchor="middle" className="rg-sub">{sub}</text>}
 </g>;
}
function Anchor({n,p,basis,source,dims,keep,selected,onPick}){
 if(!p)return null;const x=p.x-p.w/2,y=p.y-p.h/2,lines=wrapLabel(n.name,12.5,2),dimLines=packLabels(dims,18,lines.length>1?1:2),dimTop=y+24+(lines.length-1)*19+22;
 return <g className={'rg-box anchor kind-'+nodeKind(n)+(selected===n.id?' is-selected':'')+(keep&&!keep.has(n.id)?' is-dim':'')} tabIndex="0" role="button" aria-label={n.name} onClick={()=>onPick(n.id)} onKeyDown={e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();onPick(n.id)}}}>
  <rect x={x} y={y} width={p.w} height={p.h} rx="10"/>
  {lines.map((l,i)=><text key={i} x={p.x} y={y+24+i*19} textAnchor="middle" className="rg-anchor-title">{l}</text>)}
  {dimLines.map((l,i)=><text key={i} x={p.x} y={dimTop+i*16} textAnchor="middle" className="rg-dims">{l}</text>)}
  <text x={p.x} y={y+p.h-12} textAnchor="middle" className="rg-sub">{clip(source?.publisher||source?.short||'',12)} · {basis==='SAVED'?state(n):basis==='EXPLORE'?'探索中心':'本页主要来源方法'}</text>
 </g>;
}
function Edge({e,keep,selected,onPick,lead}){
 const target=e.kind==='evidence'?e.evidence.id:e.kind==='question'?e.question.id:e.id;
 const saved=e.kind==='relation'&&userSaved(e.relation);
 const cls=e.kind==='relation'?'rel '+(saved?'USER_SAVED':e.relation.disposition):e.kind==='evidence'?'evl '+e.evidence.role:e.kind==='candidate'?'cand'+(lead?' has-verdict':'')+(e.candidate.context?' is-context':''):'ai';
 const on=keep&&!keep.has(e.id)?' is-dim':'';
 const label=e.kind==='candidate'?(lead?LEAD_LABEL[lead.status]:e.candidate.context?'他框架线索':'线索'):e.kind==='relation'?(saved?'已保存':TYPE[e.relation.type]||e.relation.type):'';
 return <g className={'rg-edge '+cls+(selected===target?' is-selected':'')+on} onClick={()=>onPick(target)}>
  <path className="rg-hit" d={e.d}/><path className="rg-line" d={e.d} markerEnd={e.kind==='relation'&&!SYMMETRIC.includes(e.relation.type)?'url(#rg-arrow)':undefined}/>
  {e.label&&<text x={e.label.x} y={e.label.y} textAnchor="middle" className="rg-label">{label}</text>}
  {e.pill&&<g className={'rg-pill'+(saved?' is-saved':'')}><rect x={e.pill.x-e.pill.w/2} y={e.pill.y-e.pill.h/2} width={e.pill.w} height={e.pill.h} rx="12"/>{wrapLabel(mechanism(e.relation),8,2).map((l,i,a)=><text key={i} x={e.pill.x} y={e.pill.y+(i-(a.length-1)/2)*14+4} textAnchor="middle" className="rg-pill-text">{l}</text>)}</g>}
 </g>;
}

// Readable labels from stored metadata only: the object's own name first, its source and kind second.
const chapterTitle=(n,describe)=>{const d=describe(n.item);return d?`${d.short}《${d.title}》${d.chapter}`:n.name};
function nodeLines(n,describe){const d=describe(n.item);if(n.kind==='BOOK_CHAPTER')return [clip(`${d?.short||'书籍'} · ${d?.chapter||'章节'}`,12),clip(d?.title||n.name,13)];return wrapLabel(n.name,13,2)}
function nodeSub(n,describe){const d=describe(n.item);return n.hop==='candidate'?'线索对象 · '+clip(d?.publisher||'',8):(n.kind==='BOOK_CHAPTER'?'原书原文':clip(d?.publisher||'',10)+' · '+SHORT_KIND[nodeKind(n)])}
const evidenceTitle=(g,describe)=>{const d=describe(g.item);return clip(d?(d.kind==='book'?`${d.short} ${d.chapter}`:`${d.publisher} ${d.short}`):'来源',12)};
function location(e){return e.paragraph_id.startsWith('text-seg-')?'转录片段 '+Number(e.paragraph_id.slice(9)):'原文段落'}
const clock=ms=>{const t=Math.floor(ms/1000);return Math.floor(t/60)+':'+String(t%60).padStart(2,'0')};
// The quote inside its own passage. Neighbouring passages stay labelled and separate, never joined into one sentence.
function Quote({e,describe,item}){
 const d=describe(item),c=e.context,open=()=>window.dispatchEvent(new CustomEvent('pi-open-evidence',{detail:e}));
 const note=e.note&&!e.note.startsWith('【')?' · AI 说明：'+e.note:'';
 if(!c)return <blockquote className="relation-quote"><p>{e.quote}</p><small>{d?.label||'来源'} · {location(e)} · 片段，无可恢复上下文{note}</small></blockquote>;
 return <blockquote className="relation-quote"><p>{c.clipped_start&&'…'}{c.text.slice(0,c.quote_start)}<mark>{c.text.slice(c.quote_start,c.quote_end)}</mark>{c.text.slice(c.quote_end)}{c.clipped_end&&'…'}</p>
  {(c.before||c.after)&&<details className="relation-neighbours"><summary>相邻内容</summary>{c.before&&<p><b>前一段（结尾）</b>{c.before}</p>}{c.after&&<p><b>后一段（开头）</b>{c.after}</p>}</details>}
  <small>{d?.label||'来源'} · {Number.isFinite(c.start_ms)?clock(c.start_ms)+'–'+clock(c.end_ms):location(e)}{d?.asr?' · 机器转录，未逐字听校':''}{c.fragment?' · 片段':''}{note} · <button className="link-button" onClick={open}>{d?.asr?'打开转录':'打开原文'}</button></small></blockquote>;
}
function Synthesis({rows}){return <div className="relation-synthesis">{rows.filter(([,t])=>t&&t!=='无').map(([k,t,c])=><section key={k} className={c}><h4>{k}</h4><p>{t}</p></section>)}</div>}
const Diagnostics=({rows=[],label='来源与运行记录'})=>rows.filter(Boolean).length?<details className="technical-diagnostics"><summary>{label}</summary>{rows.filter(Boolean).map((t,i)=><p key={i}>{t}</p>)}</details>:null;

// One model comparison: an AI interpretation with source quotes. Saving stores a relationship; it never confirms it.
function ResultCard({r,name,describe,nodeById,discovery}){
 const[label,cls]=VERDICT[r.status]||[humanStatus(r.status),'ai'],review=r.review,fixture=r.run.model?.provider==='fixture';
 const canSave=r.status==='VALID'&&r.binding_valid&&!review;
 // Runs checked by the first validator rejected side-prefixed paragraph ids (`A:p0063`); they can be re-checked offline.
 const recheck=!review&&!fixture&&r.status==='UNSUPPORTED'&&r.dropped_citations>0&&r.run.method==='connection-semantic-v1';
 const notes=[r.dropped_citations>0&&`${r.dropped_citations} 条引用无法在原文中定位，未采用`,!r.binding_valid&&'来源已变化，需要重新比较','引用只证明原文存在，不证明解释正确'].filter(Boolean);
 return <article className={'rg-result'+(fixture?' is-fixture':'')}>
  <small className="rg-meta">{fixture?'测试夹具（不是模型）':r.run.revalidation_of?'AI 比较 · 已按修正后的校验重新核对':'AI 比较'} · {when(r.run.created_at)}</small>
  <h4 className="rg-item-title">{name(r.a.id)} ↔ {name(r.b.id)}</h4>
  <div className="inspector-chips"><span className={'chip '+cls}>{label}</span>{r.relation_type&&<span className="chip">{TYPE[r.relation_type]}{r.direction==='A_TO_B'?'（左 → 右）':r.direction==='B_TO_A'?'（右 → 左）':''}</span>}<span className="chip ai">AI 解释</span></div>
  <Synthesis rows={[['判断',r.explanation,'agree'],['共同机制',r.shared_mechanism,'agree'],['差异',r.differences,'differ'],['适用限制',r.limits,'open'],['不确定之处',r.uncertainties,'open']]}/>
  {r.support.length>0&&<><h5>支持的原文</h5>{r.support.map((e,i)=><Quote key={i} e={e} describe={describe} item={nodeById[e.node_id]?.item}/>)}</>}
  {r.challenge.length>0&&<><h5>削弱或限定的原文</h5>{r.challenge.map((e,i)=><Quote key={i} e={e} describe={describe} item={nodeById[e.node_id]?.item}/>)}</>}
  <p className="rg-meta">{notes.join(' · ')}</p>
  <div className="inspector-actions">{review?<span className="chip">{review.decision==='SAVE'?'已保存为关系':'已不采纳'} · {when(review.created_at)}</span>:<>
   <button className="rg-primary" disabled={!canSave||!!discovery.busy} onClick={()=>discovery.review(r.run.run_id,r.pair_id,'SAVE')} title={canSave?'作为候选关系保存':'只有两端都有原文支持的“有意义关系”可以保存'}>保存为关系</button>
   <button disabled={!!discovery.busy} onClick={()=>discovery.review(r.run.run_id,r.pair_id,'REJECT')}>不采纳</button></>}</div>
  {recheck&&<button className="text-button" disabled={!!discovery.busy} onClick={()=>discovery.revalidate(r.run.run_id)}>按修正后的引用校验重新核对（不调用模型）</button>}
 </article>;
}

// 发现关联: find leads, pick up to three, start one AI comparison, review the results. Model details stay folded.
function DiscoverPane({preset,discovery,results,name,describe,nodeById,scoped,centre}){
 const data=discovery.data,latest=data?.latest,leads=scoped.direct,model=data?.model;
 const[chosen,setChosen]=useState(preset&&[...leads,...scoped.other].some(c=>c.id===preset)?[preset]:[]);
 const toggle=id=>setChosen(x=>x.includes(id)?x.filter(y=>y!==id):x.length<3?[...x,id]:x);
 const leadRow=c=><li key={c.id}><label><input type="checkbox" checked={chosen.includes(c.id)} onChange={()=>toggle(c.id)}/><span><span className="rg-row-title">{name(c.a.id)} ↔ {name(c.b.id)}</span><small className="rg-meta">共同词：{c.shared_terms.slice(0,5).join('、')}{c.records.length>1?` · 合并了 ${c.records.length} 条同一对的记录`:''}{results[c.id]?' · 上次：'+(VERDICT[results[c.id].status]||[''])[0]:''}</small></span></label></li>;
 const open=Object.values(results).filter(r=>!r.review),done=Object.values(results).filter(r=>r.review);
 const busy=discovery.busy,fixture=model?.provider==='fixture';
 return <>
  <h3 className="rg-pane-title">发现关联</h3>
  <p className="rg-meta">先寻找线索（本地文字比对，不调用模型），再选 1–3 条交给 AI 比较。线索不是已确立的关系。</p>
  <div className="rg-action-row">
   <button onClick={discovery.find} disabled={!!busy}>{busy==='find'?'正在寻找…':'寻找关联'}</button>
   {(latest||data?.stored_relations?.length>0)&&<button onClick={discovery.refresh} disabled={!!busy} title="按来源当前版本，重新核对已有线索和已存关系">{busy==='refresh'?'正在核对…':'刷新关联'}</button>}
   {latest&&<small className="rg-meta">上次寻找 {when(latest.created_at)}</small>}
  </div>
  <h4 className="rg-section">以「{centre}」为一端的线索 {leads.length}</h4>
  {leads.length?<ul className="rg-leads">{leads.map(c=>leadRow(c))}</ul>:<p className="rg-meta">{latest?'这次寻找没有以当前中心为一端的线索。':'还没有线索，先点“寻找关联”。'}</p>}
  {scoped.other.length>0&&<details className="rg-fold"><summary>本篇其他框架的线索 {scoped.other.length} · 两端都不是当前中心</summary><ul className="rg-leads">{scoped.other.map(c=>leadRow(c))}</ul></details>}
  {(leads.length>0||scoped.other.length>0)&&<>
   <button className="rg-primary rg-wide" disabled={!chosen.length||!model?.available||!!busy} onClick={()=>{discovery.compare(chosen);setChosen([])}}>{busy==='semantic'?'正在比较…':chosen.length?`用 AI 比较所选 ${chosen.length} 对`:'勾选线索后用 AI 比较'}</button>
   <p className="rg-meta">{fixture?'当前为测试夹具（不是模型），结果只用于检验流程。':model?.available?`将用 ${model.label} · 一次模型调用 · 结果由你审阅，不会自动保存。`:(model?.message||'模型当前不可用。')+' 不会改用其他模型。'}{!fixture&&<> <button className="link-button" onClick={()=>window.dispatchEvent(new CustomEvent('pi-open-settings'))}>在 Settings 更改</button></>}</p>
  </>}
  {open.length>0&&<><h4 className="rg-section">待审阅 {open.length}</h4>{open.map(r=><ResultCard key={r.run.run_id+r.pair_id} r={r} name={name} describe={describe} nodeById={nodeById} discovery={discovery}/>)}</>}
  {done.length>0&&<details className="rg-fold"><summary>已处理 {done.length}</summary>{done.map(r=><ResultCard key={r.run.run_id+r.pair_id} r={r} name={name} describe={describe} nodeById={nodeById} discovery={discovery}/>)}</details>}
  <Diagnostics label="来源与模型信息" rows={[model?.model&&('模型：'+humanModelName(model.model)),model?.provider&&('通道：'+humanProvider(model.provider)),model?.status&&('状态：'+humanStatus(model.status))]}/>
 </>;
}

// 记录: what is stored for this page and how it got there. Nothing here is needed for everyday reading.
function RecordPane({discovery,graph,name,onShow,legacyList}){
 const data=discovery.data,stored=data?.stored_relations||[],history=(data?.history||[]).slice().reverse();
 const inGraph=new Set(graph.relations.map(r=>r.id));
 const kind=h=>({FIND:'寻找',REFRESH:'刷新',SEMANTIC:h.provider==='fixture'?'AI 比较（测试夹具）':h.revalidation_of?'重新核对引用（未调用模型）':'AI 比较',REVIEW:h.decision==='SAVE'?'保存为关系':'不采纳'}[h.kind]);
 return <>
  <h3 className="rg-pane-title">记录</h3>
  <h4 className="rg-section">本页已存关系 {stored.length}</h4>
  {stored.length?<ul className="rg-rows">{stored.map(r=><li key={r.id}><button className="rg-row" disabled={!inGraph.has(r.id)} onClick={()=>onShow('rel:'+r.id)}><span className="rg-row-title">{name(r.a)} — {name(r.b)}</span><small className="rg-meta">{TYPE[r.type]} · {r.binding_valid?'版本有效':'已失效：'+r.issues.map(humanMessage).join('、')}</small></button></li>)}</ul>:<p className="rg-meta">本页没有已存关系。</p>}
  <Audit graph={graph} name={name}/>
  {history.length>0&&<details className="rg-fold"><summary>操作记录 {history.length}</summary><ol className="rg-history">{history.map(h=><li key={h.run_id}>{when(h.created_at)} · {kind(h)}{h.kind==='FIND'||h.kind==='REFRESH'?` · ${h.count} 条线索`:''}</li>)}</ol></details>}
  {legacyList&&<details className="rg-fold"><summary>以列表查看全部关系</summary>{legacyList}</details>}
 </>;
}

// Relationships the quality review advised against: kept for audit with their reasons, never drawn as counterevidence.
function Audit({graph,name}){
 if(!graph.rejected.length)return null;
 return <details className="rg-fold rg-audit"><summary>质量评审不建议建立的关系 {graph.rejected.length}</summary>
  <p className="rg-meta">依据现有证据不应建立这条关系，不代表两个来源互相反驳。</p>
  {graph.rejected.map(r=><div key={r.id} className="rg-audit-row"><span className="rg-row-title">{name(r.a.id)} — {name(r.b.id)}</span> <small className="rg-meta">{TYPE[r.type]}</small><p>{r.quality?.rationale||r.quality?.summary||r.reason}</p></div>)}
 </details>;
}

// 查看: whatever is selected in the graph. Nothing selected shows the relationships of the centre as a short index.
function Inspector({graph,questions,selected,nodeById,name,describe,onPick,onOpen,onExplore,exploring,results,discovery,onCompare}){
 const itemOf=id=>nodeById[id]?.item;
 const relRow=(r,from)=><button key={r.id} className="rg-row" onClick={()=>onPick('rel:'+r.id)}><span className="rg-row-title">{name(r.a.id===from?r.b.id:r.a.id)}</span><small className="rg-meta">{(r.disposition==='RECOMMENDED'||userSaved(r))&&mechanism(r)?mechanism(r)+' · ':''}{TYPE[r.type]} · {userSaved(r)?'已保存':DISP_SHORT[r.disposition]}</small></button>;
 const relEvidence=r=>{const sides=[...new Set(r.evidence.map(e=>e.node_id))];return <div className={sides.length>1?'relation-pair':''}>{sides.map(s=><div key={s}>{r.evidence.filter(e=>e.node_id===s).slice(0,3).map((e,i)=><Quote key={i} e={e} describe={describe} item={itemOf(s)}/>)}</div>)}</div>};
 if(!selected){
  const rels=graph.relations.filter(r=>r.a.id===graph.anchor||r.b.id===graph.anchor);
  return <>
   <small className="rg-meta">图的中心</small><h3 className="rg-pane-title">{name(graph.anchor)}</h3>
   <p className="rg-meta">点击图中的节点或连线，在这里查看说明与原文证据。点击只高亮，不会重排。</p>
   <h4 className="rg-section">关系 {rels.length}</h4>
   {rels.length?<div className="rg-rows">{rels.map(r=>relRow(r,graph.anchor))}</div>:<p className="rg-meta">中心还没有已存关系，可以在“发现关联”中寻找。</p>}
   {questions.length>0&&<><h4 className="rg-section">AI 提议的问题 · 不保存</h4><div className="rg-rows">{questions.map(q=><button key={q.id} className="rg-row" onClick={()=>onPick(q.id)}><span className="rg-row-title">{q.text}</span></button>)}</div></>}
  </>;
 }
 const q=questions.find(q=>q.id===selected);
 if(q)return <>
  <small className="rg-meta">AI 提议的研究问题 · 不保存</small><h3 className="rg-pane-title">{q.text}</h3>
  <div className="inspector-chips"><span className="chip prop">探索性组织假设，不代表你的观点</span></div>
  <p className="rg-body">依据研究关注中这个问题自带的关键词（{q.matched.join('、')}）与图中对象和已存关系的文字匹配得出。</p>
  {graph.mechanisms.length>0&&<Synthesis rows={[['一致',graph.mechanisms.map(m=>firstSentence(m.relation.quality?.shared_mechanism||m.relation.shared_mechanism)).filter(Boolean).join(' '),'agree'],['分歧',graph.mechanisms.map(m=>firstSentence(m.relation.quality?.differences||m.relation.differences)).filter(Boolean).join(' '),'differ'],['尚未解决',graph.mechanisms.map(m=>firstSentence(m.relation.quality?.limits||m.relation.limits)).filter(Boolean).join(' '),'open']]}/>}
  <Diagnostics rows={[q.rf_version&&('基线：'+humanContract(q.rf_version)),q.status&&('状态：'+humanStatus(q.status)),q.matched?.length&&('匹配关键词：'+q.matched.join('、'))]}/>
 </>;
 const r=graph.relations.find(r=>'rel:'+r.id===selected);
 if(r){const saved=userSaved(r);return <>
  <small className="rg-meta">{saved?'来自 AI 比较 · 你保存的关系':r.disposition==='RECOMMENDED'?'已存关系 · 质量评审推荐':'已存关系 · 探索性候选'}</small>
  <h3 className="rg-pane-title">{name(r.a.id)} {SYMMETRIC.includes(r.type)?'↔':'→'} {name(r.b.id)}</h3>
  <div className="inspector-chips"><span className={'chip '+(r.disposition==='RECOMMENDED'||saved?'ok':'ai')}>{TYPE[r.type]}</span>{saved?<span className="chip ok">已保存</span>:<span className="chip">{DISP_SHORT[r.disposition]}</span>}<span className="chip ai">AI 推断 · {r.user_confirmed?'你已确认':''}</span><span className="chip">{itemOf(r.a.id)===itemOf(r.b.id)?'同一来源':'跨来源'}</span></div>
  {(r.disposition==='RECOMMENDED'||saved)&&mechanism(r)&&<p className="rg-mechanism">机制：{mechanism(r)}</p>}
  <p className="rg-body">{r.quality?.summary||r.reason}</p>
  <Synthesis rows={[['共同机制',r.quality?.shared_mechanism||r.quality?.gain||r.shared_mechanism,'agree'],['差异',r.quality?.differences||r.differences,'differ'],['局限与尚未解决',r.quality?.limits||r.limits,'open']]}/>
  {saved&&<p className="rg-meta">机制名称与解释来自 AI 比较，不代表你已认可。</p>}
  {r.quality?.generic_risk&&<p className="rg-meta">泛化风险：{r.quality.generic_risk}</p>}
  <h5>两端原文</h5>{relEvidence(r)}
  <div className="inspector-actions">{[r.a.id,r.b.id].map(id=><button key={id} onClick={()=>onOpen(nodeById[id])}>打开来源：{clip(name(id),14)} ↗</button>)}</div>
  <Diagnostics rows={[r.type&&('类型：'+(TYPE[r.type]||r.type)),r.origin&&('来源：'+humanMessage(r.origin)),r.provenance&&('记录：'+humanMessage(r.provenance)),r.evidence?.length&&`关联原文依据：${r.evidence.length} 处`]}/>
 </>}
 const c=graph.candidates.find(c=>c.id===selected);
 if(c){const res=results[c.record];return <>
  <small className="rg-meta">线索 · 文字比对 · 不是已确立的关系{c.context?' · 两端都不是当前中心':''}</small><h3 className="rg-pane-title">{name(c.a.id)} ↔ {name(c.b.id)}</h3>
  <p className="rg-body">两边反复出现相同概念：{c.shared_terms.slice(0,8).join('、')}。这只是文字重合，是否真的相关需要比较后由你判断。</p>
  <h5>两边相关的原文段落</h5><div className="relation-pair">{c.evidence.map((e,i)=><div key={i}><Quote e={e} describe={describe} item={itemOf(e.node_id)}/></div>)}</div>
  {res?<ResultCard r={res} name={name} describe={describe} nodeById={nodeById} discovery={discovery}/>:c.binding_valid&&<div className="inspector-actions"><button className="rg-primary" onClick={()=>onCompare(c.record)}>用 AI 比较这条线索…</button></div>}
  <div className="inspector-actions">{[c.a.id,c.b.id].map(id=><button key={id} onClick={()=>onOpen(nodeById[id],c.evidence.find(e=>e.node_id===id))}>打开来源：{clip(name(id),14)} ↗</button>)}</div>
  <Diagnostics rows={[c.score!=null&&`匹配度：${Math.round(c.score*100)}%`,c.binding_valid?'引用版本有效':'来源已变更，需重新核对',c.evidence?.length&&`涉及原文段落：${c.evidence.length} 处`]}/>
 </>}
 const ev=graph.evidence.find(e=>e.id===selected);
 if(ev)return <>
  <small className="rg-meta">原文证据 · {ev.role==='challenge'?'削弱或限定图中关系':'支持图中的已存关系'}</small><h3 className="rg-pane-title">{describe(ev.item)?.label||evidenceTitle(ev,describe)}</h3>
  {ev.items.map((e,i)=><div key={i}><Quote e={e} describe={describe} item={ev.item}/><button className="text-button" onClick={()=>onPick('rel:'+e.relation)}>查看它所属的关系</button></div>)}
  <p className="rg-meta">引文可精确定位，但不证明解释正确{describe(ev.item)?.asr?'；机器转录可能有错字与否定歧义':''}。</p>
  <div className="inspector-actions"><button onClick={()=>onOpen(nodeById[ev.nodes[0]],ev.items[0])}>打开来源并定位 ↗</button></div>
  <Diagnostics rows={[ev.relations?.length&&`关联关系：${ev.relations.length} 条`,ev.nodes?.length&&`涉及框架：${ev.nodes.length} 个`,ev.items?.length&&`引文位置：${ev.items.length} 处`]}/>
 </>;
 const n=nodeById[selected];if(!n)return null;
 const rels=graph.relations.filter(r=>r.a.id===n.id||r.b.id===n.id),cands=graph.candidates.filter(c=>c.a.id===n.id||c.b.id===n.id),d=describe(n.item);
 const why=n.id!==graph.anchor&&rels.find(r=>r.a.id===graph.anchor||r.b.id===graph.anchor);
 return <>
  <small className="rg-meta">{KIND[nodeKind(n)]}{n.id===graph.anchor?' · 图的中心':''}</small><h3 className="rg-pane-title">{name(n.id)}</h3>
  <div className="inspector-chips"><span className="chip">{d?.label||'来源'}</span><span className={'chip '+(n.saved_framework_id?'ok':'ai')}>{state(n)}</span>{d?.asr&&<span className="chip">机器转录 · 未逐字听校</span>}{n.origin_type==='SOURCE_DERIVED'&&<span className="chip">来源提出</span>}</div>
  {n.question&&<p className="rg-body"><b>回答的问题：</b>{n.question}</p>}
  {n.use&&<p className="rg-body"><b>用途：</b>{n.use}</p>}
  {n.dimension_names?.length>0&&<p className="rg-meta">维度：{n.dimension_names.join('、')}</p>}
  {n.problem&&!n.question&&<p className="rg-body">{n.problem}</p>}
  {why&&<p className="rg-body"><b>为什么在图中：</b>{firstSentence(why.quality?.summary||why.reason)}</p>}
  <h4 className="rg-section">已存关系 {rels.length}</h4>{rels.length?<div className="rg-rows">{rels.map(r=>relRow(r,n.id))}</div>:<p className="rg-meta">没有已存关系。</p>}
  {cands.length>0&&<><h4 className="rg-section">线索 {cands.length}</h4><div className="rg-rows">{cands.map(c=><button key={c.id} className="rg-row" onClick={()=>onPick(c.id)}><span className="rg-row-title">{name(c.a.id===n.id?c.b.id:c.a.id)}</span><small className="rg-meta">文字比对</small></button>)}</div></>}
  <div className="inspector-actions">{exploring!==n.id&&n.id!==graph.anchor&&<button onClick={()=>onExplore(n.id)}>从这里探索</button>}<button onClick={()=>onOpen(n)}>打开来源 ↗</button></div>
  <Diagnostics rows={[n.save_origin&&('来源状态：'+humanMessage(n.save_origin)),n.version!=null&&`版本：第 ${n.version} 版`]}/>
 </>;
}
