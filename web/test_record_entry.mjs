import test from 'node:test';import assert from 'node:assert/strict';
import {recordEntryState} from './src/record-entry.js';
test('an episode needs an adopted transcript; books offer nothing; articles are ready',()=>{
 assert.equal(recordEntryState({kind:'episode'},false),'blocked');
 assert.equal(recordEntryState({kind:'episode'},true),'ready');
 assert.equal(recordEntryState({kind:'article'},false),'ready');
 assert.equal(recordEntryState({kind:'book'},true),'hidden');
 assert.equal(recordEntryState(null,true),'hidden');
});
import {recordModelChoice} from './src/record-entry.js';
test('the record call uses the selected Deep route',()=>{
 for(const m of ['luna56','luna','sol61','hydrogen','deepseek','api'])assert.equal(recordModelChoice(m),m);
 assert.equal(recordModelChoice(undefined),'sol61');
});
import {movesCount} from './src/record-entry.js';
test('movesCount counts the moves tied to a question and ignores moves without one',()=>{
 const rec={moves:[{qid:'S2'},{qid:null},{qid:'A1'},{qid:'S2'}]};
 assert.equal(movesCount(rec,'S2'),2);assert.equal(movesCount(rec,'S1'),0);assert.equal(movesCount(rec,null),0);assert.equal(movesCount({},'S1'),0);assert.equal(movesCount(null,'S1'),0);
});
import {solutionsFor,solutionsBySection,solutionName} from './src/record-entry.js';
test('R1j: a question leads to the cards that rest on it, keeping each card index; sections list the cards they argue',()=>{
 const rec={solutions:[{qid:'A1',sections:['R3','R6'],solution:'别把一次选择当成押注一生。'},{qid:null,sections:['R6']},{qid:'A1',sections:['R2']}]};
 assert.deepEqual(solutionsFor(rec,'A1').map(s=>s.index),[0,2]);assert.deepEqual(solutionsFor(rec,null),[]);assert.deepEqual(solutionsFor({},'A1'),[]);
 const by=solutionsBySection(rec);assert.deepEqual(by.R6.map(s=>s.index),[0,1]);assert.deepEqual(by.R2.map(s=>s.index),[2]);assert.deepEqual(solutionsBySection(null),{});
 assert.equal(solutionName(rec.solutions[0]),'别把一次选择当成押注一生');
});
