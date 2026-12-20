import test from 'node:test';
import assert from 'node:assert/strict';
import {shortTitle,progressNote,weekLabel,defaultMid,findMechanism,bandCards,capValue,quoteLabel,pickLine,DEEP_PARTS,DEEP_LABEL,bandGrew,bandShown,bandCaption,bandWaitNote,bandSegments,bandQuiet,bandOpenGroup,bandToggleGroup,bandNewQuestions,bandAttachedGroups,BRIEF_TAB_LABEL,BAND_TITLE} from './src/youdianyisi.js';

test('shortTitle follows the backend rule', ()=>{
 assert.equal(shortTitle('栏目｜为什么会这样：一个长故事'),'栏目');  // fallback cuts at the first separator, as before; the server sends source-aware short titles
 assert.equal(shortTitle('一二三四五六七八九十一二三四五六七八'),'一二三四五六七八九十一二三四五…');
 assert.equal(shortTitle(''),'');
});
test('progress note names the running step and a failure without retry', ()=>{
 assert.equal(progressNote({state:'IDLE'}),'');
 assert.match(progressNote({state:'RUNNING',step:'deep'}),/2\/3/);
 assert.match(progressNote({state:'FAILED',failed_step:'vcheck',error:'x'}),/核验.*不会自动重试/);
 assert.equal(progressNote({state:'DONE'}),'');
});
test('week label only when positive; default question is the first qualified', ()=>{
 assert.equal(weekLabel(0),'');assert.equal(weekLabel(2),'本周 +2');
 const net={qualified:[{mid:'M04'}],growing:[{mid:'M09'}]};
 assert.equal(defaultMid(net),'M04');assert.equal(defaultMid({qualified:[],growing:[{mid:'M09'}]}),'M09');assert.equal(defaultMid(null),null);
 assert.equal(findMechanism(net,'M09').mid,'M09');assert.equal(findMechanism(net,'x'),null);
});
test('band shows at most 3 complete cards and hides when none', ()=>{
 const c=i=>({this_source:'s'+i,quote:'q',title:'t'});
 assert.equal(bandCards([c(1),c(2),c(3),c(4)]).length,3);
 assert.equal(bandCards([{this_source:'',quote:'q',title:'t'}]).length,0);
 assert.equal(bandCards(null).length,0);
 assert.equal(quoteLabel('episode'),'转录（机器）');assert.equal(quoteLabel('article'),'原文');
 assert.equal(pickLine({points:[{this_source:'一句'}]}),'一句');assert.equal(pickLine(null),'');
});
test('cap input accepts only whole numbers; deep parts are the four labelled ones', ()=>{
 assert.equal(capValue(' 150000 '),150000);assert.equal(capValue('-1'),null);assert.equal(capValue('1.5'),null);assert.equal(capValue(''),null);
 assert.deepEqual(DEEP_PARTS.map(p=>DEEP_LABEL[p]),['条件对照','分歧','回答到哪一步','还缺什么']);
});

const R=(pid,dest,mid)=>({pid,text:'点 '+pid,key:'k'+pid,title:'T'+pid,dest,...(mid?{mid,question_name:'名'+mid}:{})});
const B=(c,x={})=>({available:true,enabled:true,counts:{new_points:3,new_questions:1,attached:0,pool:2,...c},new_list:[R('a','new','m1'),R('b','pool'),R('c','pool')],attached_groups:[],pool_list:[R('b','pool'),R('c','pool')],
 waiting:{points:5,articles:2,reason:'cap'},new_question:{mid:'m1',name:'名m1',question:'问题？',dots:[{pid:'a',new:true},{pid:'x',new:false},{pid:'y',new:false}]},...x});
