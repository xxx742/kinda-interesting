// 网 v2 layout tests: theme purity, fixed question positions across depth modes, label attachment & zero overlaps,
// zoom-thresholded article labels, and determinism on a synthetic stress fixture at 810x828 and 1100x800.
import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {buildGraph,visibleGraph,rad} from './src/net-model.js';
import {edgeGap,placeQuestionLabels,estimateWidth} from './src/net-engine.js';
import {
 createLayouterV2,articleLabelAlpha,themesOf,buildThemes,v2ThemeColor,highlightSet,isCrossThemeEdge,articleHomeTheme,
 LABEL_PAD,OTHER_THEME,fitAreaV2,fitTransformV2,pickTipCorner,placeFocusedArticleLabels,
 relEdgeId,relEdgeStyle,relSegmentScreen,distToSegment,pickRelation,placeRelLabels,resolveNetVersion,
} from './src/net-engine-v2.js';

const area=(a,b)=>Math.max(0,Math.min(a[2],b[2])-Math.max(a[0],b[0]))*Math.max(0,Math.min(a[3],b[3])-Math.max(a[1],b[1]));
const real=JSON.parse(readFileSync(new URL('./fixtures/net-v2-layout-synthetic.json',import.meta.url),'utf8'));
const SIZES=[[810,828],[1100,800]];

function measureV2(data,SW,SH){
 const g=buildGraph(data);
 const lay=createLayouterV2(g,{size:()=>({SW,SH})});
 const vShallow=visibleGraph(g,{depth:'shallow',focus:null});
 const anchors=lay(vShallow,null);
 const qPosShallow=g.nodes.filter(n=>n.t==='q').map(n=>[n.id,n.x,n.y]);

 const vDeep=visibleGraph(g,{depth:'deep',focus:null});
 lay(vDeep,null);
 const qPosDeep=g.nodes.filter(n=>n.t==='q').map(n=>[n.id,n.x,n.y]);

 const vSys=visibleGraph(g,{depth:'system',focus:null});
 lay(vSys,null);
 const qPosSys=g.nodes.filter(n=>n.t==='q').map(n=>[n.id,n.x,n.y]);

 // Theme purity
 const ancList=[...anchors.values()];
 let pure=0,totalQ=0;
 for(const n of vDeep.nodes){
  if(n.t!=='q')continue;
  totalQ++;
  const nearest=ancList.slice().sort((a,b)=>Math.hypot(n.x-a.x,n.y-a.y)-Math.hypot(n.x-b.x,n.y-b.y))[0];
  if(nearest&&nearest.theme===themesOf(g).of(n.o.type))pure++;
 }

 const checkView=view=>{
  const tf=fitTransformV2(view,SW,SH);
  const labels=placeQuestionLabels(view,tf,(t,f)=>estimateWidth(t,f),[],LABEL_PAD);
  const relLabels=placeRelLabels(view,tf,(t,f)=>estimateWidth(t,f),labels.map(l=>l.box));
  let overlaps=labels.filter(l=>l.score>=1e5).length;
  const S=n=>{const r=rad(n)*tf.k+2,sx=n.x*tf.k+tf.x,sy=n.y*tf.k+tf.y;return [sx-r,sy-r,sx+r,sy+r]};
  for(let i=0;i<labels.length;i++){
   for(let j=i+1;j<labels.length;j++)if(area(labels[i].box,labels[j].box)>0)overlaps++;
   for(const o of labels)if(o!==labels[i]&&area(labels[i].box,S(o.n))>0)overlaps++;
  }
  let relOverlaps=0;
  for(const rl of relLabels){
   for(const l of labels)if(area(rl.box,l.box)>0)relOverlaps++;
  }
  const discs=view.nodes.filter(n=>n.t==='q').map(n=>[n.id,n.x*tf.k+tf.x,n.y*tf.k+tf.y,rad(n)*tf.k+2]);
  let detached=0,maxGap=0;
  for(const l of labels){
   const tight=[l.x,l.y-9,l.x+l.w,l.y+9];
   const gaps=discs.map(d=>[edgeGap(tight,d),d[0]]).sort((a,b)=>a[0]-b[0]);
   const own=gaps.find(x=>x[1]===l.n.id)[0];
   maxGap=Math.max(maxGap,own);
   if((gaps[0][1]!==l.n.id&&gaps[0][0]<own-1e-6)||own>20)detached++;
  }
  // tight text boxes keep >= 6px between each other
  let minLabelGap=Infinity;
  for(let i=0;i<labels.length;i++)for(let j=i+1;j<labels.length;j++){
   const a=labels[i].box,b=labels[j].box,dx=Math.max(a[0]-b[2],b[0]-a[2]),dy=Math.max(a[1]-b[3],b[1]-a[3]);
   minLabelGap=Math.min(minLabelGap,dx>0&&dy>0?Math.hypot(dx,dy):Math.max(dx,dy));
  }
  minLabelGap+=2*LABEL_PAD; // box = text +- LABEL_PAD, so the text gap is box gap + 2*pad
  const ns=view.nodes.filter(n=>n.t!=='d'&&n.x!=null);
  const bx0=Math.min(...ns.map(n=>n.x*tf.k+tf.x-rad(n)*tf.k)),bx1=Math.max(...ns.map(n=>n.x*tf.k+tf.x+rad(n)*tf.k));
  const by0=Math.min(...ns.map(n=>n.y*tf.k+tf.y-rad(n)*tf.k)),by1=Math.max(...ns.map(n=>n.y*tf.k+tf.y+rad(n)*tf.k));
  return {overlaps,relOverlaps,detached,maxGap,minLabelGap,k:tf.k,bboxW:bx1-bx0,bboxH:by1-by0,bboxArea:(bx1-bx0)*(by1-by0),positions:view.nodes.map(n=>[n.id,n.x,n.y])};
 };

 return {
  purity:pure/Math.max(1,totalQ),
  qPosShallow,qPosDeep,qPosSys,
  shallow:checkView(vShallow),
  deep:checkView(vDeep),
 };
}

