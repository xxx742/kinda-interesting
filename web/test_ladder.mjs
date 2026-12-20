// Source ladder (?pi_layout=ladder): the selected path, reactions as interest only, echoes across sources, and the 4394
// reading-trio links from map nodes to Deep Dive sections and Frameworks methods.
import test from 'node:test';import assert from 'node:assert/strict';
import {REACTIONS,nextReaction,withReaction,reactionOf,findNode,pathOf,trioChips,linkOf,branchOf,childOf,questionEcho,quoteLabel} from './src/ladder.js';

const rel=(id,key,relation='支持')=>({id,key,title:'T'+key,kind:'文章',relation,why:'w'});
const ladder={slug:'s',key:'A:1',title:'中心',up:[{id:'U1',ref:'Q5',text:'大问题'}],
 down:[{id:'D1',text:'一',related:[rel('D1-r1','B:2'),rel('D1-r2','C:3','相反')]},{id:'D2',text:'二',related:[]},{id:'D3',text:'三',related:[]}],
 tensions:[{a:'D1',b:'D3',why:'x'}],children:{D1:[{id:'D1.1',text:'细',related:[rel('D1.1-r1','E:5')]}]}};

test('branch and child ids',()=>{
 assert.equal(branchOf('D2.1-r3'),'D2');assert.equal(childOf('D2.1-r3'),'D2.1');assert.equal(childOf('D2-r1'),null);assert.equal(branchOf('U1'),null);
});

test('nodes are found with their type and owner',()=>{
 assert.equal(findNode(ladder,'C').type,'center');
 assert.equal(findNode(ladder,'U1').type,'up');
 assert.equal(findNode(ladder,'D1-r2').owner.id,'D1');
 assert.equal(findNode(ladder,'D1.1').parent.id,'D1');
 assert.equal(findNode(ladder,'D1.1-r1').owner.id,'D1.1');
 assert.equal(findNode(ladder,'nope'),null);
});

test('the selected path runs from the source to the node, through its question',()=>{
 const ids=id=>[...pathOf(ladder,id)].sort();
 assert.deepEqual(ids('C'),['C']);
 assert.deepEqual(ids('U1'),['C','U1']);
 assert.deepEqual(ids('D2'),['C','D2']);
 assert.deepEqual(ids('D1.1'),['C','D1','D1.1']);
 assert.deepEqual(ids('D1.1-r1'),['C','D1','D1.1','D1.1-r1']);
 assert.deepEqual(ids('D1-r2'),['C','D1','D1-r2']);
});

test('links lead from Deep Dive sections, explanations and methods back to the questions they answer',()=>{
 const linked={...ladder,links:{U1:{analysis_id:'a1',deep:{section:0},method:{id:'m1'}},D1:{analysis_id:'a1',deep:{section:2},alternative:{index:0}},D3:{analysis_id:'a1',deep:{section:2}}}};
 const c=trioChips({[linked.key]:linked})['a1'];
 assert.deepEqual(c.sections[2].map(x=>x.node),['D1','D3'],'two questions answered by one section');
 assert.deepEqual(c.alternatives[0].map(x=>[x.node,x.type]),[['D1','down']]);
 assert.deepEqual(c.methods.m1.map(x=>[x.ladder,x.node,x.type]),[['A:1','U1','up']]);
 const both=trioChips({[linked.key]:{...linked,links_extra:[{node:'D3',analysis_id:'a0',section:1,alternative:0,method:'M2'}]}});
 assert.deepEqual([both.a0.sections[1][0].node,both.a0.alternatives[0][0].node,both.a0.methods.M2[0].node],['D3','D3','D3'],'an older version leads back too');
 assert.equal(linkOf(linked,'D2'),null);assert.equal(linkOf(ladder,'D1'),null);
});

test('reactions: clicking the active one clears it; the original map is untouched; pass is a fourth choice',()=>{
 assert.deepEqual(REACTIONS.map(r=>r[1]),['有意思','值得深入','可以看看','跳过']);
 const r={'s/D1':{value:'deepen'}};
 assert.equal(nextReaction(r,'s','D1','deepen'),'clear');
 assert.equal(reactionOf(withReaction(r,'s','D1','clear'),'s','D1'),null);
 assert.equal(reactionOf(r,'s','D1'),'deepen');
});

test('chapters of one book collapse into its whole-book ladder; the own book is left out',()=>{
 const graph={questions:{Q5:{mechanisms:['M1','M2','M3']}},mechanisms:{M1:{source_item:'book:book-1'},M2:{source_item:'book:book-2'},M3:{source_item:'G:7'}},
  sources:{'book:book-1':{book:'PP'},'book:book-2':{book:'PP'},'G:7':{title:'文',kind:'article'}}};
 const ladders={'book:sha':{key:'book:sha',title:'PP',kind_label:'书',up:[]}};
 assert.deepEqual(questionEcho(graph,ladders,'Q5','A:1').map(x=>[x.key,x.title]),[['book:sha','PP'],['G:7','文']]);
 assert.deepEqual(questionEcho(graph,ladders,'Q5','book:sha','PP').map(x=>x.key),['G:7']);
});

test('a library question links other ladders and graph sources, never this source',()=>{
 const graph={questions:{Q5:{mechanisms:['M1','M2']}},mechanisms:{M1:{source_item:'A:1'},M2:{source_item:'F:6'}},sources:{'F:6':{title:'别处',kind:'episode'}}};
 const ladders={'A:1':ladder,'book:x':{key:'book:x',title:'书',kind_label:'书',up:[{ref:'Q5'}]}};
 assert.deepEqual(questionEcho(graph,ladders,'Q5','A:1').map(x=>[x.key,x.kind]),[['book:x','书'],['F:6','播客']]);
 assert.deepEqual(questionEcho(graph,ladders,'Q9','A:1'),[]);
});

test('quote labels say what kind of text it is',()=>{
 assert.equal(quoteLabel('原文'),'原文');assert.equal(quoteLabel('机器转录（未经听校）'),'转录（未经听校）');assert.equal(quoteLabel('章节分析（AI 解读，不是原书文字）'),'章节分析（AI 解读）');
});
