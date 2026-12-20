// 有点意思 v2 · batch B: pure derivations behind the figures (rail thumbnail, 网 right panel, 资料库 figures, 设置 sparklines).
// Everything is computed from stored data passed in (net2, library items); nothing here fetches or calls a model. Local time throughout.
import {buildGraph,visibleGraph} from './net-model.js';
import {createLayouter} from './net-engine.js';
import {netClass} from './net-position.js';

/** Local calendar day 'YYYY-MM-DD' of an ISO instant (or Date); '' when absent / invalid. */
export function parisDay(value){
 const n=value instanceof Date?value.getTime():Date.parse(value||'');if(!Number.isFinite(n))return '';
 return new Intl.DateTimeFormat('en-CA',{year:'numeric',month:'2-digit',day:'2-digit'}).format(n);
}
const addDays=(day,n)=>{const d=new Date(day+'T12:00:00Z');d.setUTCDate(d.getUTCDate()+n);return d.toISOString().slice(0,10)};
/** The last `n` local days ending at `today`, oldest first. */
export const lastDays=(today,n=35)=>Array.from({length:n},(_,i)=>addDays(today,i-(n-1)));
export const mdLabel=day=>day?(+day.slice(5,7))+'/'+(+day.slice(8,10)):'';

/** Day -> {article,episode} counts for the given days, from each item's own published_at. */
export function dayCounts(items,days){
 const idx=new Map(days.map(d=>[d,{article:0,episode:0}]));
 for(const x of items){const c=idx.get(parisDay(x.source?.published_at));if(c&&(x.kind==='article'||x.kind==='episode'))c[x.kind]++}
 return days.map(d=>({day:d,...idx.get(d)}));
}

/** Point row of a source for the dots + 「短名」 line: null when the source has no 有意思卡 points.
 *  12-06 r4: three states that must agree everywhere: inNet (sits in a question), pool (seen by the net, in no question), waiting (has a card, never attached yet).
 *  The server says which (by_source.in_net / pool / waiting); an older payload without them falls back to points − pool. */
export function sourcePoints(net2,key,short=0){
 const b=net2?.by_source?.[key];if(!b||!(b.points>0))return null;
 const names=(b.mids||[]).map(m=>net2.questions.find(q=>q.mid===m)?.name).filter(Boolean);
 const pool=b.pool||0,known=Number.isFinite(b.in_net);
 const inNet=known?b.in_net:Math.max(0,b.points-pool),waiting=known?Math.max(0,+b.waiting||0):0;
 return {total:b.points,pool,inNet,waiting,names,bridge:!!b.bridge};
}
/** The three words a single point can have in the Reader (位置卡 rows, 有意思在哪 tags). */
export const looseWord=r=>r.state==='exhausted'?'三次自动尝试已用完':r.state==='retired'?'已停止自动匹配':r.state==='wait'?WAIT_WORD:POOL_WORD;
export const POOL_WORD='在池里（还没连上问题）',WAIT_WORD='等着挂进网';

const listMaterials=new WeakMap();
function materialsBySource(net2){
 if(listMaterials.has(net2))return listMaterials.get(net2);
 const questions=new Map((net2.questions||[]).map(q=>[q.mid,q.name]));
 const sources=new Map();
 for(const m of net2.materials||[]){
  if(!questions.has(m.mid)||!['point','answer','solution'].includes(m.kind))continue;
  if(!sources.has(m.article))sources.set(m.article,[]);
  sources.get(m.article).push(m);
 }
 const index={sources,questions};
 listMaterials.set(net2,index);
 return index;
}

/** Answers count distinct materials; their question count deduplicates target questions, not answers. */
export function listPoints(net2,key){
 if(!net2)return null;
 const {sources,questions}=materialsBySource(net2),mats=sources.get(key)||[];
 const answers=new Set(),answerMids=new Set(),solutions=new Set(),mids=new Set();
 for(const m of mats){
  const id=m.id??m.uid??m;
  mids.add(m.mid);
  if(m.kind==='answer'){answers.add(id);answerMids.add(m.mid)}
  if(m.kind==='solution')solutions.add(id);
 }
 const b=net2.by_source?.[key],pool=b?.pool||0,waiting=b?.waiting||0;
 const total=b?.points??0;
 if(!total&&!mids.size&&!pool&&!waiting)return null;
 const inNet=b?.in_net??Math.max(0,total-pool-waiting);
 const names=[...mids].map(mid=>questions.get(mid)).filter(Boolean);
 const shown=names.slice(0,2).map(n=>'「'+n+'」').join('');
 const text=[
  total>0&&total+' 个点',answers.size>0&&answers.size+' 条回答，涉及 '+answerMids.size+' 个问题',solutions.size>0&&solutions.size+' 个解法',
  shown&&'挂在'+shown+(names.length>2?' 等 '+names.length+' 个问题':''),
  pool>0&&pool+' 个在池里',waiting>0&&waiting+' 个等着挂进网',
 ].filter(Boolean).join(' · ');
 return {total,inNet,pool,waiting,answers:answers.size,answerQuestions:answerMids.size,solutions:solutions.size,text};
}
/** Cover of a library item for list rows: same sources as the Reader header; books use their edition cover. '' when none. */
export function itemCover(x){
 if(!x)return '';
 if(x.kind==='book')return x.book?.edition_sha256?'/api/book-cover/'+x.book.edition_sha256:'';
 return (x.kind==='episode'?x._podcast_artwork:null)||x._cover?.url||x._channel_logo||'';
}

