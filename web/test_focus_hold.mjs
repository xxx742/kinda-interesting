// 12-07 r4: no choice is asked of the user during or after an Update; the new 精选 replaces the old one by itself.
import test from 'node:test';import assert from 'node:assert/strict';import {readFileSync} from 'node:fs';
import {focusHold,focusStatusView,RUNNING_LINE} from './src/focus-hold.js';
const src=f=>readFileSync(new URL('./src/'+f,import.meta.url),'utf8');
const A={selection_id:'a'},B={selection_id:'b'};
test('during an Update the list keeps the previous selection, even when the new one has already been stored',()=>{
 assert.deepEqual(focusHold({shown:A,rec:null,running:true}),{show:A,holding:true},'new snapshot without a selection yet');
 assert.deepEqual(focusHold({shown:A,rec:B,running:true}),{show:A,holding:true},'selection stored but the job is still running');
});
test('the moment the job has ended the new selection is shown without any click',()=>{
 assert.deepEqual(focusHold({shown:A,rec:B,running:false}),{show:B,holding:false});
 // the transition as the client sees it: running poll, then the finishing poll
 let shown=A;const steps=[{rec:null,running:true},{rec:B,running:true},{rec:B,running:false}].map(s=>{const v=focusHold({shown,...s});shown=v.show;return v.show.selection_id});
 assert.deepEqual(steps,['a','a','b']);
});
test('first selection and unchanged selection need no hold; no previous and no new means nothing',()=>{
 assert.deepEqual(focusHold({shown:null,rec:A,running:true}),{show:A,holding:false});
 assert.deepEqual(focusHold({shown:A,rec:A,running:true}),{show:A,holding:false});
 assert.deepEqual(focusHold({shown:null,rec:null,running:false}),{show:null,holding:false});
});
const fb=(state,extra={})=>({active:true,current:true,state,generation:{allowed:true,budget:3,calls_used:1},...extra});
test('while running: no strip in the list at all (the running line is the band caption)',()=>{
 for(const state of ['PENDING','WAITING_SCREENING','RUNNING','FAILED']){
  const v=focusStatusView({fb:fb(state),running:true,hasPicks:false,hasFallback:true});
  assert.deepEqual(v,{kind:'none'});
 }
});
test('after the update the user is never asked to generate or continue; only a failed selection keeps a retry',()=>{
 for(const state of ['PENDING','WAITING_SCREENING','BUDGET_EXHAUSTED']){
  const v=focusStatusView({fb:fb(state),running:false,hasPicks:true,hasFallback:true});
  assert.equal(v.kind,'quiet');assert.ok(!v.button);assert.ok(!/生成 Focus|继续完成初筛|用现有候选/.test(v.text),v.text);
 }
 const failed=focusStatusView({fb:fb('FAILED',{generation:{allowed:true,last_error:'boom'}}),running:false,hasPicks:true,hasFallback:true});
 assert.equal(failed.kind,'retry');assert.ok(failed.button);assert.match(failed.text,/仍是上一次的精选/);
 assert.equal(focusStatusView({fb:fb('READY'),running:false,hasPicks:true}).kind,'none');
 assert.equal(focusStatusView({fb:{active:false},running:false}).kind,'none');
});
test('structure: main.jsx uses the helper, no 查看新推荐 button, the poll refetches when the running flag changes',()=>{
 const main=src('main.jsx'),jsx=src('focus-brief.jsx');
 assert.match(main,/focusHold\(\{shown:shownFocus\.current/);assert.doesNotMatch(main,/查看新推荐|setHeldFocus|onContinue/);
 assert.match(main,/const ydBusy=Boolean\(data\?\.refresh\?\.running\|\|/);assert.match(main,/\},\[ydBusy\]\)/,'the polling effect reruns (and refetches) when running flips (12-10: or the background 有点意思 step ends)');
 assert.doesNotMatch(jsx,/继续完成初筛|用现有候选生成|生成 Focus 推荐/);
});
