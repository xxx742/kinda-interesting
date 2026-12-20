import React from 'react';
import {usePresentationSlot} from './presentation.js';
import FavoriteMark from './favorite-mark.jsx';
import {materialMix,materialSources} from './viz-data.js';
import {STATUS_ZH,DEFAULT_INSTANCES,DEFAULT_SOLUTIONS,DEFAULT_ARTICLE_ITEMS,TRUNC_POINT_TITLE,TRUNC_ANSWER_SOURCE,TRUNC_ANSWER_TEXT,trunc,directory,questionView,articleView,questionDomain,searchNet} from './net-model.js';
// 有点意思 v2 · 网: the 420px right panel. Layout and hierarchy follow wireframe states 11-16 (wireframes.html #w2, "右面板 · 全部状态"):
//   11 directory · 12 instances · 13 solutions · (14 removed 12-11) · 15 hub question (relations + shared sources) · 16 article.
// Every card here is a stored, read-only view of GET /api/youdianyisi/net2; nothing in this file calls a model. 12-11 (user): 想深 and 分歧与反例 removed; each 读透 answer shows its own 竞争解释 · 反转条件.

const TABS=[['inst','实例'],['sol','解法']];

function Cover({presentation,label,size=40}){
 const {url,pending}=presentation||{},[failed,setFailed]=React.useState(null),show=!!url&&url!==failed;
 const slot=usePresentationSlot(show?null:pending);
 return <span ref={slot} className="net-cov" style={{width:size,height:size}} data-ch={show?undefined:(label||'文').trim().slice(0,1)} aria-hidden="true">{show&&<img src={url} alt="" referrerPolicy="no-referrer" onError={()=>setFailed(url)}/>}</span>;
}

// A card that opens something is one real button element.
const Open=({onOpen,label,className='',expanded,children})=><div className={className} role="button" tabIndex={0} aria-label={label} aria-expanded={expanded} onClick={onOpen} onKeyDown={e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();onOpen()}}}>{children}</div>;

function Tag({children,tone}){return <span className={'net-ev'+(tone?' '+tone:'')}>{children}</span>}

// 12-11 W1 · 在问题里看一篇: in the question panel a card (点 / 读透回答 / 解法 / 旧框架) opens IN PLACE instead of jumping away. Below the source line it shows the stored 速览
// (at most 4 lines), 为何值得读, then the three places to go. ctx.exp = {id, toggle(uid), glance(key,isBook), read(key), net(key)} (built in QuestionPanel from ctx.glance / readKey / netKey); the article panel gets none and keeps its direct open.
const PRIMARY={point:'打开原文，定位到这一段',answer:null,solution:'打开读透页签',framework:'打开读透页签'};
function Glance({m,ctx,art}){
 const {exp,open}=ctx,g=exp.glance(m.article,art.kind==='book');
 const primary=m.kind==='answer'?(m.verified===false?'打开读透里这个问题':'打开读透对应小节'):m.kind==='point'&&art.kind==='episode'?'打开转录，定位到这一段':PRIMARY[m.kind];
 const why=g.why,tag=<span className="net-gtag">AI 解读</span>;
 return <div className="net-glance">
  {g.quick&&<div className="net-gblk"><b>速览{tag}</b><p className="net-gquick">{g.quick}</p></div>}
  {why&&<div className="net-gblk">
   {why&&<><b>为何值得读{tag}</b>
    {why.kind==='pick'?<>{why.learn&&<p>{why.learn}</p>}{why.links.length>0&&<ul className="net-glinks">{why.links.map((l,i)=><li key={i}><b>{l.head}：{l.text}</b>{l.why&&<span>{l.why}</span>}</li>)}</ul>}</>:<p>{why.text}</p>}</>}
  </div>}
  <div className="net-gbtns">
   <button type="button" className="net-btn pri" onClick={()=>open(m)}>{primary}</button>
   {m.kind!=='answer'&&<button type="button" className="net-btn" onClick={()=>exp.read(m.article)}>读透</button>}
   <button type="button" className="net-btn" onClick={()=>exp.net(m.article)}>在网里看这一篇</button>
   <button type="button" className="net-link net-gfold" onClick={()=>exp.toggle(m.uid)}>收起</button>
  </div>
 </div>;
}

