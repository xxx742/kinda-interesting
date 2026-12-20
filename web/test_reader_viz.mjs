import test from 'node:test';import assert from 'node:assert/strict';import {readFileSync} from 'node:fs';
import {pickLine,hasPoints} from './src/youdianyisi.js';
import {episodeAxis,pointParagraph,pnum,pidOf,paragraphOfQuote,pointRows,recordModel,questionNodes,totalMarks,layerSets,usableRecord,isPodcastRecord,isV5Record,sectionParas,ddNotes,solNotes,paragraphMap,timelineModel,paragraphAtMs,mmss,pageOfEvidence,bookChapterModel,stripBlocks} from './src/reader-viz.js';
test('paragraph numbers',()=>{assert.equal(pnum('P012'),12);assert.equal(pidOf(7),'P007');assert.equal(pnum(''),0);assert.equal(paragraphOfQuote(['甲 乙','丙丁'],'丙 丁'),2);assert.equal(paragraphOfQuote(['a'],'zz'),0)});
test('pointRows: in net vs pool',()=>{
 const card={points:[{sid:'s1',kind:'k',this_source:'x',paragraph_id:'P003'},{sid:'s2',this_source:'y'}]};
 const net={questions:[{mid:'m1',name:'短名'}],materials:[{kind:'point',article:'a',sid:'s1',mid:'m1'}]};
 const r=pointRows(card,net,'a');assert.equal(r[0].inNet,true);assert.deepEqual(r[0].names,['短名']);assert.equal(r[0].paragraph,3);assert.equal(r[1].inNet,false)});
test('recordModel, notes, marks, questions',()=>{
 const rec={key:'k',production:true,sections:[{id:'S1',heading:'h',paragraphs:[{text:'一句。二句。',source_paragraphs:['P002','P001']}]}],
  solutions:[{solution:'s',sections:['S1'],quotes:[{paragraph_id:'P004',quote:'q'}]}],questions:{q1:{text:'问'}},up:[{qid:'q1',answer:{text:'答。'},verified:{answers:true}}],down:[]};
 assert.ok(usableRecord(rec));assert.ok(!usableRecord({sections:[]}));
 const m=recordModel(rec);assert.equal(m.secs[0].n,1);assert.deepEqual(m.sols[0].sectionNumbers,[1]);
 const dd=ddNotes(m,5),sol=solNotes(m,5);assert.equal(dd[0].n,2);assert.equal(sol[0].n,4);
 const marks=totalMarks(layerSets([{n:2}],dd,sol));assert.equal(marks[1],'net');assert.equal(marks[0],'dd');assert.equal(marks[3],'sol');
 const q=questionNodes(rec,{records:{}},()=>[]);assert.equal(q.up[0].full,true);assert.equal(q.up[0].text,'问')});

test('episode paragraphs, timeline',()=>{
 const item={kind:'episode',transcript:{segments:[{text:'甲'},{text:'乙'},{text:'丙'}]},_paragraphs:[{id:'para-a',start_index:0,end_index:2,start_ms:0,end_ms:60000},{id:'para-b',start_index:2,end_index:3,start_ms:60000,end_ms:600000}]};
 const pm=paragraphMap(item);assert.equal(pm.total,2);assert.equal(pm.lines[0],'甲 乙');assert.equal(pm.ids[1],'para-b');assert.equal(pm.prefix,'');
 const m=recordModel({sections:[{id:'S1',heading:'h',paragraphs:[{text:'x',source_paragraphs:['P001','P002','P009']}]}],solutions:[{quotes:[{paragraph_id:'P002'}]}]});
 const t=timelineModel(item,m);assert.equal(t.dur,600000);assert.deepEqual(t.rows[0].ticks.map(x=>x.ms),[0,60000]);assert.deepEqual(t.sol.map(x=>x.n),[2]);
 assert.equal(paragraphAtMs(item._paragraphs,30000),1);assert.equal(paragraphAtMs(item._paragraphs,61000),2);assert.equal(mmss(276000),'4:36');assert.equal(mmss(3661000),'1:01:01');
 assert.equal(timelineModel({_paragraphs:[]},m),null)});
