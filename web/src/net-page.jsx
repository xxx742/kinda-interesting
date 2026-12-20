import {researchGraph,ResearchQuestion,ResearchOriginal} from './research-evidence.jsx';
import React,{useState,useEffect,useRef,useMemo,useCallback} from 'react';
import './net.css';
import {NO_FAVORITES} from './favorites.js';
import {favoriteGold} from './net-favorite.js';
import {useNet2,useNetReads} from './net-store.js';
import {logView} from './view-log.js';
import {parisTime} from './youdianyisi.js';
import {mdLabel} from './viz-data.js';
import {buildGraph,readerTabFor,resolveNetVersion,materialPlace} from './net-model.js';
import {readerTarget} from './net-locate.js';
import {createNetEngine} from './net-engine.js';
import {createNetEngineV2,themesOf,v2ThemeColor,v2ArticleColors} from './net-engine-v2.js';
import {DirectoryPanel,QuestionPanel,ArticlePanel,SearchPanel} from './net-panel.jsx';
import * as nav from './history-nav.js';
import {glanceFor,pickView,netPlace,readNetPlace,questionPlace,netReaderReturn} from './net-glance.js';
import {learnFor} from './focus-brief.jsx';
// 有点意思 v2 · 网 (S2): the main page behind the 网 nav item. Canvas (left) + 420px panel (right), both read GET /api/youdianyisi/net2.
// Opening the page, selecting, switching depth and switching tabs read stored files only. The one model path is the explicit
// 想深 button inside <Deep/> (POST /api/youdianyisi/deep), unchanged from v1.
const STORE='yds-net-v2';
const DEPTHS=[['shallow','问题'],['deep','问题 + 文章'],['system','全部']];
const FRESH_UI={tab:'inst',instMore:false,solMore:false,artMore:false,open:null};
const SPLIT_KEY='personal-insight-net-panel-w-v1',SPLIT_MIN=320,SPLIT_MAX=640,SPLIT_DEFAULT=420;
const readSplit=()=>{try{const v=Number(localStorage.getItem(SPLIT_KEY));return Number.isFinite(v)&&v>=SPLIT_MIN&&v<=SPLIT_MAX?v:SPLIT_DEFAULT}catch{return SPLIT_DEFAULT}};
const readStore=()=>{try{return JSON.parse(sessionStorage.getItem(STORE)||'null')||{}}catch{return {}}};
const readNetVersion=()=>{try{const q=new URLSearchParams(location.search).get('pi_net');if(q!==null)sessionStorage.setItem('pi_net',q);const v=resolveNetVersion(sessionStorage.getItem('pi_net'));return v==='v1'?'v1':'v2'}catch{return 'v2'}};
const docIsDark=()=>typeof document!=='undefined'&&document.documentElement?.dataset?.theme==='dark';

export default function NetPage({favorites=NO_FAVORITES,netVersion=readNetVersion(),csrf,reloadKey,latest=null,pickOf=null,onOpenSource,coverOf=()=>null,query='',onClearQuery=()=>{},onLibrarySearch=()=>{}}){
 const {data:raw,error}=useNet2(true,reloadKey);
 const d=useMemo(()=>raw?researchGraph(raw):null,[raw]);
 if(error)return <section className="yds-empty" aria-label="网" role="alert"><h2>读取失败</h2><p>{error}</p></section>;
 if(!d)return <section className="yds-empty" aria-label="网" role="status"><p>正在读取…</p></section>;
 if(!d.questions.length)return <section className="yds-empty" aria-label="网"><h2>网正在建立</h2><p>这里会把文章和播客里谈到的相同问题放在一起。</p><p>更新今日或读透后，新内容里的点会先留在池里等待挂接；有足够多相关点时，这里就会长出问题。</p></section>;
 return <NetBody favorites={favorites} netVersion={netVersion} d={d} latest={latest} pickOf={pickOf} csrf={csrf} reloadKey={reloadKey} onOpenSource={onOpenSource} coverOf={coverOf} query={query} onClearQuery={onClearQuery} onLibrarySearch={onLibrarySearch}/>;
}