function Material({m,ctx}){
 const mark=<FavoriteMark favorite={ctx.favorites?.[m.article]}/>;
 const {ART,open,coverOf,exp}=ctx,art=ART[m.article]||{},title=art.title||m.title||'（标题未记录）',pub=art.publisher||'发布方未记录',isOpen=!!exp&&exp.id===m.uid;
 // Wording of every card follows wireframe states 12, 13 and 16; titles and answer sentences are cut to the lengths the wireframe shows.
 if(m.kind==='point'){
  const card=<Open className="net-icard" label={exp?(isOpen?'收起《'+title+'》':'展开《'+title+'》：速览与去处'):'打开《'+title+'》原文'} expanded={exp?isOpen:undefined} onOpen={()=>exp?exp.toggle(m.uid):open(m)}>
   <Cover presentation={coverOf(m.article)} label={pub}/>
   <div className="net-ib"><div className="net-cpub"><span>{pub} · {m.research?'研究候选材料':'点'}</span></div><div className="net-isrc" title={title}>{mark}{trunc(title,TRUNC_POINT_TITLE)}</div><div className="net-ipt net-clamp">{m.condition||m.text}</div></div>
   {/* 12-11 (user): no label box on point cards (点（原有） removed 12-10, AI 解读 removed 12-11); the card itself says 「· 点」 */}
  </Open>;
  return exp?<div className={'net-xw'+(isOpen?' open':'')}>{card}{isOpen&&<Glance m={m} ctx={ctx} art={art}/>}</div>:card;
 }
 if(m.kind==='answer')return <div className={'net-acard'+(isOpen?' open':'')}>
  <div className="net-atag"><Tag tone={m.verified===false?undefined:'gr'}>单篇回答</Tag><span className="net-muted">出自《{trunc(title,20)}》</span></div>
  <div className="net-aq">{m.question}</div><div className="net-ipt net-clamp">{trunc(m.text,TRUNC_ANSWER_TEXT)}</div>
  {(m.alternative||m.reversal)&&<details className="net-alt"><summary>竞争解释 · 反转条件</summary>{m.alternative&&<div className="net-kv"><b>竞争解释</b><div>{m.alternative}</div></div>}{m.reversal&&<div className="net-kv"><b>反转条件</b><div>{m.reversal}</div></div>}</details>}
  {exp?<Open className="net-asrc is-x" label={(isOpen?'收起《':'展开《')+title+'》：速览与去处'} expanded={isOpen} onOpen={()=>exp.toggle(m.uid)}><Cover presentation={coverOf(m.article)} label={pub} size={22}/><span className="net-asrc-t" title={title}>{mark}{trunc(title,TRUNC_ANSWER_SOURCE)}</span><span className="net-xt">{isOpen?'收起 ▴':'展开 ▾'}</span></Open>
   :<div className="net-asrc"><Cover presentation={coverOf(m.article)} label={pub} size={22}/><span className="net-asrc-t" title={title}>{mark}{trunc(title,TRUNC_ANSWER_SOURCE)}</span>
   <button className="net-btn sm" onClick={()=>open(m)}>{m.verified===false?'打开读透里这个问题':'打开读透对应小节'}</button></div>}
  {isOpen&&<Glance m={m} ctx={ctx} art={art}/>}
 </div>;
 const source=<Open className="net-icard flat" label={exp?(isOpen?'收起来源《':'展开来源《')+title+'》：速览与去处':'来源 · 打开《'+title+'》的读透页签'} expanded={exp?isOpen:undefined} onOpen={()=>exp?exp.toggle(m.uid):open(m)}><Cover presentation={coverOf(m.article)} label={pub} size={30}/><div className="net-ib"><div className="net-cpub"><span>{exp?'来源（点开：速览、为何值得读与去处）':'来源（可点 → Reader · 读透）'}</span>{exp&&<span className="net-xt">{isOpen?'收起 ▴':'展开 ▾'}</span>}</div><div className="net-isrc" title={title}>{mark}{title}</div></div></Open>;
 if(m.kind==='solution')return <div className={'net-solc'+(isOpen?' open':'')}>
  <div className="net-solt">解法 <span className="net-muted">作者给出的解法 · AI 整理</span></div>
  <div className="net-sols">{m.text}</div>
  {m.when&&<div className="net-kv"><b>适用情境</b><div>{m.when}</div></div>}
  {m.overturns&&<div className="net-kv"><b>推翻的常见看法</b><div>{m.overturns}</div></div>}
  {source}{isOpen&&<Glance m={m} ctx={ctx} art={art}/>}
 </div>;
 return <div className={'net-solc'+(isOpen?' open':'')}>
  <div className="net-solt">旧方法 <span className="net-muted">已有框架 · 回应这个问题</span></div>
  <div className="net-sols">{m.text}</div>
  {m.question&&<div className="net-kv"><b>它回应的问题</b><div>{m.question}</div></div>}
  {m.use&&<div className="net-kv"><b>用法</b><div>{m.use}</div></div>}
  {m.limits&&<div className="net-kv"><b>限制</b><div>{m.limits}</div></div>}
  {source}{isOpen&&<Glance m={m} ctx={ctx} art={art}/>}
 </div>;
}

