// Focused component behavior without browser/screen automation or new dependencies.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
import {transform} from 'esbuild';
import * as library from './src/library.js';
const source=fs.readFileSync(new URL('./src/book.jsx',import.meta.url),'utf8');
const {code}=await transform(source,{loader:'jsx',format:'cjs'});
const states=[],effects=[];let cursor=0,mount=true;
const React={createElement:(type,props,...children)=>({type,props:props||{},children}),useState(initial){const i=cursor++;if(!(i in states))states[i]=initial;return[states[i],v=>{states[i]=typeof v==='function'?v(states[i]):v}]},useEffect(fn){if(mount)effects.push(fn)}};
let connected=false,refreshes=0,opened;
const book={title:'TEST_ONLY public book',authors:['Test author'],edition_sha256:'test-edition',rights:['Public domain'],issues:[],spine:[],chapters:[{chapter_id:'c1',item:'book:c1',title:'CHAPTER I',order:0,paragraphs:1}],toc:[{label:'CHAPTER I',depth:1,chapter_id:'c1',position:0}]};
const context={module:{exports:{}},require:name=>name==='react'?React:library,fetch:async()=>{if(!connected)throw new TypeError('Failed to fetch');return{ok:true,json:async()=>({books:[book]})}},Error,TypeError,requestAnimationFrame:fn=>fn(),document:{getElementById:()=>null}};
vm.runInNewContext(code,context);
function render(){cursor=0;const tree=context.module.exports.BookMap({csrf:'test',onOpen:(...args)=>{opened=args},onImported:async()=>{refreshes++}});mount=false;return tree}
const text=x=>typeof x==='string'?x:Array.isArray(x)?x.map(text).join(' '):x&&typeof x==='object'?text(x.children):'';
const nodes=x=>Array.isArray(x)?x.flatMap(nodes):x&&typeof x==='object'?[x,...nodes(x.children)]:[];
const flush=()=>new Promise(resolve=>setImmediate(resolve));
let tree=render();assert.match(text(tree),/Loading imported books/);effects.forEach(fn=>fn());await flush();tree=render();assert.match(text(tree),/无法连接有点意思/);
connected=true;await nodes(tree).find(n=>n.type==='button'&&text(n)==='Retry connection').props.onClick();tree=render();
assert.equal(refreshes,1);assert.doesNotMatch(text(tree),/Cannot connect/);{const all=nodes(tree),title=all.findIndex(n=>text(n)===book.title),importer=all.findIndex(n=>n.type?.name==='BookImport');assert.ok(title>=0&&importer>title)}
nodes(tree).find(n=>n.type==='button'&&text(n)==='Open book overview').props.onClick();tree=render();
const chapter=nodes(tree).find(n=>n.type==='button'&&text(n)==='CHAPTER I');assert.equal(chapter.props.disabled,false);chapter.props.onClick();assert.equal(opened[0],'book:c1');
cursor=0;states.length=0;mount=false;
{const importer=context.module.exports.BookImport({csrf:'test'});const intake=nodes(importer).find(n=>n.type==='details'&&n.props.className==='book-intake');assert.equal(intake.props.open,undefined,'Import stays collapsed');assert.match(text(intake),/只存在本机，需无 DRM；PDF 需带目录书签。导入后自动生成一次全书骨架（1 次模型调用）。/);const input=nodes(importer).find(n=>n.props.type==='file');assert.equal(input.props.disabled,true,'No import without explicit legal acknowledgment');}
cursor=0;states.length=0;mount=false;
const item={title:'TEST_ONLY public book — CHAPTER I',_key:'book:c1',_revision:'source1',book:{chapter_title:'CHAPTER I',edition_sha256:'edition1'},content:{text:'TEST_ONLY quote'},evidence:[{id:'p1',locator:{start:0,end:15,href:'chapter.xhtml',text_sha256:'hash'}}]};
const chapterTree=context.module.exports.BookChapter({item,csrf:'test'});assert.match(text(chapterTree),/TEST_ONLY quote/);assert.doesNotMatch(text(chapterTree),/Source location and citation|Verify citation|Safe text edition/);  // reading text only; technical details are not shown
assert.equal(library.libraryVisible({_discovery_hidden:true,kind:'book',_library_visible:true}),true);assert.equal(library.libraryVisible({_discovery_hidden:true,kind:'episode'}),false);
assert.equal(library.bookAuxiliary({title:'THE FULL PROJECT GUTENBERG LICENSE'}),true);
assert.equal(library.bookReadingChapters({chapters:[{title:'CHAPTER I'},{title:'THE FULL PROJECT GUTENBERG LICENSE'}]}).length,1);
console.log('PASS Books: service failure/retry, existing book first, chapter opening, secondary import, legal guard, English citation controls');
