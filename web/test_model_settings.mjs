import test from 'node:test';import assert from 'node:assert/strict';
import {canon,updateChoice,mixLabel,updatePayload,modelRouteLabel,SETTINGS_TABS,MODEL_TABS,settingsTabFromSearch,diagnosticStatusLabel,rowValue,sourceStatusLine,syncDay,GEMINI_SPLIT,UPDATE_STAGES,describeDefaultModel,updateAllowanceNote,firstUpdateCostNote,noChannelGuide,NO_MODEL_CHANNEL,channelCatalog,settingsColumnSummaries} from './src/model-settings.js';
import fs from 'node:fs';
const all=m=>Object.fromEntries(UPDATE_STAGES.map(s=>[s,m]));
test('a single model sets all five Update stages',()=>{
 assert.deepEqual(updatePayload('luna'),{action:'model',screening_model:'luna',focus_model:'luna',quick_model:'luna',cards_model:'luna',attach_model:'luna'});
 assert.deepEqual(updatePayload('sol61'),{action:'model',...Object.fromEntries(['screening','focus','quick','cards','attach'].map(s=>[s+'_model','sol61']))});
 assert.deepEqual(updatePayload('deepseek'),{action:'model',screening_model:'deepseek',focus_model:'deepseek',quick_model:'deepseek',cards_model:'deepseek',attach_model:'deepseek'});
 assert.equal(updateChoice(all('deepseek')),'deepseek');
});
test('a connected route with no successful run is labeled unverified',()=>{
 assert.equal(modelRouteLabel('IMPLEMENTED_UNVERIFIED'),'已接通 · 未验证');
 assert.equal(modelRouteLabel('MISSING_AUTHORIZATION'),'缺少授权');
});
test('Gemini 4 is one entry that splits like AGY_DEFAULT: fast for screening, quick and cards',()=>{
 const p=updatePayload('hydrogen');
 assert.deepEqual(p,{action:'model',screening_model:'hydrogen_low',focus_model:'hydrogen',quick_model:'hydrogen_low',cards_model:'hydrogen_low',attach_model:'hydrogen'});
 assert.equal(updateChoice(GEMINI_SPLIT),'hydrogen');
 assert.equal(updateChoice(all('hydrogen')),'hydrogen');
 assert.equal(updateChoice({...GEMINI_SPLIT,cards:'sol61'}),'mix');
 assert.equal(updateChoice(all('hydrogen_low')),'mix');
});
test('mixed detection, luna56 counted as Luna 6, and the mix label names the real combination',()=>{
 assert.equal(updateChoice(all('luna')),'luna');assert.equal(updateChoice(all('luna56')),'luna');assert.equal(updateChoice(all('sol61')),'sol61');
 const mix={screening:'luna',focus:'luna56',quick:'luna',cards:'sol61',attach:'sol61'};
 assert.equal(updateChoice(mix),'mix');
 assert.equal(mixLabel(mix),'现在的组合：初筛到速览 Luna 6，卡片与挂接 Sol 6.2');
 assert.equal(mixLabel({screening:'luna',focus:'sol61',quick:'luna',cards:'luna',attach:'luna'}),'现在的组合：初筛 Luna 6，选推荐 Sol 6.2，速览到挂接 Luna 6');
 assert.equal(updateChoice({}),'mix');
 assert.equal(canon('luna56'),'luna');assert.equal(rowValue('luna56'),'luna');assert.equal(rowValue('hydrogen_low'),'hydrogen');assert.equal(rowValue('sol61'),'sol61');
 assert.ok(!/luna56|hydrogen/.test(mixLabel(all('hydrogen_low'))));
});
test('source status line: one short Chinese line per status, never a code, English text or URL',()=>{
 const at='2026-12-11T10:46:32+00:00';
 assert.equal(syncDay(at),'12/11');
 assert.equal(sourceStatusLine({status:'SUCCESS',created:30},at),'12/11 同步 · 新 30 条');
 assert.equal(sourceStatusLine({status:'SUCCESS_WITH_NEW_ITEMS'},at),'12/11 同步 · 有新内容');
 assert.equal(sourceStatusLine({status:'SUCCESS_NO_NEW_ITEMS',created:0},at),'12/11 同步 · 没有新内容');
 assert.equal(sourceStatusLine({status:'SUCCESS',created:0,message:''},at),'12/11 同步 · 没有新内容');
 assert.equal(sourceStatusLine({status:'INCOMPLETE_CONTENT',message:'Feed returned no articles; successful transport does not prove source supply/coverage'},at),'12/11 同步 · 源站没返回文章');
 assert.equal(sourceStatusLine({status:'SUCCESS',created:0,message:'源站拒绝访问 RSS；本次经 Apple 播客目录获取'},at),'12/11 同步 · 没有新内容 · 经 Apple 播客目录获取');
 for(const [status,text] of [['AUTH_REQUIRED','需要来源凭据'],['SOURCE_UNAVAILABLE','连不上源站'],['FAILED','同步没完成'],['SOURCE_REFUSED','源站拒绝访问，每次更新仍会试一次']])assert.equal(sourceStatusLine({status},at),'12/11 同步 · '+text);
 assert.equal(sourceStatusLine({status:'SOMETHING_ELSE'},at),'12/11 同步 · 状态未知');
 assert.equal(sourceStatusLine(undefined,at),'尚无同步记录');
 assert.equal(sourceStatusLine({status:'SUCCESS',created:2},null),'已同步 · 新 2 条');
 assert.equal(syncDay('2026-12-11T23:30:00+00:00'),'12/12'); // Paris day, not UTC
 for(const st of ['SUCCESS','SUCCESS_WITH_NEW_ITEMS','SUCCESS_NO_NEW_ITEMS','INCOMPLETE_CONTENT','AUTH_REQUIRED','SOURCE_UNAVAILABLE','FAILED','SOURCE_REFUSED','X'])assert.doesNotMatch(sourceStatusLine({status:st,message:'Feed returned'},at),/[A-Z]{4,}|Feed|https?:/);
});
test('settingsTabFromSearch defaults to first tab across sources/models/data, accepts known pi_tab, and diagnosticStatusLabel maps to 3 plain Chinese words',()=>{
 assert.equal(MODEL_TABS.length,3);
 assert.deepEqual(SETTINGS_TABS.sources.map(t=>t[0]),['subscribed','add','sync']);
 assert.deepEqual(SETTINGS_TABS.models.map(t=>t[0]),['keys','stages','diagnostics']);
 assert.deepEqual(SETTINGS_TABS.data.map(t=>t[0]),['updates','storage','export']);
 assert.equal(settingsTabFromSearch('sources',''),'subscribed');
 assert.equal(settingsTabFromSearch('sources','?pi_settings=sources&pi_tab=add'),'add');
 assert.equal(settingsTabFromSearch('sources','?pi_settings=sources&pi_tab=sync'),'sync');
 assert.equal(settingsTabFromSearch('sources','?pi_settings=sources&pi_tab=unknown'),'subscribed');
 assert.equal(settingsTabFromSearch('models','?pi_settings=models'),'keys');
 assert.equal(settingsTabFromSearch('models','?pi_settings=models&pi_tab=stages'),'stages');
 assert.equal(settingsTabFromSearch('models','?pi_settings=models&pi_tab=diagnostics'),'diagnostics');
 assert.equal(settingsTabFromSearch('models','?pi_settings=models&pi_tab=unknown'),'keys');
 assert.equal(settingsTabFromSearch('data','?pi_settings=data'),'updates');
 assert.equal(settingsTabFromSearch('data','?pi_settings=data&pi_tab=storage'),'storage');
 assert.equal(settingsTabFromSearch('data','?pi_settings=data&pi_tab=export'),'export');
 assert.equal(settingsTabFromSearch('data','?pi_settings=data&pi_tab=unknown'),'updates');
 assert.equal(settingsTabFromSearch('appearance','?pi_settings=appearance&pi_tab=keys'),'');
 assert.equal(diagnosticStatusLabel('VERIFIED'),'可用');
 assert.equal(diagnosticStatusLabel('IMPLEMENTED_UNVERIFIED'),'未验证');
 assert.equal(diagnosticStatusLabel('MISSING_AUTHORIZATION'),'不可用');
 assert.equal(diagnosticStatusLabel('DISABLED_HERE'),'不可用');
 assert.equal(diagnosticStatusLabel(undefined),'不可用');
});