// v3.3 · 材料构成 (one square per material, colour = 点 / 单篇回答 / 解法 / 框架) and 来自 N 篇 (按材料数; small squares per material, 桥 · when the article is a bridge).
const SHOWN_SOURCES=6;
function MaterialHead({d,mid,onPick,ui,setUi,favorites}){
 const mix=materialMix(d,mid),srcs=materialSources(d,mid);
 const restored=srcs.findIndex(a=>a.key===ui.source),restoredRow=React.useRef(null);
 const showMore=ui.srcMore??(restored>=SHOWN_SOURCES),shown=showMore?srcs:srcs.slice(0,SHOWN_SOURCES);
 React.useEffect(()=>{if(ui.source&&!ui.open)restoredRow.current?.scrollIntoView({block:'nearest'})},[ui.source,ui.open]);
 return <>
  <div className="net-comp"><div className="net-comp-h">材料构成</div>
   <div className="net-mixbar" role="img" aria-label={mix.map(k=>k.label+' '+k.n).join('，')}>{mix.flatMap(k=>Array.from({length:k.n},(_,i)=><i key={k.kind+i} className={k.cls}/>))}</div>
   <div className="net-mixkey">{mix.map(k=><span key={k.kind}><i className={k.cls}/>{k.label} {k.n}</span>)}</div></div>
  <div className="net-comp-h net-srch">来自 {new Set(srcs.map(a=>a.work).filter(Boolean)).size} 篇（按作品计，以下按材料数排列）</div>
  {shown.map(a=><button key={a.key} className="net-srow" aria-current={a.key===ui.source?'true':undefined} ref={a.key===ui.source?restoredRow:null} onClick={()=>onPick('a:'+a.key)} aria-label={'选中《'+a.title+'》'}><span className="net-srow-t">{a.title}<FavoriteMark favorite={favorites?.[a.key]}/></span>
   <span className="net-srow-s">{a.mats.map(m=><i key={m.uid} className={MATERIAL_CLS[m.kind]}/>)}{a.bridge&&<span className="net-srow-bridge">桥</span>}<em>{a.mats.length} 条材料</em></span></button>)}
  {srcs.length>SHOWN_SOURCES&&<button className="net-srow more" aria-expanded={showMore} onClick={()=>setUi(u=>({...u,srcMore:!showMore}))}>{showMore?'收起':'还有 '+(srcs.length-SHOWN_SOURCES)+' 条来源记录'}</button>}
 </>;
}
const MATERIAL_CLS={point:'k-pt',answer:'k-an',solution:'k-so',framework:'k-fw'};

function MoreRow({hidden,noun,expanded,onToggle,verb='展开'}){
 if(hidden<=0&&!expanded)return null;
 return <button className="net-pc more" aria-expanded={expanded} onClick={onToggle}><b>{expanded?'已显示全部':'还有 '+hidden+' '+noun}</b> {(expanded||verb)&&<span className="net-muted">{expanded?'折叠':verb}</span>}</button>;
}

