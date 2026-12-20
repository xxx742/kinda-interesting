import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {netClass,netMark,NET_CLASSES} from './src/net-position.js';

const net2={
 articles:[{key:'bridge',mids:['M01','M02','M03'],bridge:true},{key:'one',mids:['M01'],bridge:false},{key:'one-pool',mids:['M02'],bridge:false}],
 by_source:{bridge:{points:3,pool:0,mids:['M01','M02','M03'],bridge:true},'one':{points:2,pool:0,mids:['M01'],bridge:false},'one-pool':{points:3,pool:2,mids:['M02'],bridge:false},
  pooled:{points:2,pool:2,mids:[],bridge:false},empty:{points:0,pool:0,mids:[],bridge:false},unattached:{points:2,pool:0,mids:[],bridge:false}}};

test('the four Library positions and their order', ()=>{
 assert.deepEqual(NET_CLASSES.map(c=>c[1]),['桥','已连上','在池里','没读出点']);
 assert.deepEqual(['bridge','one','one-pool','pooled','empty','unattached','never-seen'].map(k=>netClass(net2,k)),['bridge','linked','linked','pool','none',null,null]);
});
test('card mark wording follows the wireframe and hides when nothing is attached', ()=>{
 assert.equal(netMark(net2,'bridge'),'● 连到 3 个问题');
 assert.equal(netMark(net2,'one'),'◐ 1 个问题');
 assert.equal(netMark(net2,'one-pool'),'◐ 1 个问题 · 2 个点在池里');
 assert.equal(netMark(net2,'pooled'),'○ 只有池里的点');
 for(const k of ['empty','unattached','never-seen'])assert.equal(netMark(net2,k),'');
 assert.equal(netMark(null,'bridge'),'');
});
test('an old server without by_source still classifies by articles alone', ()=>{
 const old={articles:net2.articles};
 assert.equal(netClass(old,'bridge'),'bridge');assert.equal(netClass(old,'one-pool'),'linked');assert.equal(netMark(old,'one-pool'),'◐ 1 个问题');assert.equal(netClass(old,'pooled'),null);
});
test('rail has four items and the net line; Library tabs are All/Articles/Podcasts/Books with the 4420 filter plus 在网里的位置', ()=>{
 const shell=readFileSync(new URL('./src/workspace-shell.jsx',import.meta.url),'utf8'),main=readFileSync(new URL('./src/main.jsx',import.meta.url),'utf8');
 assert.doesNotMatch(shell,/'我的'/);
 assert.match(shell,/网里 \{q\} 个问题、\{pts\} 个点，池里另有/);
 assert.match(main,/items=\{\[\["content","全部",libraryTotal[^\]]*\],\["articles","文章",[^\]]*\],\["podcasts","播客",[^\]]*\],\["books","书",[^\]]*\]\]\}/); // v4.1 (batch B): counts follow the labels
 assert.doesNotMatch(main,/\["saved","已保存"\]/);assert.doesNotMatch(main,/library-body|libraryWide|filterSide|library-tabs-row|搜索结果命中/);
 assert.match(main,/<summary>筛选来源、日期与内容类型/);assert.match(main,/aria-label="在网里的位置"/);assert.match(main,/<option value="all">全部位置<\/option>/);
 assert.match(main,/当前集合/);
});
test('list rows (v2.3 / v4.4, batch B): 来源 · 类型 · 日期 → 标题 → dots line; the old pill is gone', ()=>{
 const main=readFileSync(new URL('./src/main.jsx',import.meta.url),'utf8'),lists=readFileSync(new URL('./src/viz-lists.jsx',import.meta.url),'utf8');
 assert.match(main,/<FeedListRow [^>]*meta=\{rowMeta\(/);assert.doesNotMatch(main,/className="net-mark"/);
 assert.match(lists,/vz-li-meta[^]*vz-li-title[^]*PointsLine/);const data=readFileSync(new URL('./src/viz-data.js',import.meta.url),'utf8');assert.match(data,/'挂在'/);assert.match(data,/等着挂进网/);assert.match(lists,/vz-pointsline-text.*\{text\}/);
});
test('网 toolbar: no own search, depth labels 问题 / 问题 + 文章 / 全部 after 显示, pool toggle lives bottom-right on stage, no old-links UI', ()=>{
 const page=readFileSync(new URL('./src/net-page.jsx',import.meta.url),'utf8'),panel=readFileSync(new URL('./src/net-panel.jsx',import.meta.url),'utf8');
 assert.doesNotMatch(page,/type="search"|搜索问题、来源|net-res/);
 assert.match(page,/\['shallow','问题'\],\['deep','问题 \+ 文章'\],\['system','全部'\]/);assert.match(page,/net-stats/); // v3.1 (batch B): the stats line replaces the 显示 label
 assert.match(page,/适配视图/);
 const tb=page.slice(page.indexOf('className="net-tb"'),page.indexOf('</div>',page.indexOf('适配视图')));assert.doesNotMatch(tb,/显示旧连接|池里还有/);
 assert.doesNotMatch(panel,/net-old-link|显示旧连接|池里还有/);
 assert.match(page,/net-pool-toggle[^]*池里还有 \{d\.pool_unattached\} 个点没连上/);
 assert.doesNotMatch(page,/旧连接|oldLinks|oldOpen/);
});
test('今日 card groups: points show their source link (opens the Reader), no 凭什么 / 原文 toggles, no Mxx codes, links never wrap', ()=>{
 const src=readFileSync(new URL('./src/today-band.jsx',import.meta.url),'utf8'),css=readFileSync(new URL('./src/youdianyisi.css',import.meta.url),'utf8');
 assert.match(src,/来自 /);assert.match(src,/onOpen\?\.\(row\.key\)/);assert.match(src,/长出新问题/);assert.match(src,/挂进已有问题/);assert.match(src,/留在池里/);assert.match(src,/值得读透/);
 assert.doesNotMatch(src,/凭什么|BandPicture|今天的新点|\bM\d\d\b/);
 assert.match(css,/\.yds-today \.yds-fold, \.yds-today \.yds-link \{[^}]*white-space:nowrap; flex-shrink:0/);
 assert.match(src,/className="yds-link"/);
});