test('describeDefaultModel shows mixed without mutating saved stage settings',()=>{
 const original={
  stage_models:{screening:'hydrogen_low',quick:'hydrogen_low',focus:'hydrogen',cards:'hydrogen_low',attach:'luna',deep:'hydrogen'},
  skeleton_model:'hydrogen',
 };
 const snapshot=JSON.stringify(original);
 const res=describeDefaultModel(original);
 assert.equal(res.mixed,true);
 assert.equal(res.choice,'mix');
 assert.equal(res.label,'各环节不同 · 见高级');
 assert.match(res.description,/挂到网上.*Luna 6/);
 assert.equal(JSON.stringify(original),snapshot);
});

test('channelCatalog uses local catalog when present and marks fallback unconfirmed',()=>{
 const confirmed=channelCatalog({model_catalog:{codex:{models:[{id:'luna',slug:'gpt-6-luna',label:'Luna 6',confirmed:true}],unconfirmed:false}}},'codex');
 assert.equal(confirmed.unconfirmed,false);
 assert.equal(confirmed.models[0].label,'Luna 6');
 const fallbackCodex=channelCatalog({},'codex');
 assert.equal(fallbackCodex.unconfirmed,true);
 assert.ok(fallbackCodex.models.every(m=>m.confirmed===false));
 const fallbackAgy=channelCatalog({},'antigravity');
 assert.equal(fallbackAgy.unconfirmed,true);
 assert.equal(fallbackAgy.models[0].id,'hydrogen');
});

