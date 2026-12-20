/* TEST_ONLY: read-only DOM/computed-style and screenshot checks. */
const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
const fs=require('fs'),path=require('path'),assert=require('assert/strict');
const BASE=process.env.BASE_URL||'http://127.0.0.1:4382',OUT=process.env.QA_OUTPUT||'/tmp/pi-visual-contract';
(async()=>{fs.mkdirSync(OUT,{recursive:true});const browser=await chromium.launch({channel:'chrome',headless:true});const report={matrix:[],errors:[]};try{
 const page=await browser.newPage();page.setDefaultTimeout(12000);page.on('pageerror',e=>report.errors.push(e.message));
 await page.route('**/api/**',r=>r.request().method()==='GET'?r.continue():r.fulfill({status:403,body:'read-only QA'}));
 const style=async(selector)=>page.locator(selector).first().evaluate(el=>{const s=getComputedStyle(el);return {font:s.fontFamily,size:s.fontSize,line:s.lineHeight,weight:s.fontWeight,color:s.color,scrollbar:s.scrollbarWidth}});
 for(const width of [1440,390])for(const theme of ['light','dark']){
  await page.setViewportSize({width,height:1000});const state=await(await page.request.get(BASE+'/api/state')).json();await page.goto(BASE);await page.waitForFunction(n=>document.querySelector('.nav-foot')?.textContent.includes(n+' 条内容'),state.items.length);await page.getByLabel('颜色主题').selectOption(theme);
  let pageHeading,contentHeading;
  for(const nav of ['Daily Brief','All Articles','My Insights']){
   await page.getByRole('button',{name:new RegExp('^'+nav)}).click();await page.locator('.feed-heading h1').filter({hasText:nav}).waitFor();
   const h1=await style('.feed-heading h1');assert.equal(h1.size,'28px');assert.equal(h1.line,'35px');const slogan=await style('.brand-slogan');assert.equal(slogan.size,'13px');assert.equal(slogan.weight,'500');const brand=await style('.wordmark');assert.equal(brand.size,'22px');assert.equal(brand.weight,'700');if(width===1440)assert.equal(await page.locator('.studio-nav').evaluate(e=>e.getBoundingClientRect().width),204);if(pageHeading)assert.deepEqual(h1,pageHeading);else pageHeading=h1;
   assert(await page.getByText('值得留意，值得想深。',{exact:true}).first().isVisible());
   assert(await page.locator('.wordmark').isVisible());
   if(nav==='Daily Brief'){assert.equal(await page.locator('.feed-heading .eyebrow').innerText(),'发现 · DISCOVER');assert.equal(await page.locator('.feed-heading').getByText('值得留意，值得想深。',{exact:true}).count(),0);assert.equal(await page.locator('.feed-heading').getByText('A SMALL BRIEF. A WIDER VIEW.',{exact:true}).count(),0);}
   const titles=page.locator('.feed-row h3,.knowledge-object h3');if(await titles.count()){
    const h=await style('.feed-row h3,.knowledge-object h3');assert.equal(h.size,'20px');if(contentHeading)assert.deepEqual(h,contentHeading);else contentHeading=h;
   }
   const scroll=await style('.intelligence-feed');assert.equal(scroll.scrollbar,'thin');
   assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
   await page.screenshot({path:path.join(OUT,`${width}-${theme}-${nav.replaceAll(' ','-')}.png`)});
   report.matrix.push({width,theme,nav,h1,contentHeading,scrollbar:scroll.scrollbar,status:'PASS'});
  }
  await page.getByRole('button',{name:/^All Articles/}).click();await page.getByLabel('Search articles, podcasts, insights').fill('E227');await page.waitForFunction(()=>document.querySelectorAll('.retrieval-result').length===2);
  const searchTitle=await style('.retrieval-result>h3');assert.deepEqual(searchTitle,contentHeading);
  await page.getByRole('button').filter({hasText:'E227 疲惫经济学'}).first().click();
  assert.match(await page.locator('.reader-top>div:first-child').innerText(),/知行小酒馆/);
  const reading=await style('.reading-scroll');assert.equal(reading.scrollbar,'thin');
  await page.getByRole('button',{name:'节目来源',exact:true}).click();
  const overflow=await page.locator('.reading-scroll').evaluate(el=>{const before=el.scrollTop;el.scrollTop=el.scrollHeight;return {before,after:el.scrollTop,hasOverflow:el.scrollHeight>el.clientHeight}});
  assert(overflow.hasOverflow&&overflow.after>overflow.before,'native scrolling remains operational');
  await page.screenshot({path:path.join(OUT,`${width}-${theme}-search-source.png`)});
  report.matrix.push({width,theme,nav:'Search / long Source',searchTitle,reading,overflow,status:'PASS'});
 }
 assert.equal(report.matrix.length,16);assert.deepEqual(report.errors,[]);report.status='PASS';
 }catch(e){report.status='FAIL';report.error=e.stack;process.exitCode=1}finally{fs.writeFileSync(path.join(OUT,'visual-contract.json'),JSON.stringify(report,null,2));await browser.close();console.log(JSON.stringify({status:report.status,states:report.matrix.length,error:report.error}))}})();
