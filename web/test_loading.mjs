import test from 'node:test';import assert from 'node:assert/strict';
import {holdReader} from './src/navigation.js';
test('previous Reader is kept while the next one loads or the list is about to auto-select',()=>{
 assert.equal(holdReader({pendingRead:true,hasPrevious:true}),true);
 assert.equal(holdReader({awaitingSelect:true,hasPrevious:true}),true);
});
test('nothing to hold, nothing pending, or a read error: no hold',()=>{
 assert.equal(holdReader({pendingRead:true,hasPrevious:false}),false);
 assert.equal(holdReader({hasPrevious:true}),false);
 assert.equal(holdReader({pendingRead:true,hasPrevious:true,failed:true}),false);
});