function QRow({q,right,onPick}){
 return <button className="net-topic" onClick={()=>onPick('q:'+q.mid)}><b>{q.name}</b> <span className="net-muted">{right}</span></button>;
}

// ---------- 12-11 (user): search results (the top search box on the 网 page) ----------
// 收藏的来源先显示，其余仍按问题、文章、点分组。 a row selects that node exactly as a canvas click does (onPick = the page's goto). The last line hands the same text to the library.
const SEARCH_GROUPS=[['questions','问题'],['favorites','收藏'],['articles','文章'],['points','点']];
export function SearchPanel({d,g,query,onPick,onLibrary,favorites={}}){
 const q=query.trim(),r=React.useMemo(()=>searchNet(d,g,q,undefined,favorites),[d,g,q,favorites]),total=r.totals.favorites+r.totals.questions+r.totals.articles+r.totals.points;
 const lib=<div className="net-pc"><button className="net-link" onClick={onLibrary}>在资料库里搜「{q}」</button></div>;
 if(!total)return <div className="net-panel-in"><div className="net-pc"><b>网里没有找到「{q}」</b></div>{lib}</div>;
 return <div className="net-panel-in">
  <div className="net-muted">网里搜「{q}」：{total} 处</div>
  {SEARCH_GROUPS.map(([k,label])=>r[k].length>0&&<div key={k}><div className="net-relg grp">{label} {r.totals[k]}</div>
   {r[k].map(x=><button key={x.id} className="net-topic" onClick={()=>onPick(x.id)}><b>{x.title}{k==='favorites'&&<FavoriteMark favorite={favorites[x.id.slice(2)]}/>}</b>{x.context&&<div className="net-muted">{x.context}</div>}</button>)}
   {r.totals[k]>r[k].length&&<div className="net-muted net-note">还有 {r.totals[k]-r[k].length} 条，换个更具体的词</div>}</div>)}
  {lib}
 </div>;
}

// ---------- state 11 ----------
export function DirectoryPanel({d,onPick}){
 return <div className="net-panel-in">
  <h2 className="net-pq big">{d.questions.length} 个问题</h2>
  <div className="net-muted">按 核心 → 成立 → 候选；研究候选另列。数字 = 材料数</div>
  {directory(d).map(g=>g.items.length>0&&<div key={g.status}><div className="net-relg grp">{g.label} {g.items.length}</div>
   {g.items.map(q=><button key={q.mid} className="net-drow" onClick={()=>onPick('q:'+q.mid)}>
    <span className={'net-sd '+q.status} aria-label={STATUS_ZH[q.status]}/><span className={'net-dn'+(q.status==='core'?' core':'')}>{q.name}</span><span className="net-muted net-dty">{questionDomain(q)}</span><span className="net-dc">{q.total}</span></button>)}</div>)}
 </div>;
}

