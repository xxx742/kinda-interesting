import test from 'node:test';import assert from 'node:assert/strict';
import {dropPointDuplicates} from './src/reader-viz.js';
test('a 点 that is itself the net material shows once (12-17 user)',()=>{
 const pt=[{id:'pt-3',n:12,text:'好工具不该一味追求“直接给答案”，\n而要故意增加思考的阻力。'}];
 const net=[{id:'net-a',n:12,text:'好工具不该一味追求“直接给答案”，而要故意增加思考的阻力。'},{id:'net-b',n:20,text:'另一条网里的回答'}];
 assert.deepEqual(dropPointDuplicates(net,pt).map(x=>x.id),['net-b']);
 assert.equal(dropPointDuplicates(net,[]).length,2);
});