test('book chapter pages and strip',()=>{
 assert.equal(pageOfEvidence('pg024-032'),24);assert.equal(pageOfEvidence('x'),0);
 const a={sections:[{heading:'a',paragraphs:[{id:'p1',text:'t'}]},{heading:'b',paragraphs:[{id:'p2',text:'u'}]}],anchors:[{paragraph_ids:['p1'],evidence:[{id:'pg024-032'},{id:'pg026-001'}]},{paragraph_ids:['p2'],evidence:[{id:'pg030-004'}]}],methods:[{name:'m'}]};
 const m=bookChapterModel(a);assert.equal(m.p0,24);assert.equal(m.p1,30);assert.equal(m.span,7);assert.deepEqual([...m.secs[0].pages].sort(),[24,26]);assert.equal(m.secs[1].pages.size,1);
 assert.equal(bookChapterModel({sections:[{paragraphs:[]}],anchors:[]}).span,0);
 const book={chapters:[{item:'c0',title:'Title Page',auxiliary:true,order:0},{item:'c1',title:'1 Intro',order:1,paragraphs:3}]};
 const items=[{_key:'c1',content:{text:'x'.repeat(100)},_analyses:[{status:'SUCCESS',model:'m',methods:[{},{}],generated_at:'1'}]}];
 const b=stripBlocks(book,items);assert.equal(b[0].front,true);assert.equal(b[0].read,false);assert.equal(b[1].read,true);assert.equal(b[1].methods,2);assert.equal(b[1].label,'1');assert.equal(b[1].len,100)});

test('pointRows: a card point the net never saw is waiting, a pool point is in the pool (12-06 r4)',()=>{
 const card={points:[{sid:'s1',this_source:'x'},{sid:'s2',this_source:'y'},{sid:'s3',this_source:'z'}]};
 const net={questions:[{mid:'m1',name:'短名'}],materials:[{kind:'point',article:'a',sid:'s1',mid:'m1'}],by_source:{a:{points:3,pool:1,in_net:1,waiting:1,pool_sids:['s2']}}};
 assert.deepEqual(pointRows(card,net,'a').map(r=>r.state),['net','pool','wait']);
 const none={questions:[],materials:[],by_source:{a:{points:3,pool:0,in_net:0,waiting:3,pool_sids:[]}}};
 assert.deepEqual(pointRows(card,none,'a').map(r=>r.state),['wait','wait','wait']);
 // no by_source at all (old payload): outside every question reads as pool, as before
 assert.deepEqual(pointRows(card,{questions:[],materials:[]},'a').map(r=>r.state),['pool','pool','pool']);
});

test('Reader 速览 wording (12-06 r4): pool and waiting words, the question is text + a separate link, 为何推荐 in the 有意思在哪 ink',()=>{
 const rd=f=>readFileSync(new URL('./src/'+f,import.meta.url),'utf8'),viz=rd('reader-viz.jsx'),fb=rd('focus-brief.jsx'),css=rd('reader-viz.css'),shell=rd('workspace-shell.jsx');
 assert.match(viz,/实心 = 挂在网里，空心 = 在池里（还没连上问题）/);assert.doesNotMatch(viz,/<span>在池里<\/span>|pool>在池里</);
 assert.match(viz,/looseWord\(r\)/);assert.match(rd('viz-data.js'),/r\.state==='wait'\?WAIT_WORD:POOL_WORD/);assert.match(viz,/<PointsLine info=\{listPoints\(net2,itemKey\)\} reader/);assert.match(rd('viz-lists.jsx'),/is-wait/);
 assert.match(fb,/带着这个问题读透 →/);assert.doesNotMatch(fb,/className="text-button focus-link-text"/);assert.match(fb,/className="vz-link rv-locate" onClick=\{\(\)=>onOpenQuestion\(l\)\}/);
 assert.match(css,/\.rv-why \.vz-doc-value li > span \{ color:var\(--text\); \}|\.reader-document \.rv-why \.vz-doc-value li > span \{ color:var\(--text\); \}/);
 assert.match(shell,/这一篇的 \{wait\} 个点等着挂进网/);
});

test('有意思在哪 hides 不要, keeps a tier-less point (12-07) and shows the retired 常识可用 tier (12-10, user)',()=>{
 const card={points:[{sid:'a-1',tier:'有意思',this_source:'甲'},{sid:'a-2',tier:'不要',this_source:'乙'},{sid:'a-3',this_source:'丙'},{sid:'a-4',tier:'常识可用',this_source:'丁'}]};
 const r=pointRows(card,{questions:[],materials:[],by_source:{}},'a');
 assert.deepEqual(r.map(x=>x.sid),['a-1','a-3','a-4']);assert.deepEqual(r.map(x=>x.n),[1,2,3]);
 assert.deepEqual(pointRows({points:[{sid:'b-1',tier:'不要'}]},null,'b'),[]);
 assert.equal(pickLine({points:[{tier:'不要',this_source:'乙'},{tier:'有意思',this_source:'甲'}]}),'甲');
 assert.equal(hasPoints({points:[{tier:'不要',this_source:'乙'}]}),false);
 assert.equal(hasPoints({points:[{tier:'常识可用',this_source:'丁'}]}),true);
});

