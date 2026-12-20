// 有点意思 v2 · 网 (default layout engine; v1 kept via ?pi_net=v1):
// Two-stage deterministic layout (Stage 1: theme-clustered questions; Stage 2: fixed questions, bridges at weighted centroids,
// leaves on outer arcs), theme hues derived from the data (1-8 themes, light & dark),
// zoom-thresholded article labels, dashed/hoverable causal relations, fixed bottom-left tooltip, and 0.15 hover dimming.
import {articleTriangle} from './net-favorite.js';
import {visibleGraph,stats,rad,rQ,trunc,KIND_ZH,STATUS_ZH,resolveNetVersion} from './net-model.js';
import {lcg,simulate,placeQuestionLabels,readPalette,estimateWidth,edgeGap,FONT,qFont} from './net-engine.js';
export {resolveNetVersion};

export const THEME_ORDER=['人与关系','组织与制度','技术与能力','认知与判断','市场与竞争'];
export const OTHER_THEME='其他';
export const LABEL_PAD=3; // box padding around a question label: two boxes never closer than 2*LABEL_PAD = 6px
export const TIP_EDGE=14,TIP_LEGEND_BOTTOM=60,TIP_MAX_W=360;

export function fitAreaV2(SW,SH){
 // 12-12: B also clears the 问题数 chart docked bottom-left above the legend partly (B 150 broke the label-overlap test at 810x828; 112 is the largest that passes); T only clears the toolbar.
 const L=140,R=140,T=60,B=112;
 return {L,T,w:Math.max(60,SW-L-R),h:Math.max(60,SH-T-B)};
}
export function fitTransformV2(view,SW,SH){
 const ns=view.nodes.filter(n=>n.x!=null);if(!ns.length)return null;
 const x0=Math.min(...ns.map(n=>n.x-rad(n))),x1=Math.max(...ns.map(n=>n.x+rad(n))),y0=Math.min(...ns.map(n=>n.y-rad(n))),y1=Math.max(...ns.map(n=>n.y+rad(n)));
 const {L,T,w,h}=fitAreaV2(SW,SH);
 const k=Math.min(2.4,w/Math.max(1,x1-x0),h/Math.max(1,y1-y0));
 return {k,x:L+w/2-k*(x0+x1)/2,y:T+h/2-k*(y0+y1)/2};
}
export function pickTipCorner({litBoxes=[],SW=810,SH=828,tipW=320,tipH=96,hasCrumb=false,bar=null}={}){
 const w=Math.min(TIP_MAX_W,Math.max(120,tipW),Math.max(120,SW-TIP_EDGE*2));
 const h=Math.max(40,tipH);
 // 12-12 (user): top-right card starts level with the toolbar's top edge when the toolbar leaves room beside it;
 // on a narrow canvas it drops below the toolbar. bar = {top,bottom,right} of the toolbar, measured in canvas px.
 const besideBar=!!bar&&!hasCrumb&&SW-TIP_EDGE-w>=bar.right+12;
 // 12-12 (user): the card sits top-right first, where the eye already is; the 问题数 chart moved to the bottom-left corner,
 // so that corner is never offered. Fallbacks: top-left (below the toolbar or the focus crumb), then bottom-right.
 const tlTop=hasCrumb?110:74,trTop=hasCrumb?110:besideBar?bar.top:bar?bar.bottom+8:60,bot=Math.max(tlTop+h,SH-TIP_LEGEND_BOTTOM);
 const cands=[
  {name:'tr',rect:[SW-TIP_EDGE-w,trTop,SW-TIP_EDGE,trTop+h],style:{left:'auto',right:TIP_EDGE+'px',top:trTop+'px',bottom:'auto'}},
  {name:'tl',rect:[TIP_EDGE,tlTop,TIP_EDGE+w,tlTop+h],style:{left:TIP_EDGE+'px',right:'auto',top:tlTop+'px',bottom:'auto'}},
  {name:'br',rect:[SW-TIP_EDGE-w,bot-h,SW-TIP_EDGE,bot],style:{left:'auto',right:TIP_EDGE+'px',top:'auto',bottom:TIP_LEGEND_BOTTOM+'px'}},
 ];
 const boxArea=(a,b)=>Math.max(0,Math.min(a[2],b[2])-Math.max(a[0],b[0]))*Math.max(0,Math.min(a[3],b[3])-Math.max(a[1],b[1]));
 let best=cands[0],bestArea=Infinity;
 for(const c of cands){
  let hit=0;
  for(const lb of litBoxes)hit+=boxArea(c.rect,lb);
  if(hit===0)return c;
  if(hit<bestArea){bestArea=hit;best=c}
 }
 return best;
}

// Single source of truth for the theme hues (8 restrained slots, light & dark) and the neutral v2 article greys; shared by canvas and Legend.
// Slots 0-4 are the five known themes (fixed hue per name); other theme names take the free slots in sorted order.
const SLOTS={
 light:['#a85542','#43648a','#2f6e62','#73537d','#946927','#5b7a3a','#8a4f6e','#4f7480'],
 dark:['#d98773','#7ea3cf','#6eb8a8','#b28fbd','#cfa35c','#9bbd78','#d08fb0','#86b4c4'],
};
export const V2_THEME_HUES={
 light:{_fallback:'#6b7470',leaf:'#aeb5ae',bridge:'#5d6760',estTint:0.18},
 dark:{_fallback:'#9aa5a1',leaf:'#556168',bridge:'#929ea4',estTint:0.20},
};
export const MAX_THEMES=8;

// Themes come from the data: distinct question `type` values (known names first in THEME_ORDER, then the rest sorted).
// A missing / unknown / surplus type goes to the neutral group 「其他」 (key ''). Returns {list:[{key,label,slot}],of(type)->key}.
export function buildThemes(graph){
 const present=[...new Set(graph.nodes.filter(n=>n.t==='q').map(n=>n.o.type||''))].filter(Boolean);
 const known=THEME_ORDER.filter(t=>present.includes(t));
 const extra=present.filter(t=>!THEME_ORDER.includes(t)).sort();
 const free=[0,1,2,3,4,5,6,7].filter(i=>!known.some(t=>THEME_ORDER.indexOf(t)===i));
 const list=[],keys=new Set();
 for(const t of known){list.push({key:t,label:t,slot:THEME_ORDER.indexOf(t)});keys.add(t)}
 for(const t of extra){if(!free.length)break;list.push({key:t,label:t,slot:free.shift()});keys.add(t)}
 const hasOther=graph.nodes.some(n=>n.t==='q'&&!keys.has(n.o.type||''));
 if(hasOther)list.push({key:'',label:OTHER_THEME,slot:-1});
 return {list,of:t=>keys.has(t||'')&&t?t:''};
}
export function v2ThemeColor(themes,key,isDark=false){
 const t=themes?.list?.find(x=>x.key===key);
 const p=isDark?V2_THEME_HUES.dark:V2_THEME_HUES.light;
 return t&&t.slot>=0?(isDark?SLOTS.dark:SLOTS.light)[t.slot]:p._fallback;
}
export function v2ArticleColors(isDark=false){
 const p=isDark?V2_THEME_HUES.dark:V2_THEME_HUES.light;
 return {leaf:p.leaf,bridge:p.bridge};
}
export function themesOf(graph){return graph._v2themes||(graph._v2themes=buildThemes(graph))}
function isDarkDoc(){return typeof document!=='undefined'&&document.documentElement?.dataset?.theme==='dark'}

// Pure decision helper for article label visibility / opacity by zoom and focus state.
// Hidden at default zoom (~0.8-1.2); fades in smoothly from zoom >= 1.55 to 1.0 at zoom >= 2.0; always 1 on hover/select/neighbor.
export const ARTICLE_LABEL_ZOOM_START=1.55;
export const ARTICLE_LABEL_ZOOM_FULL=2.0;
export function articleLabelAlpha(zoom,{active=false,neighbor=false}={}){
 if(active||neighbor)return 1;
 if(!(zoom>=ARTICLE_LABEL_ZOOM_START))return 0;
 if(zoom>=ARTICLE_LABEL_ZOOM_FULL)return 1;
 return (zoom-ARTICLE_LABEL_ZOOM_START)/(ARTICLE_LABEL_ZOOM_FULL-ARTICLE_LABEL_ZOOM_START);
}

// ---------- theme ordering & anchor placement ----------
function themeAffinity(graph){
 const {Q,nodes,edges}=graph,G=themesOf(graph).of;
 const themes=themesOf(graph).list.map(t=>t.key);
 const idx=new Map(themes.map((t,i)=>[t,i]));
 const T=themes.length;
 const W=Array.from({length:T},()=>new Float64Array(T));
 for(const n of nodes){
  if(n.t!=='a'||!n.o.mids||n.o.mids.length<2)continue;
  const ts=[...new Set(n.o.mids.map(m=>Q[m]?G(Q[m].type):null).filter(t=>t!=null&&idx.has(t)))];
  for(let i=0;i<ts.length;i++)for(let j=i+1;j<ts.length;j++){
   const a=idx.get(ts[i]),b=idx.get(ts[j]),w=2/ts.length;
   W[a][b]+=w;W[b][a]+=w;
  }
 }
 for(const e of edges){
  if(e.k!=='rel')continue;
  const qa=graph.NODE[e.a]?.o,qb=graph.NODE[e.b]?.o;
  if(!qa||!qb)continue;
  const a=idx.get(G(qa.type)),b=idx.get(G(qb.type));
  if(a!=null&&b!=null&&a!==b){W[a][b]+=2;W[b][a]+=2}
 }
 return {themes,W};
}

