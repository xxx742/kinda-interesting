// R6 step 0 · agent operations are marked in the browser, not guessed afterwards.
import test from 'node:test';import assert from 'node:assert/strict';
import {installAgentMode,isAgentTest,withAgentHeader,FLAG,HEADER} from './src/agent-mode.js';

function fakeWin(url,{flag=null,state={pi:{app:1}}}={}){
 const store=new Map(flag?[[FLAG,flag]]:[]),calls=[];
 const w={location:{href:url,origin:new URL(url).origin},localStorage:{getItem:k=>store.has(k)?store.get(k):null,setItem:(k,v)=>store.set(k,v),removeItem:k=>store.delete(k)},
  history:{state,replaceState(s,t,u){this.state=s;w.location.href=new URL(u,url).href}},Request,Headers,calls,store};
 w.fetch=(input,init)=>{calls.push({input,init});return Promise.resolve({ok:true})};
 return w;
}
test('?pi_agent_test=1 sets the flag, removes the parameter and keeps history.state',()=>{
 const w=fakeWin('http://localhost:4422/?pi_settings=sources&pi_agent_test=1#x');
 assert.equal(installAgentMode(w),true);assert.equal(w.store.get(FLAG),'1');
 assert.equal(w.location.href,'http://localhost:4422/?pi_settings=sources#x');assert.deepEqual(w.history.state,{pi:{app:1}});
});
test('?pi_agent_test=0 clears the flag and leaves fetch alone',()=>{
 const w=fakeWin('http://localhost:4422/?pi_agent_test=0',{flag:'1'});const orig=w.fetch;
 assert.equal(installAgentMode(w),false);assert.equal(w.store.has(FLAG),false);assert.equal(w.fetch,orig);assert.equal(w.location.href,'http://localhost:4422/');
});
test('without the flag nothing changes',async()=>{
 const w=fakeWin('http://localhost:4422/?a=1');const orig=w.fetch;
 assert.equal(installAgentMode(w),false);assert.equal(w.fetch,orig);assert.equal(isAgentTest(w),false);assert.equal(w.location.href,'http://localhost:4422/?a=1');
});
test('with the flag every same-origin request carries X-Agent-Test: 1, merged with existing headers; other origins are untouched',async()=>{
 const w=fakeWin('http://localhost:4422/',{flag:'1'});installAgentMode(w);installAgentMode(w); // installing twice wraps once
 await w.fetch('/api/view',{method:'POST',headers:{'Content-Type':'application/json','X-Workspace-CSRF':'t'}});
 await w.fetch('/api/state',{headers:new Headers({A:'b'})});
 await w.fetch('/api/net2');
 await w.fetch(new Request('http://localhost:4422/api/x',{headers:{'X-K':'v'}}));
 await w.fetch('https://example.org/x',{headers:{Z:'1'}});
 const h=i=>new Headers(w.calls[i].init.headers);
 assert.equal(h(0).get(HEADER),'1');assert.equal(h(0).get('Content-Type'),'application/json');assert.equal(h(0).get('X-Workspace-CSRF'),'t');assert.equal(w.calls[0].init.method,'POST');
 assert.equal(h(1).get(HEADER),'1');assert.equal(h(1).get('A'),'b');
 assert.equal(h(2).get(HEADER),'1');
 assert.equal(h(3).get(HEADER),'1');assert.equal(h(3).get('X-K'),'v');
 assert.equal(new Headers(w.calls[4].init.headers).get(HEADER),null);
 assert.equal(w.calls.length,5);
});
test('withAgentHeader accepts array headers',()=>{
 const o=withAgentHeader('/x',{headers:[['A','1']]});assert.equal(o.headers.get('A'),'1');assert.equal(o.headers.get(HEADER),'1');
});
