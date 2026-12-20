// 有点意思 v2 · 网: the canvas. A self-contained force layout (no d3) plus drawing and interaction, ported from the wireframe's live canvas
// (wireframes.html #w2). Colours are read from CSS variables on every draw pass of a theme change, so light and dark both work.
import {articleTriangle} from './net-favorite.js';
import {visibleGraph,stats,rad,rQ,trunc,KIND_ZH,STATUS_ZH} from './net-model.js';

export function lcg(seed){let s=(seed>>>0)||1;return()=>((s=(Math.imul(1664525,s)+1013904223)>>>0)/4294967296)}

// d3-force semantics: link, many-body (with distanceMax), collide, x/y centring; alpha decays towards 0.
export function simulate(nodes,links,cfg,ticks,alpha0,rnd){
 const alphaDecay=1-Math.pow(0.001,1/300),vd=0.4;let alpha=alpha0;
 const deg=new Map();for(const l of links){deg.set(l.source,(deg.get(l.source)||0)+1);deg.set(l.target,(deg.get(l.target)||0)+1)}
 const n=nodes.length,maxD2=cfg.distanceMax*cfg.distanceMax;
 const jig=()=>(rnd()-.5)*1e-6;
 for(let t=0;t<ticks;t++){
  alpha+=(0-alpha)*alphaDecay;
  for(const l of links){
   const s=l.source,g=l.target;let x=g.x+g.vx-s.x-s.vx||jig(),y=g.y+g.vy-s.y-s.vy||jig();
   const d=Math.hypot(x,y),k=(d-l.distance)/d*alpha*l.strength;x*=k;y*=k;
   const b=deg.get(s)/(deg.get(s)+deg.get(g));g.vx-=x*b;g.vy-=y*b;s.vx+=x*(1-b);s.vy+=y*(1-b);
  }
  for(let i=0;i<n;i++){const a=nodes[i];for(let j=i+1;j<n;j++){const b=nodes[j];
   const dx=b.x-a.x||jig(),dy=b.y-a.y||jig();let l=dx*dx+dy*dy;if(l>=maxD2)continue;if(l<1)l=Math.sqrt(l);
   a.vx+=dx*cfg.charge(b)*alpha/l;a.vy+=dy*cfg.charge(b)*alpha/l;b.vx-=dx*cfg.charge(a)*alpha/l;b.vy-=dy*cfg.charge(a)*alpha/l}}
  for(let i=0;i<n;i++){const a=nodes[i],ra=cfg.collide(a);for(let j=i+1;j<n;j++){const b=nodes[j],r=ra+cfg.collide(b);
   let x=a.x+a.vx-b.x-b.vx||jig(),y=a.y+a.vy-b.y-b.vy||jig();const l2=x*x+y*y;if(l2>=r*r)continue;
   const l=Math.sqrt(l2),k=(r-l)/l;x*=k;y*=k;const rb2=cfg.collide(b)**2,ra2=ra*ra,w=rb2/(ra2+rb2);
   a.vx+=x*w;a.vy+=y*w;b.vx-=x*(1-w);b.vy-=y*(1-w)}}
  for(const a of nodes){a.vx+=(0-a.x)*cfg.x*alpha;a.vy+=(0-a.y)*cfg.y*alpha}
  for(const a of nodes){if(a.fx!=null){a.x=a.fx;a.vx=0}else{a.vx*=vd;a.x+=a.vx}if(a.fy!=null){a.y=a.fy;a.vy=0}else{a.vy*=vd;a.y+=a.vy}}
 }
}