// Choose circular ordering of themes minimizing weighted chord length so themes sharing bridges sit adjacent.
function orderThemes(themes,W){
 const T=themes.length;
 if(T<=3)return themes;
 const pos=Array.from({length:T},(_,i)=>i);
 // Fix element 0 at slot 0 to avoid rotational duplicates; test all (T-1)! permutations (T <= 8).
 let bestOrder=pos.slice(),bestCost=Infinity;
 function permute(k,arr){
  if(k===T){
   let cost=0;
   for(let i=0;i<T;i++)for(let j=i+1;j<T;j++){
    const step=Math.min(j-i,T-(j-i));
    cost+=W[arr[i]][arr[j]]*Math.sin(Math.PI*step/T);
   }
   if(cost<bestCost-1e-9){bestCost=cost;bestOrder=arr.slice()}
   return;
  }
  for(let i=k;i<T;i++){
   [arr[k],arr[i]]=[arr[i],arr[k]];
   permute(k+1,arr);
   [arr[k],arr[i]]=[arr[i],arr[k]];
  }
 }
 permute(1,pos.slice()); // (T-1)! <= 5040 for T <= 8
 return bestOrder.map(i=>themes[i]);
}

export function computeThemeAnchors(graph,aspect){
 const {themes,W}=themeAffinity(graph);
 const ordered=orderThemes(themes,W);
 const T=ordered.length;
 const anchors=new Map();
 if(T===0)return anchors;
 if(T===1){anchors.set(ordered[0],{x:0,y:0,angle:0,theme:ordered[0]});return anchors}
 const qNodes=graph.nodes.filter(n=>n.t==='q');
 const G=themesOf(graph).of,counts=ordered.map(t=>Math.max(1,qNodes.filter(n=>G(n.o.type)===t).length));
 const avgCount=counts.reduce((a,b)=>a+b,0)/T;
 // Lightly weight angular span by sqrt(count) so larger clusters get more angular room without starving small ones.
 const weights=counts.map(c=>0.7+0.3*Math.sqrt(c/avgCount));
 const wSum=weights.reduce((a,b)=>a+b,0);
 const a=Math.max(0.72,Math.min(1.8,aspect||1));
 const R=205+15*Math.sqrt(Math.max(1,qNodes.length));
 const Rx=R*Math.sqrt(a),Ry=R/Math.sqrt(a);
 // Rotate so the largest cluster sits near the left/right or top-right cleanly.
 let maxIdx=0;for(let i=1;i<T;i++)if(counts[i]>counts[maxIdx])maxIdx=i;
 let acc=-Math.PI/2;
 const rawAngles=[];
 for(let i=0;i<T;i++){
  const span=2*Math.PI*(weights[i]/wSum);
  rawAngles.push(acc+span/2);
  acc+=span;
 }
 const shift=-Math.PI*0.2-rawAngles[maxIdx];
 for(let i=0;i<T;i++){
  const th=rawAngles[i]+shift;
  anchors.set(ordered[i],{x:Rx*Math.cos(th),y:Ry*Math.sin(th),angle:th,theme:ordered[i]});
 }
 return anchors;
}