// ---------- states 12-15 ----------
export function QuestionPanel({d,g,mid,ui,setUi,onPick,onBack,ctx,csrf,reloadKey}){
 // 12-11 W1: only here do cards open in place; ui.open is the open card (one at a time), part of the history place
 const xctx=React.useMemo(()=>({...ctx,exp:{glance:ctx.glance,read:ctx.readKey,net:ctx.netKey,id:ui.open||null,toggle:uid=>setUi(u=>({...u,open:u.open===uid?null:uid}))}}),[ctx,ui.open,setUi]);
 const v=questionView(d,g,mid);if(!v)return null;
 const {q}=v,tab=TABS.some(([id])=>id===ui.tab)?ui.tab:'inst';
 const nInst=v.instances.length;
 const instShown=ui.instMore||v.instances.findIndex(m=>m.uid===ui.open)>=DEFAULT_INSTANCES?v.instances:v.instances.slice(0,DEFAULT_INSTANCES);
 const solShown=ui.solMore||v.solutions.findIndex(m=>m.uid===ui.open)>=DEFAULT_SOLUTIONS?v.solutions:v.solutions.slice(0,DEFAULT_SOLUTIONS);
 const biasBox=v.bias&&<div className="net-pc bias"><b>偏多提示</b><div className="net-muted">「{q.name}」的 {v.bias.links} 条挂接里{v.bias.fromNew===v.bias.links?'全部':'大多'}来自一批新来源（{v.bias.newArticles} 篇），话题偏窄；不是全部问题都这样。</div></div>;
 const rels=v.rels,outs=rels.filter(x=>x.out),ins=rels.filter(x=>!x.out);
 const predicts=String(q.predicts||'').trim(),distinguishing=String(q.distinguishing||'').trim();
 return <div className="net-panel-in">
  <button className="net-back" onClick={onBack}>← 问题目录</button>
  <div className="net-kline">{STATUS_ZH[q.status]} · {questionDomain(q)||'类型未记录'} · {q.total} 条材料</div>
  <h2 className="net-qname">「{q.name}」</h2>
  <p className="net-qsent">{q.question}</p>
  {q.sentence&&<div className="net-pm">{q.sentence}</div>}
  {(predicts||distinguishing)&&<div className="net-pc">{predicts&&<><b>会看到什么</b><p>{predicts}</p></>}{distinguishing&&<><b>什么情况下不一样</b><p>{distinguishing}</p></>}</div>}
  {Number.isInteger(q.qualification_works)&&<p className="net-muted">用于判断是否成立的实例：{q.qualification_works} 部独立作品（至少 3 部）。</p>}
  {q.criteria&&<p className="net-muted">相关来源中 {q.criteria.read_source_articles??0} 篇有读透；直接回答本题 {q.criteria.deep_dive_articles??0} 篇。</p>}
  <MaterialHead favorites={ctx.favorites} d={d} mid={q.mid} onPick={onPick} ui={ui} setUi={setUi}/>
  <div className="net-tabs" role="tablist" aria-label={q.name+' 的内容'}>{TABS.map(([id,label])=><button key={id} role="tab" aria-selected={tab===id} className={'net-tab'+(tab===id?' on':'')} onClick={()=>setUi(u=>({...u,tab:id,open:null}))}>{label}</button>)}</div>
  {tab==='inst'&&<div role="tabpanel">
   {nInst===0?<div className="net-pc"><b>还没有实例</b></div>:instShown.map(m=><Material key={m.uid} m={m} ctx={xctx}/>)}
   <MoreRow hidden={nInst-DEFAULT_INSTANCES} noun="个实例" expanded={nInst>DEFAULT_INSTANCES&&instShown.length===nInst} onToggle={()=>setUi(u=>instShown.length===nInst?{...u,instMore:false,open:null}:{...u,instMore:true})}/>
   {v.counters.length>0&&<><div className="net-relh">反例</div>{v.counters.map(m=><Material key={m.uid} m={m} ctx={xctx}/>)}</>}
   {biasBox}
  </div>}
  {tab==='sol'&&<div role="tabpanel">
   {v.solutions.length===0?<div className="net-pc"><b>网里还没有收进解法。</b></div>:solShown.map(m=><Material key={m.uid} m={m} ctx={xctx}/>)}
   <MoreRow hidden={v.solutions.length-DEFAULT_SOLUTIONS} noun="张解法卡" expanded={v.solutions.length>DEFAULT_SOLUTIONS&&solShown.length===v.solutions.length} onToggle={()=>setUi(u=>solShown.length===v.solutions.length?{...u,solMore:false,open:null}:{...u,solMore:true})}/>
   {(q.record_solutions||[]).map(r=><div className="net-solc" key={r.article+':'+r.index}>
    <div className="net-solt">单篇解读 · 未单独核验</div>
    <p>{r.text}</p><blockquote>{r.quotes[0].quote}</blockquote>
    <a className="net-link" href={'#'+new URLSearchParams({reading:r.article,solution:String(r.index),at:r.record_at||''})}
     onClick={e=>{if(e.metaKey||e.ctrlKey||e.shiftKey||e.altKey)return;e.preventDefault();ctx.open({...r,kind:'record_solution'})}}>回到《{r.title||'这份来源'}》的原读透</a>
   </div>)}
   {v.respondAnswers.length>0&&<div className="net-muted net-note">另有 {v.respondAnswers.length} 条单篇回答以“回应”身份挂在「{q.name}」。</div>}
  </div>}
  <div className="net-rel">
   <div className="net-relh">相连的问题</div>
   {rels.length===0&&<div className="net-relg">暂无相连的问题</div>}
   {outs.length>0&&<div className="net-relg">它{outs.map(x=>x.r.type).filter((t,i,a)=>a.indexOf(t)===i).join('、')}的</div>}
   {outs.map(({r,other})=><Open key={r.a+r.b+r.type} className="net-relc" label={'选中问题 '+g.Q[other].name} onOpen={()=>onPick('q:'+other)}><b>{r.type} → {g.Q[other].name}</b><div className="net-sx">{r.check_why||r.why}</div><Tag>{STATUS_ZH[g.Q[other].status]}问题「{g.Q[other].name}」</Tag></Open>)}
   {ins.length>0&&<div className="net-relg">{ins.map(x=>x.r.type).filter((t,i,a)=>a.indexOf(t)===i).join('、')}它的</div>}
   {ins.map(({r,other})=><Open key={r.a+r.b+r.type} className="net-relc" label={'选中问题 '+g.Q[other].name} onOpen={()=>onPick('q:'+other)}><b>{g.Q[other].name} {r.type}它</b><div className="net-sx">{r.check_why||r.why}</div><Tag>{STATUS_ZH[g.Q[other].status]}问题「{g.Q[other].name}」</Tag></Open>)}
   <div className="net-relh gap">和它共用来源的问题</div>
   {v.sharedWith.length===0&&<div className="net-relg">还没有和别的问题共用来源。</div>}
   {v.sharedWith.map(s=><QRow key={s.mid} q={g.Q[s.mid]} right={'共用 '+s.count+' 篇 · '+questionDomain(g.Q[s.mid])} onPick={onPick}/>)}
   {v.topics.length>0&&<><div className="net-relh gap">出现在这些话题里</div>{v.topics.map(t=><div key={t} className="net-topic plain">{t}</div>)}</>}
  </div>
 </div>;
}