test('今日 card wording: tabs in Chinese, caption, wait note with its reason', ()=>{
 assert.equal(BAND_TITLE,'网今天长了什么');
 assert.deepEqual(BRIEF_TAB_LABEL,{picks:'精选',recent:'最近发布'});
 assert.deepEqual(bandCaption(B()),{lead:'网今天长了什么',rest:' · +3 新点 · 1 新问题'});
 assert.equal(bandWaitNote(B()),'另有 5 个新点（来自 2 篇）这次没挂进网：今天剩下的模型额度不够做下一步挂网，下次更新时接着挂。');
 assert.equal(bandWaitNote(B({}, {waiting:{points:5,articles:2,reason:'cap_exhausted'}})),'另有 5 个新点（来自 2 篇）这次没挂进网：今天的模型额度用完了，下次更新时接着挂。');
 assert.equal(bandWaitNote(B({}, {waiting:{points:5,articles:0,reason:'cap'}})),'另有 5 个新点这次没挂进网：今天剩下的模型额度不够做下一步挂网，下次更新时接着挂。');
 assert.equal(bandWaitNote(B({}, {waiting:{points:2,articles:1,reason:'pending'}})),'另有 2 个新点（来自 1 篇）这次没挂进网：上次更新没做完，下次更新时接着挂。');
 assert.equal(bandWaitNote(B({}, {waiting:{points:0,articles:0,reason:null}})),'');
 assert.equal(bandWaitNote({counts:{}}),'');
 assert.equal(bandGrew(B()),true);assert.equal(bandGrew(B({new_questions:0})),false);
});
test('今日 card is hidden without a run for today, when disabled, or without data', ()=>{
 assert.equal(bandShown(B()),true);
 assert.equal(bandShown({day:'2026-12-05',available:false,enabled:true}),false);
 assert.equal(bandShown(B({}, {enabled:false})),false);
 assert.equal(bandShown(null),false);
});
test('去向条: one segment per destination in fixed order, counts from the points, waiting last; nothing grew = quiet caption and no bar', ()=>{
 const segs=bandSegments(B());
 assert.deepEqual(segs.map(s=>[s.id,s.label,s.cls,s.n]),[['new','长出新问题','is-bridge',1],['attached','挂进已有问题','is-linked',0],['pool','留在池里','is-pool',2],['rest','等着挂进网','is-rest',5]]);
 const none=B({new_points:0,new_questions:0,attached:0,pool:0},{new_list:[],pool_list:[],waiting:{points:0,articles:0,reason:null},new_question:null});
 assert.equal(bandQuiet(none),true);assert.equal(bandCaption(none).lead,'网今天没有长出新东西');
 // 12-17 (user): during the Update the caption is the running line, never the (already new) Update time; afterwards 正在长 while cards/attach run.
 assert.deepEqual(bandCaption({...none,since:'2026-12-17T19:13:05Z'},true),{lead:'正在更新，新的推荐好了会自动换上',rest:'',dots:true});
 assert.equal(bandCaption({...none,growing:true,since:'2026-12-17T19:13:05Z'}).lead,'今日网正在长');assert.equal(bandQuiet(B()),false);
 assert.equal(bandQuiet(B({new_points:0,new_questions:0},{new_list:[],waiting:{points:3,articles:1,reason:'cap'}})),false);
});
test('groups: 长出新问题 opens by default, a click switches, the same click closes, an empty 新问题 does not default open', ()=>{
 assert.equal(bandOpenGroup(null,B()),'new');
 assert.equal(bandOpenGroup(bandToggleGroup('new','pool'),B()),'pool');
 assert.equal(bandOpenGroup(bandToggleGroup('new','new'),B()),'');
 assert.equal(bandOpenGroup(null,B({},{new_list:[R('b','pool')]})),null);
 const q=bandNewQuestions(B())[0];assert.equal(q.name,'名m1');assert.equal(q.today,1);assert.equal(q.before,2);assert.equal(q.points.length,1);
 const att=B({},{new_list:[R('p','attached','m9'),R('q','attached','m9')],attached_groups:[{mid:'m9',name:'名m9',pids:['p','q']}]});
 assert.deepEqual(bandAttachedGroups(att).map(g=>[g.name,g.points.length]),[['名m9',2]]);
 const text=[BAND_TITLE,bandCaption(B()).rest,bandWaitNote(B()),...bandSegments(B()).map(s=>s.label)].join(' ');
 assert.ok(!/\bM\d\d\b/.test(text)&&!/\bP\d{3}\b/.test(text));
});

test('12-11: the band caption names the latest Update (Paris) instead of the calendar day',()=>{
 const b={available:true,enabled:true,counts:{new_points:0,new_questions:0},new_list:[],since:'2026-12-10T23:17:02+00:00'};
 assert.deepEqual(bandCaption(b),{lead:'上次更新今日没长出新东西',rest:' · 12-11 00:17'});
 const g={...b,counts:{new_points:15,new_questions:2},new_list:[{dest:'new'}]};
 assert.equal(bandCaption(g).rest,' · 12-11 00:17');
});

test('12-17: while cards/attach still run, the band says 正在长 with dots, never 没长出新东西', ()=>{
 const growing={available:true,growing:true,since:'2026-12-17T09:17:46Z',counts:{new_points:0,new_questions:0},new_list:[]};
 assert.deepEqual(bandCaption(growing),{lead:'今日网正在长',rest:'',dots:true});
 assert.equal(bandCaption({...growing,growing:false}).lead,'上次更新今日没长出新东西');
});
