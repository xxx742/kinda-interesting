// 有点意思 v2 · 网: pure derivations from GET /api/youdianyisi/net2 (stored files only). No fetch, no React, no model.
import {capCopy,isCapReason} from './cap-copy.js';
// Graph for the canvas, what is visible at each depth, and the data each right-panel state needs (wireframe states 11-16).
export const STATUS_ZH={core:'核心',established:'成立',candidate:'候选',research:'研究候选'};
export const STATUS_ORDER=['core','established','candidate'];
export const KIND_ZH={point:'点',answer:'单篇回答',solution:'解法',framework:'旧方法'};
export const BIAS_MIN_LINKS=15; // 偏多提示 shows only when one question holds at least this many verified links
export const DEFAULT_INSTANCES=4, DEFAULT_SOLUTIONS=2, DEFAULT_ARTICLE_ITEMS=2;
// Cut lengths that reproduce the wireframe cards (state 12 / 15 / 16): point source title, answer source title, answer sentence.
export const TRUNC_POINT_TITLE=30, TRUNC_ANSWER_SOURCE=22, TRUNC_ANSWER_TEXT=70;
export const DEEP_TAB_BUTTON_COST='约 6 万 Token';

export const rQ=q=>5+4.6*Math.sqrt(q.total);
export const rad=n=>n.t==='q'?rQ(n.o):n.t==='a'?(n.o.bridge?6.2:4.6):n.t==='p'?2.8:2.1;
export const trunc=(s,n)=>{s=String(s||'');return [...s].length>n?[...s].slice(0,n-1).join('')+'…':s};

// ---------- graph ----------
export function buildGraph(d){
 const Q={},ART={},NODE={},nodes=[],edges=[],adj={};
 for(const q of d.questions){Q[q.mid]=q;const n={id:'q:'+q.mid,t:'q',o:q,label:q.name};NODE[n.id]=n;nodes.push(n)}
 for(const a of d.articles){ART[a.key]=a;const n={id:'a:'+a.key,t:'a',o:a,label:a.title};NODE[n.id]=n;nodes.push(n)}
 for(const m of d.materials){const n={id:'d:'+m.uid,t:'d',o:m,label:m.text||m.title||''};NODE[n.id]=n;nodes.push(n);if(ART[m.article])edges.push({k:'dot',a:n.id,b:'a:'+m.article})}
 for(const a of d.articles)for(const mid of a.mids)if(Q[mid])edges.push({k:'member',a:'q:'+mid,b:'a:'+a.key});
 for(const r of d.relations)if(Q[r.a]&&Q[r.b])edges.push({k:'rel',a:'q:'+r.a,b:'q:'+r.b,o:r});
 for(const e of edges){(adj[e.a]=adj[e.a]||new Set()).add(e.b);(adj[e.b]=adj[e.b]||new Set()).add(e.a)}
 const pool=(d.pool_points||[]).map((p,i)=>{const n={id:'pool:'+i,t:'p',o:p,label:p.text||p.title||''};NODE[n.id]=n;return n});
 return {Q,ART,NODE,nodes,edges,adj,pool};
}

// depth: shallow = questions + bridge articles; deep = + every article; system = + material dots. focus = one node and its neighbours.
export function visibleGraph(g,{depth,focus,showPool=false}){
 const {NODE,adj,nodes,edges,pool=[]}=g,sys=depth==='system',deep=depth!=='shallow';
 const okArt=n=>deep||n.o.bridge;
 const keep=new Set();
 if(focus&&NODE[focus]){
  const f=NODE[focus];keep.add(f.id);
  if(f.t==='q'){
   for(const a of adj[f.id]||[]){const n=NODE[a];if(n.t==='a'&&okArt(n)){keep.add(a);if(n.o.bridge)for(const q of n.o.mids)keep.add('q:'+q)}}
   for(const e of edges)if(e.k==='rel'&&(e.a===f.id||e.b===f.id)){keep.add(e.a);keep.add(e.b)}
  }else if(f.t==='a'){for(const q of f.o.mids)keep.add('q:'+q)}
  if(sys)for(const id of [...keep])if(NODE[id].t==='a')for(const x of adj[id]||[])if(NODE[x].t==='d'&&keep.has('q:'+NODE[x].o.mid))keep.add(x);
 }else{
  for(const n of nodes){if(n.t==='q')keep.add(n.id);else if(n.t==='a'&&okArt(n))keep.add(n.id);else if(n.t==='d'&&sys)keep.add(n.id)}
 }
 const visibleNodes=[...keep].map(i=>NODE[i]);
 if(showPool&&pool.length)visibleNodes.push(...pool);
 return {nodes:visibleNodes,edges:edges.filter(e=>keep.has(e.a)&&keep.has(e.b))};
}