function NetBody({favorites,netVersion,d,latest,pickOf,csrf,reloadKey,onOpenSource,coverOf,query,onClearQuery,onLibrarySearch}){
 const [original,setOriginal]=useState(null);
 const [showPool,setShowPool]=useState(false);
 const g=useMemo(()=>buildGraph(d),[d]);
 const reads=useNetReads(true,reloadKey);
 const saved=useMemo(readStore,[]);
 const [depth,setDepth]=useState(DEPTHS.some(x=>x[0]===saved.depth)?saved.depth:'shallow');
 // 12-11 (user): the place recorded in history (Back / Forward / refresh) wins over the sessionStorage copy; it holds {selected,tab}.
 const placed=useMemo(()=>readNetPlace(nav.place().net),[]);
 const [selected,setSelected]=useState(placed?(placed.selected&&g.NODE[placed.selected]?placed.selected:null):saved.selected&&g.NODE[saved.selected]?saved.selected:null);
 const [focus,setFocus]=useState(null);
 const [ui,setUi]=useState(placed?{...FRESH_UI,...placed}:FRESH_UI);
 const [stat,setStat]=useState(null);
 const newMids=useMemo(()=>(latest?.new_questions||[]).filter(m=>g.Q[m]),[latest,g]);
 const newKey=newMids.join(',');
 const [panelW,setPanelW]=useState(readSplit);
 const pageRef=useRef(null);
 const clampW=w=>Math.round(Math.min(SPLIT_MAX,Math.max(SPLIT_MIN,Math.min(w,(pageRef.current?.clientWidth||9999)-10-320))));
 const refit=()=>requestAnimationFrame(()=>requestAnimationFrame(()=>engine.current?.fit()));
 const saveW=w=>{refit();try{if(w===SPLIT_DEFAULT)localStorage.removeItem(SPLIT_KEY);else localStorage.setItem(SPLIT_KEY,String(w))}catch{}};
 const dragSplit=e=>{if(e.button!==0)return;e.preventDefault();const node=e.currentTarget,x0=e.clientX,w0=panelW;let w=w0;node.setPointerCapture(e.pointerId);node.classList.add('is-drag');
  const move=ev=>{w=clampW(w0-(ev.clientX-x0));setPanelW(w)};
  const end=()=>{node.removeEventListener('pointermove',move);node.removeEventListener('pointerup',end);node.removeEventListener('pointercancel',end);node.classList.remove('is-drag');saveW(w)};
  node.addEventListener('pointermove',move);node.addEventListener('pointerup',end);node.addEventListener('pointercancel',end)};
 const keySplit=e=>{const step=e.shiftKey?64:16,w={ArrowLeft:panelW+step,ArrowRight:panelW-step,Home:SPLIT_MIN,End:SPLIT_MAX}[e.key];if(w!=null){e.preventDefault();const v=clampW(w);setPanelW(v);saveW(v)}else if(e.key==='Enter'){e.preventDefault();setPanelW(SPLIT_DEFAULT);saveW(SPLIT_DEFAULT)}};
 const landing=useRef(null),canvasRef=useRef(null),tipRef=useRef(null),stageRef=useRef(null),engine=useRef(null),pending=useRef(null),panelRef=useRef(null);
 useEffect(()=>{try{sessionStorage.setItem(STORE,JSON.stringify({depth,selected}))}catch{}},[depth,selected]);

 const openPoolPoint=useCallback(p=>{
  if(!p?.key||!onOpenSource)return;
  const dest={name:'网',place:netPlace(selected,ui.tab,ui.open,ui)};
  if(p.sid&&(p.quote||p.paragraph_id)){
   onOpenSource(p.key,readerTabFor('point'),{target:readerTarget({kind:'point',article:p.key,quote:p.quote,paragraph_id:p.paragraph_id}),question:dest});
  }else{
   onOpenSource(p.key,readerTabFor('article'),{question:dest});
  }
 },[onOpenSource,selected,ui]);

 const select=useCallback(id=>{
  if(id&&g.NODE[id]?.t==='p'){openPoolPoint(g.NODE[id].o);return}
  setOriginal(null);
  const origin=id?.startsWith('a:')?questionPlace(g,selected,ui,id.slice(2)):null;
  const n=id&&g.NODE[id],place=n?.t==='d'?materialPlace(d,g,n.o.uid):null;
  setSelected(id||null);setUi(origin?{...FRESH_UI,origin}:place?{...FRESH_UI,...place}:FRESH_UI);
  landing.current=place?place.open:null;if(n){const mid=n.t==='q'?n.o.mid:n.t==='d'?n.o.mid:null;if(mid)logView('question',mid)}
  if(panelRef.current)panelRef.current.scrollTop=0;
 },[d,g,selected,ui,openPoolPoint]);
 // the opened card scrolls into view once the panel has rendered it
 useEffect(()=>{if(!landing.current||!panelRef.current)return;const el=panelRef.current.querySelector('[aria-expanded="true"]:not(.more)');landing.current=null;if(el)el.scrollIntoView({block:'center'})},[selected,ui]);
 const cb=useRef({});cb.current={select,onFocus:id=>{setFocus(id);select(id)}};

 // the engine lives as long as the graph; React state drives it
 const isV2=netVersion==='v2';
 const [isDark,setIsDark]=useState(docIsDark);
 useEffect(()=>{
  if(!canvasRef.current)return;
  const e=(isV2?createNetEngineV2:createNetEngine)({canvas:canvasRef.current,tip:tipRef.current,graph:g,onSelect:id=>cb.current.select(id),onFocus:id=>cb.current.onFocus(id)});
  engine.current=e;
  const ro=new ResizeObserver(()=>e.resize());ro.observe(stageRef.current);
  const onTheme=()=>{setIsDark(docIsDark());e.recolor()};
  const mo=new MutationObserver(onTheme);mo.observe(document.documentElement,{attributes:true,attributeFilter:['data-theme','class']});
  const mm=matchMedia('(prefers-color-scheme: dark)');mm.addEventListener('change',onTheme);
  setStat(e.update({depth,selected,focus,newMids,favorites,showPool}));
  if(selected)pending.current=selected; // arriving with a selection (from the Reader strip or tags): centre on it
  return()=>{ro.disconnect();mo.disconnect();mm.removeEventListener('change',onTheme);e.destroy();engine.current=null};
 // eslint-disable-next-line react-hooks/exhaustive-deps
 },[g,isV2]);
 useEffect(()=>{
  const e=engine.current;if(!e)return;
  setStat(e.update({depth,selected,focus,newMids,favorites,showPool}));
  if(pending.current){const id=pending.current;pending.current=null;e.goto(id)}
 },[depth,selected,focus,newKey,favorites,showPool]);

 const exitFocus=useCallback(()=>{setFocus(null)},[]);
 useEffect(()=>{
  const k=ev=>{
   if(ev.key!=='Escape')return;
   if(focus){exitFocus();return}
   if(selected)select(null);
  };
  window.addEventListener('keydown',k);return()=>window.removeEventListener('keydown',k);
 },[focus,selected,select,exitFocus]);

 const goto=useCallback(id=>{
  const e=engine.current;if(!e||!g.NODE[id])return;
  const r=e.goto(id);
  if(r){pending.current=id;setFocus(r.needs.focus);setDepth(r.needs.depth)}
  select(id);
 },[g,select]);

 // 12-11 (user): Back / Forward. Part 'net' = {selected,tab}. Mounting only stages it (memory), so the app part that opened this page owns the entry;
 // a restore re-selects exactly as a click would (goto centres the node and widens depth/focus when it is hidden) and then sets the tab.
 const restoreRef=useRef();restoreRef.current=p=>{const n=readNetPlace(p?.net)||{selected:null,tab:'inst'},id=n.selected&&g.NODE[n.selected]?n.selected:null;onClearQuery();if(id)goto(id);else{select(null);setFocus(null)}setUi({...FRESH_UI,...n})};
 useEffect(()=>nav.onRestore(p=>restoreRef.current(p)),[]);
 const mounted=useRef(false);
 useEffect(()=>{const v=netPlace(selected,ui.tab,ui.open,ui);if(!mounted.current){mounted.current=true;nav.stage('net',v)}else nav.record('net',v)},[selected,ui.tab,ui.open,ui.source,ui.origin]);

 const destination=useCallback(key=>netReaderReturn(g,selected,ui,key),[g,selected,ui]);
 const ctx=useMemo(()=>({Q:g.Q,ART:g.ART,coverOf,favorites,
  openKey:(key,kind)=>{
   const m=d.materials.find(x=>x.article===key&&x.research&&x.mid===(ui.origin?.mid||ui.origin?.selected?.slice(2)))||(!d.articles.find(x=>x.key===key)?.regular&&d.materials.find(x=>x.article===key&&x.research));
   return m?setOriginal(m):onOpenSource(key,readerTabFor(kind),{question:destination(key)});
  },
  // S3: a card opens its source in the closest Reader tab and hands over what to locate there (see net-locate.js readerTarget).
  open:m=>m.research?setOriginal(m):onOpenSource(m.article,readerTabFor(m.kind),{target:readerTarget(m),question:destination(m.article)}),
  // 12-11 W1: the expanded card. 速览 / 为何值得读 are stored text (net-reads + the Today pick); 读透 only opens this source's 读透 tab (never starts a run); 在网里看这一篇 selects its node.
  glance:(key,isBook)=>{const pk=pickOf?.(key);return glanceFor({read:reads?.[key]||null,pick:pk?pickView(pk.entry,learnFor(pk.entry,pk.item)):null,isBook})},
  readKey:key=>onOpenSource(key,'deep',{question:destination(key)}),
  netKey:key=>goto('a:'+key),
 }),[g,d,ui.origin,coverOf,onOpenSource,reads,pickOf,goto,favorites,destination]);

 const selNode=selected&&g.NODE[selected];
 const selMid=selNode&&(selNode.t==='q'||selNode.t==='d')?selNode.o.mid:null;
 const focusNode=focus&&g.NODE[focus];
 const run=d.meta?.integrate;

 return <section className="net-page" aria-label="网" ref={pageRef} style={{'--net-panel-w':panelW+'px'}}>
  <div className="net-stage" ref={stageRef}>
   <canvas ref={canvasRef} aria-label="问题网：问题、来源文章与核验成立的关系"/>
   <div className="net-top">
   <div className="net-tb">
    <span className="net-stats" title={'挂接：AI 解读；读透回答'+(run?.at?' · '+parisTime(run.at):'')}><b>{d.counts.questions-(d.research_candidates?.length||0)}</b> 个问题{d.research_candidates?.length>0&&<> · <b>{d.research_candidates.length}</b> 个研究候选</>}<b title={sourceBreakdown(d.counts.articles_by_kind)}>{d.counts.articles}</b> 个来源<b>{d.counts.bridges}</b> 座桥</span>
    <div className="net-seg" role="group" aria-label="显示范围">{DEPTHS.map(([id,label])=><button key={id} aria-pressed={depth===id} onClick={()=>setDepth(id)}>{label}</button>)}</div>
    <button className="net-btn" onClick={()=>engine.current?.fit()}>适配视图</button>
   </div>
   {!isV2&&<Growth growth={latest?.growth}/>}
   </div>
   {isV2&&<Growth growth={latest?.growth} docked/>}
   {d.pool_unattached>0&&<button type="button" className={'net-btn net-pool-toggle'+(showPool?' is-on':'')} aria-pressed={showPool} title={d.pool_retry?`其中 ${d.pool_retry.exhausted} 个已用完三次自动尝试，${d.pool_retry.retired} 个已停止匹配，${d.pool_retry.eligible} 个仍可参与自动匹配`:undefined} onClick={()=>setShowPool(v=>!v)}>{showPool?'收起池里的点':<>池里还有 {d.pool_unattached} 个点没连上</>}</button>}
   {focusNode&&<div className="net-crumb"><button className="net-btn" onClick={exitFocus}>← 返回全图（Esc）</button><span>只看：<b>{(focusNode.label||'').slice(0,18)}</b> 和它的邻居</span></div>}
   <div className={'net-tip'+(isV2?' is-v2':'')} ref={tipRef} role="tooltip"/>
   <Legend hasResearch={d.questions.some(q=>q.status==='research')} hasNew={newMids.length>0} system={depth==='system'} showPool={showPool} isV2={isV2} isDark={isDark} themes={isV2?themesOf(g):null}/>
  </div>
  <div className="net-split" role="separator" aria-orientation="vertical" aria-label="调整画布与右栏宽度" aria-valuemin={SPLIT_MIN} aria-valuemax={SPLIT_MAX} aria-valuenow={panelW} tabIndex={0} title="拖动调整右栏宽度（320–640px）；双击恢复 420px" onPointerDown={dragSplit} onKeyDown={keySplit} onDoubleClick={()=>{setPanelW(SPLIT_DEFAULT);saveW(SPLIT_DEFAULT)}}/>
  <aside className="net-panel" ref={panelRef} aria-label="问题详情">
   {original?<ResearchOriginal key={original.uid} material={original} onBack={()=>setOriginal(null)}/>:query.trim()?<SearchPanel favorites={favorites} d={d} g={g} query={query} onPick={id=>{goto(id);onClearQuery()}} onLibrary={onLibrarySearch}/>
    :selMid&&g.Q[selMid]?.status==='research'?<ResearchQuestion key={selMid} q={g.Q[selMid]} materials={d.materials.filter(m=>m.mid===selMid)} onOpen={setOriginal} onBack={()=>select(null)}/>:selMid?<QuestionPanel key={selMid} d={d} g={g} mid={selMid} ui={ui} setUi={setUi} onPick={goto} onBack={()=>select(null)} ctx={ctx} csrf={csrf} reloadKey={reloadKey}/>
    :selNode?.t==='a'?<ArticlePanel key={selNode.o.key} d={d} g={g} keyOf={selNode.o.key} ui={ui} setUi={setUi} onPick={goto} onBack={()=>select(null)} ctx={ctx}/>
    :<DirectoryPanel d={d} onPick={goto}/>}
  </aside>
 </section>;
}

