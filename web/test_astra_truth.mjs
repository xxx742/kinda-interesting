import test from 'node:test';
import assert from 'node:assert/strict';
import {readerTarget,recordSolutionIndex} from './src/net-locate.js';
import {readingReceiptLine,pointRows} from './src/reader-viz.js';

test('record pointers open the original deep reading; a newer unrelated card is not a fallback',()=>{
 const t=readerTarget({kind:'record_solution',article:'book:x',index:1,qid:'M13',text:'原解读',record_at:'old'});
 assert.equal(t.tab,'deep');
 assert.equal(recordSolutionIndex({generated_at:'old',solutions:[{},{}]},t),1);
 assert.equal(recordSolutionIndex({generated_at:'new',solutions:[{qid:'M13',solution:'原解读'}]},t),0);
 assert.equal(recordSolutionIndex({generated_at:'new',solutions:[{qid:'M12',solution:'原解读'}]},t),-1);
});
test('a legacy total is never stated as a reading delta',()=>{
 const legacy=readingReceiptLine({state:'DONE',points:3,attached:1});
 assert.match(legacy,/旧记录未区分/);assert.doesNotMatch(legacy,/新增 3/);
 const base={state:'DONE',delta_known:true,new_points:0,reused_points:3,new_attached:0,reused_attached:1};
 assert.match(readingReceiptLine(base),/新增 0 个点、0 条连接；沿用 3 个点、1 条连接/);
 assert.match(readingReceiptLine({...base,event:'followup_refresh'}),/^后续更新/);
 const rows=pointRows({points:[{sid:'x',tier:'有意思',supported:true}]},{by_source:{a:{pool_sids:['x'],pool_stopped:{x:'exhausted'}}}},'a');
 assert.equal(rows[0].state,'exhausted');
});
