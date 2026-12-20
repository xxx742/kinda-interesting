// 12-11 W1 · 在问题里看一篇: which text an expanded card shows, and how the open card is kept in the history place.
import test from 'node:test';import assert from 'node:assert/strict';import fs from 'node:fs';
import {glanceFor,pickView,netPlace,readNetPlace,questionPlace,netReaderReturn} from './src/net-glance.js';
import {createHistoryNav} from './src/history-nav.js';
const read=f=>fs.readFileSync(new URL('./src/'+f,import.meta.url),'utf8');

const entry={focus_links:[{relation:'ADVANCES',target:'Q1',text:'买来的能力还是交出的权力',justification:'给出了加盟商被绑定的数据。'},{relation:'OPENS',target:'NEW_LEAD',text:'一条新线索',justification:'尚无他例。'}]};
test('为何值得读: a current Today pick wins, then the stored reason, then nothing',()=>{
 const pk=pickView(entry,'能学到加盟模式如何检验。');
 const withPick=glanceFor({read:{quick:'速览。',reason:'初筛理由。'},pick:pk});
 assert.equal(withPick.why.kind,'pick');assert.equal(withPick.why.learn,'能学到加盟模式如何检验。');
 assert.deepEqual(withPick.why.links.map(l=>l.head),['推进研究问题','开启新线索']);assert.equal(withPick.why.links[0].why,'给出了加盟商被绑定的数据。');
 const reason=glanceFor({read:{quick:'速览。',reason:'初筛理由。'}});assert.deepEqual(reason.why,{kind:'reason',text:'初筛理由。'});
 assert.equal(glanceFor({read:{quick:'',reason:''}}).why,null);
});
test('速览: shown only when stored; without it the note says so (articles), books just get buttons',()=>{
 const some=glanceFor({read:{quick:'这一篇讲了什么。',reason:'理由'}});assert.equal(some.quick,'这一篇讲了什么。');assert.equal(some.noQuick,false);
 const none=glanceFor({read:{quick:'',reason:'理由'}});assert.equal(none.quick,'');assert.equal(none.noQuick,true);assert.deepEqual(none.why,{kind:'reason',text:'理由'});
 const book=glanceFor({read:{quick:'',reason:''},isBook:true});assert.equal(book.noQuick,false);assert.equal(book.why,null);assert.equal(book.ready,true);
});
test('not loaded (or a source the library does not hold): only the buttons, no claim about 速览',()=>{
 for(const read of [null,undefined])assert.deepEqual(glanceFor({read}),{ready:false,quick:'',why:null,noQuick:false});
});
test('a pick with nothing to show is not a pick',()=>{
 assert.equal(pickView({focus_links:[]},'  '),null);assert.equal(pickView(null,'x'),null);
 assert.equal(pickView({focus_links:[]},'只有一句').links.length,0);
});
test('no engineering code reaches the card text',()=>{
 const g=glanceFor({read:{quick:'',reason:'理由'},pick:pickView({focus_links:[{relation:'CHALLENGES',target:'L3',text:'研究线索名',justification:'x'}]},'学到')});
 assert.equal(g.why.links[0].head,'挑战研究线索');
 for(const l of g.why.links)assert.doesNotMatch(JSON.stringify(l),/\bL\d|Q\d|M\d{2}/);
});
test('the place keeps the open card; without one it stays {selected, tab}',()=>{
 assert.deepEqual(netPlace('q:M01','inst',null),{selected:'q:M01',tab:'inst'});
 assert.deepEqual(netPlace('q:M01','sol','u7'),{selected:'q:M01',tab:'sol',open:'u7'});
 assert.deepEqual(readNetPlace({selected:'q:M01',tab:'sol',open:'u7'}),{selected:'q:M01',tab:'sol',open:'u7'});
 assert.deepEqual(readNetPlace({selected:'q:M01',tab:'x'}),{selected:'q:M01',tab:'inst',open:null});
 assert.equal(readNetPlace(undefined),null);
});
test('toggling a card is one history step, and Back after leaving restores it open',()=>{
 const stack=[{state:null}],w={i:0,ls:{},location:{href:'http://x/'},addEventListener(t,f){w.ls[t]=f}};
 w.history={get state(){return stack[w.i].state},pushState(s){stack.splice(w.i+1);stack.push({state:s});w.i++},replaceState(s){stack[w.i]={state:s}}};
 let t=0;const h=createHistoryNav({win:w,now:()=>t,settleMs:400,coalesceMs:250}),seen=[];h.onRestore(p=>seen.push(p));
 h.record('app',{nav:'Questions'});t=1000;h.record('net',netPlace('q:M01','inst',null));
 t=2000;h.record('net',netPlace('q:M01','inst','u7'));assert.equal(stack.length,3);assert.deepEqual(w.history.state.pi.net,{selected:'q:M01',tab:'inst',open:'u7'});
 t=3000;h.record('app',{nav:'All Articles',key:'k'});assert.equal(stack.length,4);assert.equal(w.history.state.pi.net.open,'u7'); // leaving to the Reader keeps the open card in the place
 t=4000;w.i--;w.ls.popstate({state:stack[w.i].state});
 assert.deepEqual(readNetPlace(seen.at(-1).net),{selected:'q:M01',tab:'inst',open:'u7'});
 t=4100;h.record('net',netPlace('q:M01','inst','u7'));assert.equal(stack.length,4); // the effect after a restore writes the same place: nothing
 t=5000;h.record('net',netPlace('q:M01','inst',null));assert.equal(stack.length,4+0); // collapsing right after a restore replaces (settle window), never cuts forward history
});
test('wiring: only the question panel opens cards in place; the article panel keeps the direct open; nothing here starts a run',()=>{
 const panel=read('net-panel.jsx'),page=read('net-page.jsx');
 assert.match(panel,/ctx=\{xctx\}/);assert.doesNotMatch(panel.slice(panel.indexOf('export function ArticlePanel')),/xctx|exp\./);
 assert.match(page,/readKey:key=>onOpenSource\(key,'deep',\{question:destination\(key\)\}\)/);assert.match(page,/netKey:key=>goto\('a:'\+key\)/);
 assert.match(page,/netPlace\(selected,ui\.tab,ui\.open,ui\)/);
 for(const f of ['net-panel.jsx','net-page.jsx','net-glance.js','net-others.jsx','net-others.js'])assert.ok(!/method\s*:\s*['"]POST/.test(read(f)),f+' must not POST');
 assert.doesNotMatch(panel,/为何推荐/);assert.match(panel,/为何值得读/);
});

test('both Reader exits preserve the actual question, source, tab and open card; direct article search invents no question',()=>{
 const g={NODE:{'q:M02':{t:'q',o:{mid:'M02'}},'a:k':{t:'a',o:{key:'k'}}},Q:{M02:{mid:'M02',name:'第二个问题'}},ART:{k:{title:'原文',mids:['M01','M02']}}};
 const ui={tab:'inst',open:'the-answer'},origin=questionPlace(g,'q:M02',ui,'k');
 assert.deepEqual(origin,{selected:'q:M02',tab:'inst',open:'the-answer',source:'k'});
 const article=readNetPlace(netPlace('a:k','inst',null,{origin}));
 assert.deepEqual(netReaderReturn(g,'a:k',article,'k'),netReaderReturn(g,'q:M02',ui,'k'));
 assert.deepEqual(netReaderReturn(g,'q:M02',ui,'unverified-only'),{name:'第二个问题',place:{selected:'q:M02',tab:'inst',open:'the-answer'}});
 assert.deepEqual(netReaderReturn(g,'a:k',{},'k'),{name:'原文',place:{selected:'a:k',tab:'inst'}});
 assert.ok(!readNetPlace({...article,selected:'a:unrelated'}).origin);
});