// ---------- state 16 ----------
export function ArticlePanel({d,g,keyOf,ui,setUi,onPick,onBack,ctx}){
 const v=articleView(d,g,keyOf);if(!v)return null;
 const {a}=v,shown=ui.artMore?v.mats:v.mats.slice(0,DEFAULT_ARTICLE_ITEMS);
 return <div className="net-panel-in">
  <button className="net-back" onClick={onBack}>← 问题目录</button>
  <div className="net-ptag"><span className="net-kt net-kt-g">{a.kind==='episode'?'播客':'文章'}</span>{a.bridge&&<span className="net-kt net-kt-w">桥 · 连 {a.mids.length} 个问题</span>}
   {a.publisher||'发布方未记录'}{a.publisher_basis==='same account id'&&'（按同一账号 id 推断）'}</div>
  <h2 className="net-pq">{a.title}<FavoriteMark favorite={ctx.favorites?.[a.key]}/></h2>
  <button className="net-btn pri" onClick={()=>ctx.openKey(a.key,'article')}>打开这一篇（Reader）</button>
  <div className="net-rel">
   <div className="net-relh">它连到的问题</div>
   {v.qs.map(x=><Open key={x.mid} className="net-relc" label={'选中问题 '+g.Q[x.mid].name} onOpen={()=>onPick('q:'+x.mid)}><b>{g.Q[x.mid].name}</b> <span className="net-muted">{x.count} 条材料 · {questionDomain(g.Q[x.mid])}</span></Open>)}
  </div>
  <div className="net-relh gap">这一篇里被挂进网的材料 {v.mats.length}</div>
  {shown.map(m=><Material key={m.uid} m={m} ctx={ctx}/>)}
  <MoreRow hidden={v.mats.length-DEFAULT_ARTICLE_ITEMS} noun="条" verb="" expanded={ui.artMore} onToggle={()=>setUi(u=>({...u,artMore:!u.artMore}))}/>
 </div>;
}
