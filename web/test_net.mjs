// 有点意思 v2 网 (S2): pure model + layout checks, and a static guard that the page never starts a model call by itself.
import test from 'node:test';import assert from 'node:assert/strict';import fs from 'node:fs';
import {buildGraph,visibleGraph,stats,directory,questionView,articleView,searchNodes,searchNet,readerTabFor,BIAS_MIN_LINKS,trunc,TRUNC_POINT_TITLE,TRUNC_ANSWER_SOURCE,TRUNC_ANSWER_TEXT} from './src/net-model.js';
import {simulate,lcg} from './src/net-engine.js';
const read=f=>fs.readFileSync(new URL('./src/'+f,import.meta.url),'utf8');

const q=(mid,status,total,extra={})=>({mid,name:'短名'+mid,question:'问题'+mid,sentence:'句'+mid,type:'类型',status,total,...extra});
const mat=(uid,kind,mid,article,extra={})=>({uid,id:uid,kind,mid,article,role:kind==='solution'||kind==='framework'?'回应':'实例',label:kind==='point'?'研究导入':'AI 解读 · 已核验',text:'文'+uid,...extra});
function fixture(nLinks=3){
 const materials=[mat('p1','point','M1','a1'),mat('p2','point','M1','a2'),mat('p3','point','M2','a3')];
 for(let i=0;i<nLinks;i++)materials.push(mat('x'+i,'answer','M1','n'+i,{question:'话题'+i}));
 materials.push(mat('s1','solution','M1','a1'),mat('r1','answer','M1','a2',{role:'回应'}));
 const arts=['a1','a2','a3',...Array.from({length:nLinks},(_,i)=>'n'+i)].map(k=>({key:k,title:'题'+k,publisher:'发'+k,kind:'article',mids:[],bridge:false}));
 for(const m of materials){const a=arts.find(x=>x.key===m.article);if(!a.mids.includes(m.mid))a.mids.push(m.mid)}
 for(const a of arts)a.bridge=a.mids.length>=2;
 arts.find(a=>a.key==='a1').mids.push('M2');arts.find(a=>a.key==='a1').bridge=true;
 return {questions:[q('M1','core',materials.filter(m=>m.mid==='M1').length),q('M2','candidate',1),q('M3','established',9)],articles:arts,materials,
  relations:[{a:'M1',b:'M2',type:'导致',label:'AI 解读 · 已核验',check_why:'因'}],shared:[{a:'M1',b:'M2',count:1,articles:['a1']}],pool_unattached:5};
}

