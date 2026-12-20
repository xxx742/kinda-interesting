import {test} from 'node:test';
import assert from 'node:assert/strict';
import {observePresentation,pendingPresentation} from './src/presentation.js';

test('a pending visible revision requests presentation once; a completed miss does not retry',()=>{
 const orig={window:globalThis.window,observer:globalThis.IntersectionObserver};
 let cb;const events=[];
 try{
  globalThis.window={dispatchEvent:e=>events.push({type:e.type,...e.detail})};
  globalThis.IntersectionObserver=class{constructor(f,o){cb=f;assert.deepEqual(o,{rootMargin:'100px'})}observe(){}disconnect(){}};
  const item={_key:'source',_revision:'hash',_presentation_pending:true};
  const p=pendingPresentation(item);assert.deepEqual(p,{key:'source',revision:'hash'});
  const stop=observePresentation({},p.key,p.revision);
  cb([{isIntersecting:false}]);assert.equal(events.length,0);
  cb([{isIntersecting:true}]);cb([{isIntersecting:true}]);
  assert.deepEqual(events,[{type:'presentation-needed',key:'source',revision:'hash'}]);stop();
  assert.equal(pendingPresentation({...item,_presentation_pending:false}),null);
  const cancel=observePresentation({},'later','old');cancel();cb([{isIntersecting:true}]);assert.equal(events.length,1);
 }finally{
  if(orig.window===undefined)delete globalThis.window;else globalThis.window=orig.window;
  if(orig.observer===undefined)delete globalThis.IntersectionObserver;else globalThis.IntersectionObserver=orig.observer;
 }
});
