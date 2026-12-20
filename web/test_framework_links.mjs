import assert from 'node:assert/strict';
import {neighbors} from './src/framework-links.js';
const data={relationships:[{id:'one',type:'COMPONENT_OF',a:{id:'component'},b:{id:'central'},binding_valid:true},{id:'two',type:'RELATED_BY_ANALOGY',a:{id:'central'},b:{id:'cross-case'},binding_valid:true}]};
assert.equal(neighbors(data,'component')[0].targetId,'central');assert.equal(neighbors(data,'component')[0].label,'所属主框架');assert.equal(neighbors(data,'central')[0].targetId,'component');assert.equal(neighbors(data,'central')[0].label,'组件');assert.equal(neighbors(data,'cross-case')[0].id,neighbors(data,'central')[1].id);assert.equal(neighbors(data,'cross-case')[0].label,'跨域类比');assert.deepEqual(neighbors(data,'unknown'),[]);console.log('forward/reverse navigation, inverse labels, one stored edge and unknown target PASS');

const {relationshipGroups}=await import('./src/framework-links.js');
const edge=(id,disposition,valid=true,qualityValid=true)=>({id,type:'RELATED_BY_ANALOGY',a:{id:'central'},b:{id},binding_valid:valid,quality:{binding_valid:qualityValid,disposition}});
const reviewed={relationships:[edge('weak','EXPLORATORY'),edge('bad','NOT_RECOMMENDED'),edge('useful','RECOMMENDED'),edge('stale','RECOMMENDED',false),edge('old-review','RECOMMENDED',true,false)]};
const groups=relationshipGroups(reviewed,'central');assert.deepEqual(groups.recommended.map(r=>r.id),['useful']);assert.deepEqual(groups.exploratory.map(r=>r.id),['old-review','weak']);assert.deepEqual(groups.notRecommended.map(r=>r.id),['bad']);assert.deepEqual(groups.unavailable.map(r=>r.id),['stale']);assert.equal(relationshipGroups({relationships:[edge('weak-only','EXPLORATORY')]},'central').recommended.length,0);assert.equal(neighbors(reviewed,'useful')[0].targetId,'central');assert.equal(neighbors(reviewed,'central')[0].id,'stale');
console.log('Quality/type separation, categorical ordering, stale evidence/review and zero recommendations PASS');

// Exact anchors cannot turn explicitly blocked semantics into a recommendation.
for (const semantic_status of ['REJECTED','AMBIGUOUS_EVIDENCE']) {
 const blocked={...edge('blocked','RECOMMENDED'),semantic_status,quality:{binding_valid:true,disposition:'RECOMMENDED'}};
 if(relationshipGroups({relationships:[blocked]},'central').recommended.length)throw Error('Semantic gate bypass');
}
{const {relationSentence}=await import('./src/framework-links.js');
 const e={type:'DEEPENS',a:{id:'m2'},b:{id:'saved'}},rows=neighbors({relationships:[e]},'saved');
 assert.equal(relationSentence(rows[0],'制度化休息'),'「制度化休息」深化本框架');
 assert.equal(relationSentence(neighbors({relationships:[e]},'m2')[0],'效率余量'),'本框架深化「效率余量」');
 assert.equal(relationSentence(rows[0],'制度化休息','效率余量'),'「制度化休息」深化「效率余量」');
 console.log('relation direction sentence names both ends from either side PASS');}