test('podcast-v4 record: threads as sections with speakers, no solutions; point rows carry who / exchange',()=>{
 const rec={contract:'podcast-v4',production:true,key:'k',thesis:{title:'T',text:'概述'},sections:[{id:'S1',heading:'一条线',speakers:['付宇','Bessie'],paragraphs:[{text:'说了。',source_paragraphs:['P001','P002']},{text:'接话。',source_paragraphs:[]}]}],up:[],down:[],solutions:[]};
 assert.ok(isPodcastRecord(rec));assert.ok(!isPodcastRecord({contract:'x'}));assert.ok(usableRecord(rec));
 const m=recordModel(rec);assert.deepEqual(m.secs[0].speakers,['付宇','Bessie']);assert.equal(m.secs[0].paras.length,2);assert.deepEqual([...sectionParas(m.secs[0])],[1,2]);assert.equal(m.sols.length,0);
 assert.deepEqual(recordModel({sections:[{id:'S1',heading:'h',paragraphs:[]}]}).secs[0].speakers,[]);
 const dd=ddNotes(m,5);assert.equal(dd.length,1);assert.equal(dd[0].n,1);   // the first reading paragraph carries the thread's source paragraphs
 const rows=pointRows({points:[{sid:'a',this_source:'x',who:['付宇','Bessie'],exchange:'追问后改写'},{sid:'b',this_source:'y'}]},{questions:[],materials:[]},'k');
 assert.deepEqual(rows[0].who,['付宇','Bessie']);assert.equal(rows[0].exchange,'追问后改写');assert.deepEqual(rows[1].who,[]);assert.equal(rows[1].exchange,'')});
