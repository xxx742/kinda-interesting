import test from 'node:test';import assert from 'node:assert/strict';
import {withoutReference,reconcileReference,shouldRestoreSession,autoSelectAllowed,autoSelectTarget} from './src/navigation.js';
const chapter='?pi_item=book%3Ab1&pi_node=chapter%3Ab1&pi_source_revision=r1&pi_node_version=v1';
test('legacy absolute bookmarks and relative references keep the same target',()=>{
 const legacy=new URL('http://127.0.0.1:4381/'+chapter);
 const portable=new URL('/'+chapter,'http://127.0.0.1:4481');
 assert.equal(legacy.search,portable.search);
 assert.equal(shouldRestoreSession(legacy.search),false);
});

const library={nav:'All Articles',collection:'frameworks',libraryCollection:'articles',query:'',matches:[{_key:'a1'}],bookMaps:[{edition_sha256:'e1'}]};
const allowed=(search,extra={})=>autoSelectAllowed({loaded:true,nav:'All Articles',hasSelection:null,activeBook:null,readerClosed:false,search,...extra});

test('in-app Book reference is removed when the user switches Library collection (P0-1)',()=>{
 const kept=reconcileReference(chapter,{key:'book:b1'},false);assert.equal(kept.search,chapter);
 const next=reconcileReference(kept.search,null,kept.hold);
 assert.deepEqual(next,{search:'',hold:false});
 assert.equal(allowed(next.search),true);
 assert.deepEqual(autoSelectTarget(library),{kind:'item',value:{_key:'a1'}});
});
test('opening a different item drops the old reference even while held',()=>{
 assert.deepEqual(reconcileReference(chapter,{key:'article:x'},true),{search:'',hold:false});
});
test('Saved framework reference yields to a Saved analysis of the same source',()=>{
 const framework='?pi_item=src%3A1&pi_node=saved%3Af1&pi_source_revision=r1&pi_node_version=v1';
 assert.equal(reconcileReference(framework,{key:'src:1',frameworkId:'f1'},false).search,framework);
 assert.equal(reconcileReference(framework,{key:'src:1',frameworkId:'f2'},false).search,'');
 assert.equal(reconcileReference(framework,{key:'src:1',savedId:'a1'},false).search,'');
 assert.equal(reconcileReference(framework,{key:'src:1',methodId:'M1'},false).search,framework);
});
test('inbound reference waits while resolving and blocks auto-selection',()=>{
 const pending=reconcileReference(chapter,null,true);
 assert.deepEqual(pending,{search:chapter,hold:true});
 assert.equal(allowed(pending.search),false);
});
test('resolved reference survives reload until the selection changes',()=>{
 const resolved=reconcileReference(chapter,{key:'book:b1'},true);
 assert.deepEqual(resolved,{search:chapter,hold:false});
 assert.equal(shouldRestoreSession(resolved.search),false);
 assert.equal(reconcileReference(resolved.search,null,resolved.hold).search,'');
});
test('stale reference stays as an explicit alert until the next navigation',()=>{
 // After a failed resolution the hold is released but nothing is selected; the URL is only re-checked on navigation.
 const failed=reconcileReference(chapter,null,true);assert.equal(failed.search,chapter);
 assert.deepEqual(reconcileReference(failed.search,null,false),{search:'',hold:false});
});
test('non-reference parameters are preserved',()=>{
 assert.equal(withoutReference('?pi_settings=models&pi_item=x&pi_node=y&debug=1'),'?pi_settings=models&debug=1');
 assert.deepEqual(reconcileReference('?pi_settings=models',null,false),{search:'?pi_settings=models',hold:false});
});
test('session restore yields to direct references and Settings routes',()=>{
 assert.equal(shouldRestoreSession(''),true);
 assert.equal(shouldRestoreSession(chapter),false);
 assert.equal(shouldRestoreSession('?pi_settings=sources'),false);
});
test('auto-selection respects Settings, open selection, Books, closed Reader and missing data',()=>{
 assert.equal(allowed('',{nav:'Settings'}),false);
 assert.equal(allowed('',{hasSelection:{key:'a1'}}),false);
 assert.equal(allowed('',{activeBook:{edition_sha256:'e1'}}),false);
 assert.equal(allowed('',{readerClosed:true}),false);
 assert.equal(allowed('',{loaded:null}),false);
});
test('auto-selection target follows the visible collection',()=>{
 assert.deepEqual(autoSelectTarget({...library,libraryCollection:'books'}),{kind:'book',value:'e1'});
 assert.equal(autoSelectTarget({...library,query:'  ai '}),null);
 assert.equal(autoSelectTarget({...library,matches:[]}),null);
 assert.deepEqual(autoSelectTarget({nav:'Daily Brief',picks:[{item:{_key:'p1'}}]}),{kind:'item',value:{_key:'p1'}});
 assert.deepEqual(autoSelectTarget({nav:'Daily Brief',briefCollection:'picks',picks:[{item:{_key:'p1'}}],recent:[{_key:'r1'}]}),{kind:'item',value:{_key:'p1'}});
 assert.deepEqual(autoSelectTarget({nav:'Daily Brief',briefCollection:'recent',picks:[{item:{_key:'p1'}}],recent:[{_key:'r1'}]}),{kind:'item',value:{_key:'r1'}});
 assert.equal(autoSelectTarget({nav:'Daily Brief',briefCollection:'recent',picks:[{item:{_key:'p1'}}]}),null);
 assert.deepEqual(autoSelectTarget({nav:'My Insights',collection:'saved',saved:[{id:'s1'}]}),{kind:'saved',value:{id:'s1'}});
 assert.equal(autoSelectTarget({nav:'My Insights',collection:'confirmed',frameworks:[{id:'f1'}]}),null);
 assert.equal(autoSelectTarget({nav:'Settings'}),null);
});