/** Questions-only model for the rail thumbnail: the layout the 网 page uses in its 问题 view (buildGraph -> visibleGraph shallow -> createLayouter),
 *  circles = the questions only, edges = the questions that share articles (width = shared count) plus the verified relations. */
export function questionThumb(d){
 const g=buildGraph(d),view=visibleGraph(g,{depth:'shallow',focus:null});createLayouter(g)(view,null);
 const qs=view.nodes.filter(n=>n.t==='q'&&n.x!=null);if(!qs.length)return null;
 const at=Object.fromEntries(qs.map(n=>[n.o.mid,n]));
 const r=n=>1.6*(5+4.6*Math.sqrt(Math.max(1,n.o.total))); // drawn larger than on the canvas so circles stay legible at rail width
 const x0=Math.min(...qs.map(n=>n.x-r(n))),x1=Math.max(...qs.map(n=>n.x+r(n))),y0=Math.min(...qs.map(n=>n.y-r(n))),y1=Math.max(...qs.map(n=>n.y+r(n)));
 const shared=(d.shared||[]).filter(s=>at[s.a]&&at[s.b]).map(s=>({a:at[s.a],b:at[s.b],count:s.count}));
 const rel=(d.relations||[]).filter(s=>at[s.a]&&at[s.b]).map(s=>({a:at[s.a],b:at[s.b]}));
 const pad=10;
 return {nodes:qs.map(n=>({mid:n.o.mid,x:n.x,y:n.y,r:r(n),total:n.o.total,status:n.o.status})),shared:shared.map(s=>({ax:s.a.x,ay:s.a.y,bx:s.b.x,by:s.b.y,count:s.count})),
  rel:rel.map(s=>({ax:s.a.x,ay:s.a.y,bx:s.b.x,by:s.b.y})),box:[x0-pad,y0-pad,x1-x0+2*pad,y1-y0+2*pad]};
}

/** 材料构成: one square per material of a question, in the order 点 / 单篇回答 / 解法 / 框架. */
export const MATERIAL_KINDS=[['point','点','k-pt'],['answer','单篇回答','k-an'],['solution','解法','k-so'],['framework','框架','k-fw']];
export function materialMix(d,mid){
 const ms=d.materials.filter(m=>m.mid===mid);
 return MATERIAL_KINDS.map(([kind,label,cls])=>({kind,label,cls,n:ms.filter(m=>m.kind===kind).length})).filter(k=>k.n>0);
}
/** 来自 N 篇: articles of the question by material count (desc), each with its materials' kinds. */
export function materialSources(d,mid){
 const by=new Map();
 for(const m of d.materials)if(m.mid===mid){if(!by.has(m.article))by.set(m.article,[]);by.get(m.article).push(m)}
 const art=Object.fromEntries(d.articles.map(a=>[a.key,a]));
 return [...by.entries()].map(([key,ms])=>({key,work:art[key]?.work_key===null?null:(art[key]?.work_key||key),title:art[key]?.title||ms[0].title||'（标题未记录）',bridge:!!art[key]?.bridge,mats:ms}))
  .sort((a,b)=>b.mats.length-a.mats.length||a.title.localeCompare(b.title));
}

/** v4.3 counts for the position bar (same classes as the 资料库 filter, so a click shows exactly the number on the segment). */
export function positionCounts(items,net2){
 const c={bridge:0,linked:0,pool:0};
 // same classes as the 资料库 filter (netClass), so a click shows exactly the number on the segment; sources attached only through Deep Dive answers count too
 for(const x of items){const k=netClass(net2,x._key);if(c[k]!=null)c[k]++}
 return {...c,inNet:c.bridge+c.linked,withPoints:c.bridge+c.linked+c.pool,rest:items.length-(c.bridge+c.linked+c.pool)};
}
