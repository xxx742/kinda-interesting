import assert from 'node:assert/strict';
import test from 'node:test';
import {evidenceIndex,evidencePage} from './src/evidence.js';

test('long transcript search reaches late evidence while page renders at most twenty rows',()=>{
 const segments=Array.from({length:2500},(_,i)=>({id:`s${i}`,start_ms:i*2000,end_ms:i*2000+2000,text:i===2300?'Late episode: evaluate actual decisions':'Common transcript passage '+i}));
 const item={content:{text:''},transcript:{segments},evidence:segments.map(s=>({id:'e-'+s.id,kind:'audio',locator:{segment_id:s.id,start_ms:s.start_ms,end_ms:s.end_ms}})),candidates:[{id:'producer',text:'Opening fragment'}]};
 const index=evidenceIndex(item);const first=evidencePage(index,'',0);
 assert.equal(first.choices.length,20);assert.equal(first.total,2500);assert.equal(first.pages,125);
 const found=evidencePage(index,'actual decisions');assert.equal(found.total,1);assert.equal(found.choices[0].id,'e-s2300');
 const timestamp=evidencePage(index,'76:40');assert.ok(timestamp.choices.some(e=>e.id==='e-s2300'));
 assert.equal(evidencePage(index,'',999).page,124);
 // Keeping IDs rather than visible row positions preserves a selection after searching/paging.
 const selected=new Set([found.choices[0].id]);assert.equal(index.filter(e=>selected.has(e.id))[0].text,segments[2300].text);
 assert.deepEqual(item.candidates,[{id:'producer',text:'Opening fragment'}]);
});

test('article evidence uses codepoints and supports keyword filtering',()=>{
 const item={content:{text:'标题😀后续文本'},evidence:[{id:'later',kind:'text',locator:{start:2,end:5}}]};
 const result=evidencePage(evidenceIndex(item),'😀后');assert.equal(result.total,1);assert.equal(result.choices[0].text,'😀后续');
 assert.equal(evidencePage(evidenceIndex(item),'missing').total,0);
});

test('transcript text evidence keeps timestamp navigation and does not promote legacy coverage',async()=>{
 const {transcriptStatus,evidenceFor}=await import('./src/evidence.js');
 const evidence={id:'asr1',kind:'text',locator:{segment_id:'s1',start:0,end:4,start_ms:1200,end_ms:2400}};
 const item={content:{text:'真实转录'},evidence:[evidence],transcript:{coverage:'FULL_VERIFIED',segments:[{id:'s1',text:'真实转录',start_ms:1200,end_ms:2400}]}};
 assert.equal(transcriptStatus(item).state,'incomplete');
 assert.equal(transcriptStatus({...item,_transcript_status:{valid:true}}).state,'full');
 assert.equal(transcriptStatus({kind:'episode'}).state,'description');
 assert.equal(evidenceIndex(item)[0].label,'00:01–00:02');
 assert.equal(evidenceFor(item,'asr1').locator.segment_id,'s1');
 assert.equal(evidencePage(evidenceIndex(item),'真实转录').total,1);
});
