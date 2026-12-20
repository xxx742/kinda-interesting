// 12-09: 能学到什么 prefers the full-text learn of the pick Quick, falls back to the selection learn.
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
const src=readFileSync(new URL('./src/focus-brief.jsx',import.meta.url),'utf8');
const m=/export function learnFor\(entry,item\)\{[^\n]*\}/.exec(src);
assert.ok(m,'learnFor present');
const learnFor=new Function('return '+m[0].replace('export ',''))();
assert.equal(learnFor({learn:'旧'},{_reader_quick:{status:'SUCCESS',learn:'新'}}),'新');
assert.equal(learnFor({learn:'旧'},{_reader_quick:{status:'SUCCESS'}}),'旧');
assert.equal(learnFor({learn:'旧'},{_quick_source_stale:true,_reader_quick:{status:'SUCCESS',learn:'新'}}),'旧');
assert.equal(learnFor({learn:'旧'},null),'旧');
assert.equal(learnFor({learn:'旧'},{_reader_quick:{status:'SUCCESS',learn:'',learn_rev:'r6-1219-learn'}}),'');   // r6 empty: row hidden, no fallback
assert.equal(learnFor({learn:'旧'},{_reader_quick:{status:'SUCCESS',learn:'',learn_rev:'r5-1209-learn'}}),'旧');
assert.match(src,/const learn=learnFor\(entry,item\);/);
assert.match(src,/if\(!rows\.length\)return null;/);
const mQuick=/export function isLearnFromQuick\(item\)\{[^\n]*\}/.exec(src);
assert.ok(mQuick,'isLearnFromQuick present');
const isLearnFromQuick=new Function('return '+mQuick[0].replace('export ',''))();
assert.equal(isLearnFromQuick({_reader_quick:{status:'SUCCESS',learn:'新'}}),true);
assert.equal(isLearnFromQuick({_reader_quick:{status:'SUCCESS'}}),false);
assert.equal(isLearnFromQuick({_quick_source_stale:true,_reader_quick:{status:'SUCCESS',learn:'新'}}),false);
assert.equal(isLearnFromQuick(null),false);

const mRead=/export function didFocusReadText\(entry,record=null\)\{[^\n]*\}/.exec(src);
assert.ok(mRead,'didFocusReadText present');
const EXCERPT=/^AI 只读了开头约 (\d+) 字/;
const didFocusReadText=new Function('EXCERPT','return '+mRead[0].replace('export ',''))(EXCERPT);
assert.equal(didFocusReadText({fact_flags:[]},{pool:{excerpt_chars:0}}),false);
assert.equal(didFocusReadText({fact_flags:[]},{pool:{excerpt_chars:600}}),true);
assert.equal(didFocusReadText({fact_flags:['AI 只读了开头约 600 字节选']},{pool:{excerpt_chars:0}}),false);
assert.equal(didFocusReadText({fact_flags:[]},null),false);
assert.equal(didFocusReadText({fact_flags:['AI 只读了开头约 600 字节选']},null),true);
assert.match(src,/依据标题与初筛判断，具体内容以原文为准/);
console.log('learnFor ok');
