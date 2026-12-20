// 网 layout (12-11, 布局有点混乱): the settled layout must use the canvas aspect, keep question labels apart, and not fling nodes
// that hang on a single causal edge. Runs the real layouter on a synthetic graph and on a synthetic stress fixture.
// NET_LAYOUT_REPORT=1 prints the numbers without asserting (used for the before/after table).
import test from 'node:test';import assert from 'node:assert/strict';import {readFileSync} from 'node:fs';
import {buildGraph,visibleGraph,rad} from './src/net-model.js';
import {createLayouter,edgeGap,fitArea,fitTransform,placeQuestionLabels,estimateWidth,lcg} from './src/net-engine.js';

const AS=(SW,SH)=>{const a=fitArea(SW,SH);return a.w/a.h}; // the layout aims at the area left between toolbar and legend
const REPORT=!!process.env.NET_LAYOUT_REPORT;
const area=(a,b)=>Math.max(0,Math.min(a[2],b[2])-Math.max(a[0],b[0]))*Math.max(0,Math.min(a[3],b[3])-Math.max(a[1],b[1]));
const median=a=>{const s=[...a].sort((x,y)=>x-y);return s[Math.floor(s.length/2)]};

export function measure(data,depth,SW,SH){
 // the app builds the layout in its default depth (deep) and the user then switches; positions persist across depths
 const g=buildGraph(data),lay=createLayouter(g,{aspect:AS(SW,SH),size:()=>({SW,SH})});lay(visibleGraph(g,{depth:'deep',focus:null}),null);
 const view=visibleGraph(g,{depth,focus:null});lay(view,null);
 const ns=view.nodes.filter(n=>n.t!=='d');
 const x0=Math.min(...ns.map(n=>n.x-rad(n))),x1=Math.max(...ns.map(n=>n.x+rad(n))),y0=Math.min(...ns.map(n=>n.y-rad(n))),y1=Math.max(...ns.map(n=>n.y+rad(n)));
 const cx=ns.reduce((s,n)=>s+n.x,0)/ns.length,cy=ns.reduce((s,n)=>s+n.y,0)/ns.length;
 const relOnly=view.nodes.filter(n=>n.t==='q'&&view.edges.filter(e=>e.k==='member'&&e.a===n.id).length<=2&&view.edges.some(e=>e.k==='rel'&&(e.a===n.id||e.b===n.id)));
 const dist=ns.map(n=>Math.hypot(n.x-cx,n.y-cy)),qd=view.nodes.filter(n=>n.t==='q').map(n=>Math.hypot(n.x-cx,n.y-cy));
 const tf=fitTransform(view,SW,SH),labels=placeQuestionLabels(view,tf,(t,f)=>estimateWidth(t,f));
 let overlaps=labels.filter(l=>l.score>=1e5).length; // a label with no clear spot counts as an overlap too
 const S=n=>{const r=rad(n)*tf.k+2,sx=n.x*tf.k+tf.x,sy=n.y*tf.k+tf.y;return [sx-r,sy-r,sx+r,sy+r]};
 for(let i=0;i<labels.length;i++){
  for(let j=i+1;j<labels.length;j++)if(area(labels[i].box,labels[j].box)>0)overlaps++;
  for(const o of labels)if(o!==labels[i]&&area(labels[i].box,S(o.n))>0)overlaps++; // label i over another question's circle
 }
 // every question label belongs visibly to its own circle: its own circle is the nearest one (among question circles), within 20px of the label edge
 const discs=view.nodes.filter(n=>n.t==='q').map(n=>[n.id,n.x*tf.k+tf.x,n.y*tf.k+tf.y,rad(n)*tf.k+2]);
 let detached=0,maxGap=0;
 for(const l of labels){
  const tight=[l.x,l.y-9,l.x+l.w,l.y+9],gaps=discs.map(d=>[edgeGap(tight,d),d[0]]).sort((a,b)=>a[0]-b[0]),own=gaps.find(g=>g[1]===l.n.id)[0];
  maxGap=Math.max(maxGap,own);if(gaps[0][1]!==l.n.id&&gaps[0][0]<own-1e-6||own>20)detached++;
 }
 return {detached,maxGap,aspect:(x1-x0)/(y1-y0),canvas:AS(SW,SH),overlaps,relRatio:relOnly.length?Math.max(...relOnly.map(n=>Math.hypot(n.x-cx,n.y-cy)))/median(qd):0,ratio:Math.max(...dist)/median(dist),qRatio:Math.max(...qd)/median(qd),k:tf.k,nodes:view.nodes.length};
}

