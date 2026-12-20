/* TEST_ONLY, read-only: computed typography roles and screenshots for the Books / model A/B (docs/TYPOGRAPHY_STANDARD.md).
   Every non-GET request is refused, so nothing is imported, saved or generated. Screenshots contain private book pages and
   are written outside Git (QA_OUTPUT, default <data root>/qa/ab-4393). Run against 4393 with ASSERT=1; against 4392 to record. */
const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
const fs=require('fs'),path=require('path'),assert=require('assert/strict');
const BASE=process.env.BASE_URL||'http://127.0.0.1:4393',OUT=process.env.QA_OUTPUT||path.join(__dirname,'..','private-data','qa','ab-4393'),STRICT=process.env.ASSERT==='1';
const TAG=new URL(BASE).port;
const EXPECT={
 'book text':{family:'Georgia',size:'17px',line:'30px',weight:'400'},
 'pdf text':{family:'Georgia',size:'15px',line:'26px',weight:'400'},
 'reader title':{family:'Georgia',size:'29px',line:'38px',weight:'500'},
 'card title':{family:'Georgia',size:'19px',line:'28px',weight:'500'},
 'card summary':{family:'-apple-system',size:'13px',line:'20px',weight:'400'},
 'card source':{family:'-apple-system',size:'10px',line:'15px'},
 'boundary note':{family:'-apple-system',size:'13px',line:'21px'},
 'locator':{family:'-apple-system',size:'10px',line:'15px'},
 'import summary':{family:'-apple-system',size:'13px',line:'20px',weight:'600'},
 'import text':{family:'-apple-system',size:'13px',line:'21px',weight:'400'},
 'import label':{family:'-apple-system',size:'13px',line:'22px',weight:'400'},
 'toast':{family:'-apple-system',size:'13px',line:'22px',weight:'400'},
 'update notice':{family:'-apple-system',size:'13px',line:'22px',weight:'400'},
};
(async()=>{
 fs.mkdirSync(OUT,{recursive:true});
 const browser=await chromium.launch({channel:'chrome',headless:true});const report={base:BASE,roles:[],tabs:{},errors:[],failures:[]};
 try{for(const theme of ['light','dark']){
  const page=await browser.newPage({viewport:{width:1440,height:900},colorScheme:theme});page.setDefaultTimeout(15000);
  page.on('pageerror',e=>report.errors.push(e.message));
  // Non-GET never reaches the server. /api/refresh answers a mocked busy reply so the error notice can be measured.
  await page.route('**/api/**',r=>r.request().method()==='GET'?r.continue():r.fulfill({status:r.request().url().endsWith('/api/refresh')?409:403,contentType:'application/json',body:JSON.stringify({error:r.request().url().endsWith('/api/refresh')?'刷新正在进行，请等待完成。':'read-only QA'})}));
  const style=async(label,selector)=>{const loc=page.locator(selector).first();if(!await loc.count()){report.roles.push({theme,label,missing:true});return}
   const s=await loc.evaluate(el=>{const c=getComputedStyle(el);return {family:c.fontFamily.split(',')[0].replace(/["']/g,'').trim(),size:c.fontSize,line:c.lineHeight,weight:c.fontWeight}});
   report.roles.push({theme,label,...s});const want=EXPECT[label];
   if(STRICT&&want)for(const k of Object.keys(want))if(s[k]!==want[k])report.failures.push(`${theme} ${label}: ${k} ${s[k]} ≠ ${want[k]}`)};
  const shot=async name=>page.screenshot({path:path.join(OUT,`${TAG}-${theme}-${name}.png`)});
  const overflow=async name=>{if(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth+1))report.failures.push(`${theme} ${name}: horizontal overflow`)};
  await page.goto(BASE);await page.waitForSelector('.editorial-app');
  await page.getByRole('button',{name:/Library/}).first().click();await page.getByRole('tab',{name:'Books'}).click();await page.waitForSelector('.book-edition-card');
  await style('card title','.book-edition-card h3');await style('card source','.book-edition-card small');await shot('books-list');await overflow('books-list');
  await page.locator('.book-intake summary').first().click();await page.waitForTimeout(200);
  await style('import summary','.book-intake summary');await style('import text','.book-intake p');await style('import label','.book-intake label');
  const clipped=await page.evaluate(()=>{const d=document.querySelector('.book-intake'),p=d?.closest('.collection-panel');return d&&p?[...d.querySelectorAll('p,label')].some(e=>e.getBoundingClientRect().right>p.getBoundingClientRect().right+1):false});
  if(clipped)report.failures.push(`${theme} book import: text extends past the collection column`);
  await shot('books-import');await page.locator('.book-intake summary').first().click();
  // Error notices overlay the top-right and never move the page.
  await page.getByRole('button',{name:/Daily Brief/}).first().click();await page.waitForTimeout(600);
  const before=await page.evaluate(()=>document.querySelector('.collection-panel')?.getBoundingClientRect().top);
  const update=page.getByRole('button',{name:'更新今日'});
  if(await update.isEnabled()){await update.click();await page.waitForSelector('.app-toast');
   const after=await page.evaluate(()=>document.querySelector('.collection-panel')?.getBoundingClientRect().top);
   const box=await page.locator('.app-toast').first().boundingBox();
   if(after!==before)report.failures.push(`${theme} error notice shifted the page by ${after-before}px`);
   if(!(box.y<140&&box.x+box.width>1440-40))report.failures.push(`${theme} toast is not top-right: ${JSON.stringify(box)}`);
   await style('toast','.app-toast');await shot('error-toast');await page.locator('.app-toast-close').first().click();}
  else report.tabs.toast='Update disabled; toast not measured';
  // Update status is a top-right notice, never a toolbar chip.
  if(await page.locator('.job-chip').count())report.failures.push(`${theme} update status is back in the toolbar`);
  await style('update notice','.app-toast.is-notice, .app-toast.is-progress');
  await page.getByRole('button',{name:/Library/}).first().click();await page.getByRole('tab',{name:'Books'}).click();await page.waitForSelector('.book-edition-card');
  await page.locator('.book-edition-card',{hasText:'Principles of Scientific Management'}).click();await page.waitForSelector('.book-overview');await shot('taylor-overview');
  // A book opens on 全书骨架; 原文 opens a chapter, and the chapter list moves between chapters.
  await page.getByRole('tab',{name:'原文'}).click();await page.waitForSelector('.book-chapter-nav');
  await page.locator('.book-chapter-nav button',{hasText:/^CHAPTER I$/}).first().click();await page.waitForSelector('.book-chapter section p');await page.waitForTimeout(800);
  report.tabs[theme]=await page.locator('.reader-tabs [role=tab]').allInnerTexts();
  await style('book text','.book-chapter section p');await style('reader title','.reader-title-group h1');
  await shot('taylor-ch1-source');await overflow('taylor-ch1-source');
  const deep=page.getByRole('tab',{name:'Deep Dive'});
  if(await deep.count()){await deep.click();await page.waitForTimeout(1200);await shot('taylor-ch1-deep');}
  const analysis=page.getByRole('tab',{name:'AI 解释'});
  if(await analysis.count()){await analysis.click();await page.waitForTimeout(800);await shot('taylor-ch1-ai-explanation');}
  const fw=page.getByRole('tab',{name:'Frameworks'});
  if(await fw.count()){await fw.click();await page.waitForTimeout(1200);await shot('taylor-ch1-frameworks');}
  const pp=page.locator('.book-edition-card',{hasText:'Power and Progress'});
  await page.getByRole('button',{name:/Library/}).first().click();await page.getByRole('tab',{name:'Books'}).click();await page.waitForSelector('.book-edition-card');
  if(await pp.count()){
   await pp.click();await page.waitForSelector('.book-overview');await shot('pp-overview');
   await page.getByRole('tab',{name:'原文'}).click();await page.waitForSelector('.book-chapter-nav');
   await page.locator('.book-chapter-nav button',{hasText:'1 Control over Technology'}).first().click();
   // PDF reader (option C): page and text side by side; a paragraph click highlights it on the page.
   await page.waitForSelector('.pdf-pagebox canvas',{timeout:30000});
   const para=page.locator('.pdf-text-column section',{hasText:'productivity bandwagon'}).first();await para.click();await page.waitForTimeout(1500);
   if(!(await page.locator('.textLayer span.pdf-hit').count()))report.failures.push(`${theme} pdf reader: paragraph not highlighted on the page`);
   await style('pdf text','.pdf-text-column p');await shot('pp-ch1-page-view');await overflow('pp-ch1');
  }else report.tabs.pdf='Power and Progress not imported on this server';
  await page.goto(BASE+'/?pi_settings=models');await page.waitForTimeout(2500);await shot('settings-models');await overflow('settings-models');
  await page.goto(BASE);await page.waitForSelector('.editorial-app');await page.getByRole('button',{name:/Library/}).first().click();await page.waitForSelector('.collection-card p');
  await style('card summary','.feed-row .card-copy p, .collection-card p');await shot('library-all');
  await page.close();
 }}finally{await browser.close()}
 fs.writeFileSync(path.join(OUT,`${TAG}-report.json`),JSON.stringify(report,null,1));
 console.log(JSON.stringify({base:BASE,tabs:report.tabs,failures:report.failures,errors:report.errors.slice(0,5),out:OUT},null,1));
 if(STRICT){assert.deepEqual(report.failures,[]);assert.deepEqual(report.errors,[])}
})().catch(e=>{console.error(e);process.exit(1)});
