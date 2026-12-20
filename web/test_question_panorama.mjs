// S1 (2026-11-29): pure helpers behind the question panorama and its three entry points.
import test from 'node:test';import assert from 'node:assert/strict';
import {standingList,standingFor,isStandingQid,sourceCount,anchorIds,groupByAnchor,verdictLabel,stanceOf,promotedNote,excludedNote,mapLink,answersOf,textOf,quoteKind,canLocate,anchorTarget} from './src/question-panorama.js';

const src=(key,kind,extra={})=>({key,title:'T'+key,kind_label:kind,generated_at:'2026-11-29T10:00:00Z',qid:'R88b0a1',question:'成员问题',answer:'答',quote:{paragraph_id:'P1',quote:'原话'},alternative:'',reversal:'',sections:[],verified:'yes',...extra});
const atlas={questions:{Q5:{text:'生产率收益如何分配？'},Q6:{text:'谁决定方向？'},N1:{text:'n1',standing:true},R88b0a1:{text:'m',standing:true}},standing:[
 {id:'R88b0a2',text:'甲',origin:'APPROVED_DEFAULT',anchors:['Q5'],members:[],compare:{sources:['a','b','c'],verdict:'分歧',why:'因',stances:{a:'支持'}},sources:[src('a','播客'),src('b','书'),src('c','文章')],excluded:2},
 {id:'N1',text:'乙',origin:'PROMOTED',anchors:['Q5','Q6'],members:['R88b0a1','S11'],sources:[src('a','播客')],excluded:0},
 {id:'N2',text:'丙',origin:'APPROVED_DEFAULT',anchors:[],members:[],sources:[],excluded:0}]};

test('missing standing is tolerated everywhere',()=>{
 assert.deepEqual(standingList(null),[]);assert.deepEqual(standingList({}),[]);assert.deepEqual(groupByAnchor({}),[]);
 assert.equal(standingFor({},'Q5'),null);assert.equal(mapLink({},'Q5'),'');assert.deepEqual(anchorIds(undefined),[]);
});
test('a member qid finds its standing question; the map link counts sources',()=>{
 assert.equal(standingFor(atlas,'S11').id,'N1');assert.equal(standingFor(atlas,'R88b0a2').id,'R88b0a2');assert.equal(standingFor(atlas,'zz'),null);
 assert.equal(mapLink(atlas,'R88b0a1'),'问题全景 · 1 篇 →');assert.equal(mapLink(atlas,'R88b0a2'),'问题全景 · 3 篇 →');assert.equal(mapLink(atlas,'zz'),'');
 assert.ok(isStandingQid(atlas,'N1'));assert.ok(!isStandingQid(atlas,'Q5'));assert.equal(sourceCount(atlas.standing[0]),3);
});
test('groups by anchor with anchor text, most sources first; entries without an anchor come last',()=>{
 const g=groupByAnchor(atlas);assert.deepEqual(g.map(x=>x.anchor),['Q5','Q6','']);
 assert.equal(g[0].text,'生产率收益如何分配？');assert.deepEqual(g[0].items.map(e=>e.id),['R88b0a2','N1']);assert.deepEqual(g[1].items.map(e=>e.id),['N1']);assert.deepEqual(g[2].items.map(e=>e.id),['N2']);
 assert.deepEqual(anchorIds(atlas),['Q5','Q6']);assert.equal(anchorTarget('Q5'),'[data-anchor-group="Q5"]');
});
test('compare verdict and stances in either shape; promoted and excluded notes',()=>{
 const e=atlas.standing[0];assert.equal(verdictLabel(e),'分歧');assert.equal(verdictLabel(atlas.standing[1]),'');
 assert.equal(stanceOf(e,'a'),'支持');assert.equal(stanceOf(e,'b'),'');assert.equal(stanceOf({compare:{stances:[{key:'x',line:'L'}]}},'x'),'L');
 assert.equal(promotedNote(atlas.standing[1]),'由两篇内容的回答自动升为常驻问题');assert.equal(promotedNote(e),'');
 assert.equal(excludedNote(2),'另有 2 篇的回答未通过核验，未计入');assert.equal(excludedNote(0),'');
});
test('quote labels stay distinct: original, machine transcript, book chapter analysis; books cannot be located',()=>{
 assert.equal(quoteKind('文章'),'原文');assert.equal(quoteKind('播客'),'机器转录（未经听校）');assert.match(quoteKind('书'),/AI 解读/);
 assert.ok(canLocate('文章')&&canLocate('播客')&&!canLocate('书'));
});
test('one source answering several members keeps them all; text accepts string or object',()=>{
 const s={...src('a','文章'),answers:[{qid:'x',answer:'1'},{qid:'y',answer:'2'}]};
 assert.deepEqual(answersOf(s).map(a=>a.qid),['x','y']);assert.equal(answersOf(src('a','文章')).length,1);assert.deepEqual(answersOf(null),[]);
 assert.equal(textOf('t'),'t');assert.equal(textOf({quote:'q'}),'q');assert.equal(textOf(undefined),'');
});
