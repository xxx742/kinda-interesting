// 12-07 r4: 最近发布 orders by max(published_at, imported_at); the row still shows the real publication date.
import test from 'node:test';import assert from 'node:assert/strict';
import {recentFirst,effectiveTime} from './src/library.js';
const it=(key,published_at,imported_at)=>({_key:key,source:{published_at,...(imported_at?{imported_at}:{})}});
test('an item imported by hand sorts by its import time, others by publication time',()=>{
 const rows=[it('b','2026-12-06T10:00:00Z'),it('old','2020-01-01T00:00:00Z','2026-12-07T09:00:00Z'),it('a','2026-12-05T10:00:00Z')].sort(recentFirst);
 assert.deepEqual(rows.map(r=>r._key),['old','b','a']);
 assert.equal(effectiveTime(it('x','2026-12-06T10:00:00Z','2026-12-01T00:00:00Z')),Date.parse('2026-12-06T10:00:00Z'),'an older import never lowers the time');
 assert.equal(effectiveTime({source:{}}),-Infinity);
});