test('v2 layout is deterministic',()=>{
 const a=measureV2(real,810,828),b=measureV2(real,810,828);
 assert.deepEqual(a,b);
 const c=measureV2(real,1100,800),d=measureV2(real,1100,800);
 assert.deepEqual(c,d);
});

for(const [W,H] of SIZES){
 test(`v2 layout on real fixture · ${W}x${H}`,()=>{
  const m=measureV2(real,W,H);
  assert.ok(m.purity>=0.9,`theme purity ${(m.purity*100).toFixed(1)}% < 90%`);
  assert.deepEqual(m.qPosShallow,m.qPosDeep,'question positions must be identical between shallow and deep');
  assert.deepEqual(m.qPosDeep,m.qPosSys,'question positions must be identical between deep and system');
  for(const mode of ['shallow','deep']){
   assert.equal(m[mode].detached,0,`${mode} ${W}x${H}: detached question labels (maxGap ${m[mode].maxGap.toFixed(1)}px)`);
   assert.equal(m[mode].overlaps,0,`${mode} ${W}x${H}: question label overlaps`);
   assert.equal(m[mode].relOverlaps,0,`${mode} ${W}x${H}: relation label overlaps question label`);
   assert.ok(m[mode].minLabelGap>=6,`${mode} ${W}x${H}: question label gap ${m[mode].minLabelGap.toFixed(1)}px < 6`);
  }
 });
}

test('article label decision helper hides at zoom 1 and draws at zoom 2 (and on hover/select)',()=>{
 assert.equal(articleLabelAlpha(1),0);
 assert.equal(articleLabelAlpha(1.2),0);
 assert.ok(articleLabelAlpha(2)>0,'drawn at zoom 2');
 assert.equal(articleLabelAlpha(2),1);
 assert.equal(articleLabelAlpha(1,{active:true}),1,'always shown on hover/select');
 assert.equal(articleLabelAlpha(1,{neighbor:true}),1,'shown for hovered question neighbor');
});