// ---------- Stage 1 (questions only) + Stage 2 (articles around fixed questions) ----------
export function createLayouterV2(graph,opts={}){
 const {NODE,Q}=graph,G=themesOf(graph).of;
 let lastAspectKey=null,lastAnchors=new Map();

 function ensureStage1(SW,SH){
  const area=fitAreaV2(SW,SH),aspect=area.w/area.h;
  const key=`${Math.round(SW)}x${Math.round(SH)}`;
  if(lastAspectKey===key&&graph.nodes.filter(n=>n.t==='q').every(n=>n.x!=null))return lastAnchors;
  lastAspectKey=key;

  const rnd=lcg(7),simRnd=lcg(11);
  const anchors=computeThemeAnchors(graph,aspect);
  lastAnchors=anchors;

  // Deterministic sorted order of questions
  const qNodes=graph.nodes.filter(n=>n.t==='q').slice().sort((a,b)=>a.o.mid.localeCompare(b.o.mid));
  if(!qNodes.length)return anchors;

  for(const n of qNodes){
   const anc=anchors.get(G(n.o.type))||{x:0,y:0};
   n.x=anc.x+(rnd()-0.5)*70;
   n.y=anc.y+(rnd()-0.5)*70;
   n.vx=0;n.vy=0;n.fx=null;n.fy=null;
  }

  // Build question-question links from shared bridge counts and causal rel edges.
  const pairW=new Map();
  const addPair=(m1,m2,w)=>{
   if(!Q[m1]||!Q[m2]||m1===m2)return;
   const k=m1<m2?m1+'\0'+m2:m2+'\0'+m1;
   pairW.set(k,(pairW.get(k)||0)+w);
  };
  for(const a of graph.nodes){
   if(a.t!=='a'||!a.o.mids||a.o.mids.length<2)continue;
   const ms=a.o.mids.filter(m=>Q[m]);
   for(let i=0;i<ms.length;i++)for(let j=i+1;j<ms.length;j++)addPair(ms[i],ms[j],2/ms.length);
  }
  const qLinks=[];
  for(const [k,w] of pairW){
   const [m1,m2]=k.split('\0');
   const n1=NODE['q:'+m1],n2=NODE['q:'+m2];
   const sameTheme=G(n1.o.type)===G(n2.o.type);
   qLinks.push({
    source:n1,target:n2,
    distance:sameTheme?82:230,
    strength:sameTheme?0.10*Math.min(2.4,0.7+0.3*w):0.022*Math.min(2.4,0.6+0.25*w),
   });
  }
  for(const e of graph.edges){
   if(e.k!=='rel')continue;
   const n1=NODE[e.a],n2=NODE[e.b];
   if(!n1||!n2)continue;
   qLinks.push({source:n1,target:n2,distance:135,strength:0.09});
  }

  const QROOM_V2=30;
  const cfg={
   charge:()=>-300,
   collide:n=>rad(n)+QROOM_V2,
   x:0,y:0,
   distanceMax:210,
  };
  const anchorList=[...anchors.values()];
  const TICKS=260,alphaDecay=1-Math.pow(0.001,1/300);
  let alpha=1.0;
  for(let t=0;t<TICKS;t++){
   alpha+=(0-alpha)*alphaDecay;
   // Pull each question toward its own theme anchor before running one simulate step.
   if(anchorList.length>1){
    for(const n of qNodes){
     const anc=anchors.get(G(n.o.type));
     if(!anc)continue;
     n.vx+=(anc.x-n.x)*0.27*alpha;
     n.vy+=(anc.y-n.y)*0.27*alpha;
    }
   }else{
    for(const n of qNodes){n.vx+=(0-n.x)*0.06*alpha;n.vy+=(0-n.y)*0.06*alpha}
   }
   simulate(qNodes,qLinks,cfg,1,alpha,simRnd);
  }

  // Theme purity check: ensure every question is closer to its own theme anchor than any other.
  if(anchorList.length>1){
   for(let pass=0;pass<6;pass++){
    let moved=false;
    for(const n of qNodes){
     const own=anchors.get(G(n.o.type));
     if(!own)continue;
     const dOwn=Math.hypot(n.x-own.x,n.y-own.y);
     let dMinOther=Infinity;
     for(const a of anchorList){if(a.theme!==own.theme)dMinOther=Math.min(dMinOther,Math.hypot(n.x-a.x,n.y-a.y))}
     if(dOwn>dMinOther*0.86){
      n.x=own.x+(n.x-own.x)*0.82;
      n.y=own.y+(n.y-own.y)*0.82;
      moved=true;
     }
    }
    if(moved)simulate(qNodes,[],{charge:()=>0,collide:n=>rad(n)+QROOM_V2,x:0,y:0,distanceMax:10},20,0.4,simRnd);
    else break;
   }
  }

  // Label-aware nudging on questions ONLY (so question positions stay identical across shallow/deep/system).
  const qView={nodes:qNodes,edges:graph.edges.filter(e=>e.k==='rel')};
  for(let pass=0;pass<12;pass++){
   const tfBase=fitTransformV2(qView,SW,SH);
   if(!tfBase)break;
   // Test both base zoom and slightly tighter 0.86x zoom (which approximates deep mode with outer leaves).
   const scaleTf=f=>({...tfBase,k:tfBase.k*f,x:area.L+area.w/2-(tfBase.k*f)*(area.L+area.w/2-tfBase.x)/tfBase.k,y:area.T+area.h/2-(tfBase.k*f)*(area.T+area.h/2-tfBase.y)/tfBase.k});
   const scales=[tfBase,scaleTf(0.92),scaleTf(0.86)];
   let bad=[];
   for(const tf of scales){
    const ls=placeQuestionLabels(qView,tf,(t,f)=>estimateWidth(t,f),[],LABEL_PAD);
    for(const l of ls)if(!l.attached||l.score>=1e5)bad.push({l,tf});
   }
   if(!bad.length)break;
   for(const {l,tf} of bad){
    const other=l.nearest&&l.nearest!==l.n.id?qNodes.find(m=>m.id===l.nearest):qNodes.filter(m=>m!==l.n).sort((a,b)=>Math.hypot(a.x-l.n.x,a.y-l.n.y)-Math.hypot(b.x-l.n.x,b.y-l.n.y))[0];
    if(!other)continue;
    const dx=other.x-l.n.x,dy=other.y-l.n.y,d=Math.hypot(dx,dy)||1,m=9/tf.k;
    const tryMove=(node,mx,my)=>{
     if(anchorList.length<=1){node.x+=mx;node.y+=my;return}
     const own=anchors.get(G(node.o.type));if(!own){node.x+=mx;node.y+=my;return}
     const nx=node.x+mx,ny=node.y+my;
     const dOwn=Math.hypot(nx-own.x,ny-own.y);
     let dMinOther=Infinity;for(const a of anchorList)if(a.theme!==own.theme)dMinOther=Math.min(dMinOther,Math.hypot(nx-a.x,ny-a.y));
     if(dOwn<dMinOther*0.92){node.x=nx;node.y=ny}
    };
    tryMove(other,dx/d*m,dy/d*m);
    tryMove(l.n,-dx/d*m,-dy/d*m);
   }
  }

  // Stage 2: place articles with question positions strictly frozen.
  placeArticles(qNodes,anchors);
  if(graph.pool?.length)placePoolPoints(graph.pool,graph,{SW,SH});
  return anchors;
 }

 function placeArticles(qNodes){
  // Precompute material weight per (article, mid) so bridge centroids weight by link density.
  const matCount=new Map();
  for(const n of graph.nodes){
   if(n.t!=='d')continue;
   const k=n.o.article+'\0'+n.o.mid;
   matCount.set(k,(matCount.get(k)||0)+1);
  }

  const artNodes=graph.nodes.filter(n=>n.t==='a').slice().sort((a,b)=>a.o.key.localeCompare(b.o.key));
  const bridges=artNodes.filter(n=>n.o.bridge&&n.o.mids.filter(m=>Q[m]).length>=2);
  const leaves=artNodes.filter(n=>!bridges.includes(n));
  const rng=lcg(23);

  // 2a. Place bridges at weighted centroid of their questions, pushing off any question disc.
  for(const b of bridges){
   let wx=0,wy=0,ws=0;
   for(const mid of b.o.mids){
    const q=NODE['q:'+mid];if(!q)continue;
    const w=Math.max(1,matCount.get(b.o.key+'\0'+mid)||1);
    wx+=q.x*w;wy+=q.y*w;ws+=w;
   }
   let x=ws?wx/ws:0,y=ws?wy/ws:0;
   x+=(rng()-0.5)*8;y+=(rng()-0.5)*8;
   b.tx=x;b.ty=y;b.x=x;b.y=y;b.vx=0;b.vy=0;
  }
  resolveArticleCollisions(bridges,qNodes,[],70,0.22);

  // 2b. Place single-question leaves on a short arc on the outer side of their question.
  const byQ=new Map();
  for(const l of leaves){
   const mid=l.o.mids.find(m=>Q[m]);if(!mid)continue;
   if(!byQ.has(mid))byQ.set(mid,[]);
   byQ.get(mid).push(l);
  }
  for(const [mid,list] of byQ){
   const q=NODE['q:'+mid];if(!q)continue;
   // Outward direction: away from nearby questions (blended with outward from origin) -> points into open exterior space.
   let ox=q.x,oy=q.y;
   const od=Math.hypot(ox,oy)||1;ox/=od;oy/=od;
   let rx=0,ry=0;
   for(const other of qNodes){
    if(other===q)continue;
    const dx=q.x-other.x,dy=q.y-other.y,d2=dx*dx+dy*dy;
    if(d2<1||d2>260*260)continue;
    const d=Math.sqrt(d2);rx+=dx/(d*d);ry+=dy/(d*d);
   }
   const rd=Math.hypot(rx,ry);
   if(rd>1e-5){ox=ox*0.45+(rx/rd)*0.55;oy=oy*0.45+(ry/rd)*0.55}
   const theta0=Math.atan2(oy,ox);
   list.sort((a,b)=>a.o.key.localeCompare(b.o.key));

   // Single arc up to 6 leaves; two staggered arcs if more (e.g. M08 with 11 leaves).
   const row1Max=6;
   const row1=list.slice(0,row1Max),row2=list.slice(row1Max);
   const placeArc=(items,radius)=>{
    const m=items.length;if(!m)return;
    const span=m===1?0:Math.min(1.65,0.34*(m-1));
    for(let i=0;i<m;i++){
     const th=m===1?theta0:theta0-span/2+span*(i/(m-1));
     const a=items[i];
     a.tx=q.x+Math.cos(th)*radius;
     a.ty=q.y+Math.sin(th)*radius;
     a.x=a.tx;a.y=a.ty;a.vx=0;a.vy=0;
    }
   };
   placeArc(row1,rad(q)+25);
   if(row2.length)placeArc(row2,rad(q)+42);
  }
  resolveArticleCollisions(leaves,qNodes,bridges,60,0.28);

  // 2c. Place material dots in tight rings around their fixed parent articles.
  const dotsByA=new Map();
  for(const d of graph.nodes){
   if(d.t!=='d')continue;
   if(!dotsByA.has(d.o.article))dotsByA.set(d.o.article,[]);
   dotsByA.get(d.o.article).push(d);
  }
  for(const [akey,dots] of dotsByA){
   const a=NODE['a:'+akey];if(!a||a.x==null)continue;
   dots.sort((x,y)=>x.id.localeCompare(y.id));
   const m=dots.length;
   for(let i=0;i<m;i++){
    const th=(2*Math.PI*i)/Math.max(1,m)-Math.PI/2;
    const r=rad(a)+8+(i>=6?5:0);
    dots[i].x=a.x+Math.cos(th)*r;
    dots[i].y=a.y+Math.sin(th)*r;
    dots[i].vx=0;dots[i].vy=0;
   }
  }
 }

 function resolveArticleCollisions(articles,qNodes,fixedArticles,iters,tether){
  const n=articles.length;if(!n)return;
  for(let t=0;t<iters;t++){
   const alpha=1-t/iters;
   // Spring back toward ideal target (weighted centroid or arc slot).
   for(const a of articles){
    a.vx+=(a.tx-a.x)*tether;
    a.vy+=(a.ty-a.y)*tether;
   }
   // Article-article collision only (never moves questions or fixedArticles).
   for(let i=0;i<n;i++){
    const a=articles[i],ra=rad(a)+4.5;
    for(let j=i+1;j<n;j++){
     const b=articles[j],rb=rad(b)+4.5,r=ra+rb;
     let dx=a.x-b.x,dy=a.y-b.y,d2=dx*dx+dy*dy;
     if(d2>=r*r)continue;
     if(d2<1e-6){dx=1e-3;dy=0;d2=1e-6}
     const d=Math.sqrt(d2),push=(r-d)/d*0.5;
     a.vx+=dx*push;a.vy+=dy*push;
     b.vx-=dx*push;b.vy-=dy*push;
    }
    for(const b of fixedArticles){
     const r=ra+rad(b)+4.5;
     let dx=a.x-b.x,dy=a.y-b.y,d2=dx*dx+dy*dy;
     if(d2>=r*r)continue;
     if(d2<1e-6){dx=1e-3;dy=0;d2=1e-6}
     const d=Math.sqrt(d2),push=(r-d)/d*0.8;
     a.vx+=dx*push;a.vy+=dy*push;
    }
    // Keep articles outside fixed question circles so they are never occluded behind a question disc.
    for(const q of qNodes){
     const r=ra+rad(q)+4;
     let dx=a.x-q.x,dy=a.y-q.y,d2=dx*dx+dy*dy;
     if(d2>=r*r)continue;
     if(d2<1e-6){dx=1e-3;dy=0;d2=1e-6}
     const d=Math.sqrt(d2),push=(r-d)/d*0.9;
     a.vx+=dx*push;a.vy+=dy*push;
    }
   }
   for(const a of articles){
    a.vx*=0.55*(0.4+0.6*alpha);
    a.vy*=0.55*(0.4+0.6*alpha);
    a.x+=a.vx;a.y+=a.vy;
   }
  }
 }

 return function layout(view,focus){
  const sz=opts.size?opts.size():{SW:1000,SH:800};
  return ensureStage1(sz.SW,sz.SH);
 };
}

export function hashPoolKey(s){
 let h=2166136261>>>0;
 for(let i=0;i<s.length;i++){h^=s.charCodeAt(i);h=Math.imul(h,16777619)>>>0}
 return h>>>0;
}

/** The visible article triangle a pool point came from (same source key), or null when that article is not drawn. */
export function poolSourceNode(view,p){
 return view.nodes.find(n=>n.t==='a'&&n.x!=null&&p.o?.key&&(n.o.key===p.o.key||n.o.work_key===p.o.key))||null;
}

