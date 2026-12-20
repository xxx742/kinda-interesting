import test from 'node:test';import assert from 'node:assert/strict';
import {anchorFor,savedCenters,contextGraph,proposeQuestions,layoutGraph,neighbourhood,boxesOverlap,mechanismLabel,zoomView,ZOOM,MIN_VIEW,wrapLabel,packLabels} from './src/relation-graph.js';
// SYNTHETIC fixture mirroring the stored framework-knowledge shape: a saved framework, two method candidates,
// a book chapter and a second source, with recommended, exploratory, rejected and unbound relations.
const n=(id,item,extra={})=>({id,item,name:id,state:'CANDIDATE',user_confirmed:false,version:'v',source_revision:'r',...extra});
const nodes=[n('saved:F','ep1',{saved_framework_id:'F',state:'SAVED',name:'效率余量归属框架'}),n('method:A:M1','ep1',{method_id:'M1',analysis_id:'A',name:'生产力—目标转移分析'}),n('method:A:M2','ep1',{method_id:'M2',analysis_id:'A'}),n('method:A:M3','ep1',{method_id:'M3',analysis_id:'A'}),
 n('chapter:book-1','book:1',{kind:'BOOK_CHAPTER'}),n('chapter:book-2','book:2',{kind:'BOOK_CHAPTER'}),n('method:B:M1','ep2',{method_id:'M1',analysis_id:'B'}),n('method:B:M2','ep2',{method_id:'M2',analysis_id:'B'}),n('method:B:M3','ep2',{method_id:'M3',analysis_id:'B'})];
const ev=(node,pid)=>({node_id:node,paragraph_id:pid,quote:'q '+pid,start:0,end:1,source_revision:'r',content_sha256:'s'});
const rel=(id,a,b,type,disp,extra={})=>({id,a:{id:a},b:{id:b},type,binding_valid:true,evidence:[ev(a,id+'-a'),ev(b,id+'-b')],quality:{binding_valid:true,disposition:disp,relationship:'组件关系：目标转移是效率余量如何被组织吸收的局部机制。',shared_mechanism:'生产率 收益 分配',limits:'l'},reason:'劳动 工资',...extra});
const knowledge={nodes,relationships:[rel('r1','method:A:M1','saved:F','COMPONENT_OF','RECOMMENDED'),rel('r2','method:A:M2','saved:F','DEEPENS','RECOMMENDED'),rel('r3','saved:F','method:B:M1','RELATED_BY_ANALOGY','EXPLORATORY'),rel('r4','saved:F','method:B:M3','RELATED_BY_ANALOGY','RECOMMENDED'),
 rel('r5','chapter:book-1','saved:F','DEEPENS','RECOMMENDED'),rel('r6','chapter:book-2','method:B:M1','RELATED_BY_ANALOGY','EXPLORATORY'),rel('r7','chapter:book-1','method:B:M2','CONTRASTS_WITH','NOT_RECOMMENDED',{semantic_status:'REJECTED'}),{...rel('r8','method:A:M3','method:B:M2','OVERLAPS_WITH','RECOMMENDED'),binding_valid:false}]};
const rf={rf_version:'rf-test',questions:[{id:'Q1',text:'无关问题',keywords:['芯片','出口'],status:'AI_INFERRED'},{id:'Q5',text:'生产率收益如何分配？',keywords:['生产率','分配','收益','劳动'],status:'AI_INFERRED'}]};

const describe=item=>({short:item,title:item,asr:item.startsWith('ep'),kind:item.startsWith('book')?'book':'episode'});
const overlaps=(L)=>{const bs=[...Object.entries(L.P),...L.edges.filter(e=>e.pill).map(e=>[e.id,e.pill])];const out=[];for(let i=0;i<bs.length;i++)for(let j=i+1;j<bs.length;j++){const[a,p]=bs[i],[b,q]=bs[j];if(Math.abs(p.x-q.x)<(p.w+q.w)/2+2&&Math.abs(p.y-q.y)<(p.h+q.h)/2+2)out.push(a+'×'+b)}return out};
test('anchor: the Saved Framework of the source; a labelled primary method when there is none; nothing without knowledge',()=>{
 assert.deepEqual(anchorFor(knowledge,{item:'ep1'}),{id:'saved:F',basis:'SAVED'});
 assert.deepEqual(anchorFor(knowledge,{item:'ep2'}),{id:'method:B:M1',basis:'PRIMARY_METHOD'},'the method with most usable relations');
 assert.deepEqual(anchorFor(knowledge,{item:'ep1',savedId:'F'}),{id:'saved:F',basis:'SAVED'});
 assert.equal(anchorFor(knowledge,{item:'nothing'}),null)});