// 12-10 E1: the net counts articles, episodes and book chapters together; the number is 来源 and the tooltip splits it.
const KIND_WORD={article:'文章',episode:'播客',podcast:'播客',book:'书籍'};
function sourceBreakdown(by){return by?Object.entries(by).map(([k,n])=>(KIND_WORD[k]||k)+' '+n).join(' · '):''}
// v3.1: the 问题数 growth chart, one bar per update-run day that exists (counts computed from the stored attach records; nothing hard-coded).
// 12-12 (user): at most the last 7 update days, so the chart keeps one width; docked bottom-left in v2.
function Growth({growth,docked=false}){
 growth=growth?.slice(-7);if(!growth?.length)return null;
 const max=Math.max(...growth.map(g=>g.questions)),last=growth.length-1;
 return <div className={'net-grow'+(docked?' is-docked':'')} aria-label={'问题数：'+growth.map(g=>mdLabel(g.day)+' '+g.questions).join('，')}><span>问题数</span>
  <div>{growth.map((g,i)=><div key={g.day} className={i===last?'on':''}><i style={{height:Math.max(5,Math.round(g.questions/max*(docked?18:30)))+'px'}}/><b>{g.questions}</b><small>{mdLabel(g.day)}</small></div>)}</div></div>;
}
// Two-row legend: row 1 holds shape/status items; row 2 holds theme colours only.
function Legend({hasResearch,hasNew,system,showPool=false,isV2=false,isDark=false,themes=null}){
 const artCol=isV2?v2ArticleColors(isDark):null;
 return <div className="net-leg" aria-label="图例">
  <div className="net-leg-row">
   <span><svg width="13" height="13" aria-hidden="true"><circle cx="6.5" cy="6.5" r="5" className="lg-core"/></svg>核心</span>
   <span><svg width="13" height="13" aria-hidden="true"><circle cx="6.5" cy="6.5" r="4.5" className="lg-est"/></svg>成立</span>
   <span><svg width="13" height="13" aria-hidden="true"><circle cx="6.5" cy="6.5" r="4" className="lg-cand"/></svg>候选</span>
   {hasResearch&&<span>研究候选（未成立）</span>}
   <span className="net-muted">按材料多少分层 · 圆大小 = 材料数</span>
   <span><svg width="13" height="13" aria-hidden="true"><path d="M6.5 1 L12 11.5 L1 11.5Z" className="lg-leaf" style={artCol?{fill:artCol.leaf}:undefined}/></svg>文章</span>
   <span><svg width="13" height="13" aria-hidden="true"><path d="M6.5 1 L12 11.5 L1 11.5Z" className="lg-bridge" style={artCol?{fill:artCol.bridge}:undefined}/></svg>桥（连 2 个问题）</span>
   <span><svg width="15" height="15" aria-hidden="true"><path d="M7.5 1 L14 13 L1 13Z" fill={favoriteGold(isDark)}/></svg>收藏</span>
   <span><svg width="18" height="8" aria-hidden="true"><line x1="0" y1="4" x2="18" y2="4" className="lg-edge"/></svg>归属</span>
   <span><svg width="24" height="10" aria-hidden="true">{isV2?<><line x1="0" y1="5" x2="17" y2="5" className="lg-rel-v2"/><polygon points="23,5 17,2 17,8" className="lg-rel-head"/></>:<line x1="0" y1="5" x2="22" y2="5" className="lg-rel"/>}</svg>导致</span>
   {hasNew&&<span><svg width="15" height="15" aria-hidden="true"><circle cx="7.5" cy="7.5" r="6" className="lg-halo"/></svg>今天新长出</span>}
   {system&&<span><svg width="8" height="8" aria-hidden="true"><circle cx="4" cy="4" r="2" className="lg-dot"/></svg>材料点</span>}
   {showPool&&<span><svg width="10" height="10" aria-hidden="true"><circle cx="5" cy="5" r="3" className="lg-pool"/></svg>池里的点</span>}
  </div>
  {isV2&&themes?.list?.length>0&&<div className="net-leg-row">
   {themes.list.map(t=><span key={t.key||'other'}><svg width="12" height="12" aria-hidden="true"><circle cx="6" cy="6" r="4.5" style={{fill:v2ThemeColor(themes,t.key,isDark)}}/></svg>{t.label}</span>)}
  </div>}
 </div>;
}
