import test from 'node:test';import assert from 'node:assert/strict';
import {showNoteBlocks,splitShowNotes} from './src/shownotes.js';
// SYNTHETIC lines shaped like the four observed shows' publisher notes; words are placeholders.
const sv101='第一段导语。\n\n第二段导语。\n\n【主播】\n\n主持人甲，节目主持人\n\n【你将听到】\n\n小标题问题？\n\n02:25 第一个话题\n\n1:02:13 后面的话题：带冒号';
const chuhai='【本期简介】 ：\n\n导语一。\n\n导语二。\n\n【本期嘉宾】：\n\n嘉宾乙，前某公司经理\n\n【Timeline】：\n\n00:52 快问快答\n\n话题解释。\n\n🎵BGM：\n\n曲名 — 作者';
const xiaojiuguan='🎁\n\n欢迎在某平台分享你的想法，抽奖截止时间：11 月 1 日。\n\n🔗 官方地址\n\n如果显示不全，请访问官网。\n\n⏱ 时间轴\n\n04:34 某个年份\n\n08:08「一句引语」';
const zhang='嘉宾介绍一段。\n\nOUTLINE:\n\n00:02:11 第一个话题\n\nLINKS：\n\nDISCLAIMER: 本内容不作为投资建议。';
const plain='只有一段简介，没有任何标记。\n第二行仍是正文。';

test('labels and timestamps are recognised the same way for every show',()=>{
 assert.deepEqual(showNoteBlocks(sv101).filter(b=>b.type==='heading').map(b=>b.text),['【主播】','【你将听到】']);
 assert.deepEqual(showNoteBlocks(chuhai).filter(b=>b.type==='heading').map(b=>b.text),['【本期简介】 ：','【本期嘉宾】：','【Timeline】：','🎵BGM：']);
 assert.deepEqual(showNoteBlocks(xiaojiuguan).filter(b=>b.type==='heading').map(b=>b.text),['🔗 官方地址','⏱ 时间轴']);
 assert.deepEqual(showNoteBlocks(sv101).filter(b=>b.type==='time').map(b=>[b.stamp,b.text]),[['02:25','第一个话题'],['1:02:13','后面的话题：带冒号']]);
 assert.equal(showNoteBlocks(xiaojiuguan)[0].type,'paragraph','a lone emoji is text, not a label');
 assert.deepEqual(showNoteBlocks(zhang).map(b=>b.type),['paragraph','heading','time','heading','paragraph'],'a label with text after the colon stays prose');
});

test('publisher words and order survive; nothing is added',()=>{
 for(const text of [sv101,chuhai,xiaojiuguan,zhang,plain]){
  const {intro,notes}=splitShowNotes(text);
  const back=[...intro,...notes].map(b=>b.type==='time'?b.stamp+' '+b.text:b.text);
  assert.deepEqual(back,text.split('\n').map(l=>l.trim()).filter(Boolean));
 }
});

test('the notes start at the first label after prose, including when the text opens with a label',()=>{
 assert.equal(splitShowNotes(sv101).notes[0].text,'【主播】');
 assert.equal(splitShowNotes(chuhai).intro[0].text,'【本期简介】 ：');assert.equal(splitShowNotes(chuhai).notes[0].text,'【本期嘉宾】：');
 assert.equal(splitShowNotes(xiaojiuguan).notes[0].text,'🔗 官方地址');
 assert.deepEqual(splitShowNotes(plain).notes,[]);
 assert.equal(showNoteBlocks('【这是一个很长的方括号句子，里面其实是一整句正文内容而不是标签】').at(0).type,'paragraph');
});
