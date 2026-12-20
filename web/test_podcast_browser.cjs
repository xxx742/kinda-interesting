/* TEST_ONLY browser regression. Never writes the Store or calls model endpoints.
 * Browser plugin not available; user explicitly requires actual Playwright.
 * BASE_URL=http://127.0.0.1:4382 PLAYWRIGHT_MODULE=/.../playwright node web/test_podcast_browser.cjs
 */
const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
const fs=require('node:fs/promises'),path=require('node:path'),assert=require('node:assert/strict');
const BASE=process.env.BASE_URL||'http://127.0.0.1:4382';
const OUT=path.resolve(process.env.QA_OUTPUT||'/tmp/personal-insight-browser-qa');
const tabs=['Quick Insight','深度分析','分析方法','节目来源'];
(async()=>{
 await fs.mkdir(OUT,{recursive:true});
 const report={baseUrl:BASE,browser:'Chrome via Playwright',browserPlugin:'not available',matrix:[],checks:[],screenshots:[],blockedMutations:[],console:[],pageErrors:[],resourceFailures:[]};
 const browser=await chromium.launch({channel:'chrome',headless:true});
 const ctx=await browser.newContext({viewport:{width:1440,height:1000}});
 const page=await ctx.newPage();page.setDefaultTimeout(12000);
 page.on('console',m=>{if(['error','warning'].includes(m.type()))report.console.push({type:m.type(),text:m.text()})});
 page.on('pageerror',e=>report.pageErrors.push(e.message));
 page.on('requestfailed',r=>report.resourceFailures.push({url:r.url(),error:r.failure()?.errorText}));
 await page.route('**/api/**',async r=>{if(r.request().method()!=='GET'){report.blockedMutations.push(r.request().url());return r.fulfill({status:403,contentType:'application/json',body:'{"error":"TEST_ONLY read-only browser QA blocks writes"}'});}await r.continue()});
 const response=await page.request.get(BASE+'/api/state');assert.equal(response.status(),200);const state=await response.json();
 const episodes=state.items.filter(i=>i.kind==='episode'&&i.title.includes('E227'));
 assert.equal(episodes.length,2,'exactly two independent real E227 episodes required');assert.notEqual(episodes[0]._key,episodes[1]._key);
 const zx=episodes.find(i=>i.transcript),sv=episodes.find(i=>!i.transcript);assert(zx&&sv);
 const reader=page.locator('.context-reader');
 async function loaded(){await page.goto(BASE);await page.getByRole('button',{name:/^All Articles/}).click();await page.locator('.feed-row').first().waitFor();}
 async function select(item){await page.getByRole('button',{name:/^All Articles/}).click();await page.locator('.feed-row').filter({has:page.locator('h3',{hasText:item.title.replace(/^\[[^\]]+\]\s*/, '')})}).first().click();await reader.locator('.episode-identity').waitFor();}
 async function tab(label){await reader.locator('.reading-tabs').getByRole('button',{name:label,exact:true}).click();await reader.locator('.reading-tabs button.active').filter({hasText:label}).waitFor();}
 async function check(name,fn){try{const detail=await fn();report.checks.push({name,status:'PASS',detail});}catch(e){report.checks.push({name,status:'FAIL',error:e.stack});throw e;}}
 async function shot(name){const file=path.join(OUT,name+'.png');await page.screenshot({path:file,fullPage:false});report.screenshots.push(file);}
 try{
 await loaded();assert.match(await page.title(),/Personal Insight/i);assert(await page.locator('#root').innerText());assert.equal(await page.locator('vite-error-overlay').count(),0);
 for(const width of [1440,390])for(const theme of ['light','dark']){
  await page.setViewportSize({width,height:1000});await page.getByLabel('颜色主题').selectOption(theme);await page.waitForFunction(t=>document.documentElement.dataset.theme===t,theme);
  for(const episode of episodes){await select(episode);let first;
   for(const label of tabs){await tab(label);await page.waitForFunction(()=>{const i=document.querySelector('.episode-identity img');return i?.complete&&i.naturalWidth>0});
    const measurements=await reader.evaluate(el=>{const i=el.querySelector('.episode-identity'),s=getComputedStyle(i),img=i.querySelector('img'),h=i.querySelector('h1'),media=i.querySelector('figure');return {viewport:innerWidth,theme:document.documentElement.dataset.theme,title:h.textContent,show:i.querySelector('strong').textContent,caption:i.querySelector('figcaption p').textContent,artwork:img?.getAttribute('src')||null,artworkLoaded:!!img?.complete&&img?.naturalWidth>0,fallback:!!i.querySelector('.podcast-artwork-fallback'),background:getComputedStyle(document.body).backgroundColor,color:s.color,font:getComputedStyle(h).fontFamily,headerWidth:i.getBoundingClientRect().width,mediaWidth:media.getBoundingClientRect().width,docWidth:document.documentElement.scrollWidth,readerWidth:el.clientWidth,readerScrollWidth:el.scrollWidth,identityHeight:i.getBoundingClientRect().height}});
    assert.equal(measurements.viewport,width);assert.equal(measurements.theme,theme);assert(measurements.show);assert(measurements.artworkLoaded,'real E227 artwork must actually load');assert(measurements.title.includes('E227'));assert(measurements.docWidth<=width+1,`document overflow ${JSON.stringify(measurements)}`);assert(measurements.readerScrollWidth<=measurements.readerWidth+1,`reader overflow ${JSON.stringify(measurements)}`);assert(measurements.mediaWidth<=measurements.headerWidth+1);assert(measurements.font&&measurements.color);
    const identity=JSON.stringify([measurements.title,measurements.show,measurements.caption,measurements.artwork]);if(first)assert.equal(identity,first,'episode identity must equal across four Tabs');else first=identity;
    report.matrix.push({key:episode._key,tab:label,...measurements,status:'PASS'});
    if(label==='Quick Insight'||(label==='节目来源'&&width===390))await shot(`${width}-${theme}-${episode===zx?'zhixing':'silicon'}-${label==='Quick Insight'?'quick':'source'}`);
   }
  }
 }
 assert.equal(report.matrix.length,32);
 await page.setViewportSize({width:1440,height:1000});
 await check('cached Deep evidence navigates to exact original ASR segment',async()=>{
  await select(zx);await tab('深度分析');const details=reader.locator('details.step-evidence').filter({has:page.getByRole('button',{name:'定位转录片段 →',includeHidden:true})}).first();await details.locator('summary').click();
  const quote=await details.locator('blockquote p').first().innerText();await details.getByRole('button',{name:'定位转录片段 →'}).first().click();await reader.locator('.original-segments .segment').first().waitFor();
  const visible=await reader.locator('.original-segments .segment p').allTextContents();assert(visible.some(t=>t.includes(quote)||quote.includes(t)),'opened originals must include cited quote');return {quote,originals:visible.length};
 });
 await check('all 99 paragraphs exactly preserve raw content and original segment navigation',async()=>{
  await select(zx);await tab('节目来源');await reader.getByRole('button',{name:/展开完整转录/}).click();
  while(await reader.getByRole('button',{name:'继续显示段落',exact:true}).count())await reader.getByRole('button',{name:'继续显示段落',exact:true}).click();
  const texts=await reader.locator('.transcript-paragraph > p').allTextContents();assert.equal(texts.length,99);const chars=Array.from(zx.content.text);const expected=zx._paragraphs.map(p=>p.start===undefined?zx.transcript.segments.slice(p.start_index,p.end_index).map(s=>s.text).join('\n'):chars.slice(p.start,p.end).join(''));assert.deepEqual(texts,expected);
  const p=reader.locator('.transcript-paragraph').nth(1);assert.equal(await p.locator('.transcript-segment').count(),zx._paragraphs[1].end_index-zx._paragraphs[1].start_index);return {paragraphs:texts.length,segments:zx.transcript.segments.length};
 });
 await check('local audio loads real metadata and paragraph timestamp seeks correctly',async()=>{
  const audio=reader.locator('audio');await audio.evaluate(a=>a.load());await page.waitForFunction(()=>document.querySelector('.context-reader audio')?.readyState>=1,{},{timeout:25000});
  const expected=zx._paragraphs[1].start_ms/1000;await reader.locator('.transcript-paragraph').nth(1).locator('button').first().click();await page.waitForFunction(t=>Math.abs(document.querySelector('.context-reader audio').currentTime-t)<1,expected);const result=await audio.evaluate(a=>({duration:a.duration,currentTime:a.currentTime,readyState:a.readyState}));await audio.evaluate(a=>a.pause());assert(result.duration>0);return result;
 });
 await check('description-only episode preserves Quick pending and Deep/Framework empty states',async()=>{await select(sv);await tab('Quick Insight');assert.match(await reader.locator('.reading-scroll').innerText(),/轻量判断待处理/);for(const t of ['深度分析','分析方法']){await tab(t);assert.match(await reader.innerText(),/还没有已生成的深度分析/);}await tab('节目来源');assert.match(await reader.innerText(),/Description-only/);assert.equal(await reader.locator('.transcript-toggle').count(),0);});
 await check('WeChat source body matches stored original text',async()=>{const article=state.items.find(i=>i.kind==='article');assert(article);await page.getByRole('button',{name:/^All Articles/}).click();await page.locator('.feed-row').filter({has:page.locator('h3',{hasText:article.title.replace(/^\[[^\]]+\]\s*/,'')})}).first().click();await tab('原文与图片');const paragraphs=await reader.locator('.source-body > p').allTextContents();assert(paragraphs.length);const chars=Array.from(article.content.text);const expected=article.evidence.filter(e=>e.kind==='text').map(e=>chars.slice(e.locator.start,e.locator.end).join(''));assert.deepEqual(paragraphs,expected);return {paragraphs:paragraphs.length};});
 await check('search E227 returns two distinct real shows',async()=>{await page.getByLabel('Search articles, podcasts, insights').fill('E227');await page.waitForFunction(()=>document.querySelectorAll('.retrieval-result').length===2);const headings=await page.locator('.retrieval-result > h3').allTextContents();assert.equal(new Set(headings).size,2);await page.getByLabel('Clear search').click();return headings;});
 await check('Daily Brief and My Insights retained saved analysis/framework navigation',async()=>{await page.getByRole('button',{name:/^Daily Brief/}).click();await page.getByRole('tablist',{name:'Daily Brief collections'}).waitFor();await page.getByRole('tab',{name:/最近发布/}).waitFor();await page.getByRole('button',{name:/^My Insights/}).click();assert(await page.locator('.knowledge-object').count());await page.locator('.knowledge-object').first().click();await reader.locator('#framework-candidate').waitFor();await page.getByRole('button',{name:/已保存分析 ·/}).click();await page.locator('.knowledge-object').first().click();await reader.getByText('已保存快照 · 未确认',{exact:true}).waitFor();return {savedAnalyses:state.saved_analyses.length,savedFrameworks:state.saved_frameworks.length};});
 assert.deepEqual(report.console,[],'real app navigation must have no console errors/warnings');
 // API interception below changes only this disposable browser response, never disk/Store.
 const successSvg='<svg xmlns="http://www.w3.org/2000/svg" width="80" height="80"><rect width="80" height="80" fill="#9b7158"/></svg>';
 let artworkFailures=0; await page.route('**/qa-artwork/**',r=>r.request().url().endsWith('broken.svg')&&artworkFailures++===0?r.abort('failed'):r.fulfill({contentType:'image/svg+xml',body:successSvg}));
 let injected;
 await page.route('**/api/state',r=>r.fulfill({contentType:'application/json',body:JSON.stringify(injected||state)}));
 await check('missing artwork has explicit accessible fallback',async()=>{injected=structuredClone(state);const item=injected.items.find(i=>i._key===zx._key);delete item._podcast_artwork;await loaded();await select(item);await reader.getByRole('img',{name:'节目封面暂不可用'}).waitFor();assert.equal(await reader.locator('img.podcast-artwork').count(),0);});
 await check('broken artwork falls back; switching to different URL recovers image',async()=>{injected=structuredClone(state);injected.items.find(i=>i._key===zx._key)._podcast_artwork=BASE+'/qa-artwork/broken.svg';injected.items.find(i=>i._key===sv._key)._podcast_artwork=BASE+'/qa-artwork/working.svg';await loaded();await select(zx);await reader.getByRole('img',{name:'节目封面暂不可用'}).waitFor();await select(sv);await page.waitForFunction(()=>{const i=document.querySelector('.episode-identity img');return i?.complete&&i.naturalWidth>0});assert.equal(await reader.locator('img.podcast-artwork').getAttribute('src'),BASE+'/qa-artwork/working.svg');await select(zx);await page.waitForFunction(()=>{const i=document.querySelector('.episode-identity img');return i?.complete&&i.naturalWidth>0});assert.equal(await reader.locator('img.podcast-artwork').getAttribute('src'),BASE+'/qa-artwork/broken.svg');});
 await check('same failed artwork URL on a different episode retries successfully',async()=>{artworkFailures=0;injected=structuredClone(state);for(const i of injected.items.filter(i=>i.kind==='episode'))i._podcast_artwork=BASE+'/qa-artwork/broken.svg';await loaded();await select(zx);await reader.getByRole('img',{name:'节目封面暂不可用'}).waitFor();await select(sv);await page.waitForFunction(()=>{const i=document.querySelector('.episode-identity img');return i?.complete&&i.naturalWidth>0});});
 await check('historical Saved/Framework snapshot cannot borrow current show or artwork',async()=>{
  injected=structuredClone(state);const retained=injected.saved_analyses.find(r=>r.item===zx._key);assert(retained);if(!injected.saved_frameworks.some(r=>r.item===zx._key))injected.saved_frameworks.push({...structuredClone(retained),framework_id:'TEST_ONLY-historical-framework',parent_analysis_id:retained.analysis.analysis_id,parent_analysis:retained.analysis,framework:retained.analysis.transferable_framework});const current=injected.items.find(i=>i._key===zx._key);current._source_label='TEST_ONLY current show';current._podcast_artwork=BASE+'/qa-artwork/current.svg';
  for(const row of [...injected.saved_analyses,...injected.saved_frameworks].filter(r=>r.item===zx._key)){row.source_snapshot.podcast={...row.source_snapshot.podcast,show_name:'TEST_ONLY historical show'};delete row.source_snapshot._podcast_artwork;delete row.source_snapshot._source_label;row.source_revision='TEST_ONLY older revision';row._presentation={_source_label:'TEST_ONLY historical show'};}
  await loaded();await page.getByRole('button',{name:/^My Insights/}).click();
  const frame=injected.saved_frameworks.find(f=>f.item===zx._key);assert(frame);await page.locator('.knowledge-object').filter({has:page.locator('h3',{hasText:frame.framework.name})}).click();assert.equal(await reader.locator('.episode-identity strong').innerText(),'TEST_ONLY historical show');assert.equal(await reader.locator('img.podcast-artwork').count(),0);await reader.getByRole('img',{name:'节目封面暂不可用'}).waitFor();
  await page.getByRole('button',{name:/已保存分析 ·/}).click();await page.locator('.knowledge-object').filter({has:page.locator('h3',{hasText:zx.title.replace(/^\[[^\]]+\]\s*/,'')})}).click();assert.equal(await reader.locator('.episode-identity strong').innerText(),'TEST_ONLY historical show');assert.equal(await reader.locator('img.podcast-artwork').count(),0);
 });
 assert.equal(report.blockedMutations.length,0,'ordinary navigation must never attempt POST');assert.deepEqual(report.pageErrors,[]);assert.equal(report.console.length,2,'only two deliberate broken image console errors expected');assert(report.console.every(e=>e.type==='error'&&e.text==='Failed to load resource: net::ERR_FAILED'));report.expectedConsoleErrors='Two deliberately aborted TEST_ONLY artwork requests; normal matrix/regressions have zero console errors/warnings.';report.status='PASS';
 }catch(e){report.status='FAIL';report.error=e.stack;await shot('failure').catch(()=>{});process.exitCode=1;}finally{await fs.writeFile(path.join(OUT,'results.json'),JSON.stringify(report,null,2));await browser.close();console.log(JSON.stringify({status:report.status,matrix:report.matrix.length,checks:report.checks.map(c=>({name:c.name,status:c.status})),error:report.error,output:OUT},null,2));}
})();
