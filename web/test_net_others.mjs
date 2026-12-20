// 12-11 W2 · 挂在「…」 · 还有 N 篇 ▾: the other sources of one question, from the cached net2.
import test from 'node:test';import assert from 'node:assert/strict';import fs from 'node:fs';
import {othersFor,MAX} from './src/net-others.js';
const read=f=>fs.readFileSync(new URL('./src/'+f,import.meta.url),'utf8');

const art=(key,title,mids,extra={})=>({key,title,publisher:'发布方',kind:'article',mids,...extra});
const mat=(uid,article,mid,kind,extra={})=>({uid,article,mid,kind,text:'T-'+uid,...extra});
const net={
 questions:[{mid:'M1',name:'短名',question:'问题全文？'},{mid:'M2',name:'另一个',question:'另一个问题？'}],
 articles:[art('me','我这篇',['M1']),art('a','A',['M1']),art('b','B',['M1','M2']),art('c','C',['M1']),art('d','D',['M1']),art('e','E',['M1']),art('f','F',['M1']),art('g','G',['M1']),art('solo','独一篇',['M2'])],
 materials:[
  mat('p0','me','M1','point'),
  mat('p1','a','M1','point',{condition:'条件句',text:'点原文'}),
  mat('p2','b','M1','answer'),mat('p2b','b','M1','point'),mat('p2c','b','M1','point'),
  mat('p3','c','M1','solution'),mat('p3b','c','M1','point',{text:'丙的点'}),
  mat('p4','d','M1','point'),mat('p5','e','M1','point'),mat('p6','f','M1','point'),mat('p7','g','M1','point'),
  mat('x','solo','M2','point'),mat('y','b','M2','point'),
 ],
};
test('other sources: most material first, at most 5 listed, the rest counted; the current source is never listed',()=>{
 const o=othersFor(net,'me','M1');
 assert.equal(MAX,5);assert.equal(o.total,7);assert.equal(o.rows.length,5);assert.equal(o.rest,2);
 assert.deepEqual(o.rows.slice(0,3).map(r=>r.key),['b','c','a']); // 3, 2, 1 materials; ties by title
 assert.ok(!o.rows.some(r=>r.key==='me'));assert.equal(o.question,'问题全文？');assert.equal(o.name,'短名');
});
test('one sentence per source is that source\'s own point or answer, as stored (condition || text), not rewritten or cut',()=>{
 const o=othersFor(net,'me','M1');
 assert.equal(o.rows.find(r=>r.key==='a').text,'条件句');
 assert.equal(o.rows.find(r=>r.key==='b').text,'T-p2'); // point/answer in net order; a solution never outranks them
 assert.equal(o.rows.find(r=>r.key==='c').text,'丙的点');
 const long=Array(400).fill('字').join('');
 assert.equal(othersFor({...net,materials:[...net.materials,mat('L','solo','M1','answer',{text:long})],articles:[...net.articles.filter(a=>a.key!=='solo'),art('solo','独一篇',['M1','M2'])]},'me','M1',20).rows.find(r=>r.key==='solo').text,long);
});
test('a question with only this source is not expandable; unknown question gives null',()=>{
 assert.equal(othersFor(net,'solo','M2').total,1); // b is the other one
 assert.equal(othersFor(net,'b','M2').total,1);
 const alone=othersFor({...net,articles:[art('me','我这篇',['M1'])]},'me','M1');assert.equal(alone.total,0);assert.deepEqual(alone.rows,[]);assert.equal(alone.rest,0);
 assert.equal(othersFor(net,'me','M9'),null);assert.equal(othersFor(null,'me','M1'),null);
});
test('a 反例 or a 解法 is used for the sentence only when the source has nothing better; alternative and reversal are never part of it',()=>{
 const n2={...net,materials:[mat('k','a','M1','answer',{text:'回答',alternative:'竞争解释',reversal:'反转条件'}),...net.materials.filter(m=>m.article!=='a')]};
 const row=othersFor(n2,'me','M1').rows.find(r=>r.key==='a');
 assert.equal(row.text,'回答');assert.ok(!('alternative' in row)&&!('reversal' in row));
});
test('one shared component serves both places; it opens sources in the Reader and the question in the 网; no fetch',()=>{
 const comp=read('net-others.jsx');
 assert.match(read('reader-viz.jsx'),/<NetOthers /);assert.match(read('net-strip.jsx'),/<NetOthers /);
 assert.match(comp,/在网里看这个问题 →/);assert.match(comp,/onOpenSource\?\.\(r\.key\)/);assert.match(comp,/onNet\(shown\.mid\)/);assert.doesNotMatch(comp,/fetch\(/);
 assert.doesNotMatch(comp,/竞争解释|反转条件/);
 assert.doesNotMatch(comp,/\{(?:info|shown|q)\.mid\}/); // no question id on screen
});

test('the existing comparison disclosure names the action and has no button for a lone source',()=>{
 const s=read('net-others.jsx');assert.match(s,/n>0\s*\?<button/);assert.match(s,/比较另外 '\+n\+' 篇/);
 assert.match(s,/收起比较/);assert.match(s,/aria-expanded=\{isOpen\}/);assert.match(s,/shown.rest>0\?'还有 '/);
});