// synthetic: 24 questions, 34 bridge articles linking 2-3 questions, a few leaves, one causal edge to an otherwise unattached question
function synthetic(){
 const r=lcg(3),questions=[],articles=[],relations=[];
 for(let i=0;i<24;i++)questions.push({mid:'Q'+i,name:'问题'+i+'号样例名',question:'?',status:i<3?'core':i<10?'established':'candidate',total:1+Math.floor(r()*14),type:'t'});
 for(let i=0;i<34;i++){const a=Math.floor(r()*23),b=(a+1+Math.floor(r()*22))%23;articles.push({key:'B'+i,title:'桥'+i,mids:['Q'+a,'Q'+b],bridge:true,kind:'article'})}
 for(let i=0;i<40;i++)articles.push({key:'L'+i,title:'叶'+i,mids:['Q'+Math.floor(r()*23)],bridge:false,kind:'article'});
 relations.push({a:'Q0',b:'Q23',type:'导致'});
 return {questions,articles,materials:[],relations,shared:[]};
}
const real=JSON.parse(readFileSync(new URL('./fixtures/net-layout-synthetic.json',import.meta.url),'utf8'));
const SIZES=[[1100,800],[810,828],[800,800]]; // 810x828 = the real 网 canvas measured at a 1440x900 window (the 420px panel and sidebar leave it near-square)
const GRAPHS={synthetic:synthetic(),real};

test('layout is deterministic',()=>{
 const a=measure(real,'shallow',1100,800),b=measure(real,'shallow',1100,800);assert.deepEqual(a,b);
});

for(const [name,data] of Object.entries(GRAPHS))for(const depth of ['shallow','deep'])for(const [W,H] of SIZES){
 test(`${name} · ${depth} · ${W}x${H}`,()=>{
  const m=measure(data,depth,W,H);
  if(REPORT){console.log(`${name.padEnd(9)} ${depth.padEnd(7)} ${W}x${H}  aspect ${m.aspect.toFixed(2)} (usable area ${m.canvas.toFixed(2)})  label overlaps ${m.overlaps}  detached labels ${m.detached} (max gap ${m.maxGap.toFixed(0)}px)  max/median ${m.ratio.toFixed(2)}  questions max/median ${m.qRatio.toFixed(2)}  causal-only/median ${m.relRatio.toFixed(2)}  zoom ${m.k.toFixed(2)}`);return}
  // the layout itself is fitted to the canvas aspect with ~25% tolerance on the wide canvas; the square canvas must not become a wide strip
  if(W>H*1.1)assert.ok(Math.abs(m.aspect/m.canvas-1)<=.25,`aspect ${m.aspect.toFixed(2)} vs canvas ${m.canvas.toFixed(2)}`);
  else assert.ok(m.aspect/m.canvas>=.7&&m.aspect/m.canvas<=1.4,`aspect ${m.aspect.toFixed(2)} vs canvas ${m.canvas.toFixed(2)}`);
  assert.equal(m.detached,0,'a question label is farther than 20px from its circle or nearer to another node');
  assert.equal(m.overlaps,0,'question labels overlap another label or question circle');
  assert.ok(m.relRatio<=MAX_REL_RATIO,`a question held only by a causal edge sits ${m.relRatio.toFixed(2)}x the median distance away`);
  assert.ok(m.qRatio<=MAX_Q_RATIO,`a question sits ${m.qRatio.toFixed(2)}x the median distance from the centroid`);
 });
}
// bounds from the before-numbers (real graph, wide canvas: farthest question 2.2x the median, the causal-only question flung to the top)
const MAX_Q_RATIO=2.2,MAX_REL_RATIO=1.7;
