import test from 'node:test';import assert from 'node:assert/strict';
import {rehydrateReaderResponse,savedReaderItem} from './src/library.js';
const item={_key:'s:1',_revision:'current',content:{text:'正文',sha256:'h'},evidence:[{id:'p1',quote:'q'}],transcript:{segments:[{id:'s1'}]},audio:{sha256:'a'}};
const full={revision:'historical',title:'历史标题',content:item.content,evidence:item.evidence,transcript:item.transcript};
const row=snapshot=>({item:'s:1',source_revision:'historical',analysis:{analysis_id:'a'},source_snapshot:snapshot});

test('shared Saved snapshot fields rehydrate to the same values the full response carried',()=>{
 const shared={revision:'historical',title:'历史标题',_shared_with_item:['content','evidence','transcript']};
 const out=rehydrateReaderResponse({item,saved_analyses:[row(shared)],saved_frameworks:[]});
 assert.deepEqual(out.saved_analyses[0].source_snapshot,full);
 assert.deepEqual(savedReaderItem(out.saved_analyses[0],item),savedReaderItem(row(full),item));
});
test('historical fields and unshared snapshots pass through untouched',()=>{
 const historical={...full,content:{text:'旧正文',sha256:'old'}};
 const out=rehydrateReaderResponse({item,saved_analyses:[row(historical)],saved_frameworks:[row({...historical,_shared_with_item:['evidence']})]});
 assert.equal(out.saved_analyses[0].source_snapshot,historical);
 assert.deepEqual(out.saved_frameworks[0].source_snapshot.content,{text:'旧正文',sha256:'old'});
 assert.equal(out.saved_frameworks[0].source_snapshot.revision,'historical');
});
test('a shared field without its reader item fails loudly instead of rendering empty history',()=>{
 assert.throws(()=>rehydrateReaderResponse({item:null,saved_analyses:[row({_shared_with_item:['content']})],saved_frameworks:[]}),/missing reader item/);
 assert.throws(()=>rehydrateReaderResponse({item:{_key:'s:1'},saved_analyses:[row({_shared_with_item:['content']})],saved_frameworks:[]}),/unavailable: content/);
});