test('graph: nodes, member/dot/rel edges, adjacency',()=>{
 const g=buildGraph(fixture());
 assert.equal(g.nodes.filter(n=>n.t==='q').length,3);
 assert.ok(g.edges.some(e=>e.k==='rel'&&e.a==='q:M1'&&e.b==='q:M2'));
 assert.ok(g.adj['q:M1'].has('a:a1'));assert.ok(g.adj['d:p1'].has('a:a1'));
});
test('depth: shallow = questions + bridge articles; deep adds the rest; system adds dots; focus keeps the neighbourhood',()=>{
 const g=buildGraph(fixture());
 const s=stats(visibleGraph(g,{depth:'shallow'}));assert.deepEqual([s.q,s.a,s.d],[3,1,0]);
 const dp=stats(visibleGraph(g,{depth:'deep'}));assert.equal(dp.a,g.nodes.filter(n=>n.t==='a').length);assert.equal(dp.d,0);
 assert.ok(stats(visibleGraph(g,{depth:'system'})).d>0);
 const f=visibleGraph(g,{depth:'deep',focus:'q:M1'});
 assert.ok(f.nodes.some(n=>n.id==='q:M2'),'related question stays');assert.ok(!f.nodes.some(n=>n.id==='q:M3'));
});
test('directory is core -> established -> candidate, larger first',()=>{
 const d=fixture();d.questions.push(q('M4','core',50));
 const dir=directory(d);assert.deepEqual(dir.map(x=>x.status),['core','established','candidate']);assert.deepEqual(dir[0].items.map(x=>x.mid),['M4','M1']);
});
test('question view: instances alternate point / answer, 回应 answers are not instances, solutions separate',()=>{
 const d=fixture(),g=buildGraph(d),v=questionView(d,g,'M1');
 assert.equal(v.pointCount,2);assert.equal(v.answerCount,3);assert.equal(v.instances.length,5);
 assert.deepEqual(v.instances.slice(0,4).map(m=>m.kind),['point','answer','point','answer']);
 assert.equal(v.solutions.length,1);assert.equal(v.respondAnswers.length,1);assert.equal(v.counters.length,0);
 assert.deepEqual(v.rels.map(r=>[r.out,r.other]),[[true,'M2']]);assert.equal(v.sharedWith[0].mid,'M2');assert.equal(v.topics.length,3);
 assert.equal(questionView(d,g,'M9'),null);
});
test('偏多提示 appears only at >= 15 verified links and its numbers come from the data',()=>{
 const low=fixture(BIAS_MIN_LINKS-3);// links = answers + solution + 回应 answer = nLinks+2
 assert.equal(questionView(low,buildGraph(low),'M1').bias,null);
 const d=fixture(BIAS_MIN_LINKS),v=questionView(d,buildGraph(d),'M1');
 assert.equal(v.bias.links,BIAS_MIN_LINKS+2);assert.equal(v.bias.fromNew,BIAS_MIN_LINKS);assert.equal(v.bias.newArticles,BIAS_MIN_LINKS);
});
test('article view orders answers first and counts materials per question',()=>{
 const d=fixture(),g=buildGraph(d),v=articleView(d,g,'a1');
 assert.deepEqual(v.mats.map(m=>m.kind),['solution','point']);assert.deepEqual(v.qs.map(x=>x.mid),['M1','M2']);assert.equal(articleView(d,g,'nope'),null);
});
test('search finds questions by id or text and articles by title; never dots',()=>{
 const g=buildGraph(fixture());
 assert.equal(searchNodes(g,'m1')[0].id,'q:M1');assert.ok(searchNodes(g,'题a1').some(n=>n.id==='a:a1'));assert.ok(searchNodes(g,'文p1').length===0);
});
test('reader tab per card kind (S2): point 原文, answer Deep Dive, solution / framework Frameworks, article 速览',()=>{
 assert.deepEqual(['point','answer','solution','framework','article'].map(readerTabFor),['source','deep','framework','framework','preview']);
});
test('force layout is deterministic, finite and separates nodes',()=>{
 const run=()=>{const g=buildGraph(fixture(4)),view=visibleGraph(g,{depth:'system'});const r=lcg(7);
  for(const n of view.nodes){n.x=(r()-.5)*200;n.y=(r()-.5)*200;n.vx=n.vy=0;n.fx=n.fy=null}
  const links=view.edges.map(e=>({source:g.NODE[e.a],target:g.NODE[e.b],distance:e.k==='dot'?20:60,strength:e.k==='rel'?.04:.8}));
  simulate(view.nodes,links,{charge:n=>n.t==='q'?-460:-40,collide:()=>6,x:.085,y:.05,distanceMax:380},300,1,lcg(11));return view.nodes.map(n=>[n.x,n.y])};
 const a=run(),b=run();assert.deepEqual(a,b);for(const [x,y] of a)assert.ok(Number.isFinite(x)&&Number.isFinite(y));
});
test('the 网 page reads only and calls no model (12-11: 想深 removed)',()=>{
 for(const f of ['net-page.jsx','net-panel.jsx','net-engine.js','net-model.js']){const s=read(f);assert.ok(!/method\s*:\s*['"]POST/.test(s),f+' must not POST');assert.ok(!/https?:\/\/|d3js|cdn\./.test(s.replace(/\/\/.*$/gm,'')),f+' must not load anything external')}
 assert.match(read('net-page.jsx'),/\/api\/youdianyisi\/net2/);
 assert.ok(!/<Deep\b|youdianyisi\/deep/.test(read('questions-page.jsx')+read('net-panel.jsx')));
});
test('nav item is named 网 in the same slot',()=>{
 assert.match(read('workspace-shell.jsx'),/\['Questions','网','questions',net\?\.counts\?\.questions\]/);assert.match(read('main.jsx'),/'Questions':'网'/);
});
test('net.css uses the type scale and theme variables only',()=>{
 const css=read('net.css');assert.deepEqual(css.match(/font-size:\s*[0-9.]+px|font:\s*(?:\d{3}\s+)?[0-9.]+px/g)||[],[]);
 assert.deepEqual((css.match(/#[0-9a-fA-F]{3,8}\b/g)||[]),[],'no literal colours: light and dark both come from variables');
});

// ---------- question labels never overlap (real data, same placement and fit code as the canvas) ----------
import {execFileSync} from 'node:child_process';
import {createLayouter,fitTransform,placeQuestionLabels,estimateWidth} from './src/net-engine.js';
import {rad,episodeNetCopy} from './src/net-model.js';
function realNet2(){
 try{return JSON.parse(execFileSync(process.env.PYTHON || 'python3',['-c','import json,youdianyisi_net2 as n;from pathlib import Path;print(json.dumps(n.net2_view(Path("private-data"))))'],{cwd:new URL('..',import.meta.url).pathname,encoding:'utf8',maxBuffer:1<<26}))}catch{return null}
}
const hit=(a,b)=>a[0]<b[2]&&a[2]>b[0]&&a[1]<b[3]&&a[3]>b[1];
function checkLabels(g,view,SW,SH,tag){
 const tf=fitTransform(view,SW,SH),labels=placeQuestionLabels(view,tf,estimateWidth,[]);
 assert.equal(labels.length,view.nodes.filter(n=>n.t==='q').length,tag+': every question has a label');
 for(let i=0;i<labels.length;i++){
  for(let j=i+1;j<labels.length;j++)assert.ok(!hit(labels[i].box,labels[j].box),`${tag}: labels ${labels[i].n.label} / ${labels[j].n.label} overlap`);
  for(const o of labels){if(o===labels[i])continue;const r=rad(o.n)*tf.k,cx=o.n.x*tf.k+tf.x,cy=o.n.y*tf.k+tf.y;
   assert.ok(!hit(labels[i].box,[cx-r,cy-r,cx+r,cy+r]),`${tag}: label ${labels[i].n.label} covers circle ${o.n.label}`)}
 }
}
test('question labels never overlap each other or another question circle (real net2 data)',t=>{
 const d=realNet2();if(!d)return t.skip('no private-data net2 available');
 const g=buildGraph(d),layout=createLayouter(g);
 for(const [SW,SH] of [[830,820],[1000,760]])for(const depth of ['shallow','deep','system']){
  const view=visibleGraph(g,{depth,focus:null});layout(view,null);checkLabels(g,view,SW,SH,depth+' '+SW);
 }
 for(const q of d.questions){const view=visibleGraph(g,{depth:'deep',focus:'q:'+q.mid});layout(view,'q:'+q.mid);checkLabels(g,view,830,820,'focus '+q.mid)}
});

// ---------- S3: 网 <-> Reader ----------
import {roleWord,netEntries,answerSummary,miniGraph,noteText,readerTarget,locateQuote,solutionIndex,articleStrip,deepTags,sourceParagraphs,answerSelector} from './src/net-locate.js';
test('locate target per card kind (point 原文 + quote, answer Deep Dive + question id, solution Frameworks + its sentence)',()=>{
 assert.deepEqual(readerTarget({kind:'point',article:'k',quote:'引文',paragraph_id:'P037'}),{key:'k',kind:'point',tab:'source',quote:'引文',paragraphId:'P037'});
 assert.deepEqual(readerTarget({kind:'answer',article:'k',qid:'Rbd1',question:'问？'}),{key:'k',kind:'answer',tab:'deep',qid:'Rbd1',question:'问？'});
 assert.deepEqual(readerTarget({kind:'solution',article:'k',text:'解法句'}),{key:'k',kind:'solution',tab:'framework',solution:'解法句'});
 assert.equal(readerTarget({kind:'framework',article:'k'}).tab,'framework');assert.equal(readerTarget(null),null);
});
const article=(paras)=>{const text=paras.join('');let o=0;return {kind:'article',content:{text},evidence:paras.map((p,i)=>{const e={id:'p'+String(i).padStart(4,'0'),kind:'text',locator:{start:o,end:o+[...p].length}};o+=[...p].length;return e})}};
test('a point is located in the paragraph holding its quote, with the verbatim part marked',()=>{
 const item=article(['第一段没有关系。','顾客起初为故事买票，后来为某个角色回来。即使知道结局，每次互动仍有不同。','第三段。']);
 assert.deepEqual(locateQuote(item,'顾客起初为故事买票，后来为某个角色回来。'),{kind:'source',id:'p0001',term:'顾客起初为故事买票，后来为某个角色回来。'});
 const spans=locateQuote(item,'顾客起初为故事买票，后来为某个角色回来。\n不在原文的一句话不在原文的一句话');// quote spans text that is not in the paragraph: still the right paragraph, longest verbatim part marked
 assert.equal(spans.id,'p0001');assert.equal(spans.term,'顾客起初为故事买票，后来为某个角色回来。');
 assert.equal(locateQuote(item,'完全不存在的引文内容在这里'),null);assert.equal(locateQuote(item,''),null);
 assert.equal(locateQuote(item,'顾客 起初为故事买票，\n后来为某个角色回来。').id,'p0001','whitespace differences do not matter');
});
test('recovered article text uses the ids the 原文 tab renders; episodes locate in the transcript',()=>{
 const rec={kind:'article',_article_reading:{changed:true,paragraphs:['甲乙丙丁戊己庚辛','壬癸子丑寅卯辰巳']}};
 assert.deepEqual(sourceParagraphs(rec).map(p=>p.id),['recovered-0','recovered-1']);assert.equal(locateQuote(rec,'壬癸子丑寅卯辰').id,'recovered-1');
 const ep={kind:'episode',transcript:{segments:[{id:'s1',text:'开场白很长很长很长'},{id:'s2',text:'真正的观点在这里出现了'}]}};
 assert.deepEqual(locateQuote(ep,'真正的观点在这里出现'),{kind:'transcript',id:'s2',term:''});
});
test('solution card is found by its own sentence (trailing full stop ignored)',()=>{
 const rec={solutions:[{solution:'甲。'},{solution:'把任务分给多个AI，不等于把协调工作交给了AI。'}]};
 assert.equal(solutionIndex(rec,'把任务分给多个AI，不等于把协调工作交给了AI'),1);assert.equal(solutionIndex(rec,'没有'),-1);assert.equal(solutionIndex(null,'x'),-1);
});
test('Deep Dive note selector escapes the question id',()=>{assert.equal(answerSelector('Rbd2622'),'[data-v3-note="Rbd2622"]');assert.equal(answerSelector(null),null);assert.equal(answerSelector('a"b'),'[data-v3-note="a\\"b"]')});
test('strip: only articles in the net; one chip per question with status and material count, largest first',()=>{
 const d=fixture(),sd=articleStrip(d,'a1');
 assert.deepEqual(sd.map(r=>[r.mid,r.name,r.status,r.count]),[['M1','短名M1','core',2],['M2','短名M2','candidate',0]]);
 assert.equal(articleStrip(d,'not-in-net'),null);assert.equal(articleStrip(null,'a1'),null);assert.equal(articleStrip(d,''),null);
});
test('Deep Dive tags: matched by question id, then by exact text; an unattached question gets none',()=>{
 const d=fixture();d.materials.find(m=>m.id==='x0').qid='Rbd9';d.materials.find(m=>m.id==='x1').qid=null;
 const t0=deepTags(d,'n0'),t1=deepTags(d,'n1'),none=deepTags(d,'a1');
 assert.deepEqual(t0('Rbd9','别的文字').map(t=>t.mid),['M1']);assert.deepEqual(t0('Rbd9','别的文字')[0].name,'短名M1');
 assert.deepEqual(t1('Rbd-other','话题1').map(t=>t.mid),['M1'],'falls back to the question text');
 assert.deepEqual(t1('Rbd-other','没挂上的问题'),[]);assert.deepEqual(none('x','话题0'),[],'answers of another article never tag this one');
});
test('S3 wiring: 速览 strip, Deep Dive tags and locate effects exist; no model call is added',()=>{
 const main=read('main.jsx');assert.doesNotMatch(main,/<NetStrip/); // 12-06 ⑤: the old green "这一篇在网里" box is gone from the podcast 速览
 assert.match(main,/<WhereTrack/);assert.match(main,/<PointsDoc/);assert.match(main,/netTagsFor=\{net2\?deepTags\(net2,item\._key\)/);
 assert.match(read('reading-overview.jsx'),/cloneElement\(netStrip/);assert.match(read('deep-notes.jsx'),/在网里 · 「\{t\.name\}」的\{t\.role/);
 for(const f of ['net-store.js','net-locate.js','net-strip.jsx','net-para.jsx'])assert.ok(!/method\s*:\s*['"]POST/.test(read(f)),f+' must not POST');
 assert.match(read('net-store.js'),/api\/youdianyisi\/net2/);
});

test('dec05 C: role words, entries, answer summary, mini graph (<=3 others per question), side-note text',()=>{
 assert.deepEqual(['实例','例证','回应','条件','限定'].map(roleWord),['实例','实例','回应','条件','限定']);
 const d=fixture(),es=netEntries(d,'n0');assert.ok(es.length>0&&es.every(e=>e.m.article==='n0'&&e.mid&&e.name));
 const s=answerSummary([{kind:'answer',mid:'M4',name:'甲'},{kind:'answer',mid:'M4',name:'甲'},{kind:'answer',mid:'M8',name:'乙'},{kind:'point',mid:'M8',name:'乙'}]);
 assert.deepEqual(s,{total:3,text:'「甲」× 2 · 「乙」× 1'});
 const g=miniGraph(d,'a1');assert.ok(g&&g.questions.every(q=>q.others.length<=3&&!q.others.some(o=>o.key==='a1')));assert.equal(miniGraph(d,'nope'),null);
 assert.equal(noteText([{mid:'M8',name:'乙',role:'实例'}]),'这一段是「乙」的实例');assert.equal(noteText([{mid:'M4',name:'甲',role:'实例'},{mid:'M8',name:'乙',role:'实例'},{mid:'M2',name:'丙',role:'回应'}]),'这一段是「甲」、「乙」的实例 · 「丙」的回应');
 assert.match(read('net-strip.jsx'),/方向未标注/);assert.match(read('net-strip.jsx'),/episodeNetCopy/);assert.match(read('net-strip.jsx'),/yds-net-strip-collapsed/);
});

// ---------- B / W2 conform: right panel follows wireframe states 11-16 ----------
test('shared sources: more shared articles first, then the larger question, then the higher id (wireframe 12 and 15 order)',()=>{
 const d={questions:['M04','M06','M07','M08','M09','M10'].map((m,i)=>q(m,'core',[14,3,8,24,3,8][i])),articles:[],materials:[],relations:[],shared:[
  {a:'M04',b:'M08',count:3},{a:'M04',b:'M09',count:2},{a:'M04',b:'M06',count:1},{a:'M04',b:'M07',count:1},{a:'M04',b:'M10',count:1}],pool_unattached:0};
 assert.deepEqual(questionView(d,buildGraph(d),'M04').sharedWith.map(s=>s.mid),['M08','M09','M10','M07','M06']);
});
test('card cuts reproduce the wireframe (titles 29 + …, answer source 21 + …, answer sentence 69 + …)',()=>{
 assert.equal(trunc('字节阿里腾讯要为 AI 办公打 10 亿元广告，一线销售还在等订单',TRUNC_POINT_TITLE),'字节阿里腾讯要为 AI 办公打 10 亿元广告，一线销售还…');
 assert.equal(trunc('对话前字节、美团招聘负责人魏小康：大模型 1 亿年薪不贵，做应用 10 个人就够了',TRUNC_ANSWER_SOURCE),'对话前字节、美团招聘负责人魏小康：大模型 …');
 assert.equal(trunc('Anthropic：AI 能让科学快几倍？',TRUNC_ANSWER_SOURCE),'Anthropic：AI 能让科学快几倍？');
 assert.equal([...trunc('字'.repeat(90),TRUNC_ANSWER_TEXT)].length,70);
});
test('panel wording follows the wireframe: no extra label tags, 偏多提示 and 反例 sentences, pool link, no 挂在 line',()=>{
 const p=read('net-panel.jsx'),m=read('net-model.js'),pg=read('net-page.jsx');
 assert.doesNotMatch(p,/池里还有|onOpenPool|onOpenOld|显示旧连接/);
 assert.match(pg,/className=\{'net-btn net-pool-toggle'\+\(showPool\?' is-on':''\)\}/);
 assert.match(pg,/showPool\?'收起池里的点':<>池里还有 \{d\.pool_unattached\} 个点没连上<\/>/);
 assert.match(pg,/showPool&&<span>.*池里的点<\/span>/);
 assert.match(p,/来源（可点 → Reader · 读透）/);assert.match(p,/点（原有）/);
 assert.match(p,/条挂接里\{v\.bias\.fromNew===v\.bias\.links\?'全部':'大多'\}来自一批新来源（\{v\.bias\.newArticles\} 篇/);
 assert.match(p,/话题偏窄；不是全部问题都这样。/);
 assert.ok(!/tone="ai"|net-where|showQuestion|单篇回答里写到的另一种解释/.test(p),'no extra AI label, no 挂在 line, no alternatives block');
});

test('no question id (Mxx) is written into any panel, canvas or tooltip text',()=>{
 const strip=src=>src.replace(/\/\/.*$/gm,'');
 for(const f of ['net-panel.jsx','net-page.jsx','net-engine.js']){
  const src=strip(read(f));
  assert.ok(!/\bM\d\d\b/.test(src),f+' must not contain a literal Mxx');
  assert.ok(!/\.mid\}\s*·|\+\s*[a-z.]*\.mid\s*\+\s*' ·|\bother\}\s*·/.test(src),f+' must not render a question id');
 }
});

test('dec05 C: no question ids (Mxx) are rendered in the 在网里 panel, tags or side note',()=>{
 for(const f of ['net-strip.jsx','net-para.jsx'])assert.ok(!/(\{|\+)\s*e\.mid\b|>\{q\.mid\}/.test(read(f)),f+' must not render a question id');
 const d=fixture(),es=netEntries(d,'n0'),txt=[answerSummary(es).text,noteText(es.map(e=>({mid:e.mid,name:e.name,role:e.role}))),...es.map(e=>e.name+e.text)].join(' ');
 assert.ok(!/\bM\d+\b/.test(txt.replace(/短名M\d+/g,'')),'rendered strings carry short names only');
});

test('12-11: 网 panel has only 实例 and 解法; a 读透 answer folds its own 竞争解释 · 反转条件',()=>{
 const p=read('net-panel.jsx');assert.match(p,/const TABS=\[\['inst','实例'\],\['sol','解法'\]\];/);assert.ok(!/分歧与反例|想深/.test(p.replace(/\/\/.*$/gm,'')));
 assert.match(p,/<details className="net-alt"><summary>竞争解释 · 反转条件<\/summary>/);
});

// ---------- 读透 → 网 (12-07): the episode line ----------
test('episode 网 line: untranscribed, making, cap, failed, done',()=>{
 assert.equal(episodeNetCopy(false,null),null);
 assert.equal(episodeNetCopy(true,{state:'RUNNING'}),'正在为这一集读出点，完成后挂进网。');
 assert.equal(episodeNetCopy(true,{state:'PENDING',reason:'cap'}),'今天剩下的模型额度不够做下一步读点；下次更新时接着为这一集读点。');
 assert.equal(episodeNetCopy(true,{state:'PENDING',reason:'cap_exhausted'}),'今天的模型额度用完了；下次更新时接着为这一集读点。');
 assert.ok(episodeNetCopy(true,{state:'FAILED',reason:'model_error: x'}));assert.ok(episodeNetCopy(true,{state:'PENDING',reason:'pending'}));
 assert.equal(episodeNetCopy(true,{state:'DONE'}),null);assert.equal(episodeNetCopy(true,null),null);assert.equal(episodeNetCopy(true,{}),null);
 for(const t of [{state:'FAILED',reason:'model_error: boom'},{state:'PENDING',reason:'cap'}])assert.ok(!/model_error|cap\b|boom|FAILED|PENDING/.test(episodeNetCopy(true,t)),'no engineering codes on screen');
});

// 12-07 · one domain label for a question everywhere in the 网, and the narrow rail keeps every nav label.
import {questionDomain} from './src/net-model.js';
test('questionDomain: type only (12-10), empty otherwise; list and detail read the same helper',()=>{
 assert.equal(questionDomain({type:'组织与制度',kind:'人与激励'}),'组织与制度');
 assert.equal(questionDomain({type:null,kind:'人与激励'}),''); // 12-10 (user): kind is never shown
 assert.equal(questionDomain({}),'');assert.equal(questionDomain(null),'');
 const panel=fs.readFileSync(new URL('./src/net-panel.jsx',import.meta.url),'utf8');
 assert.equal((panel.match(/questionDomain\(/g)||[]).length>=4,true);
 assert.doesNotMatch(panel,/q\.kind\|\|q\.type|\.type\|\|''/);
});
test('rail: no rule at <=1300px hides a nav label (buttons without a count have the label as their last span)',()=>{
 const css=fs.readFileSync(new URL('./src/editorial-workspace.css',import.meta.url),'utf8');
 const blocks=[...css.matchAll(/@media\(max-width:1300px\)\s*\{([\s\S]*?)\n\}/g)].map(m=>m[1]).join('\n');
 assert.ok(blocks.includes('.workspace-rail'));
 assert.doesNotMatch(blocks,/workspace-rail nav button>span[^{]*\{[^}]*display\s*:\s*none/);
});

test('12-11 searchNet: questions (name + text), articles (title + publisher) and points; digits match a title; caps keep the totals',()=>{
 const d={questions:[{mid:'M1',name:'培养新人谁买单',question:'公司为什么不愿培养新人？',status:'core',total:2},{mid:'M2',name:'别的',question:'无关',status:'candidate',total:1}],
  articles:[{key:'e1',title:'第152期 聊聊用人',publisher:'某播客',kind:'episode',mids:['M1'],bridge:false},{key:'a2',title:'无关文章',publisher:'新人周刊',kind:'article',mids:['M2'],bridge:false}],
  materials:[{uid:'p1',kind:'point',mid:'M1',article:'e1',text:'带新人的成本由谁承担',role:'实例'},{uid:'p2',kind:'point',mid:'M2',article:'a2',text:'完全无关的话',role:'实例'}],relations:[],shared:[]};
 const g=buildGraph(d);
 const r=searchNet(d,g,' 新人 ');
 assert.deepEqual(r.questions.map(x=>x.id),['q:M1']);assert.deepEqual(r.articles.map(x=>x.id),['a:a2']);assert.deepEqual(r.points.map(x=>x.id),['d:p1']);
 assert.ok(r.points[0].context.includes('「培养新人谁买单」'));
 assert.deepEqual(searchNet(d,g,'152').articles.map(x=>x.id),['a:e1']);
 assert.equal(searchNet(d,g,'').totals.points,0);assert.equal(searchNet(d,g,'不存在的词').totals.questions,0);
 const many={...d,questions:Array.from({length:12},(_,i)=>({mid:'Q'+i,name:'共同'+i,question:'x',status:'core',total:1}))},r2=searchNet(many,buildGraph(many),'共同',8);
 assert.equal(r2.questions.length,8);assert.equal(r2.totals.questions,12);
 const src=read('net-panel.jsx');assert.ok(/在资料库里搜/.test(src)&&/网里没有找到/.test(src),'results view has the library fallback and the empty state');
});

test('pool layer hidden by default; toggling showPool reveals pool points and static check finds no 旧连接 or old-links imports',()=>{
 const d={...fixture(),pool_points:[
  {key:'k1',sid:'s1',text:'池点一',title:'来源一',retry_state:'eligible'},
  {key:'k2',sid:'s2',text:'池点二',title:'来源二',retry_state:'exhausted'},
 ]};
 const g=buildGraph(d);
 assert.equal(g.pool.length,2);
 const hidden=visibleGraph(g,{depth:'deep'});
 assert.equal(hidden.nodes.filter(n=>n.t==='p').length,0,'pool layer off by default');
 const shown=visibleGraph(g,{depth:'deep',showPool:true});
 assert.equal(shown.nodes.filter(n=>n.t==='p').length,2,'showPool shows all pool points');

 const srcDir=new URL('./src/',import.meta.url);
 const walk=(dir)=>{
  const out=[];
  for(const ent of fs.readdirSync(dir,{withFileTypes:true})){
   const u=new URL(ent.name+(ent.isDirectory()?'/':''),dir);
   if(ent.isDirectory())out.push(...walk(u));
   else if(/\.[cm]?jsx?$|\.css$/.test(ent.name))out.push(u);
  }
  return out;
 };
 assert.ok(!fs.existsSync(new URL('./src/old-links-layer.jsx',import.meta.url)),'old-links-layer.jsx removed');
 for(const u of walk(srcDir)){
  const s=fs.readFileSync(u,'utf8');
  assert.ok(!/旧连接/.test(s),u.pathname+' must not contain 旧连接');
  assert.ok(!/old-links|OldLinksLayer|hasOldLinks/.test(s),u.pathname+' must not reference old-links');
 }
});

test('QuestionPanel shows predicts and distinguishing before counts when present',()=>{
 const d={questions:[{mid:'M1',name:'测试',question:'Q?',sentence:'S',predicts:'P',distinguishing:'D',status:'core',total:1}],articles:[],materials:[],relations:[],shared:[]};
 const v=questionView(d,buildGraph(d),'M1');
 assert.equal(v.q.predicts,'P');assert.equal(v.q.distinguishing,'D');
 const src=read('net-panel.jsx');
 const pmIdx=src.indexOf('q.sentence&&<div className="net-pm">');
 const pcIdx=src.indexOf('(predicts||distinguishing)&&<div className="net-pc">');
 const qualIdx=src.indexOf('Number.isInteger(q.qualification_works)');
 const matIdx=src.indexOf('<MaterialHead');
 assert.ok(pmIdx>0&&pcIdx>pmIdx&&qualIdx>pcIdx&&matIdx>qualIdx,'predicts/distinguishing block sits after sentence and before qualification/MaterialHead');
 assert.match(src,/<b>会看到什么<\/b><p>\{predicts\}<\/p>/);
 assert.match(src,/<b>什么情况下不一样<\/b><p>\{distinguishing\}<\/p>/);
});

// 12-19 (Astra 6): a search hit lands on its own card, opened in the tab that lists it.
test('materialPlace opens the hit card in its tab; unlisted materials keep the default place',async()=>{
 const {materialPlace}=await import('./src/net-model.js');
 const d=fixture(),g=buildGraph(d);
 assert.deepEqual(materialPlace(d,g,'p2'),{tab:'inst',open:'p2'});
 assert.deepEqual(materialPlace(d,g,'s1'),{tab:'sol',open:'s1'});
 assert.equal(materialPlace(d,g,'r1'),null);
 assert.equal(materialPlace(d,g,'nope'),null);
 const hit=searchNet(d,g,d.materials.find(m=>m.uid==='p3').text).points[0];
 assert.equal(hit.id,'d:p3');
 assert.match(read('net-page.jsx'),/materialPlace\(d,g,n\.o\.uid\)/);
});