test('the 读透 view hides 解法 for a v4 podcast record only (12-09: v5 shows it) and the points doc shows one quiet who line',()=>{
 const src=readFileSync(new URL('./src/reader-viz.jsx',import.meta.url),'utf8');
 assert.match(src,/\{\(!podcast\|\|v5\)&&model\.sols\.length>0&&<section className="rv-sec" aria-label="解法">/);assert.match(src,/className="rv-who"/);assert.match(src,/s\.speakers\.length>0&&<small className="rv-who">/);
 assert.doesNotMatch(src.slice(src.indexOf('export function DutouView'),src.indexOf('// ---------- v9')),/fetch\(|\/api\/reading-record/)});

test('12-08 episode axis: cells by start time, tinted by the speaker who talks most; points fall back to their quote',()=>{
 const segs=[{start_ms:0,end_ms:4000,text:'甲甲'},{start_ms:4000,end_ms:5000,text:'乙乙'},{start_ms:5000,end_ms:9000,text:'乙丙'}];
 const item={kind:'episode',_paragraphs:[{id:'p1',start_index:0,end_index:2,start_ms:0,end_ms:5000},{id:'p2',start_index:2,end_index:3,start_ms:5000,end_ms:9000}],
  transcript:{segments:segs},_speakers:{speakers:[{key:'a'},{key:'b'}],codes:['a','b','b']}};
 const ax=episodeAxis(item);assert.equal(ax.dur,9000);assert.equal(ax.speakers,true);assert.deepEqual(ax.cells.map(c=>c.slot),[0,1]);
 assert.equal(episodeAxis({...item,_speakers:null}).cells[0].slot,null);
 assert.equal(episodeAxis({kind:'episode',_paragraphs:[]}),null);
 const pm=paragraphMap(item);assert.equal(pointParagraph({paragraph:2,quote:''},pm),2);assert.equal(pointParagraph({paragraph:0,quote:'乙丙'},pm),2);assert.equal(pointParagraph({paragraph:0,quote:'无'},pm),0)});

test('12-08 r2: episode 位置卡 has no per-point list, transcript line is one quiet line, back-to-top is shared',()=>{
 const rd=f=>readFileSync(new URL('./src/'+f,import.meta.url),'utf8'),viz=rd('reader-viz.jsx'),pod=rd('podcast.jsx'),main=rd('main.jsx'),frame=rd('reader-frame.jsx'),css=rd('reader-viz.css');
 assert.doesNotMatch(viz,/rv-ep-list/);assert.doesNotMatch(main,/与发布方原文分开|不证明音频准确/);assert.doesNotMatch(viz,/下方细条|点击任意位置跳到那一段<\/span>/);
 assert.match(pod,/className="spk-lead">机器转录<\/span>/);assert.doesNotMatch(pod,/机器转录，未经听校|说话人由机器推断/);
 assert.match(viz,/LAYERS\.filter\(\(\[k\]\)=>counts\[k\]>0\)/);
 assert.match(frame,/回到顶部/);assert.match(frame,/<BackToTop/);
 assert.match(css,/\.rv-row2:not\(:has\(> \.rv-why\)\) \{ grid-template-columns:minmax\(0,1fr\)/);
});

test('12-09 podcast-v5 record: accepted as a podcast record, sections carry context paragraphs, questions are the 网\'s (short name, link) or 新问题 with answer / 竞争解释 / 反转条件',()=>{
 const ans=(t,alt,rev)=>({text:t,quote:{paragraph_id:'P003',quote:'引文'},alternative:alt,reversal:rev,sections:['R1']});
 const rec={contract:'podcast-v5',production:true,key:'k',thesis:{title:'一句判断',text:'概述'},boundary:'没证明',
  sections:[{id:'R1',heading:'判断',speakers:['甲'],paragraphs:[{text:'说了。',source_paragraphs:['P002','P003'],context_paragraphs:['P001','P004']},{text:'接话。',source_paragraphs:['P007'],context_paragraphs:[]}]}],
  up:[{qid:'M03',reused:true,text:'网里的问题？',answer:ans('先给回答。再展开。','另一种','出现X则推翻')}],
  down:[{qid:'D1',reused:false,kind:'竞争解释',text:'新写的问题？',answer:ans('新回答。','','')}],solutions:[{solution:'s',quotes:[{paragraph_id:'P003',quote:'引文'}],sections:['R1']}],questions:{M03:{text:'',short:'',new:false},D1:{text:'新写的问题？',short:'',new:true}}};
 assert.ok(isPodcastRecord(rec));assert.ok(isV5Record(rec));assert.ok(!isV5Record({contract:'podcast-v4'}));assert.ok(isPodcastRecord({contract:'podcast-v4'}));assert.ok(usableRecord(rec));
 const m=recordModel(rec);assert.deepEqual(m.secs[0].paras[0].context,['P001','P004']);assert.deepEqual(m.secs[0].paras[1].context,[]);assert.equal(m.sols.length,1);assert.deepEqual(m.sols[0].sectionNumbers,[1]);
 const dd=ddNotes(m,10);assert.deepEqual(dd[0].context,[1,4]);assert.deepEqual(dd[0].anchors,[2,3]);assert.deepEqual(dd[1].context,[]);
 const Q=questionNodes(rec,{records:{},questions:{}},()=>[{mid:'x'}],{M03:{mid:'M03',name:'增强谁、淘汰谁'}});
 const [u]=Q.up,[d]=Q.down;
 assert.equal(u.text,'网里的问题？');assert.equal(u.isNew,false);assert.equal(u.mid,'M03');assert.equal(u.name,'增强谁、淘汰谁');assert.equal(u.inNet,true);assert.equal(u.alternative,'另一种');assert.equal(u.reversal,'出现X则推翻');assert.equal(u.answer,'先给回答。');assert.equal(u.others,0);assert.deepEqual(u.net,[]);
 assert.equal(d.isNew,true);assert.equal(d.mid,'');assert.equal(d.name,'');assert.equal(d.kind,'竞争解释');assert.equal(d.text,'新写的问题？');
 // the net question left the net: no link, no 新问题 label, no id shown
 const gone=questionNodes(rec,{records:{},questions:{}},null,{}).up[0];assert.equal(gone.inNet,false);assert.equal(gone.name,'');assert.equal(gone.isNew,false);
 // a short name stored with the record is the fallback
 assert.equal(questionNodes({...rec,questions:{M03:{short:'存下来的短名'}}},{},null,{}).up[0].name,'存下来的短名');
 // article records are unchanged: no node text, tags from tagsFor, others counted
 const art={key:'a',up:[{qid:'U1',answer:{text:'答。',quote:{paragraph_id:'P001'},sections:[]}}],down:[],questions:{U1:{text:'问？'}}};
 const A=questionNodes(art,{records:{b:{up:[{qid:'U1'}],down:[]}}},()=>[{mid:'M1'}]).up[0];assert.equal(A.text,'问？');assert.equal(A.others,1);assert.deepEqual(A.net,[{mid:'M1'}]);assert.equal(A.isNew,undefined)});
test('12-09 the v5 读透 shows the headline, the 问题 and 解法 sections and says 在转录里看; context lines are drawn only for the open note; no engineering id is printed for a question',()=>{
 const src=readFileSync(new URL('./src/reader-viz.jsx',import.meta.url),'utf8'),dv=src.slice(src.indexOf('function EpQuestion'),src.indexOf('// ---------- v9'));
 assert.match(dv,/\(!podcast\|\|v5\)&&record\.thesis\?\.title/);assert.match(dv,/在转录里看 →/);assert.match(dv,/竞争解释/);assert.match(dv,/反转条件/);assert.match(dv,/新问题/);
 assert.doesNotMatch(dv,/>\{q\.(qid|mid)\}/);   // ids are data attributes only, never text
 assert.match(src,/data-rv-context/);assert.match(src,/active\.context/);
 assert.doesNotMatch(dv,/fetch\(|\/api\/reading-record/)});
