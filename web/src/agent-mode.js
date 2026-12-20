// R6 step 0 · tell an agent's operations apart from the user's, reliably.
// `?pi_agent_test=1` switches a flag on in this browser profile (localStorage) and strips the parameter from the address; `?pi_agent_test=0` switches it off.
// While the flag is on, every same-origin request carries `X-Agent-Test: 1` (the server already files such writes as agent_test) and the rail shows 「测试模式」.
// Without the flag nothing here changes anything. Imported first in main.jsx so that no request leaves before the wrapper is installed.
export const FLAG='pi-agent-test',HEADER='X-Agent-Test';

export function isAgentTest(win=typeof window!=='undefined'?window:null){
 try{return win?.localStorage?.getItem(FLAG)==='1'}catch{return false}
}

// Merge the header into whatever the caller passed (init.headers as object / array / Headers, or a Request input); never overwrites the caller's own other headers.
export function withAgentHeader(input,init,Req=typeof Request!=='undefined'?Request:null,Hdr=typeof Headers!=='undefined'?Headers:null){
 const headers=new Hdr(init?.headers||(Req&&input instanceof Req?input.headers:undefined));
 headers.set(HEADER,'1');
 return {...(init||{}),headers};
}
const sameOrigin=(input,win)=>{
 try{
  const u=typeof input==='string'?input:input?.url||String(input);
  return new URL(u,win.location.href).origin===win.location.origin;
 }catch{return true}
};

export function installAgentMode(win=typeof window!=='undefined'?window:null){
 if(!win)return false;
 try{
  const url=new URL(win.location.href),p=url.searchParams.get('pi_agent_test');
  if(p!==null){
   if(p==='1')win.localStorage.setItem(FLAG,'1');else if(p==='0')win.localStorage.removeItem(FLAG);
   url.searchParams.delete('pi_agent_test');
   win.history.replaceState(win.history.state,'',url.pathname+url.search+url.hash);
  }
 }catch{}
 if(!isAgentTest(win)||win.fetch?.__agentTest)return isAgentTest(win);
 const base=win.fetch.bind(win);
 const wrapped=(input,init)=>sameOrigin(input,win)?base(input,withAgentHeader(input,init,win.Request,win.Headers)):base(input,init);
 wrapped.__agentTest=true;
 win.fetch=wrapped;
 return true;
}

if(typeof window!=='undefined')installAgentMode(window);