export function stats(view){
 let q=0,dd=0;const works=new Set(),bridges=new Set();for(const n of view.nodes){if(n.t==='q')q++;else if(n.t==='a'){const w=n.o.work_key===null?null:(n.o.work_key||n.o.key);if(w){works.add(w);if(n.o.bridge)bridges.add(w)}}else if(n.t==='d')dd++}
 return {q,a:works.size,b:bridges.size,d:dd,member:view.edges.filter(e=>e.k==='member').length,rel:view.edges.filter(e=>e.k==='rel').length};
}

// ---------- search ----------
export function searchNodes(g,text,limit=24){
 const t=String(text||'').trim().toLowerCase();if(!t)return [];
 return g.nodes.filter(n=>n.t!=='d'&&(n.label.toLowerCase().includes(t)||(n.t==='q'&&(n.o.mid.toLowerCase()===t||(n.o.question||'').toLowerCase().includes(t))))).slice(0,limit);
}

// 12-11 (user): the top search box on the 网 page searches the net itself: question short name + full text, article title + publisher,
// point / material text. Case-insensitive substring; each group is capped (`cap`) and carries its full `total`.
// Rows hold the graph node id (what a click on the canvas selects) and one muted context line; a point also names its question.
export const NET_SEARCH_CAP=8;
export function searchNet(d,g,text,cap=NET_SEARCH_CAP,favorites={}){
 const t=String(text||'').trim().toLowerCase(),out={favorites:[],questions:[],articles:[],points:[],totals:{favorites:0,questions:0,articles:0,points:0}};
 if(!t)return out;
 const has=s=>String(s||'').toLowerCase().includes(t);
 const put=(k,row)=>{out.totals[k]++;if(out[k].length<cap)out[k].push(row)};
 for(const q of d.questions)if(has(q.name)||has(q.question))put('questions',{id:'q:'+q.mid,title:q.name,context:trunc(q.question,60)});
 for(const a of d.articles)if(has(a.title)||has(a.publisher))put(favorites[a.key]?'favorites':'articles',{id:'a:'+a.key,title:a.title,context:[a.kind==='episode'?'播客':a.kind==='book'?'书章':'文章',a.publisher].filter(Boolean).join(' · ')});
 for(const m of d.materials){
  if(!m.text&&!m.condition)continue;
  if(!(has(m.text)||has(m.condition)))continue;
  const q=g.Q[m.mid];
  put('points',{id:'d:'+m.uid,title:trunc(m.text||m.condition,48),context:(q?'在「'+q.name+'」里':'')+(q&&g.ART[m.article]?.title?' · ':'')+(g.ART[m.article]?.title||'')});
 }
 return out;
}

// 12-19 (Astra 6): a search hit or a dot lands on its own card: the question tab that lists it, opened (shown even past the
// first few). A material the question lists nowhere (反例, 回应 answers) keeps the question's default place.
export function materialPlace(d,g,uid){
 const m=d.materials.find(x=>x.uid===uid);if(!m)return null;
 const v=questionView(d,g,m.mid);if(!v)return null;
 if(v.instances.some(x=>x.uid===uid))return {tab:'inst',open:uid};
 if(v.solutions.some(x=>x.uid===uid))return {tab:'sol',open:uid};
 return null;
}

// ---------- right panel ----------
// State 11: the directory, core -> established -> candidate, larger first within a group.
export function directory(d){
 return (d.questions.some(q=>q.status==='research')?[...STATUS_ORDER,'research']:STATUS_ORDER).map(s=>({status:s,label:STATUS_ZH[s],items:d.questions.filter(q=>q.status===s).sort((a,b)=>b.total-a.total||a.mid.localeCompare(b.mid))}));
}

const interleave=(a,b)=>{const out=[];for(let i=0;i<Math.max(a.length,b.length);i++){if(i<a.length)out.push(a[i]);if(i<b.length)out.push(b[i])}return out};

