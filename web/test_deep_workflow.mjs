import test from 'node:test';import assert from 'node:assert/strict';
import {durationMinutes,transcriptionState,retentionState,deepEntry,versionLabel,newestVersion,preferredVersion,generationRecord,runRequest,modelOption,isShared,openingVersion} from './src/deep-workflow.js';
const ep=(over={})=>({kind:'episode',_key:'e',podcast:{audio_url:'https://example.test/a.mp3',duration:'42:10'},...over});
test('publisher durations parse mm:ss and h:mm:ss; bare numbers stay unknown',()=>{assert.equal(durationMinutes('26:58'),26+58/60);assert.equal(durationMinutes('1:17:19'),77+19/60);assert.equal(durationMinutes('64:50.500'),64+50.5/60);assert.equal(durationMinutes('3600'),null);assert.equal(durationMinutes(null),null)});
test('transcription states follow real data, never inventing a playable source',()=>{
 assert.equal(transcriptionState(ep({_transcript_status:{valid:true}})).state,'TRANSCRIPT_AVAILABLE');
 const d=transcriptionState(ep());assert.equal(d.state,'DESCRIPTION_ONLY');assert.equal(d.action,'start');
 assert.equal(transcriptionState(ep({podcast:{duration:'40:00'}})).state,'BLOCKED');
 assert.equal(transcriptionState(ep({podcast:{audio_url:'x',duration:'1:17:19'}})).state,'DESCRIPTION_ONLY');
 assert.notEqual(transcriptionState(ep({podcast:{audio_url:'x',duration:'2:31:00'}})).state,'BLOCKED'); // 12-06: cap raised to 240 min
 const long=transcriptionState(ep({podcast:{audio_url:'x',duration:'4:01:00'}}));assert.equal(long.state,'BLOCKED');assert.equal(long.action,undefined);
 assert.equal(transcriptionState(ep({_audio_available:false})).state,'BLOCKED');
 assert.equal(transcriptionState(ep(),null,{operational:false}).state,'BLOCKED');
 assert.equal(transcriptionState(ep(),{status:'RUNNING',phase:'p'}).state,'PENDING');
 const failed=transcriptionState(ep(),{status:'ERROR',phase:'下载失败'});assert.equal(failed.state,'FAILED');assert.equal(failed.action,'retry');assert.equal(failed.detail,'下载失败');
 assert.equal(transcriptionState(ep({transcript:{segments:[]}})).state,'FAILED');
 assert.equal(transcriptionState({kind:'article'}),null)});
test('retention describes keeping, not truth, and separates archived and historical imports',()=>{
 const deep={analysis_id:'a'};assert.equal(retentionState(deep,null).state,'UNSAVED');assert.equal(retentionState({...deep,historical_import:{}},null).state,'HISTORICAL');
 assert.equal(retentionState(deep,{}).state,'SAVED');assert.equal(retentionState(deep,{_archived:true}).state,'ARCHIVED');assert.equal(retentionState(null,null),null)});
test('one primary entry: existing versions are opened, episodes without transcript transcribe first',()=>{
 const v=[{analysis_id:'a'}];
 assert.equal(deepEntry({item:{kind:'article'},deep:v[0],versions:v}),'VIEWING');
 assert.equal(deepEntry({item:ep(),deep:null,versions:v,transcription:{state:'DESCRIPTION_ONLY'}}),'OPEN_EXISTING');
 assert.equal(deepEntry({item:ep(),deep:null,versions:[],transcription:{state:'DESCRIPTION_ONLY'}}),'TRANSCRIBE_FIRST');
 assert.equal(deepEntry({item:ep(),deep:null,versions:[],transcription:{state:'TRANSCRIPT_AVAILABLE'}}),'START');
 assert.equal(deepEntry({item:{kind:'article'},deep:null,versions:[]}),'START')});
test('version labels and newest version are stable; generation record keeps provenance fields',()=>{
 assert.equal(versionLabel({schema_version:'deep-reader-v2',guidance_revision:'2.1',thinking_task:{objective:'decision_focus',context_status:'NONE'}}),'Deep v2 r2.1 · 带问题研究');
 assert.equal(versionLabel({schema_version:'deep-reader-v2',guidance_revision:'2.1',thinking_task:{objective:'decision_focus',context_status:'USER_PROVIDED_CONTEXT'}}),'Deep v2 r2.1 · 带问题研究 · 含你的背景');
 assert.equal(newestVersion([{generated_at:'2026-10-01'},{generated_at:'2026-10-29'},{}]).generated_at,'2026-10-29');
 const g=generationRecord({provider:'codex',model:'gpt-5.6-luna',method_version:'deep-reader-v2',private_method_disposition:{x:1}});assert.equal(g.contract,'deep-reader-v2');assert.deepEqual(g.framework_selection,{x:1})});