/** Place unattached pool points deterministically on an outer ring outside the question-node bounding box and question labels. */
export function placePoolPoints(poolNodes,graph,{SW=1000,SH=800}={}){
 if(!poolNodes?.length)return;
 const qNodes=graph.nodes.filter(n=>n.t==='q'&&n.x!=null);
 const artNodes=graph.nodes.filter(n=>n.t==='a'&&n.x!=null);
 let qx0=-90,qx1=90,qy0=-70,qy1=70;
 if(qNodes.length){
  qx0=Math.min(...qNodes.map(n=>n.x-rad(n)));qx1=Math.max(...qNodes.map(n=>n.x+rad(n)));
  qy0=Math.min(...qNodes.map(n=>n.y-rad(n)));qy1=Math.max(...qNodes.map(n=>n.y+rad(n)));
 }
 const cx=(qx0+qx1)/2,cy=(qy0+qy1)/2;
 const hx=Math.max(60,(qx1-qx0)/2),hy=Math.max(60,(qy1-qy0)/2);
 const Rx0=hx*Math.SQRT2+46,Ry0=hy*Math.SQRT2+46,bandW=56;
 const seen=new Map();
 for(const p of poolNodes){
  const base=`${p.o?.key||''}\0${p.o?.sid||p.o?.text||''}`;
  const occ=seen.get(base)||0;seen.set(base,occ+1);
  const rng=lcg(hashPoolKey(occ?`${base}\0${occ}`:base)||1);
  const th=rng()*Math.PI*2,band=rng();
  p.x=cx+Math.cos(th)*(Rx0+band*bandW);
  p.y=cy+Math.sin(th)*(Ry0+band*bandW);
  p.vx=0;p.vy=0;
 }
 const relEdges=graph.edges.filter(e=>e.k==='rel');
 const pushOut=(p,step)=>{
  let dx=p.x-cx,dy=p.y-cy,d=Math.hypot(dx,dy);
  if(d<1e-3){dx=1;dy=0;d=1}
  p.x+=(dx/d)*step;p.y+=(dy/d)*step;
 };
 const ensureOutside=(p,labelBoxes,k)=>{
  const pr=rad(p);
  for(let pass=0;pass<12;pass++){
   let hit=false;
   if(p.x>=qx0-12&&p.x<=qx1+12&&p.y>=qy0-12&&p.y<=qy1+12){pushOut(p,20);hit=true}
   for(const n of [...qNodes,...artNodes]){
    const minD=rad(n)+pr+8;
    if(Math.hypot(p.x-n.x,p.y-n.y)<minD){pushOut(p,minD);hit=true}
   }
   const sx=p.x*k+labelBoxes.tf.x,sy=p.y*k+labelBoxes.tf.y,sr=pr*k+4;
   for(const b of labelBoxes.boxes){
    if(sx+sr>b[0]-6&&sx-sr<b[2]+6&&sy+sr>b[1]-6&&sy-sr<b[3]+6){pushOut(p,18/Math.max(0.3,k));hit=true;break}
   }
   if(!hit)break;
  }
 };
 const baseView={nodes:[...qNodes,...artNodes],edges:relEdges};
 const tfBase=fitTransformV2(baseView,SW,SH)||{k:1,x:SW/2,y:SH/2};
 const baseBoxes={tf:tfBase,boxes:qNodes.length?placeQuestionLabels({nodes:qNodes,edges:relEdges},tfBase,estimateWidth,[],LABEL_PAD).map(l=>l.box):[]};
 for(const p of poolNodes)ensureOutside(p,baseBoxes,tfBase.k);

 // Gentle pairwise separation among pool dots while keeping them strictly outside the question box.
 for(let iter=0;iter<10;iter++){
  let moved=false;
  for(let i=0;i<poolNodes.length;i++){
   const a=poolNodes[i],ra=rad(a);
   for(let j=i+1;j<poolNodes.length;j++){
    const b=poolNodes[j],minD=ra+rad(b)+7;
    let dx=a.x-b.x,dy=a.y-b.y,d=Math.hypot(dx,dy);
    if(d>=minD)continue;
    if(d<1e-3){dx=1;dy=0;d=1}
    const push=(minD-d)*0.55;
    a.x+=(dx/d)*push;a.y+=(dy/d)*push;
    b.x-=(dx/d)*push;b.y-=(dy/d)*push;
    moved=true;
   }
  }
  if(!moved)break;
  for(const p of poolNodes)ensureOutside(p,baseBoxes,tfBase.k);
 }

 // Re-check against question label boxes at the zoomed-out fit transform that includes pool dots.
 for(let pass=0;pass<3;pass++){
  const tfPool=fitTransformV2({nodes:[...qNodes,...artNodes,...poolNodes],edges:relEdges},SW,SH)||{k:1,x:SW/2,y:SH/2};
  const poolBoxes={tf:tfPool,boxes:qNodes.length?placeQuestionLabels({nodes:qNodes,edges:relEdges},tfPool,estimateWidth,[],LABEL_PAD).map(l=>l.box):[]};
  for(const p of poolNodes)ensureOutside(p,poolBoxes,tfPool.k);
 }
}

// ---------- pure highlight / edge classification / relation helpers ----------
export function relEdgeId(e){return `rel:${e.o.a}->${e.o.b}:${e.o.type||''}`}
export function relEdgeStyle(e,{focusId=null,keep=null}={}){
 const id=relEdgeId(e);
 const active=!!focusId&&(focusId===e.a||focusId===e.b||focusId===id);
 if(active)return {active:true,dashed:false,dash:[],width:2.2,alpha:1};
 const dimmed=!!keep&&!(keep.has(e.a)&&keep.has(e.b));
 if(dimmed)return {active:false,dashed:true,dash:[5,4],width:1.25,alpha:0.15};
 return {active:false,dashed:true,dash:[5,4],width:1.25,alpha:0.55};
}
export function relSegmentScreen(e,NODE,Q,tf){
 const A=NODE[e.a],B=NODE[e.b];if(!A||!B||A.x==null||B.x==null)return null;
 const ax=A.x*tf.k+tf.x,ay=A.y*tf.k+tf.y,bx=B.x*tf.k+tf.x,by=B.y*tf.k+tf.y;
 const dx=bx-ax,dy=by-ay,L=Math.hypot(dx,dy);
 if(L<1e-3)return null;
 const ux=dx/L,uy=dy/L;
 const qa=Q[e.o.a],qb=Q[e.o.b];
 const r0=(qa?rQ(qa):rad(A))*tf.k,r1=(qb?rQ(qb):rad(B))*tf.k;
 const startPad=r0+3,tipPad=r1+3,arrowLen=7;
 if(L<=r0+r1+4)return null;
 if(L<=startPad+tipPad+arrowLen+2){
  const gap=L-r0-r1,al=Math.max(3,Math.min(arrowLen,gap*0.4));
  const x1=ax+ux*(r0+1),y1=ay+uy*(r0+1),tipX=bx-ux*(r1+1),tipY=by-uy*(r1+1);
  return {x1,y1,x2:tipX-ux*al,y2:tipY-uy*al,tipX,tipY,ux,uy,arrowLen:al};
 }
 const x1=ax+ux*startPad,y1=ay+uy*startPad,tipX=bx-ux*tipPad,tipY=by-uy*tipPad;
 return {x1,y1,x2:tipX-ux*arrowLen,y2:tipY-uy*arrowLen,tipX,tipY,ux,uy,arrowLen};
}
export function distToSegment(px,py,x1,y1,x2,y2){
 const dx=x2-x1,dy=y2-y1,l2=dx*dx+dy*dy;
 if(l2<=1e-9)return Math.hypot(px-x1,py-y1);
 const t=Math.max(0,Math.min(1,((px-x1)*dx+(py-y1)*dy)/l2));
 return Math.hypot(px-(x1+t*dx),py-(y1+t*dy));
}
export function pickRelation(px,py,view,tf,NODE,Q,maxDist=6){
 let best=null,bd=maxDist;
 for(const e of view.edges){
  if(e.k!=='rel')continue;
  const seg=relSegmentScreen(e,NODE,Q,tf);
  if(!seg)continue;
  const d=distToSegment(px,py,seg.x1,seg.y1,seg.tipX,seg.tipY);
  if(d<=bd){bd=d;best=relEdgeId(e)}
 }
 return best;
}
export function placeRelLabels(view,tf,measure,avoidBoxes=[]){
 const NODE=Object.fromEntries(view.nodes.map(n=>[n.id,n]));
 const Q={};for(const n of view.nodes)if(n.t==='q')Q[n.o.mid]=n.o;
 const placed=[],out=[];
 const boxArea=(a,b)=>Math.max(0,Math.min(a[2],b[2])-Math.max(a[0],b[0]))*Math.max(0,Math.min(a[3],b[3])-Math.max(a[1],b[1]));
 const discs=view.nodes.filter(n=>n.t!=='d'&&n.x!=null).map(n=>{
  const sx=n.x*tf.k+tf.x,sy=n.y*tf.k+tf.y,r=rad(n)*tf.k+3;
  return [sx-r,sy-r,sx+r,sy+r];
 });
 const tList=[0.5,0.43,0.57,0.36,0.64,0.29,0.71,0.22,0.78];
 const dList=[0,-10,10,-16,16,-24,24];
 for(const e of view.edges){
  if(e.k!=='rel')continue;
  const seg=relSegmentScreen(e,NODE,Q,tf);
  if(!seg)continue;
  const text=e.o.type||'';
  const font='600 12px '+FONT;
  const w=measure(text,font),h=16;
  let ang=Math.atan2(seg.tipY-seg.y1,seg.tipX-seg.x1);
  if(ang>Math.PI/2)ang-=Math.PI;
  if(ang<-Math.PI/2)ang+=Math.PI;
  const ca=Math.abs(Math.cos(ang)),sa=Math.abs(Math.sin(ang));
  const nx=-Math.sin(ang),ny=Math.cos(ang);
  const pad=2,W=w+pad*2,H=h+pad*2;
  const halfW=(W*ca+H*sa)/2,halfH=(W*sa+H*ca)/2;
  let best=null;
  for(const t of tList){
   const bx=seg.x1+(seg.x2-seg.x1)*t,by=seg.y1+(seg.y2-seg.y1)*t;
   for(const off of dList){
    const cx=bx+nx*off,cy=by+ny*off;
    const box=[cx-halfW,cy-halfH,cx+halfW,cy+halfH];
    let sc=Math.abs(t-0.5)*120+Math.abs(off)*1.4;
    for(const ab of avoidBoxes)if(boxArea(box,ab)>0)sc+=1e6;
    for(const pb of placed)if(boxArea(box,pb)>0)sc+=1e6;
    for(const db of discs)if(boxArea(box,db)>0)sc+=2e5;
    if(!best||sc<best.sc)best={sc,cx,cy,box};
   }
  }
  placed.push(best.box);
  out.push({e,text,font,cx:best.cx,cy:best.cy,ang,w,h,box:best.box});
 }
 return out;
}

