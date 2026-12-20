// 11-09 Reader consolidation: the Quick says what it was made from; stored engineering notes are said plainly.
import assert from 'node:assert/strict';
import {quickBasis,plainNote,screeningBoundary} from './src/library.js';

const transcribed={kind:'episode',_transcript_status:{valid:true},transcript:{coverage:'FULL_ASR_UNREVIEWED'}};
assert.equal(quickBasis(transcribed,{coverage:'DESCRIPTION_ONLY_NOT_TRANSCRIBED'}),'节目简介');
assert.equal(quickBasis({kind:'episode'},{coverage:'DESCRIPTION_ONLY_NOT_TRANSCRIBED'}),'节目简介');
assert.equal(quickBasis({kind:'article'},{coverage:'RSS_TEXT_ONLY',input_basis:{source_characters:9000,sent_characters:4000}}),'正文节选');
assert.equal(quickBasis({kind:'article'},{coverage:'RSS_TEXT_ONLY',input_basis:{source_characters:3000,sent_characters:3000}}),'正文');

assert.equal(plainNote('Preserved RSS text; original-page completeness and media not independently verified.'),'RSS 保存的正文；原网页是否完整、图片与视频是否齐全未核对。');
assert.equal(plainNote('QUICK_INSIGHT_PENDING'),null);
assert.equal(plainNote('已经是中文的说明'),'已经是中文的说明');

assert.equal(screeningBoundary('按预算抽取的文章节选。 · AI草稿与规则排序，未经事实核验；播客仅元数据。',{kind:'article'}),'按预算抽取的文章节选。');
console.log('reader basis: ok');