test('context: one hop by default, second hop only on expansion; rejected and unbound never drawn by default',()=>{
 const g=contextGraph(knowledge,{anchor:'saved:F'});
 assert.deepEqual(g.nodes.map(n=>n.id).sort(),['chapter:book-1','method:A:M1','method:A:M2','method:B:M1','method:B:M3','saved:F'].sort());
 assert.equal(g.hidden.second,1);assert.equal(g.hidden.rejected,1);assert.equal(g.mechanisms.length,4);
 assert.ok(!g.relations.some(r=>r.id==='r7'||r.id==='r8'));
 const x=contextGraph(knowledge,{anchor:'saved:F',expand:true});assert.ok(x.nodes.some(n=>n.id==='chapter:book-2'&&n.hop===2));
 // Evidence is grouped by source and comes only from drawn relationships. A rejected quality review is an audit record,
 // not counterevidence: it never becomes a challenge group.
 assert.ok(g.evidence.length<=5);assert.ok(g.evidence.every(e=>e.role==='support'&&e.items.length>0));
 assert.deepEqual(g.rejected.map(r=>r.id),['r7']);assert.ok(!g.evidence.some(e=>e.relations.includes('r7')));
 const contrast={...knowledge,relationships:[...knowledge.relationships,rel('r9','saved:F','method:A:M3','CONTRASTS_WITH','EXPLORATORY')]};
 assert.ok(contextGraph(contrast,{anchor:'saved:F'}).evidence.some(e=>e.role==='challenge'),'a stored contrast is genuine challenge material')});
test('the proposed question comes from Research Focus keywords, not a fixed id, and can be absent',()=>{
 const g=contextGraph(knowledge,{anchor:'saved:F'});const q=proposeQuestions(rf,g);assert.equal(q[0].question_id,'Q5');assert.equal(q[0].status,'AI_INFERRED');
 assert.deepEqual(proposeQuestions({questions:[rf.questions[0]]},g),[])});
test('layout: anchor centred, questions above, neighbours on the sides, evidence below; no collisions; selection-independent',()=>{
 for(const expand of [false,true]){
  const g=contextGraph(knowledge,{anchor:'saved:F',expand}),q=proposeQuestions(rf,g),L=layoutGraph(g,q,describe);
  assert.deepEqual(overlaps(L),[]);
  const A=L.P['saved:F'];assert.equal(A.x,0);
  assert.ok(q.every(x=>L.P[x.id].y<A.y-A.h/2),'questions above the anchor');
  assert.ok(g.nodes.filter(n=>n.id!=='saved:F').every(n=>Math.abs(L.P[n.id].x)>=320),'related objects beside the anchor');
  assert.ok(g.evidence.every(e=>L.P[e.id].y>Math.max(...g.nodes.map(n=>L.P[n.id].y))),'evidence below everything else');
  assert.deepEqual(layoutGraph(g,q,describe).P,L.P,'deterministic');
 }
 const g=contextGraph(knowledge,{anchor:'saved:F'}),q=proposeQuestions(rf,g);
 const keep=neighbourhood(g,q,'rel:r5');assert.ok(keep.has('chapter:book-1')&&keep.has('saved:F'));assert.ok(!keep.has('method:A:M1'));
 assert.ok([...keep].some(id=>id.startsWith('ev:')),'a selected relation lights up its evidence group')});
test('discovery candidates join the graph as dashed overlays; stale ones are not drawn',()=>{
 const c=(id,a,b,valid=true)=>({id,a:{id:a},b:{id:b},binding_valid:valid,evidence:[],shared_terms:['风险'],score:9});
 const g=contextGraph(knowledge,{anchor:'method:B:M1',candidates:[c('c1','method:B:M1','method:A:M3'),c('c2','method:B:M1','method:A:M2',false)]});
 assert.ok(g.nodes.some(n=>n.id==='method:A:M3'&&n.hop==='candidate'));assert.equal(g.candidates.length,1);
 assert.ok(!g.evidence.some(e=>e.nodes.includes('method:A:M3')),'candidate-only nodes bring no stored evidence');
 const L=layoutGraph(g,[],describe);assert.deepEqual(overlaps(L),[]);assert.ok(L.edges.some(e=>e.kind==='candidate'))});