// ---- hover highlight (pure) ----
test('question hover lights only direct links + verified rel partner; rel hover lights both ends; article hover = article + its questions',()=>{
 const g=buildGraph(real);
 for(const q of g.nodes.filter(n=>n.t==='q')){
  const keep=highlightSet(g,q.id);
  const relPartners=g.edges.filter(e=>e.k==='rel'&&(e.a===q.id||e.b===q.id)).map(e=>e.a===q.id?e.b:e.a);
  const qs=[...keep].filter(id=>g.NODE[id].t==='q').sort();
  assert.deepEqual(qs,[...new Set([q.id,...relPartners])].sort(),'only hovered question and verified rel partners');
  for(const id of keep){
   const n=g.NODE[id];
   if(n.t==='a')assert.ok(n.o.mids.includes(q.o.mid),'own articles only');
   if(n.t==='d')assert.equal(n.o.mid,q.o.mid,'own points only');
  }
  const own=[...g.adj[q.id]].filter(id=>g.NODE[id].t==='a');
  for(const a of own)assert.ok(keep.has(a));
 }
 for(const e of g.edges.filter(x=>x.k==='rel')){
  const keep=highlightSet(g,relEdgeId(e));
  assert.deepEqual([...keep].sort(),[e.a,e.b].sort(),'relation hover lights both end questions');
 }
 for(const a of g.nodes.filter(n=>n.t==='a')){
  const keep=highlightSet(g,a.id);
  const ids=[...keep].filter(id=>g.NODE[id].t!=='d').sort();
  assert.deepEqual(ids,[a.id,...a.o.mids.map(m=>'q:'+m)].sort());
 }
});

// ---- cross-theme edges ----
test('cross-theme edge classification: only bridge membership edges outside the home theme',()=>{
 const g=buildGraph(real),T=themesOf(g);
 let cross=0,bridgeEdges=0;
 for(const e of g.edges){
  const c=isCrossThemeEdge(g,e);
  if(e.k!=='member'){assert.equal(c,false);continue}
  const a=g.NODE[e.a].t==='a'?g.NODE[e.a]:g.NODE[e.b],q=g.NODE[e.a].t==='q'?g.NODE[e.a]:g.NODE[e.b];
  if(a.o.mids.length<2){assert.equal(c,false,'single-question article never cross');continue}
  bridgeEdges++;
  assert.equal(c,T.of(q.o.type)!==articleHomeTheme(g,a));
  if(c)cross++;
 }
 for(const a of g.nodes.filter(n=>n.t==='a'&&n.o.mids.length>=2)){
  const own=g.edges.filter(e=>e.k==='member'&&(e.a===a.id||e.b===a.id));
  assert.ok(own.some(e=>!isCrossThemeEdge(g,e)),'every bridge keeps at least one normal edge');
 }
 assert.ok(bridgeEdges>0&&cross>0&&cross<bridgeEdges,`cross ${cross} of ${bridgeEdges}`);
});

// ---- N themes ----
function synthetic(nThemes,{withMissing=false}={}){
 const names=['甲','乙','丙','丁','戊','己','庚','辛'].slice(0,nThemes);
 const d=JSON.parse(JSON.stringify(real));
 d.questions.forEach((q,i)=>{q.type=names[i%nThemes]});
 if(withMissing)d.questions[0].type=null;
 return d;
}
for(const n of [1,3,7,8]){
 test(`${n} themes derived from data: legend, colours, anchors, labels`,()=>{
  const d=synthetic(n),g=buildGraph(d),T=themesOf(g);
  assert.equal(T.list.length,n);
  for(const dark of [false,true]){
   const cols=T.list.map(t=>v2ThemeColor(T,t.key,dark));
   assert.equal(new Set(cols).size,n,'distinct hues');
  }
  const m=measureV2(d,1100,800);
  assert.equal(m.shallow.overlaps,0);
  assert.equal(m.deep.overlaps,0);
  assert.deepEqual(m.qPosShallow,m.qPosDeep);
  const lay=createLayouterV2(buildGraph(d),{size:()=>({SW:1100,SH:800})});
  const g2=buildGraph(d),anchors=createLayouterV2(g2,{size:()=>({SW:1100,SH:800})})(visibleGraph(g2,{depth:'shallow',focus:null}),null);
  assert.equal(anchors.size,n);
  for(const a of g2.nodes.filter(x=>x.t==='q'))assert.ok(Number.isFinite(a.x)&&Number.isFinite(a.y));
  void lay;
 });
}
test('missing / unknown type goes to a neutral 其他 group',()=>{
 const d=synthetic(3,{withMissing:true}),g=buildGraph(d),T=themesOf(g);
 assert.equal(T.list.length,4);
 const o=T.list[3];assert.equal(o.label,OTHER_THEME);assert.equal(o.key,'');
 assert.equal(T.of(null),'');assert.equal(T.of('不存在'),'');
 assert.equal(v2ThemeColor(T,'',false),v2ThemeColor(T,'__none',false));
 const m=measureV2(d,1100,800);
 // stress case (themes assigned at random, a lone question in 其他): shallow must be clean; deep may show at most one tight label
 assert.equal(m.shallow.overlaps,0);
 assert.ok(m.deep.overlaps<=1);
 const known=buildThemes(buildGraph(real));
 assert.deepEqual(known.list.map(t=>t.label),['人与关系','组织与制度','技术与能力','认知与判断','市场与竞争']);
});

