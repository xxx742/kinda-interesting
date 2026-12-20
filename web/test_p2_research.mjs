import test from 'node:test';import assert from 'node:assert/strict';
import {researchGraph} from './src/net-research.js';import {directory,buildGraph,questionView,stats,visibleGraph} from './src/net-model.js';import {othersFor} from './src/net-others.js';
const art=(key,w)=>({key,title:key,work_key:w,mids:['M1'],kind:'book'});
test('works keep chapter links without counting them twice',()=>{
 const d={articles:[art('ch1','w'),art('ch2','w'),art('art','a')],questions:[{mid:'M1',name:'q'}],materials:['ch1','ch2','art'].map((article,i)=>({kind:'point',article,mid:'M1',uid:i})),relations:[],shared:[]};
 assert.equal(stats(visibleGraph(buildGraph(d),{depth:'deep'})).a,2);
 assert.equal(othersFor(d,'art','M1').total,1);assert.equal(othersFor(d,'ch1','M1').total,1);assert.equal(questionView(d,buildGraph(d),'M1').articleCount,2);
});
test('research gets a separate group without mutating the production reader or edge lists',()=>{
 const d={articles:[art('raw','w')],questions:[{mid:'M1',status:'established'}],counts:{status:{established:1}},materials:[],research_candidates:[{mid:'N01',short_name:'理由',members:[{key:'raw',pid:'N01-S01',work_key:'w',quote:'原话'}]}]};
 const v=researchGraph(d);assert.equal(v.questions[1].qualified,false);assert.equal(v.questions[1].name,'理由');
 assert.equal(directory(v).at(-1).label,'研究候选');assert.equal(v.counts.articles,1);assert.equal(d.counts.status.established,1);assert.deepEqual(d.articles[0].mids,['M1']);
});