test('zoom is bounded, and a small network keeps a minimum view so text is not blown up',()=>{
 const fit={x:0,y:0,w:1000,h:500};let v=fit;for(let i=0;i<20;i++)v=zoomView(v,fit,1.5);assert.ok(Math.abs(fit.w/v.w-ZOOM.max)<1e-9);
 for(let i=0;i<20;i++)v=zoomView(v,fit,0.5);assert.ok(Math.abs(fit.w/v.w-ZOOM.min)<1e-9);
 const tiny=layoutGraph(contextGraph(knowledge,{anchor:'method:A:M3'}),[],describe);assert.ok(tiny.bounds.w>=MIN_VIEW.w&&tiny.bounds.h>=MIN_VIEW.h)});
test('mechanism labels are short phrases from stored wording',()=>{
 assert.equal(mechanismLabel({quality:{relationship:'组件关系：目标转移是效率余量如何被组织吸收的局部机制。'}}),'目标转移');
 assert.ok(mechanismLabel({reason:'x'.repeat(40)}).length<=20)});

test('labels wrap by width and never split a Latin word',()=>{
 assert.deepEqual(wrapLabel('确定性工具与领域知识分离',13,2),['确定性工具与领域知识分离']);
 assert.deepEqual(wrapLabel('业务闭环Benchmark',13,2),['业务闭环Benchmark']);
 const lines=wrapLabel('Model–Harness–Context 三层协同框架',12,2);
 for(const l of lines)assert.ok(!/^[a-z]/.test(l),'no line starts inside a word: '+lines.join(' | '));
 assert.ok(wrapLabel('一'.repeat(40),10,2)[1].endsWith('…'))});

test('a user-saved relationship carries its comparison mechanism and a state label, unlike exploratory ones',()=>{
 const saved=rel('rs','saved:F','method:B:M3','RELATED_BY_ANALOGY','EXPLORATORY',{origin:'USER_SAVED_SEMANTIC_CANDIDATE',shared_mechanism:'依据业务影响分配权限。'});
 assert.equal(mechanismLabel(saved),'依据业务影响分配权限');
 const plain=rel('rx','saved:F','method:B:M3','RELATED_BY_ANALOGY','EXPLORATORY');
 assert.notEqual(mechanismLabel(plain),'依据业务影响分配权限')});

test('no stub second line, and dimensions are packed whole',()=>{
 const two=wrapLabel('变更吞吐量—协调负担决策框架',13,2);
 assert.equal(two.length,2);assert.ok(two[1].length>3,two.join('|'));
 assert.deepEqual(packLabels(['建议影响度','执行后果','责任与接管'],17,2),['建议影响度 · 执行后果','责任与接管'])});

test('every Saved Framework of one item can be the centre without moving relationships',()=>{
 assert.deepEqual(savedCenters(knowledge,'ep1').map(n=>n.id),['saved:F'],'one saved framework: no choice to offer');
 assert.deepEqual(savedCenters(knowledge,'ep2'),[]);
 const second={...knowledge,nodes:[...nodes,n('saved:G','ep1',{saved_framework_id:'G',state:'SAVED',name:'退出速度与叙事反馈'})]};
 assert.deepEqual(savedCenters(second,'ep1').map(n=>n.id).sort(),['saved:F','saved:G']);
 assert.deepEqual(anchorFor(second,{item:'ep1'}),{id:'saved:F',basis:'SAVED'},'default unchanged: the connected one');
 assert.deepEqual(anchorFor(second,{item:'ep1',savedId:'G'}),{id:'saved:G',basis:'SAVED'});
 const g=contextGraph(second,{anchor:'saved:G'});
 assert.equal(g.anchor,'saved:G');assert.equal(g.relations.length,0,'G has no stored relationships; none are borrowed from F');
 assert.ok(contextGraph(second,{anchor:'saved:F'}).relations.length>0,'switching back keeps F intact');
 assert.equal(second.relationships,knowledge.relationships,'no relationship is created or rewritten');
});
