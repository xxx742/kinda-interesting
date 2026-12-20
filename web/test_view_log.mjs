import test from 'node:test';
import assert from 'node:assert/strict';
import {createViewLogger,navSurface,SURFACES} from './src/view-log.js';

test('identical consecutive entries are dropped, a different one resets', ()=>{
 const sent=[];const log=createViewLogger(e=>sent.push(e));
 assert.equal(log('today'),true);assert.equal(log('today'),false);
 assert.equal(log('card','k1','p1'),true);assert.equal(log('card','k1','p1'),false);assert.equal(log('card','k1','p2'),true);
 assert.equal(log('today'),true);
 assert.deepEqual(sent.map(e=>e.surface),['today','card','card','today']);
});
test('unknown surfaces are ignored; failures never throw', ()=>{
 const log=createViewLogger(()=>{throw new Error('x')});
 assert.equal(log('nope'),false);assert.doesNotThrow(()=>log('library'));
 const rej=createViewLogger(()=>Promise.reject(new Error('net')));assert.doesNotThrow(()=>rej('mine'));
});
test('navigation ids map to documented surfaces', ()=>{
 for(const n of ['Daily Brief','Questions','All Articles','My Insights','Settings'])assert.ok(SURFACES.includes(navSurface(n)),n);
 assert.equal(navSurface('x'),null);
});
