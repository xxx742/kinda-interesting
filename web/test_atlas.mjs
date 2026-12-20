// Question atlas demo (?pi_layout=ladder, 11-15): connections under a question, the hop to another source's questions,
// the meeting point, and a layout that keeps every row inside the canvas.
import test from 'node:test';import assert from 'node:assert/strict';
import {connections,hops,layout,nextReaction,withReaction,reactionOf,qidOf} from './src/atlas.js';

const ans=t=>({text:t,quote:null,alternative:'',reversal:''});
const A={key:'A:1',slug:'a',title:'甲',kind_label:'播客',up:[{qid:'Q5',answer:ans('a')}],down:[{qid:'S1',kind:'决定因素',answer:ans('a1')},{qid:'S2',kind:'竞争解释',answer:ans('a2')}]};
const B={key:'book:x',slug:'b',title:'乙',kind_label:'书',up:[{qid:'Q5',answer:ans('b')},{qid:'A1',answer:ans('b2')}],down:[{qid:'S3',kind:'决定因素',answer:ans('b3')}]};
const src=(l,role,t)=>({key:l.key,slug:l.slug,title:l.title,kind_label:l.kind_label,role,answer:t});
const atlas={ladders:{[A.key]:A,[B.key]:B},reactions:{},questions:{
 Q5:{text:'大',level:'up',origin:'LIBRARY',sources:[src(A,'up','a'),src(B,'up','b')],parents:[],children:[{id:'S3',why:'w'}]},
 A1:{text:'另一个大',level:'up',origin:'AI',sources:[src(B,'up','b2')],parents:[],children:[]},
 S1:{text:'一',level:'sub',origin:'AI',sources:[src(A,'down','a1')],parents:[],children:[]},
 S2:{text:'二',level:'sub',origin:'AI',sources:[src(A,'down','a2')],parents:[],children:[]},
 S3:{text:'三',level:'sub',origin:'AI',sources:[src(B,'down','b3')],parents:[{id:'Q5',why:'w'}],children:[]}}};
const graph={questions:{Q5:{mechanisms:['M1']}},mechanisms:{M1:{source_item:'G:7'}},sources:{'G:7':{title:'丙',kind:'article'}}};

test('a shared question connects to the other source with its answer, library echoes and narrower questions',()=>{
 const c=connections(atlas,graph,A,'Q5');
 assert.deepEqual(c.map(x=>x.id),['O:book:x','O:G:7','R:S3']);
 assert.equal(c[0].answer,'b');assert.equal(c[0].hasMap,true);assert.equal(c[1].hasMap,false);
 assert.equal(c[2].relation,'更细的问题');assert.equal(c[2].source,'乙');
 assert.deepEqual(connections(atlas,graph,A,'S1'),[],'an unshared sub-question has no connections');
 assert.deepEqual(connections(atlas,graph,B,'Q5').map(x=>x.id),['O:A:1','O:G:7'],'a narrower question already on this map is not repeated');
});

test('the hop shows the other source\'s questions and marks where the two meet',()=>{
 assert.deepEqual(hops(atlas,A,'book:x').map(h=>[h.id,h.loop]),[['H:Q5',true],['H:A1',false]]);
 assert.deepEqual(hops(atlas,A,'G:7'),[]);
});

test('layout: rows appear only along the selection and stay inside the canvas',()=>{
 const ids=sel=>layout(atlas,graph,A,sel,900).boxes.map(b=>b.id);
 assert.deepEqual(ids({q:'C',o:null,h:null}),['U:Q5','C','D:S1','D:S2']);
 assert.deepEqual(ids({q:'U:Q5',o:'O:book:x',h:null}),['H:Q5','H:A1','O:book:x','O:G:7','R:S3','U:Q5','C','D:S1','D:S2'],'an upper question opens upwards');
 const y=sel=>Object.fromEntries(layout(atlas,graph,B,sel,400).boxes.map(b=>[b.id,b.y]));
 const ys=y({q:'D:S3',o:null,h:null});assert.ok(ys['D:S3']>ys.C,'sub-questions stay under the source');
 const p=layout(atlas,graph,A,{q:'U:Q5',o:'O:book:x',h:'H:Q5'},900);
 assert.ok(p.loops.has('U:Q5'),'the meeting point is marked on this map');
 assert.deepEqual(p.lines.filter(l=>l.on).map(l=>l.id).sort(),['O:book:x>H:Q5','U:Q5>C','U:Q5>O:book:x'].sort());
 for(const w of [480,900])for(const b of layout(atlas,graph,A,{q:'U:Q5',o:'O:book:x',h:null},w).boxes)assert.ok(b.x>=0&&b.x+b.w<=w,`${b.id} inside at ${w}`);
 assert.ok(layout(atlas,graph,A,{q:'D:S1',o:null,h:null},900).empty,'an unconnected question says so');
});

test('reactions belong to the question and toggle',()=>{
 assert.equal(nextReaction({Q5:{value:'pass'}},'Q5','pass'),'clear');
 assert.equal(reactionOf(withReaction({},'S1','deepen'),'S1'),'deepen');
 assert.equal(qidOf('H:Q5'),'Q5');assert.equal(qidOf('C'),null);
});

test('lines are right-angled and none runs behind a box that is not one of its ends',()=>{
 for(const w of [420,640,900])for(const [m,sel] of [[A,{q:'U:Q5',o:'O:book:x',h:null}],[A,{q:'C',o:null,h:null}],[B,{q:'D:S3',o:null,h:null}]]){const p=layout(atlas,graph,m,sel,w);
  for(const l of p.lines){assert.match(l.d,/^M[\d.]+,[\d.]+( [VH][\d.]+)+$/,'only vertical and horizontal segments');
   const [a,b]=l.id.split('>');let x=0,y=0;
   for(const [,c,v] of l.d.matchAll(/([MVH])([\d.]+(?:,[\d.]+)?)/g)){const [nx,ny]=c==='M'?v.split(',').map(Number):c==='V'?[x,+v]:[+v,y];
    if(c!=='M')for(const box of p.boxes)if(box.id!==a&&box.id!==b){const inX=Math.max(x,nx)>box.x+1&&Math.min(x,nx)<box.x+box.w-1,inY=Math.max(y,ny)>box.y+1&&Math.min(y,ny)<box.y+box.h-1;
     assert.ok(!(inX&&inY),`${l.id} crosses ${box.id} at ${w}`)}
    x=nx;y=ny}}}
});