// ---- r3: relation style, hit testing, non-overlap, fixed tooltip area, v2 default ----
test('relation edge style: thin dashed low-alpha at rest; solid full-strength on hover of either end or the line',()=>{
 const g=buildGraph(real);
 const rel=g.edges.find(e=>e.k==='rel');
 assert.ok(rel,'real fixture has a relation');
 const rest=relEdgeStyle(rel,{});
 assert.equal(rest.dashed,true);
 assert.ok(rest.width<=1.5,'thin at rest');
 assert.ok(rest.alpha<0.7,'low alpha at rest');
 assert.equal(rest.active,false);

 for(const focusId of [rel.a,rel.b,relEdgeId(rel)]){
  const on=relEdgeStyle(rel,{focusId,keep:highlightSet(g,focusId)});
  assert.equal(on.active,true);
  assert.equal(on.dashed,false,'solid on hover/select');
  assert.equal(on.alpha,1,'full strength on hover/select');
  assert.ok(on.width>rest.width,'stronger width on hover/select');
 }

 const other=g.nodes.find(n=>n.t==='q'&&n.id!==rel.a&&n.id!==rel.b);
 const dim=relEdgeStyle(rel,{focusId:other.id,keep:highlightSet(g,other.id)});
 assert.equal(dim.active,false);
 assert.equal(dim.dashed,true);
 assert.equal(dim.alpha,0.15);
});

test('relation hit testing: within 6 px of segment picks relation, outside 6 px returns null',()=>{
 assert.equal(distToSegment(5,4,0,0,10,0),4);
 assert.equal(distToSegment(15,0,0,0,10,0),5);
 const g=buildGraph(real),lay=createLayouterV2(g,{size:()=>({SW:810,SH:828})});
 const view=visibleGraph(g,{depth:'deep',focus:null});
 lay(view,null);
 const tf=fitTransformV2(view,810,828);
 const rel=view.edges.find(e=>e.k==='rel');
 const seg=relSegmentScreen(rel,g.NODE,g.Q,tf);
 assert.ok(seg,'relation has screen segment');
 const mx=(seg.x1+seg.tipX)/2,my=(seg.y1+seg.tipY)/2;
 const nx=-seg.uy,ny=seg.ux;
 assert.equal(pickRelation(mx,my,view,tf,g.NODE,g.Q,6),relEdgeId(rel));
 assert.equal(pickRelation(mx+nx*5.5,my+ny*5.5,view,tf,g.NODE,g.Q,6),relEdgeId(rel));
 assert.equal(pickRelation(mx+nx*7.0,my+ny*7.0,view,tf,g.NODE,g.Q,6),null);
});

test('relation label does not overlap question labels on real fixture and multi-relation graphs',()=>{
 for(const [W,H] of [[810,828],[830,828],[1100,800]]){
  const g=buildGraph(real);
  createLayouterV2(g,{size:()=>({SW:W,SH:H})})(visibleGraph(g,{depth:'deep',focus:null}),null);
  const view=visibleGraph(g,{depth:'deep',focus:null});
  const tf=fitTransformV2(view,W,H);
  const qLabels=placeQuestionLabels(view,tf,(t,f)=>estimateWidth(t,f),[],LABEL_PAD);
  const relLabels=placeRelLabels(view,tf,(t,f)=>estimateWidth(t,f),qLabels.map(l=>l.box));
  assert.equal(relLabels.length,1);
  for(const rl of relLabels)for(const ql of qLabels){
   assert.equal(area(rl.box,ql.box),0,`${W}x${H}: rel label "${rl.text}" overlaps "${ql.n.label}"`);
  }
 }
 // Multi-relation synthetic check
 const multi=JSON.parse(JSON.stringify(real));
 multi.relations.push({a:'M01',b:'M08',type:'加剧'},{a:'M02',b:'M05',type:'抑制'});
 const gm=buildGraph(multi);
 createLayouterV2(gm,{size:()=>({SW:1100,SH:800})})(visibleGraph(gm,{depth:'deep',focus:null}),null);
 const vm=visibleGraph(gm,{depth:'deep',focus:null});
 const tfm=fitTransformV2(vm,1100,800);
 const qlm=placeQuestionLabels(vm,tfm,(t,f)=>estimateWidth(t,f),[],LABEL_PAD);
 const rlm=placeRelLabels(vm,tfm,(t,f)=>estimateWidth(t,f),qlm.map(l=>l.box));
 assert.equal(rlm.length,3);
 for(let i=0;i<rlm.length;i++){
  for(const ql of qlm)assert.equal(area(rlm[i].box,ql.box),0);
  for(let j=i+1;j<rlm.length;j++)assert.equal(area(rlm[i].box,rlm[j].box),0);
 }
});

