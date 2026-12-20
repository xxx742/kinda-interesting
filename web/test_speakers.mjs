// 12-07: transcript speaker turns. Pure helpers (src/speakers.js) + structure of the Reader wiring.
import test from 'node:test';import assert from 'node:assert/strict';import {readFileSync} from 'node:fs';
import {speakerNames,speakerSlot,sharePct,groupTurns} from './src/speakers.js';
const src=f=>readFileSync(new URL('./src/'+f,import.meta.url),'utf8');
const named=[{key:'0',name:'付宇',share:.471},{key:'1',name:'Bessie',share:.312},{key:'2',name:null,share:.216}];
test('names: inferred name, else 说话人一/二/三 by list order; share as whole percent',()=>{
 assert.deepEqual(speakerNames(named),{0:'付宇',1:'Bessie',2:'说话人三'});
 assert.deepEqual(speakerNames([{key:'a',name:null},{key:'b',name:null}]),{a:'说话人一',b:'说话人二'});
 assert.equal(sharePct(named[0]),'47%');assert.equal(speakerSlot(named,'2'),2);
});
test('groupTurns splits a paragraph into runs of the same speaker, uncertain (null) as its own turn, ids and order untouched',()=>{
 const segs=['s1','s2','s3','s4','s5','s6'].map(id=>({id,text:id}));
 const codes=['9','0','0',null,'1','1','1','2'];  // paragraph starts at segment index 1
 const t=groupTurns(segs.slice(0,5),codes,1);
 assert.deepEqual(t.map(x=>[x.key,x.segments.map(s=>s.id)]),[['0',['s1','s2']],[null,['s3']],['1',['s4','s5']]]);
 assert.deepEqual(t.flatMap(x=>x.segments.map(s=>s.id)),['s1','s2','s3','s4','s5']);
});
test('without speaker data the paragraph is one unlabelled turn',()=>{
 const segs=[{id:'a'},{id:'b'}];const t=groupTurns(segs,undefined,0);
 assert.equal(t.length,1);assert.equal(t[0].key,undefined);assert.deepEqual(t[0].segments,segs);
});
test('structure: Reader keeps segment ids (no per-paragraph 核对原始片段 button since 12-08), adds labels only when codes line up with the transcript',()=>{
 const p=src('podcast.jsx'),m=src('main.jsx'),css=src('reader-viz.css');
 assert.match(p,/id=\{'transcript-'\+s\.id\}/);assert.doesNotMatch(p,/核对原始片段/);assert.match(p,/onClick=\{\(\)=>seek\(p\.start_ms\)\}/);
 assert.match(p,/codes\?\.length===segs\.length/);assert.match(p,/className=\{sp\?'spk-turn':undefined\}/);
 assert.match(m,/<SpeakerLegend item=\{item\}\/>/);assert.doesNotMatch(m,/limitNote\(item\._speakers\)/);
 assert.doesNotMatch(css+p,/adoptedStyleSheets/);
 for(const c of ['.spk-legend','.spk-turn','.spk-label','.spk-dot.is-unsure'])assert.ok(css.includes(c),c);
});