const FORCES={
 charge:n=>n.t==='q'?-460:n.t==='a'?-40:-6,
 collide:n=>rad(n)+(n.t==='d'?1.5:n.t==='q'?QROOM:5), // questions keep room for their label
 x:.085,y:.05,distanceMax:380,
};
const QROOM=30,REL_DIST=110,REL_STR=.12; // a question held only by a causal edge stays near its partner (was 170 / .04, which flung it away)
// 12-11: the centring forces follow the canvas aspect (width / height). The old pair (x .085, y .05) was tuned for a small square net and
// squeezed a wide canvas into a tall blob; a weaker x than y pull lets the net spread sideways in proportion to the canvas.
export function forcesFor(aspect){
 const a=Math.max(.6,Math.min(2.2,aspect||1)),base=.11;
 return {...FORCES,x:base/Math.pow(a,ASPECT_POW),y:base*Math.pow(a,ASPECT_POW)};
}
const ASPECT_POW=1.2;

// ---------- pure geometry (shared by the canvas and the tests) ----------
export const FONT='-apple-system,PingFang SC,sans-serif';
export const qFont=n=>(n.o.status==='core'?'700 14.5px':'500 13.5px')+' '+FONT;
// Stand-in for ctx.measureText in tests: CJK characters are one em wide, Latin about .56 em.
export function estimateWidth(text,font){const px=parseFloat(/([0-9.]+)px/.exec(font)?.[1]||'13');let w=0;for(const ch of String(text))w+=(ch.codePointAt(0)>255?1:.56)*px;return w}

// One layouter per graph: positions persist across depth / focus changes, as in the wireframe canvas.
export function createLayouter(graph,opts={}){
 const {NODE}=graph,rnd=lcg(7),simRnd=lcg(11);let laidOut=false;
 return function layout(view,focus){
  const first=!laidOut;laidOut=true;
  for(const n of view.nodes){
   if(n.x==null){
    let p=null;
    if(n.t==='a'){const q=NODE['q:'+n.o.mids[0]];if(q&&q.x!=null)p=q}
    if(n.t==='d'){const a=NODE['a:'+n.o.article];if(a&&a.x!=null)p=a}
    const j=n.t==='q'?260:26;n.x=(p?p.x:0)+(rnd()-.5)*j;n.y=(p?p.y:0)+(rnd()-.5)*j;
   }
   n.vx=n.vy=0;n.fx=n.fy=null;
  }
  if(focus&&NODE[focus]){NODE[focus].fx=0;NODE[focus].fy=0}
  const links=view.edges.map(e=>({source:NODE[e.a],target:NODE[e.b],k:e.k,
   distance:e.k==='member'?(NODE[e.b].o.bridge?78:58):e.k==='dot'?20:REL_DIST,strength:e.k==='member'?.75:e.k==='dot'?.9:REL_STR}));
  simulate(view.nodes,links,forcesFor(typeof opts.aspect==='function'?opts.aspect():opts.aspect),first?420:300,first?1:.7,simRnd);
  if(opts.size)nudgeLabels(view,opts.size());
  if(focus)for(const n of view.nodes){n.fx=n.fy=null}
 };
}

// the part of the canvas not covered by the toolbar (top) and legend (bottom); the layout aims at this area's aspect, not the canvas's
export function fitArea(SW,SH){const L=150,R=150,T=76,B=118;return {L,T,w:Math.max(60,SW-L-R),h:Math.max(60,SH-T-B)}}
// 12-11: a question whose label finds no spot attached to its own circle (own circle nearest, gap <= 20px) has its nearest neighbour
// pushed apart a little, then labels are placed again; a few passes, deterministic, never moves a pinned (focus) node.
const NUDGE_PASSES=8,NUDGE_STEP=9;
function nudgeLabels(view,{SW,SH}){
 for(let pass=0;pass<NUDGE_PASSES;pass++){
  const tf=fitTransform(view,SW,SH);if(!tf)return;
  const bad=placeQuestionLabels(view,tf,(t,f)=>estimateWidth(t,f)).filter(l=>!l.attached);if(!bad.length)return;
  for(const l of bad){
   const other=l.nearest&&l.nearest!==l.n.id?view.nodes.find(m=>m.id===l.nearest):view.nodes.filter(m=>m.t==='q'&&m!==l.n).sort((a,b)=>Math.hypot(a.x-l.n.x,a.y-l.n.y)-Math.hypot(b.x-l.n.x,b.y-l.n.y))[0];
   if(!other)continue;
   const dx=other.x-l.n.x,dy=other.y-l.n.y,d=Math.hypot(dx,dy)||1,m=NUDGE_STEP/tf.k;
   if(other.fx==null){other.x+=dx/d*m;other.y+=dy/d*m}if(l.n.fx==null){l.n.x-=dx/d*m;l.n.y-=dy/d*m}
  }
 }
}
// fit the visible nodes into the area not covered by the toolbar (top) and legend (bottom)
export function fitTransform(view,SW,SH){
 const ns=view.nodes.filter(n=>n.x!=null);if(!ns.length)return null;
 const x0=Math.min(...ns.map(n=>n.x-rad(n))),x1=Math.max(...ns.map(n=>n.x+rad(n))),y0=Math.min(...ns.map(n=>n.y-rad(n))),y1=Math.max(...ns.map(n=>n.y+rad(n)));
 const {L,T,w,h}=fitArea(SW,SH);
 const k=Math.min(2.4,w/Math.max(1,x1-x0),h/Math.max(1,y1-y0));
 return {k,x:L+w/2-k*(x0+x1)/2,y:T+h/2-k*(y0+y1)/2};
}