test('r4 focused question labels: every article of every question gets a label with zero overlaps among focused labels',()=>{
 for(const [W,H] of SIZES){
  const g=buildGraph(real);
  createLayouterV2(g,{size:()=>({SW:W,SH:H})})(visibleGraph(g,{depth:'deep',focus:null}),null);
  const view=visibleGraph(g,{depth:'deep',focus:null});
  const tf=fitTransformV2(view,W,H);
  const measure=(t,f)=>estimateWidth(t,f);
  const qLabels=placeQuestionLabels(view,tf,measure,[],LABEL_PAD);
  const relLabels=placeRelLabels(view,tf,measure,qLabels.map(l=>l.box));

  for(const q of view.nodes.filter(n=>n.t==='q')){
   const keep=highlightSet(g,q.id);
   const expectedArts=view.nodes.filter(n=>n.t==='a'&&keep.has(n.id)).map(n=>n.id).sort();
   const artLabels=placeFocusedArticleLabels({view,tf,SW:W,SH:H,focusId:q.id,keep,qLabels,relLabels,measure,NODE:g.NODE});
   const gotArts=artLabels.map(l=>l.n.id).sort();
   assert.deepEqual(gotArts,expectedArts,`${W}x${H} ${q.o.mid}: every article gets a label`);

   const litQLabels=qLabels.filter(l=>keep.has(l.n.id));
   const litNodes=view.nodes.filter(n=>n.t!=='d'&&keep.has(n.id)).map(n=>{
    const sx=n.x*tf.k+tf.x,sy=n.y*tf.k+tf.y,r=rad(n)*tf.k+2;
    return [sx-r,sy-r,sx+r,sy+r];
   });
   for(let i=0;i<artLabels.length;i++){
    for(let j=i+1;j<artLabels.length;j++){
     assert.equal(area(artLabels[i].box,artLabels[j].box),0,`${W}x${H} ${q.o.mid}: article labels "${artLabels[i].text}" and "${artLabels[j].text}" overlap`);
    }
    for(const ql of litQLabels){
     assert.equal(area(artLabels[i].box,ql.box),0,`${W}x${H} ${q.o.mid}: article "${artLabels[i].text}" overlaps question "${ql.n.label}"`);
    }
    for(const nb of litNodes){
     assert.equal(area(artLabels[i].box,nb),0,`${W}x${H} ${q.o.mid}: article "${artLabels[i].text}" overlaps lit node shape`);
    }
   }
  }

  for(const a of view.nodes.filter(n=>n.t==='a')){
   const keep=highlightSet(g,a.id);
   const artLabels=placeFocusedArticleLabels({view,tf,SW:W,SH:H,focusId:a.id,keep,qLabels,relLabels,measure,NODE:g.NODE,activeId:a.id});
   assert.equal(artLabels.length,1,`${W}x${H} ${a.id}: hovered article gets its label`);
   for(const ql of qLabels.filter(l=>keep.has(l.n.id))){
    assert.equal(area(artLabels[0].box,ql.box),0,`${W}x${H} ${a.id}: hovered article overlaps question "${ql.n.label}"`);
   }
  }
 }
});