test('default version prefers the newest record on a current contract over a later pilot record',()=>{
 const v2={analysis_id:'v2',schema_version:'deep-reader-v2',generated_at:'2026-10-29T12:44'},shared={analysis_id:'s',schema_version:'shared-intelligence-v1',generated_at:'2026-10-29T12:57'},bad={analysis_id:'b',schema_version:'deep-reader-v2',status:'REJECTED',generated_at:'2026-10-30'};
 const pilot={analysis_id:'p',schema_version:'editorial-deep-v1',generated_at:'2026-10-30'};assert.equal(preferredVersion([shared,v2,bad,pilot]).analysis_id,'s');assert.equal(preferredVersion([shared]).analysis_id,'s');assert.equal(preferredVersion([shared,v2,{analysis_id:'n',schema_version:'shared-intelligence-v2',generated_at:'2026-11-01'}]).analysis_id,'n');assert.equal(isShared({schema_version:'shared-intelligence-v2'}),true);assert.equal(isShared(v2),false);assert.equal(preferredVersion([bad]).analysis_id,'b')});
test('historical version labels distinguish all requested models without inventing effective model',()=>{
 for(const [model,label] of [['gpt-5.6-luna','Luna 6'],['gpt-6-luna','Luna'],['gpt-6.2-sol','Sol']]){
  assert.match(versionLabel({schema_version:'deep-reader-v2',model}),new RegExp(label));
  const g=generationRecord({provider:'codex-cli',model,effort:'medium',execution:{requested:{model},returned_model:null,effective_model:'UNKNOWN_NOT_RETURNED_BY_CLI_EVENTS'}});
  assert.equal(g.requested_model,model);assert.equal(g.returned_model,null);assert.equal(g.effective_model,'UNKNOWN_NOT_RETURNED_BY_CLI_EVENTS');
 }
 const old=generationRecord({model:'OLD'});assert.equal(old.model,'OLD');assert.equal(old.returned_model,null);
});

test('every new run uses one contract and leaves the model to Settings on the server',()=>{
 let b=runRequest({});assert.deepEqual([b.contract,b.provider_choice,b.deep_v2,b.thinking_objective,b.new_attempt],['shared-intelligence-v2',undefined,undefined,'open_discovery',true]);
 b=runRequest({question:'Q',background:' '});assert.deepEqual([b.contract,b.deep_v2,b.thinking_objective,b.decision_context],['shared-intelligence-v2',undefined,'decision_focus',{decision_question:'Q'}]);
 b=runRequest({question:'  '});assert.deepEqual([b.thinking_objective,b.decision_context],['open_discovery',{}]);
 assert.equal(runRequest({question:'Q',rfQuestionId:'Q1'}).rf_question_id,'Q1');
 assert.equal(runRequest({rfQuestionId:'Q1'}).rf_question_id,undefined);
});
test('quality not yet compared is one reader note, not an option suffix; unusable models are disabled',()=>{
 assert.deepEqual(modelOption('luna56','Luna 5.6','VERIFIED'),{id:'luna56',label:'Luna 5.6',disabled:false,note:''});
 for(const [id,label] of [['sol61','Sol 6.2'],['luna','Luna 6']]){const o=modelOption(id,label,'VERIFIED');assert.equal(o.label,label);assert.match(o.note,/还没有和 Luna 5.6/);assert.doesNotMatch(o.note,/未验证/)}
 assert.equal(modelOption('sol61','Sol 6.2','ACCESS_DENIED').disabled,true);
});

test('a Reader opens the newest good v2, never a failed draft or an older candidate',()=>{
 const old={analysis_id:'o',schema_version:'deep-intelligence-v1',status:'SUCCESS',generated_at:'2026-10-23'},pilot={analysis_id:'p',schema_version:'deep-reader-v2',status:'SUCCESS',pilot_status:'CANDIDATE',generated_at:'2026-10-29'};
 const good={analysis_id:'g',schema_version:'shared-intelligence-v2',status:'SUCCESS',pilot_status:'CANDIDATE',generated_at:'2026-11-01T01'},bad={analysis_id:'b',schema_version:'shared-intelligence-v2',status:'READ_ONLY_NOT_ADOPTED',generated_at:'2026-11-01T02'};
 assert.equal(openingVersion([old,pilot,good,bad]).analysis_id,'g');assert.equal(openingVersion([old,pilot,bad]).analysis_id,'o');assert.equal(openingVersion([pilot,bad]),null);
});

test('a fixture version never reads as a model version',()=>{assert.match(versionLabel({schema_version:'shared-intelligence-v2',test_fixture:true,model:'test-fixture'}),/^测试夹具 · 不是模型/)});