test('settings layout CSS aligns three-column collection and centered 840px measure with library',()=>{
 const css=fs.readFileSync(new URL('./src/editorial-workspace.css',import.meta.url),'utf8');
 assert.match(css,/\.workspace-grid\s*\{\s*display:grid;\s*grid-template-columns:min\(var\(--collection-user,var\(--collection\)\)/);
 assert.match(css,/\.settings-page\s+\.settings-panel\s*\{[^}]*max-width:var\(--reading-measure\);\s*margin:0 auto;/);
 const summaries=settingsColumnSummaries({
  settings:{
   sources:[{id:'s1',name:'测试源',removed:false}],
   research_focus:{questions:[],reader_profile:'AI 与组织'},
   manual_deep_models:{luna:{auth:'CHATGPT'}},
   gemini_quota:{available:true},
   model_keys:{deepseek:{set:true},api:{set:false}},
   stage_models:{screening:'hydrogen_low',quick:'hydrogen_low',focus:'hydrogen',cards:'hydrogen_low',attach:'luna',deep:'hydrogen'},
   skeleton_model:'hydrogen',
  },
  data:{refresh:{last_rss:{sources:[{name:'测试源',status:'FAILED'}]}}},
  storage:{total_bytes:1610612736,categories:[{id:'podcast_audio',bytes:779091968,cleanable:true}]},
  formatBytes:b=>`${Math.round(b/(1024*1024))} MB`,
 });
 assert.equal(summaries.sources.warn,true);
 assert.match(summaries.sources.summary,/1 个需要处理/);
 assert.match(summaries.models.summary,/各环节不同 · 3 种通道已就绪/);
 assert.match(summaries.data.summary,/可清理/);
});

test('card channel usage and explanation follow the same routes', () => {
 const stage_models = {screening:'luna', quick:'deepseek', deep:'sol61', connections:'hydrogen_low'};
 const mixed = describeDefaultModel({stage_models});
 assert.deepEqual([...mixed.channels], ['codex', 'deepseek', 'antigravity']);
 assert.match(mixed.description, /更新今日.*Luna 6、DeepSeek/);
 assert.match(mixed.description, /资料库关联.*Gemini 4/);
 const withoutGemini = describeDefaultModel({stage_models: {...stage_models, connections:'luna'}});
 assert.equal(withoutGemini.channels.has('antigravity'), false);
 assert.doesNotMatch(withoutGemini.description, /Gemini/);
});

test('wizard names the update allowance only when the selected channels are authorized', () => {
 const codex = {manual_deep_models:{luna:{auth:'CHATGPT',can_invoke:true}}};
 const agy = {gemini_quota:{available:true}};
 assert.match(updateAllowanceNote({...codex, ...agy, stage_models:all('luna')}), /ChatGPT 订阅额度/);
 assert.match(updateAllowanceNote({...agy, stage_models:GEMINI_SPLIT}), /Google AI 订阅额度/);
 assert.match(updateAllowanceNote({...codex, ...agy, stage_models:{...GEMINI_SPLIT, quick:'luna'}}), /Google AI 订阅额度.*ChatGPT 订阅额度/);
 assert.equal(updateAllowanceNote({manual_deep_models:{luna:{auth:'CHATGPT_LOGIN_REQUIRED',can_invoke:false}},stage_models:all('deepseek')}), NO_MODEL_CHANNEL);
 assert.match(updateAllowanceNote({...codex, stage_models:all('deepseek')}), /尚未授权/);
});

test('firstUpdateCostNote names configured ready models and avoids Luna/Sol when unconfigured', () => {
 assert.doesNotMatch(firstUpdateCostNote({stage_models:all(null)}), /Luna|Sol|其他模型/);
 assert.match(firstUpdateCostNote({stage_models:all(null)}), /设置 → 模型/);
 assert.match(firstUpdateCostNote({model_keys:{deepseek:{set:true}},stage_models:all('deepseek')}), /发给 DeepSeek。/);
 assert.match(firstUpdateCostNote({gemini_quota:{available:true},stage_models:GEMINI_SPLIT}), /发给 Gemini 4。/);
 assert.match(firstUpdateCostNote({model_keys:{api:{set:true}},api_model:{model:'gpt-4.1-mini'},stage_models:all('api')}), /发给 gpt-4\.1-mini。/);
 assert.match(firstUpdateCostNote({manual_deep_models:{luna:{can_invoke:true}},stage_models:{...all('luna'),cards:'sol61',attach:'sol61'}}), /发给 Luna 6、Sol 6\.2。/);
});

test('noChannelGuide explains API key when neither Codex nor Antigravity is installed', () => {
 const neither = noChannelGuide({
  manual_deep_models:{luna:{status:'CLI_NOT_INSTALLED',can_invoke:false}},
  gemini_quota:{available:false,message:'未安装 Antigravity。'},
 });
 assert.equal(neither.neitherInstalled, true);
 assert.match(neither.text, /API Key/);
 const signedOut = noChannelGuide({
  manual_deep_models:{luna:{status:'CHATGPT_LOGIN_REQUIRED',can_invoke:false}},
  gemini_quota:{available:false,message:'请先登录 Antigravity。'},
 });
 assert.equal(signedOut.neitherInstalled, false);
 assert.equal(noChannelGuide({model_keys:{deepseek:{set:true}}}), null);
});

test('settingsColumnSummaries shows 暂无需清理 when day-one cleanable_bytes is zero', () => {
 const s = settingsColumnSummaries({
  settings:{sources:[],research_focus:{questions:[],reader_profile:''}},
  storage:{total_bytes:4800000,cleanable_bytes:0,categories:[{id:'snapshots',bytes:3000000,cleanable_bytes:0,cleanable:true}]},
  formatBytes:b=>b===0?'0 B':`${(b/1024/1024).toFixed(1)} MB`,
 });
 assert.match(s.data.summary, /暂无需清理/);
 assert.doesNotMatch(s.data.summary, /可清理/);
});