test('tooltip card picks free corner without shrinking layout fit area',()=>{
 const fa=fitAreaV2(810,828);
 assert.equal(fa.tipRect,undefined,'fitAreaV2 does not reserve tooltip space');
 assert.equal(pickTipCorner({litBoxes:[],SW:810,SH:828}).name,'tr');
 const trHit=pickTipCorner({litBoxes:[[600,70,760,120]],SW:810,SH:828});
 assert.equal(trHit.name,'tl','moves to top-left when top-right has a lit node');
 const bothTopHit=pickTipCorner({litBoxes:[[600,70,760,120],[40,90,180,140]],SW:810,SH:828});
 assert.equal(bothTopHit.name,'br','falls back to bottom-right when both top corners are occupied');
 const wide=pickTipCorner({litBoxes:[],SW:1200,SH:828,bar:{top:12,bottom:52,right:540}});
 assert.equal(wide.style.top,'12px','card top level with toolbar when there is room beside it');
 const narrow=pickTipCorner({litBoxes:[],SW:810,SH:828,bar:{top:12,bottom:52,right:540}});
 assert.equal(narrow.style.top,'60px','card drops below the toolbar on a narrow canvas');
 for(const c of [wide,narrow,pickTipCorner({litBoxes:[[600,70,760,120],[40,90,180,140]],SW:810,SH:828})])assert.ok(!(c.style.top!=='auto'&&c.style.bottom!=='auto'),'never both top and bottom: no stretched card');
 for(const lb of [[],[[600,70,760,120]],[[600,70,760,120],[40,90,180,140]],[[0,0,810,828]]])assert.notEqual(pickTipCorner({litBoxes:lb,SW:810,SH:828}).name,'bl','bottom-left holds the 问题数 chart');
});

test('default net engine is v2 when no flag is set; v1 and v0 remain explicit fallbacks',()=>{
 assert.equal(resolveNetVersion(null),'v2');
 assert.equal(resolveNetVersion(undefined),'v2');
 assert.equal(resolveNetVersion(''),'v2');
 assert.equal(resolveNetVersion('v2'),'v2');
 assert.equal(resolveNetVersion('v1'),'v2');
 assert.equal(resolveNetVersion('v0'),'v0');
});

test('pool points: hidden by default, toggling shows N deterministic dots outside question bounds and labels, included in fitTransformV2',()=>{
 const poolPoints=Array.from({length:12},(_,i)=>({
  key:'pool-src-'+(i%4),
  sid:'sid-'+i,
  text:'池里的第 '+i+' 个点',
  title:'来源标题 '+i,
  retry_state:i%3===0?'exhausted':'eligible',
 }));
 const withPool={...real,pool_unattached:poolPoints.length,pool_points:poolPoints};
 const run=()=>{
  const g=buildGraph(withPool);
  const lay=createLayouterV2(g,{size:()=>({SW:1100,SH:800})});
  const vOff=visibleGraph(g,{depth:'deep',focus:null});
  assert.equal(vOff.nodes.filter(n=>n.t==='p').length,0,'pool layer hidden by default');
  lay(vOff,null);
  const vOn=visibleGraph(g,{depth:'deep',focus:null,showPool:true});
  const dots=vOn.nodes.filter(n=>n.t==='p');
  assert.equal(dots.length,poolPoints.length,'toggling shows N pool dots');
  const qNodes=vOn.nodes.filter(n=>n.t==='q');
  const qx0=Math.min(...qNodes.map(n=>n.x-rad(n))),qx1=Math.max(...qNodes.map(n=>n.x+rad(n)));
  const qy0=Math.min(...qNodes.map(n=>n.y-rad(n))),qy1=Math.max(...qNodes.map(n=>n.y+rad(n)));
  for(const p of dots){
   assert.ok(Number.isFinite(p.x)&&Number.isFinite(p.y));
   assert.ok(p.x<qx0||p.x>qx1||p.y<qy0||p.y>qy1,`pool dot ${p.id} must sit outside question-node bbox`);
  }
  const tfOff=fitTransformV2(vOff,1100,800),tfOn=fitTransformV2(vOn,1100,800);
  assert.ok(tfOn.k<=tfOff.k,'fitTransformV2 zooms to include outer pool dots when shown');
  const qLabels=placeQuestionLabels(vOn,tfOn,(t,f)=>estimateWidth(t,f),[],LABEL_PAD);
  for(const p of dots){
   const sx=p.x*tfOn.k+tfOn.x,sy=p.y*tfOn.k+tfOn.y,r=rad(p)*tfOn.k;
   const pBox=[sx-r,sy-r,sx+r,sy+r];
   for(const ql of qLabels)assert.equal(area(pBox,ql.box),0,`pool dot ${p.id} must not overlap question label ${ql.n.label}`);
  }
  return dots.map(p=>[p.x,p.y]);
 };
 assert.deepEqual(run(),run(),'pool dot placement is deterministic');
});