// States 12-15: everything a selected question shows. Instances alternate point / single-article answer (as in the wireframe); the
// answer with role 回应 is counted with the solutions note, never as an instance.
export function questionView(d,g,mid){
 const q=g.Q[mid];if(!q)return null;
 const mats=d.materials.filter(m=>m.mid===mid);
 const points=mats.filter(m=>m.kind==='point'&&m.role!=='反例');
 const answers=mats.filter(m=>m.kind==='answer'&&m.role!=='回应'&&m.role!=='反例');
 const respondAnswers=mats.filter(m=>m.kind==='answer'&&m.role==='回应');
 const solutions=mats.filter(m=>m.kind==='solution'||m.kind==='framework');
 const counters=mats.filter(m=>m.role==='反例');
 const alternatives=mats.filter(m=>m.kind==='answer'&&m.alternative);
 const work=m=>g.ART[m.article]?.work_key===null?null:(g.ART[m.article]?.work_key||m.article);
 const articles=new Set(mats.map(work).filter(Boolean));
 const links=mats.filter(m=>m.kind!=='point');
 let bias=null;
 if(links.length>=BIAS_MIN_LINKS){
  const own=new Set(points.map(work).filter(Boolean)),fresh=links.filter(m=>work(m)&&!own.has(work(m)));
  bias={links:links.length,fromNew:fresh.length,newArticles:new Set(fresh.map(work)).size};
 }
 const sharedWith=d.shared.filter(s=>s.a===mid||s.b===mid).map(s=>({mid:s.a===mid?s.b:s.a,count:s.count})).filter(s=>g.Q[s.mid]).sort((x,y)=>y.count-x.count||g.Q[y.mid].total-g.Q[x.mid].total||y.mid.localeCompare(x.mid));
 const rels=d.relations.filter(r=>r.a===mid||r.b===mid).map(r=>({r,out:r.a===mid,other:r.a===mid?r.b:r.a})).filter(x=>g.Q[x.other]);
 const topics=[...new Set(mats.filter(m=>m.kind==='answer'&&m.question).map(m=>m.question))].slice(0,3);
 return {q,instances:interleave(points,answers),pointCount:points.length,answerCount:answers.length,solutions,respondAnswers,counters,alternatives,
  articleCount:articles.size,sharedWith,rels,topics,bias};
}

// State 16: one article: which questions it feeds and what in it was attached. Answers first, then solutions / frameworks, then points.
export function articleView(d,g,key){
 const a=g.ART[key];if(!a)return null;
 const rank={answer:0,solution:1,framework:2,point:3};
 const mats=d.materials.filter(m=>m.article===key).sort((x,y)=>rank[x.kind]-rank[y.kind]||x.mid.localeCompare(y.mid));
 const qs=a.mids.filter(m=>g.Q[m]).map(m=>({mid:m,count:mats.filter(x=>x.mid===m).length}));
 return {a,mats,qs};
}

// Which Reader tab each card opens (S2: the closest existing tab; S3 adds paragraph-level locate).
export const READER_TAB={point:'source',answer:'deep',record_solution:'deep',solution:'framework',framework:'framework',article:'preview'};
export const readerTabFor=kind=>READER_TAB[kind]||'preview';

// 读透 → 网 (12-07): the one line an episode's 网 section says only while something the user started (读透 → 网) is running, waiting or stuck. null = say nothing (not in the 网, nothing started; or DONE: the strip itself).
// dutou = {state: RUNNING|DONE|PENDING|FAILED, reason} from the reading record / cards payload; no engineering codes reach the screen.
export function episodeNetCopy(transcribed,dutou){
 const s=dutou?.state;
 if(s==='RUNNING')return '正在为这一集读出点，完成后挂进网。';
 if(s==='PENDING'&&isCapReason(dutou.reason))return capCopy(dutou.reason,'读点')+'；下次更新时接着为这一集读点。';
 if(s==='PENDING'||s==='FAILED')return '这一集的点还没有做完；下次更新时接着做。';
 return null; // not in the 网 yet and nothing started (not transcribed, or transcribed but not 读透): no box (12-07 r3)
}

/** Resolve the active 网 engine version from URL/sessionStorage flag; v2 is the default, v1 and v0 stay opt-in fallbacks. */
export const resolveNetVersion=v=>v==='v0'?'v0':'v2'; // 12-12: the old v1 canvas fallback is retired; ?pi_net=v1 (or a stored v1) opens v2

/** One reading of a question's domain label for the 网 list, the detail view and the sharing rows: `type` (the domain the integrate step assigned) first, `kind` (the question's own kind) when no type was recorded. '' when neither. */
export const questionDomain=q=>q?.type||''; // 12-10 (user): one theme scheme only (5 types); the check's 人与激励/经营与经济 kind is never shown