const area=(a,b)=>Math.max(0,Math.min(a[2],b[2])-Math.max(a[0],b[0]))*Math.max(0,Math.min(a[3],b[3])-Math.max(a[1],b[1]));
function segHitsBox(x1,y1,x2,y2,b){ // Liang-Barsky
 let t0=0,t1=1;const dx=x2-x1,dy=y2-y1;
 for(const [p,q] of [[-dx,x1-b[0]],[dx,b[2]-x1],[-dy,y1-b[1]],[dy,b[3]-y1]]){
  if(p===0){if(q<0)return false}else{const r=q/p;if(p<0){if(r>t1)return false;if(r>t0)t0=r}else{if(r<t0)return false;if(r<t1)t1=r}}
 }
 return true;
}
const ANGLES=[0,Math.PI,Math.PI/2,-Math.PI/2,Math.PI/4,-Math.PI/4,3*Math.PI/4,-3*Math.PI/4,Math.PI/8,-Math.PI/8,7*Math.PI/8,-7*Math.PI/8,3*Math.PI/8,-3*Math.PI/8,5*Math.PI/8,-5*Math.PI/8];
// Question labels are placed first, before any article label, trying every anchor around the circle at two distances. Hard rule: a
// question label never covers another question's circle or label (penalty 1e6); then other circles, then edges, then preference order.
// `extra` are boxes already taken (relation word). Returns [{n,x,y,w,box}] with x,y = left edge / vertical centre in screen space.
export function placeQuestionLabels(view,tf,measure,extra=[],pad=null){
 const S=(x,y)=>[x*tf.k+tf.x,y*tf.k+tf.y];
 const qs=view.nodes.filter(n=>n.t==='q'&&n.x!=null).sort((a,b)=>b.o.total-a.o.total);
 const circle=n=>{const [sx,sy]=S(n.x,n.y),r=rad(n)*tf.k+2;return [sx-r,sy-r,sx+r,sy+r]};
 const qCircles=new Map(qs.map(n=>[n.id,circle(n)])),others=view.nodes.filter(n=>n.t==='a'&&n.x!=null).map(circle);
 // the question circles a reader could mistake for the owner of a label (article triangles are too small to read as label owners): [id, centre x, centre y, radius]
 const discs=qs.map(n=>{const [sx,sy]=S(n.x,n.y);return [n.id,sx,sy,rad(n)*tf.k+2]});
 const segs=view.edges.filter(e=>e.k!=='dot').map(e=>{const a=view.nodes.find(n=>n.id===e.a),b=view.nodes.find(n=>n.id===e.b);return a&&b&&a.x!=null&&b.x!=null?[...S(a.x,a.y),...S(b.x,b.y),e.a,e.b]:null}).filter(Boolean);
 const placed=[],out=[];
 for(const n of qs){
  const font=qFont(n),w=measure(n.label,font),h=18,[sx,sy]=S(n.x,n.y),r=rad(n)*tf.k;
  let best=null;
  // 12-11: the gap is measured from the circle's EDGE. Near rings (4-20px) are tried first, in right / left / below / above order; the outer
  // rings only when no near anchor is free (score >= 9e5). A label whose nearest circle is another node's is penalised (9e5, just under an overlap).
  for(const dist of LABEL_GAPS){if(dist>LABEL_NEAR_MAX&&best&&best.score<9e5)break;for(let i=0;i<ANCHORS.length;i++){
   const [ax,ay,fx,fy]=ANCHORS[i],th=ANGLES[Math.min(i,ANGLES.length-1)],c=Math.cos(th),s=Math.sin(th);
   let x0,y0;
   if(i<ANGLES.length){const cx=sx+c*(r+dist),cy=sy+s*(r+dist);x0=c>.3?cx:c<-.3?cx-w:cx-w/2;y0=s>.3?cy:s<-.3?cy-h:cy-h/2}
   else{ // sliding anchors: right / left of the circle shifted up or down, above / below shifted left or right
    if(ax)x0=ax>0?sx+r+dist:sx-r-dist-w,y0=sy-h/2+fy*h*.62;else x0=sx-w/2+fx*w*.3,y0=ay>0?sy+r+dist:sy-r-dist-h}
   const box=pad==null?[x0-2,y0-1,x0+w+2,y0+h+1]:[x0-pad,y0-pad,x0+w+pad,y0+h+pad],tight=[x0,y0,x0+w,y0+h];
   let score=(i<ANGLES.length?i:i-ANGLES.length+4.5)*.4+dist/8+(dist>LABEL_NEAR_MAX?3+dist/4:0);
   for(const [id,cb] of qCircles)if(id!==n.id&&area(box,cb)>0)score+=1e6;
   for(const pb of placed)if(area(box,pb)>0)score+=1e6;
   for(const eb of extra)if(area(box,eb)>0)score+=500;
   if(area(box,qCircles.get(n.id))>0)score+=1e5;
   for(const cb of others)score+=area(box,cb)*.5;
   for(const sg of segs)if(sg[4]!==n.id&&sg[5]!==n.id?false:segHitsBox(sg[0],sg[1],sg[2],sg[3],box))score+=8;
   let nearest=null,nd=1e9;for(const d of discs){const g=edgeGap(tight,d);if(g<nd){nd=g;nearest=d[0]}}
   if(nearest!==n.id)score+=9e5;
   if(!best||score<best.score)best={score,x:x0,y:y0+h/2,box,nearest,gap:edgeGap(tight,discs.find(d=>d[0]===n.id)),dist};
  }}
  placed.push(best.box);out.push({n,x:best.x,y:best.y,w,box:best.box,font,score:best.score,nearest:best.nearest,attached:best.nearest===n.id&&best.dist<=LABEL_NEAR_MAX&&best.score<1e5});
 }
 return out;
}
const ANCHORS=[...ANGLES.map(()=>[0,0,0,0]),[1,0,0,-1],[1,0,0,1],[-1,0,0,-1],[-1,0,0,1],[0,1,-1,0],[0,1,1,0],[0,-1,-1,0],[0,-1,1,0]];
const LABEL_GAPS=[4,10,16,20,36,56,96],LABEL_NEAR_MAX=20;
// distance from a label box to a disc's edge (0 when they touch)
export function edgeGap(box,d){const dx=Math.max(box[0]-d[1],0,d[1]-box[2]),dy=Math.max(box[1]-d[2],0,d[2]-box[3]);return Math.hypot(dx,dy)-d[3]}

