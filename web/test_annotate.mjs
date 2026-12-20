// R1 U-2: quotes are found across text nodes ignoring spacing; notes stack without overlap; books offer no quotes.
import test from 'node:test';import assert from 'node:assert/strict';
import {locateSpans,stackNotes,noteQuestions,quotesInOriginal,hasShowNotesQuotes} from './src/annotate.js';

test('a quote is found inside one node and across segment nodes, ignoring spaces',()=>{
 assert.deepEqual(locateSpans(['前文。极少数人的起薪越来越高。后文'],'极少数人的起薪越来越高。'),[[0,3,15]]);
 const segs=['其实是房地产下行的这个力量的话','我们觉得那个力量','正在走到我们的身后'];
 assert.deepEqual(locateSpans(segs,'力量的话 我们觉得那个力量 正在'),[[0,11,15],[1,0,8],[2,0,2]]);
});
test('a missing or empty quote gives null, never a guess',()=>{
 assert.equal(locateSpans(['abc'],'abd'),null);
 assert.equal(locateSpans(['abc'],'   '),null);
});
test('notes keep their order and never overlap',()=>{
 const out=stackNotes([{qid:'a',top:100,height:80},{qid:'b',top:120,height:40},{qid:'c',top:400,height:10}],12);
 assert.deepEqual(out.map(n=>n.top),[100,192,400]);
});
test('book records quote AI chapter analyses, so they offer no quotes to the original',()=>{
 const atlas={questions:{Q1:{text:'大'},S1:{text:'小'}}};
 const ladder=k=>({quote_kind:k,up:[{qid:'Q1',why:'w',answer:{quote:{paragraph_id:'P1',quote:'原话'}}}],down:[{qid:'S1',kind:'决定因素',answer:{quote:{paragraph_id:'P2',quote:'另一句'}}}]});
 const art=noteQuestions(atlas,ladder('原文'));
 assert.deepEqual(art.map(r=>[r.qid,r.role,r.kind,r.quote]),[['Q1','up','大问题','原话'],['S1','down','决定因素','另一句']]);
 assert.ok(quotesInOriginal(ladder('机器转录（未经听校）')));
 assert.ok(!quotesInOriginal(ladder('章节分析（AI 解读，不是原书文字）')));
 assert.deepEqual(noteQuestions(atlas,ladder('章节分析（AI 解读，不是原书文字）')).map(r=>r.quote),['','']);
});

import {notesBySection,firstSentence} from './src/annotate.js';
test('Deep Dive notes pair each question with the first reconstruction section its answer names, never by text',()=>{
 const record={sections:[{id:'R1'},{id:'R2'},{id:'R3'}],
  up:[{qid:'Q5',answer:{text:'第一句。第二句。',sections:['R3','R2']}}],
  down:[{qid:'S1',kind:'决定因素',answer:{text:'只有一句',sections:['R1']}},{qid:'S2',kind:'竞争解释',answer:{text:'x',sections:['R9']}}]};
 const rows=notesBySection(record,{Q5:{text:'大'},S1:{text:'小'}});
 assert.deepEqual(rows.map(r=>[r.qid,r.section,r.also]),[['S1','R1',[]],['Q5','R2',['R3']],['S2',null,[]]]);
 assert.equal(firstSentence('第一句。第二句。'),'第一句。');
 assert.equal(firstSentence('他说“好。”然后走了。'),'他说“好。”然后走了。');
});
test('the show notes carry their own verbatim quotes, never the transcript quote',()=>{
 const atlas={questions:{Q1:{text:'大'},S1:{text:'小'}}};
 const ladder={quote_kind:'机器转录（未经听校）',up:[{qid:'Q1',answer:{quote:{quote:'转录原话'}},shownotes_quote:'简介里的一句'}],down:[{qid:'S1',kind:'决定因素',answer:{quote:{quote:'另一句'}}}]};
 assert.deepEqual(noteQuestions(atlas,ladder,true).map(r=>r.quote),['简介里的一句','']);
 assert.deepEqual(noteQuestions(atlas,ladder).map(r=>r.quote),['转录原话','另一句']);
 assert.equal(hasShowNotesQuotes(ladder),true);assert.equal(hasShowNotesQuotes({up:[],down:[{shownotes_quote:''}]}),false);
});
