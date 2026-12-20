// Where a source sits in the 网 (read-only, from GET /api/youdianyisi/net2: `articles` and `by_source`). No model, no writes.
// Classes (the Library filter 在网里的位置):
//   bridge   桥       in net2.articles with bridge true (in >= 2 questions)
//   linked   已连上   in net2.articles, not a bridge
//   pool     在池里   not in net2.articles, but with points waiting in the pool
//   none     没读出点 the source was processed and 0 points were read (a stored card with no points; absent from by_source = not processed)
// `null` = not shown anywhere (not processed, or points read but none attached/pooled yet).
export const NET_CLASSES=[['bridge','桥'],['linked','已连上'],['pool','在池里'],['none','没读出点']];
const cache=new WeakMap();
function index(net2){
 let m=cache.get(net2);if(m)return m;
 m=new Map();
 for(const a of net2.articles||[])m.set(a.key,{mids:a.mids||[],bridge:!!a.bridge,pool:0,waiting:0,points:null,inNet:true});
 for(const [k,b] of Object.entries(net2.by_source||{})){
  const e=m.get(k);
  if(e){e.pool=b.pool||0;e.waiting=b.waiting||0;e.points=b.points}
  else m.set(k,{mids:b.mids||[],bridge:false,pool:b.pool||0,waiting:b.waiting||0,points:b.points,inNet:false});
 }
 cache.set(net2,m);return m;
}
export function netInfo(net2,key){return net2?index(net2).get(key)||null:null}
export function netClass(net2,key){
 const e=netInfo(net2,key);if(!e)return null;
 if(e.inNet)return e.bridge||e.mids.length>=2?'bridge':'linked';
 if(e.pool>0)return 'pool';
 if(e.points===0)return 'none';
 return null;
}
// The card mark, wording as in the wireframe; '' when nothing is shown.
export function netMark(net2,key){
 const e=netInfo(net2,key),c=netClass(net2,key);
 if(!e||!c)return '';
 if(c==='bridge')return `● 连到 ${e.mids.length} 个问题`;
 if(c==='linked')return e.pool>0?`◐ 1 个问题 · ${e.pool} 个点在池里`:'◐ 1 个问题';
 if(c==='pool')return '○ 只有池里的点';
 return '';
}
