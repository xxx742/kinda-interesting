import test from 'node:test';
import assert from 'node:assert/strict';
import {POOL_WORD,WAIT_WORD,parisDay,lastDays,dayCounts,mdLabel,sourcePoints,listPoints,materialMix,materialSources,questionThumb,positionCounts} from './src/viz-data.js';

test('Paris days: an evening UTC instant that is already tomorrow in Paris counts for Paris', ()=>{
 assert.equal(parisDay('2026-12-05T23:30:00Z'),'2026-12-06');
 assert.equal(parisDay('2026-12-05T10:00:00+01:00'),'2026-12-05');
 assert.equal(parisDay(''),'');assert.equal(mdLabel('2026-12-05'),'12/5');
 const d=lastDays('2026-12-06',35);assert.equal(d.length,35);assert.equal(d[0],'2026-11-02');assert.equal(d[34],'2026-12-06');
});
test('day counts use each item\'s own published_at and ignore books / out-of-window days', ()=>{
 const days=lastDays('2026-12-06',3),items=[{kind:'article',source:{published_at:'2026-12-05T08:00:00Z'}},{kind:'episode',source:{published_at:'2026-12-05T09:00:00Z'}},{kind:'article',source:{published_at:'2026-10-01T09:00:00Z'}},{kind:'book',source:{published_at:'2026-12-05T09:00:00Z'}}];
 assert.deepEqual(dayCounts(items,days).map(b=>[b.day,b.article,b.episode]),[['2026-12-04',0,0],['2026-12-05',1,1],['2026-12-06',0,0]]);
});
const net2={questions:[{mid:'M01',name:'甲',total:5,status:'core'},{mid:'M02',name:'乙',total:3,status:'established'}],
 articles:[{key:'a',title:'A',mids:['M01','M02'],bridge:true},{key:'b',title:'B',mids:['M01'],bridge:false}],
 materials:[{uid:'1',mid:'M01',article:'a',kind:'point'},{uid:'2',mid:'M01',article:'a',kind:'answer'},{uid:'3',mid:'M01',article:'b',kind:'solution'}],
 shared:[{a:'M01',b:'M02',count:2}],relations:[],
 by_source:{a:{points:3,pool:1,mids:['M01','M02'],bridge:true},b:{points:0,pool:0,mids:['M01'],bridge:false},p:{points:2,pool:2,mids:[],bridge:false}}};
test('dots line data: filled = in the net, hollow = in the pool, short names only; none without points', ()=>{
 assert.deepEqual(sourcePoints(net2,'a'),{total:3,pool:1,inNet:2,waiting:0,names:['甲','乙'],bridge:true});
 assert.equal(sourcePoints(net2,'b'),null);assert.equal(sourcePoints(net2,'zzz'),null);
 assert.deepEqual(sourcePoints(net2,'p').names,[]);
});

const listNet=(materials,by_source={})=>({...net2,by_source,materials:materials.map(([kind,id,mid='M01'])=>({kind,id,mid,article:'a'}))});
const listInfo=(parts={})=>({total:0,inNet:0,pool:0,waiting:0,answers:0,answerQuestions:0,solutions:0,text:'',...parts});

test('list row counts each attached point on a point-only question and retains pool points', ()=>{
 const d=listNet([['point','p1'],['point','p2']],{a:{points:3,pool:1}});
 assert.deepEqual(listPoints(d,'a'),listInfo({total:3,inNet:2,pool:1,text:'3 个点 · 挂在「甲」 · 1 个在池里'}));
});

test('list row counts distinct answer materials and distinct questions independently of by_source.answers', ()=>{
 const d=listNet([['answer','a1'],['answer','a2'],['answer','a3','M02']]);
 assert.deepEqual(listPoints(d,'a'),listInfo({answers:3,answerQuestions:2,text:'3 条回答，涉及 2 个问题 · 挂在「甲」「乙」'}));
});

test('弃本读专：a blue answer dot replaces the green dot, while all 17 points count', ()=>{
 const d=listNet([
  ['point','p1'],...Array.from({length:5},(_,i)=>['point','other'+i,'M02']),
  ['answer','a1'],['answer','a2','M03'],['solution','s1','M03'],
 ],{a:{points:17,pool:11,in_net:6,waiting:0,mids:['M01','M02','M03']}});
 d.questions=[...d.questions,{mid:'M03',name:'丙'}];
 assert.deepEqual(listPoints(d,'a'),listInfo({total:17,inNet:6,pool:11,answers:2,answerQuestions:2,solutions:1,
  text:'17 个点 · 2 条回答，涉及 2 个问题 · 1 个解法 · 挂在「甲」「乙」 等 3 个问题 · 11 个在池里'}));
 assert.equal(listPoints(d,'a').total,sourcePoints(d,'a').total);
});