// Hover / selection lights ONLY direct links: a question -> itself + its own articles (+ their points of that question)
// + any question linked via a verified causal relation (exception: relation is a direct link between two questions);
// an article -> itself + its own questions (+ its points); a point -> itself, its article and its question;
// a relation line -> both end questions. Never bridge-connected second-hop questions.
export function highlightSet(graph,f){
 const {NODE,adj,edges}=graph;
 if(typeof f==='string'&&f.startsWith('rel:')){
  const e=edges.find(x=>x.k==='rel'&&relEdgeId(x)===f);
  return e?new Set([e.a,e.b]):null;
 }
 const fn=NODE[f];
 if(!fn)return null;
 const keep=new Set([f]);
 if(fn.t==='q'){
  const arts=[];
  for(const a of adj[f]||[])if(NODE[a].t==='a'){keep.add(a);arts.push(a)}
  for(const a of arts)for(const d of adj[a]||[])if(NODE[d].t==='d'&&NODE[d].o.mid===fn.o.mid)keep.add(d);
  for(const e of edges)if(e.k==='rel'&&(e.a===f||e.b===f)){keep.add(e.a);keep.add(e.b)}
 }else if(fn.t==='a'){
  for(const mid of fn.o.mids)if(NODE['q:'+mid])keep.add('q:'+mid);
  for(const d of adj[f]||[])if(NODE[d].t==='d')keep.add(d);
 }else if(fn.t==='d'){
  const a='a:'+fn.o.article,q='q:'+fn.o.mid;
  if(NODE[a])keep.add(a);if(NODE[q])keep.add(q);
 }
 return keep;
}
// An article's home theme = the theme holding most of its material (ties: first in theme order). A membership edge to a question of a
// different theme is a cross-theme (bridge) edge: drawn very faint at rest.
export function articleHomeTheme(graph,a){
 const T=themesOf(graph),G=T.of,w=new Map();
 for(const mid of a.o.mids){
  const q=graph.Q[mid];if(!q)continue;
  let c=1;for(const d of graph.adj[a.id]||[])if(graph.NODE[d].t==='d'&&graph.NODE[d].o.mid===mid)c++;
  w.set(G(q.type),(w.get(G(q.type))||0)+c);
 }
 let best=null,bw=-1;
 for(const t of T.list){const x=w.get(t.key)||0;if(x>bw){bw=x;best=t.key}}
 return best;
}
export function isCrossThemeEdge(graph,e){
 if(e.k!=='member')return false;
 const A=graph.NODE[e.a],B=graph.NODE[e.b],art=A.t==='a'?A:B,q=A.t==='q'?A:B;
 if(art.t!=='a'||q.t!=='q'||art.o.mids.length<2)return false;
 return themesOf(graph).of(q.o.type)!==articleHomeTheme(graph,art);
}
export const CROSS_EDGE_ALPHA=0.12;

function segIntersectsBox(x1,y1,x2,y2,b){
 let t0=0,t1=1;const dx=x2-x1,dy=y2-y1;
 for(const [p,q] of [[-dx,x1-b[0]],[dx,b[2]-x1],[-dy,y1-b[1]],[dy,b[3]-y1]]){
  if(p===0){if(q<0)return false}
  else{const r=q/p;if(p<0){if(r>t1)return false;if(r>t0)t0=r}else{if(r<t0)return false;if(r<t1)t1=r}}
 }
 return true;
}

// Place labels for focused articles (every article of a hovered/selected question, or the hovered/selected article itself).
// Dimmed labels are ignored; hard blockers are lit nodes, lit question labels, active relation labels, and already-placed focused article labels.
// When all 8 close candidate spots collide, searches outward radial rings and emits a thin neutral leader line.
export function placeFocusedArticleLabels({view,tf,SW,SH,focusId,keep,qLabels,relLabels,measure,NODE,colors={},activeId=null}){
 const fn=NODE[focusId];
 if(!fn||(fn.t!=='q'&&fn.t!=='a'))return [];
 const area=(a,b)=>Math.max(0,Math.min(a[2],b[2])-Math.max(a[0],b[0]))*Math.max(0,Math.min(a[3],b[3])-Math.max(a[1],b[1]));
 const hard=[];
 for(const n of view.nodes){
  if(n.t==='d'||n.x==null||!keep.has(n.id))continue;
  const sx=n.x*tf.k+tf.x,sy=n.y*tf.k+tf.y,r=rad(n)*tf.k+2;
  hard.push([sx-r,sy-r,sx+r,sy+r]);
 }
 for(const ql of qLabels)if(keep.has(ql.n.id))hard.push(ql.box);
 for(const rl of relLabels)if(keep.has(rl.e.a)&&keep.has(rl.e.b))hard.push(rl.box);
 const dimDiscs=view.nodes.filter(n=>n.t==='q'&&n.x!=null&&!keep.has(n.id)).map(n=>{
  const sx=n.x*tf.k+tf.x,sy=n.y*tf.k+tf.y,r=rad(n)*tf.k+2;
  return [sx-r,sy-r,sx+r,sy+r];
 });

 const arts=fn.t==='q'
  ?view.nodes.filter(n=>n.t==='a'&&n.x!=null&&keep.has(n.id)).sort((a,b)=>{
   const aa=activeId===a.id?0:1,ba=activeId===b.id?0:1;if(aa!==ba)return aa-ba;
   const ab=a.o.bridge?0:1,bb=b.o.bridge?0:1;if(ab!==bb)return ab-bb;
   return Math.hypot(a.x-fn.x,a.y-fn.y)-Math.hypot(b.x-fn.x,b.y-fn.y)||a.o.key.localeCompare(b.o.key);
  })
  :[fn].filter(n=>n.x!=null);

 const qx=fn.t==='q'?fn.x*tf.k+tf.x:0,qy=fn.t==='q'?fn.y*tf.k+tf.y:0;
 const refCentroid=()=>{
  const qs=view.nodes.filter(n=>n.t==='q'&&n.x!=null&&keep.has(n.id));
  if(!qs.length)return [SW/2,SH/2];
  return [qs.reduce((s,q)=>s+q.x*tf.k+tf.x,0)/qs.length,qs.reduce((s,q)=>s+q.y*tf.k+tf.y,0)/qs.length];
 };
 const [rx0,ry0]=fn.t==='a'?refCentroid():[qx,qy];
 const inBounds=b=>b[0]>=4&&b[2]<=SW-4&&b[1]>=54&&b[3]<=SH-56;
 const placed=[],out=[];
 const dists=[20,32,46,62,80,100,122,146,172,200,230,265,305,350,400,460];
 const nAng=24;

 for(const a of arts){
  const isActive=activeId===a.id;
  const maxLen=isActive?28:tf.k>=2.0?18:14;
  const text=trunc(a.label,maxLen);
  const font=isActive?'600 13px '+FONT:'12px '+FONT;
  const color=isActive?(colors.acc||'#a85542'):(colors.ink||'#222');
  const w=measure(text,font);
  const sx=a.x*tf.k+tf.x,sy=a.y*tf.k+tf.y,r=rad(a)*tf.k;
  const outAng=Math.atan2(sy-ry0,sx-rx0);

  const closeCands=[
   [sx+r+5,sy],[sx-r-5-w,sy],[sx-w/2,sy+r+13],[sx-w/2,sy-r-13],
   [sx+r+3,sy-r-7],[sx+r+3,sy+r+7],[sx-r-3-w,sy-r-7],[sx-r-3-w,sy+r+7],
  ].sort((p,q2)=>{
   const ap=Math.atan2(p[1]-sy,(p[0]+w/2)-sx),aq=Math.atan2(q2[1]-sy,(q2[0]+w/2)-sx);
   const dp=Math.abs(Math.atan2(Math.sin(ap-outAng),Math.cos(ap-outAng)));
   const dq=Math.abs(Math.atan2(Math.sin(aq-outAng),Math.cos(aq-outAng)));
   return dp-dq;
  });

  const collidesHard=b=>hard.some(o=>area(b,o)>0)||placed.some(o=>area(b,o)>0);
  let chosen=null;
  for(const allowDim of [false,true]){
   for(const [x,y] of closeCands){
    const box=[x-2,y-9,x+w+2,y+9];
    if(!inBounds(box)||collidesHard(box))continue;
    if(!allowDim&&dimDiscs.some(o=>area(box,o)>0))continue;
    chosen={x,y,box,leader:false,line:null};
    break;
   }
   if(chosen)break;
  }

  if(!chosen){
   const angles=Array.from({length:nAng},(_,i)=>{const d=((i%2===0?1:-1)*Math.ceil(i/2))*Math.PI*2/nAng;return outAng+d});
   let best=null;
   for(const dist of dists){
    for(const th of angles){
     const c=Math.cos(th),s=Math.sin(th);
     const px=sx+c*(r+dist),py=sy+s*(r+dist);
     const x=c>0.25?px:c<-0.25?px-w:px-w/2;
     const y=s>0.3?py+9:s<-0.3?py-9:py;
     const box=[x-2,y-9,x+w+2,y+9];
     if(collidesHard(box))continue;
     const cx=Math.max(x-3,Math.min(x+w+3,sx)),cy=Math.max(y-8,Math.min(y+8,sy));
     const dx=cx-sx,dy=cy-sy,L=Math.hypot(dx,dy);
     const line=L>r+2?[sx+(dx/L)*(r+2.5),sy+(dy/L)*(r+2.5),cx,cy]:null;
     let sc=dist*2+(inBounds(box)?0:1e4)+Math.abs(Math.atan2(Math.sin(th-outAng),Math.cos(th-outAng)))*12;
     for(const dd of dimDiscs)if(area(box,dd)>0)sc+=40;
     if(line){
      for(const pb of placed)if(segIntersectsBox(line[0],line[1],line[2],line[3],pb))sc+=80;
      for(const hb of hard)if(segIntersectsBox(line[0],line[1],line[2],line[3],hb))sc+=60;
     }
     if(!best||sc<best.sc)best={sc,x,y,box,leader:true,line};
    }
    if(best&&best.sc<1e4)break;
   }
   if(best)chosen=best;
  }

  if(chosen){
   placed.push(chosen.box);
   out.push({n:a,text,font,color,x:chosen.x,y:chosen.y,w,box:chosen.box,leader:chosen.leader,line:chosen.line,alpha:1});
  }
 }
 return out;
}

