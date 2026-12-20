import test from 'node:test';import assert from 'node:assert/strict';
import {anchorFor,centresFor,canonicalIds,scopeLeads,contextGraph,layoutGraph} from './src/relation-graph.js';
// SYNTHETIC fixture shaped like the November 4 cases: a page with two Saved Frameworks (P, Q), each also present as its
// source-method twin; another page with a Saved Framework (S, twin method:X:m2) and an unsaved method; a podcast with
// three unsaved methods and no Saved Framework. Names are placeholders, not user content.
const n=(id,item,extra={})=>({id,item,name:id,state:'CANDIDATE',user_confirmed:false,version:'v',source_revision:'r',...extra});
const nodes=[
 n('saved:P','page',{saved_framework_id:'P',analysis_id:'A',method_id:'m2',state:'SAVED',name:'背景反馈'}),n('saved:Q','page',{saved_framework_id:'Q',analysis_id:'A',method_id:'m1',state:'SAVED',name:'交互成本'}),
 n('method:A:m1','page',{analysis_id:'A',method_id:'m1',name:'交互成本'}),n('method:A:m2','page',{analysis_id:'A',method_id:'m2',name:'背景反馈'}),
 n('saved:S','other',{saved_framework_id:'S',analysis_id:'X',method_id:'m2',state:'SAVED',name:'任务闭环'}),n('method:X:m2','other',{analysis_id:'X',method_id:'m2',name:'任务闭环'}),n('method:X:m3','other',{analysis_id:'X',method_id:'m3',name:'客户价值'}),
 n('method:E:m1','pod',{analysis_id:'E',method_id:'m1',name:'产业替代'}),n('method:E:m2','pod',{analysis_id:'E',method_id:'m2',name:'损失分担'}),n('method:E:m3','pod',{analysis_id:'E',method_id:'m3',name:'安全财富'}),n('method:E0:m1','pod',{analysis_id:'E0',method_id:'m1',name:'旧版本方法'})];
const ev=(node,pid)=>({node_id:node,paragraph_id:pid,quote:'q',start:0,end:1,source_revision:'r',content_sha256:'s'});
const lead=(id,a,b,score)=>({id,a:{id:a,version:'v',source_revision:'r'},b:{id:b,version:'v',source_revision:'r'},score,shared_terms:['任务'],evidence:[ev(a,'pa'),ev(b,'pb')],binding_valid:true});
const knowledge={nodes,relationships:[{id:'r1',a:{id:'saved:P'},b:{id:'saved:S'},type:'DEEPENS',binding_valid:true,evidence:[ev('saved:P','x'),ev('saved:S','y')],quality:{disposition:'RECOMMENDED',binding_valid:true}}]};
// The stored batch of a page, as recorded before this change: every lead starts at a twin of Q (the Orilo shape), and one
// pair is recorded twice, once to the twin and once to the saved entry (the Tencent shape).
const batch=[lead('c1','method:A:m1','method:X:m3',13),lead('c2','method:A:m1','method:X:m2',11),lead('c3','method:A:m1','saved:S',11),lead('c4','method:A:m2','method:E:m1',9)];
const canon=canonicalIds(knowledge);

test('a saved method and its twin are one identity; unsaved methods keep their own',()=>{
 assert.equal(canon('method:A:m1'),'saved:Q');assert.equal(canon('method:X:m2'),'saved:S');
 assert.equal(canon('method:X:m3'),'method:X:m3');assert.equal(canon('saved:P'),'saved:P')});

test('direct-centre mode lists only leads incident to the centre; the rest are returned apart as context',()=>{
 for(const centre of ['saved:P','saved:Q']){
  const {direct,other}=scopeLeads(batch,centre,canon);
  for(const c of direct)assert.equal(c.a.id,centre,'a direct lead starts at the centre');
  for(const c of other){assert.ok(c.a.id!==centre&&c.b.id!==centre);assert.equal(c.context,true)}
 }
 const p=scopeLeads(batch,'saved:P',canon);
 assert.deepEqual(p.direct.map(c=>c.b.id),['method:E:m1'],'P has its own lead, which a page-wide list put below Q’s');
 assert.equal(p.other.length,2)});

test('one unordered pair is one lead; duplicate records stay listed, nothing is dropped from storage',()=>{
 const {direct}=scopeLeads(batch,'saved:Q',canon);
 const toS=direct.filter(c=>c.b.id==='saved:S');
 assert.equal(toS.length,1,'the twin record and the saved record name one pair');
 assert.deepEqual(toS[0].records.sort(),['c2','c3']);
 assert.equal(batch.length,4,'input untouched')});

test('a lead recorded from the other side is turned to start at the centre, evidence with it',()=>{
 const {direct}=scopeLeads([lead('c9','method:E:m1','saved:P',7)],'saved:P',canon);
 assert.equal(direct[0].a.id,'saved:P');assert.equal(direct[0].evidence[0].node_id,'saved:P')});

test('every centre choice: saved first, twins never offered twice, unsaved methods of the version in view',()=>{
 assert.deepEqual(centresFor(knowledge,'page','A').map(c=>c.id).sort(),['saved:P','saved:Q']);
 assert.deepEqual(centresFor(knowledge,'pod','E').map(c=>c.id).sort(),['method:E:m1','method:E:m2','method:E:m3']);
 assert.equal(centresFor(knowledge,'pod',undefined).length,4,'without a version in view, all methods');
 assert.deepEqual(centresFor(knowledge,'other','X').map(c=>c.id),['saved:S','method:X:m3'])});

test('choosing an unsaved method as centre is view state: basis METHOD, nothing saved, stored relationships unchanged',()=>{
 const before=JSON.stringify(knowledge);
 assert.deepEqual(anchorFor(knowledge,{item:'pod',centerId:'method:E:m2'}),{id:'method:E:m2',basis:'METHOD'});
 assert.deepEqual(anchorFor(knowledge,{item:'page',centerId:'saved:Q'}),{id:'saved:Q',basis:'SAVED'});
 assert.equal(anchorFor(knowledge,{item:'page',centerId:'method:E:m2'}).id,'saved:P','a centre of another page is ignored');
 for(const c of ['saved:P','saved:Q','saved:P'])contextGraph(knowledge,{anchor:c,candidates:scopeLeads(batch,c,canon).direct});
 assert.equal(JSON.stringify(knowledge),before);
 assert.equal(knowledge.relationships.length,1)});

test('graph: direct leads are drawn from the centre; context leads never touch it; no twin node appears',()=>{
 const s=scopeLeads(batch,'saved:Q',canon);
 const g=contextGraph(knowledge,{anchor:'saved:Q',candidates:[...s.direct,...s.other]});
 const ids=g.nodes.map(x=>x.id);
 assert.ok(!ids.includes('method:A:m1')&&!ids.includes('method:X:m2'),'twins are folded into their saved entry');
 for(const c of g.candidates)if(!c.context)assert.ok(c.a.id==='saved:Q'||c.b.id==='saved:Q');
 const L=layoutGraph(g);
 for(const e of L.edges.filter(e=>e.kind==='candidate')){
  assert.ok(L.P[e.candidate.a.id]&&L.P[e.candidate.b.id],'an edge is drawn only between two rendered endpoints');
  if(!e.candidate.context)assert.ok(e.d.startsWith('M'+(L.P['saved:Q'].x+(Math.sign(L.P[e.candidate.b.id].x)||1)*L.P['saved:Q'].w/2)),'a direct lead leaves the centre');
 }});