// CSS custom properties that define the canvas palette (declared in net.css for light and dark). Read through a probe element so
// color-mix() and var() resolve to a concrete colour the canvas understands.
const PALETTE={ink:'--net-ink',muted:'--net-muted',bg:'--net-bg',surface:'--net-surface',acc:'--net-acc',estF:'--net-est-fill',estS:'--net-est-stroke',
 leaf:'--net-leaf',bridge:'--net-bridge',edge:'--net-edge',dotEdge:'--net-dot-edge',dot:'--net-dot',halo:'--net-halo'};
export function readPalette(host){
 const probe=document.createElement('span');probe.style.cssText='position:absolute;visibility:hidden;pointer-events:none';host.appendChild(probe);
 const C={};for(const [k,v] of Object.entries(PALETTE)){probe.style.color='';probe.style.color='var('+v+')';C[k]=getComputedStyle(probe).color}
 probe.remove();return C;
}

export function createNetEngine({canvas,tip,graph,onSelect,onFocus,onHover}){
 const ctx=canvas.getContext('2d'),{NODE,Q,adj}=graph;
 let C=readPalette(canvas.parentElement),SW=900,SH=700,dpr=1,raf=0,alive=true;
 let st={depth:'deep',selected:null,focus:null,hover:null,newMids:[]};
 let view={nodes:[],edges:[]},tf={x:0,y:0,k:1};
 let drag=null;

 function setup(){
  const r=canvas.getBoundingClientRect();SW=Math.max(200,r.width);SH=Math.max(200,r.height);dpr=window.devicePixelRatio||1;
  const w=Math.round(SW*dpr),h=Math.round(SH*dpr);if(canvas.width!==w||canvas.height!==h){canvas.width=w;canvas.height=h}
  ctx.setTransform(dpr,0,0,dpr,0,0);
 }

 const layouter=createLayouter(graph,{aspect:()=>{const a=fitArea(SW,SH);return a.w/a.h},size:()=>({SW,SH})});
 const layout=()=>layouter(view,st.focus);

 const near1=id=>new Set([id,...(adj[id]||[])]);
 function focusSets(){
  const f=st.hover||(st.focus?null:st.selected);if(!f||!NODE[f])return null;
  const n1=near1(f),n2=new Set();
  if(NODE[f].t==='q'){for(const a of adj[f]||[])if(NODE[a].t==='a'&&NODE[a].o.bridge)for(const q of NODE[a].o.mids)if('q:'+q!==f)n2.add('q:'+q)}
  return {f,n1,n2};
 }
 const W2S=(x,y)=>[x*tf.k+tf.x,y*tf.k+tf.y];
 function tri(x,y,r){ctx.beginPath();ctx.moveTo(x,y-r*1.08);ctx.lineTo(x+r*.98,y+r*.7);ctx.lineTo(x-r*.98,y+r*.7);ctx.closePath()}
  function halo(t,x,y,font,color,al){ctx.font=font;ctx.textBaseline='middle';ctx.textAlign=al==='center'?'center':'left';ctx.lineJoin='round';ctx.lineWidth=4;ctx.strokeStyle=C.bg;ctx.globalAlpha*=.94;ctx.strokeText(t,x,y);ctx.globalAlpha/=.94;ctx.fillStyle=color;ctx.fillText(t,x,y)}

 function draw(){
  if(!alive)return;
  setup();ctx.clearRect(0,0,SW,SH);ctx.fillStyle=C.bg;ctx.fillRect(0,0,SW,SH);
  const g=ctx.createRadialGradient(SW/2,SH/2,SH*.1,SW/2,SH/2,Math.max(SW,SH)*.65);ctx.save();ctx.globalAlpha=.55;g.addColorStop(0,C.surface);g.addColorStop(1,C.bg);ctx.fillStyle=g;ctx.fillRect(0,0,SW,SH);ctx.restore();
  const fs=focusSets();
  ctx.save();ctx.translate(tf.x,tf.y);ctx.scale(tf.k,tf.k);
  const inv=1/tf.k;
  for(const e of view.edges){
   const a=NODE[e.a],b=NODE[e.b];if(a.x==null||b.x==null)continue;
   const hot=fs&&(e.a===fs.f||e.b===fs.f);
   if(e.k==='rel'){
    const rr=[rQ(Q[e.o.a]),rQ(Q[e.o.b])],dx=b.x-a.x,dy=b.y-a.y,L=Math.hypot(dx,dy)||1,ux=dx/L,uy=dy/L;
    const x1=a.x+ux*(rr[0]+3),y1=a.y+uy*(rr[0]+3),x2=b.x-ux*(rr[1]+6),y2=b.y-uy*(rr[1]+6);
    ctx.globalAlpha=fs&&!(hot||fs.n1.has(e.a)&&fs.n1.has(e.b))?.25:1;ctx.strokeStyle=C.ink;ctx.lineWidth=2.4*inv;ctx.beginPath();ctx.moveTo(x1,y1);ctx.lineTo(x2,y2);ctx.stroke();
    ctx.fillStyle=C.ink;ctx.beginPath();ctx.moveTo(x2+ux*7*inv*1.4,y2+uy*7*inv*1.4);ctx.lineTo(x2-uy*4.2*inv,y2+ux*4.2*inv);ctx.lineTo(x2+uy*4.2*inv,y2-ux*4.2*inv);ctx.closePath();ctx.fill();
    e._m=[(x1+x2)/2,(y1+y2)/2];continue;
   }
   ctx.globalAlpha=!fs?1:hot?1:.07;ctx.beginPath();ctx.moveTo(a.x,a.y);ctx.lineTo(b.x,b.y);
   if(hot){ctx.strokeStyle=C.acc;ctx.lineWidth=1.8*inv}else{ctx.strokeStyle=e.k==='dot'?C.dotEdge:C.edge;ctx.lineWidth=(e.k==='dot'?.7:1.1)*inv}
   ctx.stroke();
  }
  for(const pass of ['d','a','q'])for(const n of view.nodes){
   if(n.t!==pass||n.x==null)continue;
   const dim=fs&&!fs.n1.has(n.id),sec=fs&&fs.n2.has(n.id);
   ctx.globalAlpha=!fs?1:dim?(sec?.55:.12):1;
   const r=rad(n);
   if(n.t==='d'){ctx.fillStyle=C.dot;ctx.beginPath();ctx.arc(n.x,n.y,r,0,7);ctx.fill();continue}
   if(n.t==='a'){
    const style=articleTriangle({favorite:!!st.favorites?.[n.o.key],dark:document.documentElement.dataset.theme==='dark',fill:n.o.bridge?C.bridge:C.leaf,radius:r,alpha:ctx.globalAlpha});
    ctx.fillStyle=style.fill;ctx.globalAlpha=style.alpha;tri(n.x,n.y,style.radius);ctx.fill();
    if(st.selected===n.id||st.hover===n.id){ctx.strokeStyle=C.acc;ctx.lineWidth=2*inv;tri(n.x,n.y,style.radius+3);ctx.stroke()}continue}
   const q=n.o;ctx.beginPath();ctx.arc(n.x,n.y,r,0,7);
   if(q.status==='core'){ctx.fillStyle=C.ink;ctx.fill()}
   else if(q.status==='established'){ctx.fillStyle=C.estF;ctx.fill();ctx.strokeStyle=C.estS;ctx.lineWidth=1.3*inv;ctx.stroke()}
   else{ctx.fillStyle=C.surface;ctx.fill();ctx.strokeStyle=C.ink;ctx.lineWidth=2.2*inv;ctx.stroke()}
   if(st.newMids.includes(q.mid)){ctx.save();ctx.setLineDash([3*inv,4*inv]);ctx.beginPath();ctx.arc(n.x,n.y,r+6,0,7);ctx.strokeStyle=C.halo;ctx.lineWidth=2*inv;ctx.stroke();ctx.restore()}
   if(st.selected===n.id||st.hover===n.id){ctx.beginPath();ctx.arc(n.x,n.y,r+5,0,7);ctx.strokeStyle=C.acc;ctx.lineWidth=(st.selected===n.id?2.4:1.6)*inv;ctx.stroke()}
  }
  ctx.restore();ctx.globalAlpha=1;
  // labels: greedy, no overlap, in screen space
  const boxes=[],relBoxes=[],rect=(x,y,w,h)=>[x,y,x+w,y+h];
  const hit=b=>boxes.some(o=>b[0]<o[2]&&b[2]>o[0]&&b[1]<o[3]&&b[3]>o[1]);
  for(const n of view.nodes){if(n.t==='d'||n.x==null)continue;const [sx,sy]=W2S(n.x,n.y),r=rad(n)*tf.k+2;boxes.push([sx-r,sy-r,sx+r,sy+r])}
  for(const e of view.edges)if(e.k==='rel'&&e._m){
   const A=NODE[e.a],B=NODE[e.b],[ax,ay]=W2S(A.x,A.y),[bx,by]=W2S(B.x,B.y),L=Math.hypot(bx-ax,by-ay)||1;let nx=-(by-ay)/L,ny=(bx-ax)/L;if(nx<0){nx=-nx;ny=-ny}
   const [sx,sy]=W2S(e._m[0],e._m[1]),cx=sx+nx*16,cy=sy+ny*16;ctx.globalAlpha=1;halo(e.o.type,cx,cy,'700 14px '+FONT,C.ink,'center');boxes.push([cx-18,cy-10,cx+18,cy+10]);relBoxes.push([cx-18,cy-10,cx+18,cy+10]);
  }
  const place=(n,text,font,color,must)=>{
   ctx.font=font;const w=ctx.measureText(text).width,[sx,sy]=W2S(n.x,n.y),r=rad(n)*tf.k;
   const cands=[[sx+r+5,sy],[sx-r-5-w,sy],[sx-w/2,sy+r+13],[sx-w/2,sy-r-13],[sx+r+3,sy-r-7],[sx+r+3,sy+r+7],[sx-r-3-w,sy-r-7],[sx-r-3-w,sy+r+7]];
   for(const [x,y] of cands){const b=rect(x-2,y-9,w+4,18);if(!hit(b)){boxes.push(b);halo(text,x,y,font,color,'left');return true}}
   if(must){const [x,y]=cands[0];boxes.push(rect(x-2,y-9,w+4,18));halo(text,x,y,font,color,'left')}return false;
  };
  const dimOf=n=>fs&&!fs.n1.has(n.id)&&!fs.n2.has(n.id);
  ctx.font=FONT;
  for(const l of placeQuestionLabels(view,tf,(t,f)=>{ctx.font=f;return ctx.measureText(t).width},relBoxes)){
   ctx.globalAlpha=dimOf(l.n)?.3:1;boxes.push(l.box);halo(l.n.label,l.x,l.y,l.font,l.n.o.status==='core'?C.ink:C.muted,'left');
  }
  ctx.globalAlpha=1;
  const arts=view.nodes.filter(n=>n.t==='a');
  for(const n of arts){
   if(fs&&fs.n1.has(n.id)&&(st.hover===n.id||st.selected===n.id)){ctx.globalAlpha=1;place(n,trunc(n.label,28),'600 13px '+FONT,C.acc,true)}
   else if(fs&&fs.n1.has(n.id)&&NODE[fs.f].t==='q'){ctx.globalAlpha=1;place(n,trunc(n.label,14),'12.5px '+FONT,C.ink,false)}
  }
  if(!fs&&st.depth!=='shallow')for(const n of arts.filter(n=>n.o.bridge))place(n,trunc(n.label,11),'12px '+FONT,C.muted,false);
  ctx.globalAlpha=1;
 }

 let built=false;
 function rebuild(refit){built=true;st.hover=null;view=visibleGraph(graph,st);layout();if(refit)fit(false);draw();return stats(view)}

 // fit the visible nodes into the area not covered by the toolbar (top) and legend (bottom)
 function targetFit(){setup();return fitTransform(view,SW,SH)}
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
  for(const n of view.nodes){if(n.x==null)continue;const d=Math.hypot(n.x-p.x,n.y-p.y),r=(n.t==='a'?articleTriangle({favorite:!!st.favorites?.[n.o.key],radius:rad(n)}).radius:rad(n))+(n.t==='d'?3:5)/tf.k;if(d<r&&d<bd-(n.t==='q'?4:0)){bd=d;best=n.id}}
  return {id:best,p};
 }
 function showTip(id,p){
  if(!tip)return;if(!id){tip.style.display='none';return}
  const n=NODE[id];tip.replaceChildren();const main=document.createElement('div'),sub=document.createElement('small');
  if(n.t==='q'){main.textContent=n.o.question;sub.textContent=n.o.name+' · '+(n.o.type||'类型未记录')+' · '+STATUS_ZH[n.o.status]+' · 材料 '+n.o.total}
  else if(n.t==='a'){main.textContent=n.o.title;sub.textContent=(n.o.publisher||'发布方未记录')+' · 连到 '+n.o.mids.map(m=>Q[m].name).join('、')}
  else{main.textContent=trunc(n.o.text||n.o.title||'',110);sub.textContent=KIND_ZH[n.o.kind]+' · '+Q[n.o.mid].name+' · '+n.o.label}
  tip.append(main,sub);tip.style.display='block';
  const w=tip.parentElement.clientWidth,h=tip.parentElement.clientHeight;tip.style.left=Math.max(8,Math.min(w-tip.offsetWidth-8,p.px+16))+'px';tip.style.top=Math.max(8,Math.min(h-tip.offsetHeight-8,p.py+16))+'px';
 }
 const onMove=ev=>{
  if(drag){tf.x=drag.tx+(ev.clientX-drag.x);tf.y=drag.ty+(ev.clientY-drag.y);if(Math.hypot(ev.clientX-drag.x,ev.clientY-drag.y)>4)drag.moved=true;draw();return}
  const {id,p}=pick(ev);if(id!==st.hover){st.hover=id;canvas.style.cursor=id?'pointer':'grab';draw();onHover&&onHover(id)}showTip(id,p);
 };
 const onLeave=()=>{st.hover=null;showTip(null);drag=null;draw()};
 const onDown=ev=>{drag={x:ev.clientX,y:ev.clientY,tx:tf.x,ty:tf.y,moved:false}};
 const onUp=()=>{setTimeout(()=>{drag=null},0)};
 const onClick=ev=>{if(drag&&drag.moved)return;const {id}=pick(ev);onSelect(id)};
 const onDbl=ev=>{const {id}=pick(ev);if(!id||NODE[id].t==='d')return;onFocus(id)};
 const onWheel=ev=>{ev.preventDefault();const p=toWorld(ev),f=Math.exp(-ev.deltaY*.0012),k=Math.max(.2,Math.min(8,tf.k*f));tf.x=p.px-p.x*k;tf.y=p.py-p.y*k;tf.k=k;draw()};
 canvas.addEventListener('mousemove',onMove);canvas.addEventListener('mouseleave',onLeave);canvas.addEventListener('mousedown',onDown);window.addEventListener('mouseup',onUp);
 canvas.addEventListener('click',onClick);canvas.addEventListener('dblclick',onDbl);canvas.addEventListener('wheel',onWheel,{passive:false});

 return {
  // depth / focus changes rebuild the layout; a selection change only redraws.
  update(next){
   const rebuildNeeded=!built||next.depth!==st.depth||next.focus!==st.focus;
   st={...st,...next};
   if(rebuildNeeded)return rebuild(true);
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
  recolor(){C=readPalette(canvas.parentElement);draw()},
  redraw:draw,
  debug:()=>({st,view,tf,SW,SH,C}),
  destroy(){alive=false;cancelAnimationFrame(raf);canvas.removeEventListener('mousemove',onMove);canvas.removeEventListener('mouseleave',onLeave);canvas.removeEventListener('mousedown',onDown);
   window.removeEventListener('mouseup',onUp);canvas.removeEventListener('click',onClick);canvas.removeEventListener('dblclick',onDbl);canvas.removeEventListener('wheel',onWheel)},
 };
}
