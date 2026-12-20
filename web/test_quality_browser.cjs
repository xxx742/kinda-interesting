/* Real Store, read-only QA. No refresh, generation, feedback or history writes. */
const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
const fs=require('fs'),path=require('path'),assert=require('assert/strict');
const BASE=process.env.BASE_URL||'http://127.0.0.1:4381';
const OUT=process.env.QA_OUTPUT||'/tmp/pi-quality-lab-pepsi';
(async()=>{
 fs.mkdirSync(OUT,{recursive:true});
 const browser=await chromium.launch({channel:'chrome',headless:true});
 const report={checks:[],errors:[],warnings:[],blockedWrites:[],browser:'Chrome / Playwright',base:BASE};
 try{
  const page=await browser.newPage({viewport:{width:1440,height:1000}});
  page.setDefaultTimeout(12000);
  page.on('pageerror',e=>report.errors.push(e.message));
  page.on('console',m=>{if(m.type()==='error')report.errors.push(m.text());if(m.type()==='warning')report.warnings.push(m.text())});
  await page.route('**/api/**',r=>{
   if(r.request().method()==='GET')return r.continue();
   report.blockedWrites.push(r.request().url());return r.fulfill({status:403,body:'read-only QA'});
  });
  const state=await(await page.request.get(BASE+'/api/state')).json();
  assert.equal(state.refresh.running,false);
  const pepsi=state.items.find(i=>i.title.includes('百事为什么没能留住肯德基'));assert(pepsi);
  assert(!state.daily_brief.picks.some(p=>p.item_key===pepsi._key));
  assert(!state.editorial.picks.some(p=>p.item_key===pepsi._key));
  assert(state.daily_brief.grounding_issues.some(p=>p.item_key===pepsi._key&&p.status==='INVALID'));
  await page.goto(BASE);await page.locator('.feed-row').first().waitFor();
  assert.equal(await page.title(),'Personal Insight');assert.equal(page.url(),BASE+'/');
  for(const nav of ['Daily Brief','All Articles']){
   await page.getByRole('button',{name:new RegExp('^'+nav)}).click();
   await page.locator('.feed-heading h1').filter({hasText:nav}).waitFor();
   const row=page.locator('.feed-row').filter({hasText:'百事为什么没能留住肯德基'});
   assert.equal(await row.count(),1);
   assert(!/Agent|Muse|A\/B/.test(await row.innerText()));
   assert(!(await row.locator('.row-tags').innerText()).includes('编辑推荐'));
   if(nav==='Daily Brief')assert(await page.getByText('近期内容回退，未经模型策选',{exact:false}).isVisible());
   await row.click();await page.locator('.editorial-grounding-status').waitFor();
   const quick=await page.locator('.quick-reading').innerText();
   assert(quick.includes('已隔离'));assert(!/Agent|Muse|A\/B/.test(quick));
   assert(quick.includes('合同')||quick.includes('渠道'));
   await page.screenshot({path:path.join(OUT,nav.replaceAll(' ','-')+'-quick.png')});
   report.checks.push({nav,feed:'recent/core judgment; no editorial label',quick:'quarantined; commercial Quick retained',status:'PASS'});
   await page.getByRole('button',{name:'Close reader',exact:true}).click();
  }
  assert.equal(await page.locator('vite-error-overlay,nextjs-portal').count(),0);
  assert.deepEqual(report.errors,[]);assert.deepEqual(report.blockedWrites,[]);
  report.status='PASS';
 }catch(e){report.status='FAIL';report.error=e.stack;process.exitCode=1}
 finally{fs.writeFileSync(path.join(OUT,'browser-quality.json'),JSON.stringify(report,null,2));await browser.close();console.log(JSON.stringify(report))}
})();