test('solution-only rows have their own count', ()=>{
 assert.deepEqual(listPoints(listNet([['solution','s1']]),'a'),listInfo({solutions:1,text:'1 个解法 · 挂在「甲」'}));
});

test('list row excludes materials outside the net and frameworks, preserving pool and waiting', ()=>{
 const d=listNet([['solution','s1','missing'],['answer','a1','missing'],['framework','f1']],{a:{points:3,pool:2,waiting:1,mids:['M01'],answers:3}});
 assert.deepEqual(listPoints(d,'a'),listInfo({total:3,pool:2,waiting:1,text:'3 个点 · 2 个在池里 · 1 个等着挂进网'}));
 assert.equal(listPoints(listNet([['framework','f1']],{a:{answers:1,mids:['M01']}}),'a'),null);
 assert.equal(listPoints(d,'unknown'),null);
});

test('the list keeps legacy solutions and questions but only counts displayed Reader points', ()=>{
 const d=listNet([['point','p1'],['point','p1'],['point','p1','M02'],['solution','s1'],['solution','s1','M02']]);
 assert.deepEqual(listPoints(d,'a'),listInfo({total:0,inNet:0,solutions:1,text:'1 个解法 · 挂在「甲」「乙」'}));
});
test('材料构成 and 来自 N 篇: one square per material, articles by material count', ()=>{
 assert.deepEqual(materialMix(net2,'M01').map(k=>[k.kind,k.n]),[['point',1],['answer',1],['solution',1]]);
 const s=materialSources(net2,'M01');assert.equal(s[0].key,'a');assert.equal(s[0].bridge,true);assert.equal(s[0].mats.length,2);assert.equal(s[1].key,'b');
});
test('library position bar counts the same classes the filter uses', ()=>{
 const items=[{_key:'a'},{_key:'b'},{_key:'p'},{_key:'none'}];
 assert.deepEqual(positionCounts(items,net2),{bridge:1,linked:1,pool:1,inNet:2,withPoints:3,rest:1});
});
test('rail thumbnail: questions only, no article nodes', ()=>{
 const m=questionThumb({...net2,questions:net2.questions.map(q=>({...q,mids:[]}))});
 assert.deepEqual(m.nodes.map(n=>n.mid).sort(),['M01','M02']);assert.equal(m.shared.length,1);
});

// 12-06 r4: a point that has a card but was never attached is WAITING, not in the net (最大饺子店: header said 3 在网里, list 都在池里, rail 池里也没有).
const w3={questions:[],by_source:{
 dumpling:{points:3,pool:0,in_net:0,waiting:3,pool_sids:[],mids:[],bridge:false},
 mixed:{points:5,pool:1,in_net:2,waiting:2,pool_sids:['m-1'],mids:['M01'],bridge:false},
 pooled:{points:2,pool:2,in_net:0,waiting:0,pool_sids:['p-1','p-2'],mids:[],bridge:false}}};
test('three point states agree: in_net / pool / waiting come from the server, never points − pool', ()=>{
 const d=sourcePoints(w3,'dumpling');assert.deepEqual([d.total,d.inNet,d.pool,d.waiting],[3,0,0,3]);
 assert.equal(listPoints(w3,'dumpling').text,'3 个点 · 3 个等着挂进网');
 assert.equal(listPoints(w3,'mixed').text,'5 个点 · 1 个在池里 · 2 个等着挂进网');
 assert.equal(listPoints(w3,'pooled').text,'2 个点 · 2 个在池里');
 assert.equal(POOL_WORD,'在池里（还没连上问题）');assert.equal(WAIT_WORD,'等着挂进网');
 // an older server without in_net keeps the old arithmetic
 assert.equal(sourcePoints({questions:[],by_source:{a:{points:3,pool:1,mids:[],bridge:false}}},'a').inNet,2);
});
import fs from 'node:fs';
test('PointsLine renders all dots without MAX_LIST_DOTS cap or +N overflow', ()=>{
 const src=fs.readFileSync(new URL('./src/viz-lists.jsx',import.meta.url),'utf8');
 assert.doesNotMatch(src,/MAX_LIST_DOTS/);
 assert.doesNotMatch(src,/\+\{hidden\}/);
});

test('two different answers to one question; the same answer attached twice is still one answer',()=>{
 const directly=listPoints(listNet([['answer','essay'],['answer','experiment']]),'a');
 assert.equal(directly.text,'2 条回答，涉及 1 个问题 · 挂在「甲」');
 const reused=listPoints(listNet([['answer','a'],['answer','a','M02']]),'a');
 assert.deepEqual([reused.answers,reused.answerQuestions],[1,2]);
 assert.match(listPoints(listNet([['answer','a']]),'a').text,/^1 条回答，涉及 1 个问题/);
});