// ---------- canvas engine (v2) ----------
export function createNetEngineV2({canvas,tip,graph,onSelect,onFocus,onHover}){
 const ctx=canvas.getContext('2d'),{NODE,Q,adj}=graph;
 let C=readPalette(canvas.parentElement),isDark=isDarkDoc(),SW=900,SH=700,dpr=1,raf=0,alive=true;
  let st={depth:'deep',selected:null,focus:null,hover:null,newMids:[],showPool:false};
 let view={nodes:[],edges:[]},tf={x:0,y:0,k:1};
 let drag=null,lastLitBoxes=[];

 function setup(){
  const r=canvas.getBoundingClientRect();SW=Math.max(200,r.width);SH=Math.max(200,r.height);dpr=window.devicePixelRatio||1;
  const w=Math.round(SW*dpr),h=Math.round(SH*dpr);if(canvas.width!==w||canvas.height!==h){canvas.width=w;canvas.height=h}
  ctx.setTransform(dpr,0,0,dpr,0,0);
 }

 const layouter=createLayouterV2(graph,{size:()=>({SW,SH})});
 const layout=()=>{setup();layouter(view,st.focus)};

 // Hover / selection keeps only direct links lit (including verified relation partner questions); everything else ~0.15.
 function focusSets(){
  const f=st.hover||(st.focus?null:st.selected);
  if(!f||NODE[f]?.t==='p'||(!NODE[f]&&!String(f).startsWith('rel:')))return null;
  const keep=highlightSet(graph,f);
  return keep?{f,keep}:null;
 }
 const themes=themesOf(graph);

 const W2S=(x,y)=>[x*tf.k+tf.x,y*tf.k+tf.y];
 function tri(x,y,r){ctx.beginPath();ctx.moveTo(x,y-r*1.08);ctx.lineTo(x+r*.98,y+r*.7);ctx.lineTo(x-r*.98,y+r*.7);ctx.closePath()}
 function halo(t,x,y,font,color,al){
  ctx.font=font;ctx.textBaseline='middle';ctx.textAlign=al==='center'?'center':'left';
  ctx.lineJoin='round';ctx.lineWidth=4;ctx.strokeStyle=C.bg;
  const prev=ctx.globalAlpha;ctx.globalAlpha=prev*.94;ctx.strokeText(t,x,y);ctx.globalAlpha=prev;
  ctx.fillStyle=color;ctx.fillText(t,x,y);
 }

 function draw(){
  if(!alive)return;
  setup();ctx.clearRect(0,0,SW,SH);ctx.fillStyle=C.bg;ctx.fillRect(0,0,SW,SH);
  const g=ctx.createRadialGradient(SW/2,SH/2,SH*.1,SW/2,SH/2,Math.max(SW,SH)*.65);
  ctx.save();ctx.globalAlpha=.45;g.addColorStop(0,C.surface);g.addColorStop(1,C.bg);ctx.fillStyle=g;ctx.fillRect(0,0,SW,SH);ctx.restore();

  const fs=focusSets();
  const artCol=v2ArticleColors(isDark);
  const pal=isDark?V2_THEME_HUES.dark:V2_THEME_HUES.light;

  // Compute question labels and relation labels in screen space before drawing.
  ctx.font=FONT;
  const measure=(t,f)=>{ctx.font=f;return ctx.measureText(t).width};
  const qLabels=placeQuestionLabels(view,tf,measure,[],LABEL_PAD);
  const relLabels=placeRelLabels(view,tf,measure,qLabels.map(l=>l.box));

  // 2. Non-rel edges in world space.
  ctx.save();ctx.translate(tf.x,tf.y);ctx.scale(tf.k,tf.k);
  const inv=1/tf.k;
  for(const e of view.edges){
   if(e.k==='rel')continue;
   const a=NODE[e.a],b=NODE[e.b];if(a.x==null||b.x==null)continue;
   const hot=fs&&fs.keep.has(e.a)&&fs.keep.has(e.b);
   if(hot){
    ctx.globalAlpha=1;
    const qn=a.t==='q'?a:b.t==='q'?b:null;
    ctx.strokeStyle=qn?v2ThemeColor(themes,themes.of(qn.o.type),isDark):C.acc;
    ctx.lineWidth=(e.k==='dot'?1.2:2.0)*inv;
   }else if(fs){
    ctx.globalAlpha=0.15;ctx.strokeStyle=e.k==='dot'?C.dotEdge:C.edge;ctx.lineWidth=(e.k==='dot'?.7:1.0)*inv;
   }else{
    const cross=isCrossThemeEdge(graph,e);
    ctx.globalAlpha=cross?CROSS_EDGE_ALPHA:e.k==='dot'?0.35:0.45;
    ctx.strokeStyle=e.k==='dot'?C.dotEdge:C.edge;
    ctx.lineWidth=(e.k==='dot'?.7:1.0)*inv;
   }
   ctx.beginPath();ctx.moveTo(a.x,a.y);ctx.lineTo(b.x,b.y);ctx.stroke();
  }
  ctx.restore();ctx.globalAlpha=1;

  // 2b. Verified causal relation edges in screen space (thin dashed at rest, solid at full strength when active).
  for(const e of view.edges){
   if(e.k!=='rel')continue;
   const seg=relSegmentScreen(e,NODE,Q,tf);if(!seg)continue;
   const style=relEdgeStyle(e,{focusId:fs?.f||null,keep:fs?.keep||null});
   ctx.save();
   ctx.globalAlpha=style.alpha;
   ctx.strokeStyle=C.ink;ctx.fillStyle=C.ink;
   ctx.lineWidth=style.width;
   ctx.setLineDash(style.dashed?style.dash:[]);
   ctx.beginPath();ctx.moveTo(seg.x1,seg.y1);ctx.lineTo(seg.x2,seg.y2);ctx.stroke();
   ctx.setLineDash([]);
   const hw=style.active?3.6:3.0;
   ctx.beginPath();
   ctx.moveTo(seg.tipX,seg.tipY);
   ctx.lineTo(seg.x2-seg.uy*hw,seg.y2+seg.ux*hw);
   ctx.lineTo(seg.x2+seg.uy*hw,seg.y2-seg.ux*hw);
   ctx.closePath();ctx.fill();
   ctx.restore();
  }

  ctx.save();ctx.translate(tf.x,tf.y);ctx.scale(tf.k,tf.k);

  // 12-19 (user): hovering a pool dot draws a dashed line to its source article's triangle, so the user sees where it came from.
  const poolHot=st.hover&&NODE[st.hover]?.t==='p'?NODE[st.hover]:null;
  const poolSrc=poolHot?poolSourceNode(view,poolHot):null;
  if(poolHot&&poolSrc){ctx.save();ctx.setLineDash([4*inv,3*inv]);ctx.beginPath();ctx.moveTo(poolHot.x,poolHot.y);ctx.lineTo(poolSrc.x,poolSrc.y);ctx.strokeStyle=C.acc;ctx.lineWidth=1.4*inv;ctx.stroke();ctx.restore()}
  for(const pass of ['p','d','a','q'])for(const n of view.nodes){
   if(n.t!==pass||n.x==null)continue;
   const keep=!fs||fs.keep.has(n.id);
   ctx.globalAlpha=keep?1:0.15;
   const r=rad(n);
   if(n.t==='p'){
    const hot=st.hover===n.id;
    ctx.save();
    ctx.globalAlpha=keep?(hot?1:0.78):0.15;
    ctx.beginPath();ctx.arc(n.x,n.y,hot?r+0.8:r,0,7);
    ctx.fillStyle=C.bg;ctx.fill();
    ctx.strokeStyle=hot?C.acc:C.dot;
    ctx.lineWidth=(hot?1.8:1.25)*inv;
    ctx.stroke();
    ctx.restore();
    continue;
   }
   if(n.t==='d'){ctx.fillStyle=C.dot;ctx.beginPath();ctx.arc(n.x,n.y,r,0,7);ctx.fill();continue}
   if(n.t==='a'){
    const style=articleTriangle({favorite:!!st.favorites?.[n.o.key],dark:isDark,fill:n.o.bridge?artCol.bridge:artCol.leaf,radius:r,alpha:ctx.globalAlpha});
    ctx.fillStyle=style.fill;ctx.globalAlpha=style.alpha;
    tri(n.x,n.y,style.radius);ctx.fill();
    if(st.selected===n.id||st.hover===n.id||poolSrc===n){ctx.strokeStyle=C.acc;ctx.lineWidth=2*inv;tri(n.x,n.y,style.radius+3);ctx.stroke()}
    continue;
   }
   const q=n.o,hue=v2ThemeColor(themes,themes.of(q.type),isDark);
   ctx.beginPath();ctx.arc(n.x,n.y,r,0,7);
   if(q.status==='core'){ctx.fillStyle=hue;ctx.fill()}
   else if(q.status==='established'){
    ctx.fillStyle=C.surface;ctx.fill();
    ctx.save();ctx.globalAlpha*=pal.estTint;ctx.fillStyle=hue;ctx.fill();ctx.restore();
    ctx.strokeStyle=hue;ctx.lineWidth=1.6*inv;ctx.stroke();
   }else{
    ctx.fillStyle=C.surface;ctx.fill();ctx.save();if(q.status==='research')ctx.setLineDash([4*inv,3*inv]);ctx.strokeStyle=hue;ctx.lineWidth=2.2*inv;ctx.stroke();ctx.restore();
   }
   if(st.newMids.includes(q.mid)){ctx.save();ctx.setLineDash([3*inv,4*inv]);ctx.beginPath();ctx.arc(n.x,n.y,r+6,0,7);ctx.strokeStyle=C.halo;ctx.lineWidth=2*inv;ctx.stroke();ctx.restore()}
   if(st.selected===n.id||st.hover===n.id){
    ctx.beginPath();ctx.arc(n.x,n.y,r+5,0,7);
    ctx.strokeStyle=C.ink;ctx.lineWidth=(st.selected===n.id?2.5:1.8)*inv;ctx.stroke();
   }
  }
  ctx.restore();ctx.globalAlpha=1;

  // 3. Screen-space labels: dimmed labels draw first without blocking focused labels.
  const boxes=[],rect=(x,y,w,h)=>[x,y,x+w,y+h];
  const hit=b=>boxes.some(o=>b[0]<o[2]&&b[2]>o[0]&&b[1]<o[3]&&b[3]>o[1]);
  const drawRelLabel=(rl,style)=>{
   ctx.save();
   ctx.translate(rl.cx,rl.cy);
   ctx.rotate(rl.ang);
   ctx.fillStyle=C.bg;
   ctx.globalAlpha=style.alpha<0.3?0.15:0.88;
   ctx.fillRect(-rl.w/2-3,-rl.h/2+1,rl.w+6,rl.h-2);
   ctx.globalAlpha=style.active?1:(style.alpha<0.3?0.15:0.78);
   halo(rl.text,0,0,rl.font,C.ink,'center');
   ctx.restore();
  };

  if(fs){
   // Dimmed labels first (do not block focused labels).
   for(const rl of relLabels){
    const style=relEdgeStyle(rl.e,{focusId:fs.f,keep:fs.keep});
    if(!style.active&&style.alpha<0.3)drawRelLabel(rl,style);
   }
   for(const l of qLabels){
    if(fs.keep.has(l.n.id))continue;
    ctx.globalAlpha=0.15;
    halo(l.n.label,l.x,l.y,l.font,l.n.o.status==='core'?C.ink:C.muted,'left');
   }
   ctx.globalAlpha=1;

   // Focused labels (active relation labels, focused question + partner labels, focused article labels).
   const litBoxes=[];
   for(const n of view.nodes){
    if(n.t==='d'||n.x==null||!fs.keep.has(n.id))continue;
    const [sx,sy]=W2S(n.x,n.y),r=rad(n)*tf.k+2;
    litBoxes.push([sx-r,sy-r,sx+r,sy+r]);
   }
   if(String(fs.f).startsWith('rel:')){
    const e=view.edges.find(x=>x.k==='rel'&&relEdgeId(x)===fs.f);
    const seg=e&&relSegmentScreen(e,NODE,Q,tf);
    if(seg){
     for(const t of [0.2,0.4,0.5,0.6,0.8]){
      const mx=seg.x1+(seg.tipX-seg.x1)*t,my=seg.y1+(seg.tipY-seg.y1)*t;
      litBoxes.push([mx-6,my-6,mx+6,my+6]);
     }
    }
   }
   for(const rl of relLabels){
    const style=relEdgeStyle(rl.e,{focusId:fs.f,keep:fs.keep});
    if(style.active||style.alpha>=0.3){drawRelLabel(rl,style);litBoxes.push(rl.box)}
   }
   for(const l of qLabels){
    if(!fs.keep.has(l.n.id))continue;
    ctx.globalAlpha=1;
    halo(l.n.label,l.x,l.y,l.font,l.n.o.status==='core'?C.ink:C.muted,'left');
    litBoxes.push(l.box);
   }
   const artLabels=placeFocusedArticleLabels({view,tf,SW,SH,focusId:fs.f,keep:fs.keep,qLabels,relLabels,measure,NODE,colors:C,activeId:st.hover||st.selected});
   for(const al of artLabels){
    if(al.leader&&al.line){
     ctx.save();ctx.globalAlpha=0.5;ctx.strokeStyle=C.muted;ctx.lineWidth=1;
     ctx.beginPath();ctx.moveTo(al.line[0],al.line[1]);ctx.lineTo(al.line[2],al.line[3]);ctx.stroke();ctx.restore();
    }
   }
   for(const al of artLabels){
    ctx.globalAlpha=al.alpha;
    halo(al.text,al.x,al.y,al.font,al.color,'left');
    litBoxes.push(al.box);
   }
   ctx.globalAlpha=1;
   lastLitBoxes=litBoxes;
  }else{
   lastLitBoxes=[];
   for(const n of view.nodes){if(n.t==='d'||n.t==='p'||n.x==null)continue;const [sx,sy]=W2S(n.x,n.y),r=rad(n)*tf.k+2;boxes.push([sx-r,sy-r,sx+r,sy+r])}
   for(const rl of relLabels){
    const style=relEdgeStyle(rl.e,{});
    drawRelLabel(rl,style);
    boxes.push(rl.box);
   }
   for(const l of qLabels){
    ctx.globalAlpha=1;
    boxes.push(l.box);
    halo(l.n.label,l.x,l.y,l.font,l.n.o.status==='core'?C.ink:C.muted,'left');
   }
   ctx.globalAlpha=1;
   const place=(n,text,font,color,alpha)=>{
    ctx.font=font;const w=ctx.measureText(text).width,[sx,sy]=W2S(n.x,n.y),r=rad(n)*tf.k;
    const cands=[[sx+r+5,sy],[sx-r-5-w,sy],[sx-w/2,sy+r+13],[sx-w/2,sy-r-13],[sx+r+3,sy-r-7],[sx+r+3,sy+r+7],[sx-r-3-w,sy-r-7],[sx-r-3-w,sy+r+7]];
    ctx.globalAlpha=alpha;
    for(const [x,y] of cands){const b=rect(x-2,y-9,w+4,18);if(!hit(b)){boxes.push(b);halo(text,x,y,font,color,'left');ctx.globalAlpha=1;return true}}
    ctx.globalAlpha=1;
    return false;
   };
   const arts=view.nodes.filter(n=>n.t==='a'&&n.x!=null).sort((a,b)=>(b.o.bridge?1:0)-(a.o.bridge?1:0)||a.o.key.localeCompare(b.o.key));
   for(const n of arts){
    const alpha=articleLabelAlpha(tf.k,{});
    if(alpha<=0)continue;
    const maxLen=tf.k>=2.0?18:14;
    place(n,trunc(n.label,maxLen),'12px '+FONT,C.muted,alpha);
   }
   ctx.globalAlpha=1;
  }
 }

 let built=false;
 function rebuild(refit){built=true;st.hover=null;view=visibleGraph(graph,st);layout();if(refit)fit(false);draw();return stats(view)}

 function targetFit(){setup();return fitTransformV2(view,SW,SH)}
 function animate(t){
  cancelAnimationFrame(raf);const a={...tf},t0=performance.now(),dur=350;
  const step=now=>{const p=Math.min(1,(now-t0)/dur),e=p<.5?2*p*p:1-Math.pow(-2*p+2,2)/2;tf={k:a.k+(t.k-a.k)*e,x:a.x+(t.x-a.x)*e,y:a.y+(t.y-a.y)*e};draw();if(p<1&&alive)raf=requestAnimationFrame(step)};
  raf=requestAnimationFrame(step);
 }
 function fit(anim){const t=targetFit();if(!t)return;if(!anim){tf=t;draw();return}animate(t)}

 // ---------- interaction ----------
 function toWorld(ev){const r=canvas.getBoundingClientRect(),px=ev.clientX-r.left,py=ev.clientY-r.top;return {px,py,x:(px-tf.x)/tf.k,y:(py-tf.y)/tf.k}}
 function pick(ev){
  const p=toWorld(ev);let best=null,bd=1e9;
  for(const n of view.nodes){if(n.x==null)continue;const d=Math.hypot(n.x-p.x,n.y-p.y),r=(n.t==='a'?articleTriangle({favorite:!!st.favorites?.[n.o.key],radius:rad(n)}).radius:rad(n))+(n.t==='d'?3:n.t==='p'?4.5:5)/tf.k;if(d<r&&d<bd-(n.t==='q'?4:0)){bd=d;best=n.id}}
  if(!best)best=pickRelation(p.px,p.py,view,tf,NODE,Q,6);
  return {id:best,p};
 }
 function appendRelTip(tipEl,e){
  const qa=Q[e.o.a],qb=Q[e.o.b];
  const rm=document.createElement('div');rm.className='net-tip-rel-title';
  rm.textContent=`${qa?.name||''} ${e.o.type||''} ${qb?.name||''}`.trim();
  const rw=document.createElement('div');rw.className='net-tip-why';
  rw.textContent=e.o.why||e.o.check_why||'';
  const rs=document.createElement('small');
  rs.textContent=(e.o.label||'AI 解读').replace(/ · 已核验/,'');
  tipEl.append(rm);if(rw.textContent)tipEl.append(rw);tipEl.append(rs);
 }
 function showTip(id){
  if(!tip)return;
  tip.style.left='';tip.style.right='';tip.style.top='';tip.style.bottom='';
  if(!id){tip.style.display='none';return}
  tip.replaceChildren();
  if(String(id).startsWith('rel:')){
   const e=view.edges.find(x=>x.k==='rel'&&relEdgeId(x)===id);
   if(!e){tip.style.display='none';return}
   appendRelTip(tip,e);
  }else{
   const n=NODE[id];if(!n){tip.style.display='none';return}
   const main=document.createElement('div'),sub=document.createElement('small');
   if(n.t==='q'){
    main.textContent=n.o.question;sub.textContent=n.o.name+' · '+(n.o.type||'类型未记录')+' · '+STATUS_ZH[n.o.status]+' · 材料 '+n.o.total;
    tip.append(main,sub);
    const rels=view.edges.filter(e=>e.k==='rel'&&(e.a===id||e.b===id));
    if(rels.length){
     const box=document.createElement('div');box.className='net-tip-rel';
     for(const e of rels)appendRelTip(box,e);
     tip.append(box);
    }
   }else if(n.t==='a'){
    main.textContent=n.o.title;sub.textContent=(n.o.publisher||'发布方未记录')+' · 连到 '+n.o.mids.map(m=>Q[m].name).join('、');
    tip.append(main,sub);
   }else if(n.t==='p'){
    main.textContent=trunc(n.o.text||n.o.title||'',110);sub.textContent='池里的点 · 来自《'+(n.o.title||'来源未记录')+'》'+(poolSourceNode(view,n)?'':' · 这篇还没挂进网，图上没有它');
    tip.append(main,sub);
   }else{
    main.textContent=trunc(n.o.text||n.o.title||'',110);sub.textContent=KIND_ZH[n.o.kind]+' · '+Q[n.o.mid].name+' · '+n.o.label;
    tip.append(main,sub);
   }
  }
  tip.style.visibility='hidden';
  tip.style.display='block';
  const tb=tip.parentElement?.querySelector('.net-tb'),sr=tip.parentElement?.getBoundingClientRect(),br=tb?.getBoundingClientRect(),bar=br&&sr?{top:br.top-sr.top,bottom:br.bottom-sr.top,right:br.right-sr.left}:null;
  const corner=pickTipCorner({litBoxes:lastLitBoxes,SW,SH,tipW:tip.offsetWidth||320,tipH:tip.offsetHeight||96,hasCrumb:!!st.focus,bar});
  tip.style.left=corner.style.left;tip.style.right=corner.style.right;tip.style.top=corner.style.top;tip.style.bottom=corner.style.bottom;
  tip.style.visibility='';
 }
 const onMove=ev=>{
  if(drag){tf.x=drag.tx+(ev.clientX-drag.x);tf.y=drag.ty+(ev.clientY-drag.y);if(Math.hypot(ev.clientX-drag.x,ev.clientY-drag.y)>4)drag.moved=true;draw();return}
  const {id}=pick(ev);if(id!==st.hover){st.hover=id;canvas.style.cursor=id?(NODE[id]?'pointer':'default'):'grab';draw();onHover&&onHover(id)}showTip(id);
 };
 const onLeave=()=>{st.hover=null;canvas.style.cursor='grab';showTip(null);drag=null;draw()};
 const onDown=ev=>{drag={x:ev.clientX,y:ev.clientY,tx:tf.x,ty:tf.y,moved:false}};
 const onUp=()=>{setTimeout(()=>{drag=null},0)};
 const onClick=ev=>{if(drag&&drag.moved)return;const {id}=pick(ev);if(id&&!NODE[id])return;onSelect(id)};
 const onDbl=ev=>{const {id}=pick(ev);if(!id||!NODE[id]||NODE[id].t==='d'||NODE[id].t==='p')return;onFocus(id)};
 const onWheel=ev=>{ev.preventDefault();const p=toWorld(ev),f=Math.exp(-ev.deltaY*.0012),k=Math.max(.2,Math.min(8,tf.k*f));tf.x=p.px-p.x*k;tf.y=p.py-p.y*k;tf.k=k;draw()};
 canvas.addEventListener('mousemove',onMove);canvas.addEventListener('mouseleave',onLeave);canvas.addEventListener('mousedown',onDown);window.addEventListener('mouseup',onUp);
 canvas.addEventListener('click',onClick);canvas.addEventListener('dblclick',onDbl);canvas.addEventListener('wheel',onWheel,{passive:false});

 return {
  update(next){
   const poolChanged=Boolean(next.showPool)!==Boolean(st.showPool);
   const rebuildNeeded=!built||next.depth!==st.depth||next.focus!==st.focus||poolChanged;
   st={...st,...next};
   if(rebuildNeeded){
    if(built&&poolChanged){st.hover=null;view=visibleGraph(graph,st);layout();fit(true);return stats(view)}
    return rebuild(true);
   }
   draw();return stats(view);
  },
  fit:()=>fit(true),
  goto(id){
   const n=NODE[id];if(!n)return;
   if(!view.nodes.includes(n)){const next={...st,focus:null};if(n.t==='a'&&!n.o.bridge&&st.depth==='shallow')next.depth='deep';return {needs:next}}
   const t={k:Math.max(tf.k,1.1)};t.x=SW/2-t.k*n.x;t.y=SH/2-t.k*n.y;animate(t);return null;
  },
  contains:id=>view.nodes.includes(NODE[id]),
  resize(){draw()},
  recolor(){C=readPalette(canvas.parentElement);isDark=isDarkDoc();draw()},
  redraw:draw,
  debug:()=>({st,view,tf,SW,SH,C}),
  destroy(){alive=false;cancelAnimationFrame(raf);canvas.removeEventListener('mousemove',onMove);canvas.removeEventListener('mouseleave',onLeave);canvas.removeEventListener('mousedown',onDown);
   window.removeEventListener('mouseup',onUp);canvas.removeEventListener('click',onClick);canvas.removeEventListener('dblclick',onDbl);canvas.removeEventListener('wheel',onWheel)},
 };
}
