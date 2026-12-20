// 12-11 (user): history-nav — one place made of parts; push on change, replace on first write / after a restore / within the coalesce window.
import test from 'node:test';import assert from 'node:assert/strict';
import {createHistoryNav} from './src/history-nav.js';
function fake(initial=null){
 const stack=[{state:initial}],w={i:0,ls:{},calls:[],location:{href:'http://x/'},addEventListener(t,f){w.ls[t]=f}};
 w.history={get state(){return stack[w.i].state},pushState(s){w.calls.push('push');stack.splice(w.i+1);stack.push({state:s});w.i++},replaceState(s){w.calls.push('replace');stack[w.i]={state:s}}};
 w.back=()=>{w.i--;w.ls.popstate({state:stack[w.i].state})};w.fwd=()=>{w.i++;w.ls.popstate({state:stack[w.i].state})};w.stack=stack;return w;
}
const mk=(w,t)=>createHistoryNav({win:w,now:()=>t.v,settleMs:400,coalesceMs:250});
test('first write replaces, later changes push, equal values do nothing',()=>{
 const w=fake(),t={v:0},h=mk(w,t);
 assert.ok(h.record('app',{nav:'a'}));t.v=1000;assert.ok(h.record('app',{nav:'b'}));t.v=2000;assert.ok(!h.record('app',{nav:'b'}));assert.ok(h.record('net',{selected:'q:1'}));
 assert.deepEqual(w.calls,['replace','push','push']);assert.deepEqual(w.history.state.pi,{app:{nav:'b'},net:{selected:'q:1'}});
});
test('Back / Forward restore the place; records right after a restore replace and keep the forward history',()=>{
 const w=fake(),t={v:0},h=mk(w,t),seen=[];h.onRestore(p=>seen.push(p));
 h.record('app',{nav:'a'});t.v=1000;h.record('app',{nav:'b'});t.v=2000;h.record('net',{selected:'q:1'});
 t.v=3000;w.back();assert.deepEqual(seen.at(-1),{app:{nav:'b'}});assert.deepEqual(h.place(),{app:{nav:'b'}});
 t.v=3100;h.record('net',{selected:'q:1'});assert.equal(w.calls.at(-1),'replace');assert.equal(w.stack.length,3);
 t.v=3600;w.fwd();assert.deepEqual(seen.at(-1).net,{selected:'q:1'});
 t.v=5000;w.back();t.v=6000;h.record('net',{selected:'q:2'});assert.equal(w.calls.at(-1),'push');assert.equal(w.stack.length,3);
});
test('a follow-up within the coalesce window replaces; stage changes memory only; fresh load restores state.pi',()=>{
 const w=fake(),t={v:0},h=mk(w,t);h.record('app',{nav:'a'});t.v=1000;h.record('app',{nav:'b',sel:null});t.v=1100;h.record('app',{nav:'b',sel:'k'});
 assert.deepEqual(w.calls,['replace','push','replace']);const n=w.calls.length;h.stage('net',{selected:'q:9'});assert.equal(w.calls.length,n);assert.deepEqual(h.place().net,{selected:'q:9'});
 const h2=createHistoryNav({win:fake({pi:{app:{nav:'z'}}}),now:()=>0});assert.deepEqual(h2.place(),{app:{nav:'z'}});
});
