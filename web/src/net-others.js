// 12-11 W2 · 在文章里看它挂的问题: the pure part of "挂在「…」 · 还有 N 篇 ▾". Reads the cached net2 only (articles / materials / questions); no fetch, no model.
// For one question and the source being read: the OTHER sources of that question, the ones with most material first, at most MAX listed, each with the one
// sentence it hangs in this question with: that source's own point (condition || text) or 读透 answer (text), shown as stored, never rewritten.
export const MAX=5;
const PREFERRED={point:0,answer:0,solution:1,framework:1};

/**
 * -> {mid, name, question, total, rows:[{key,title,kind,publisher,text,mkind}], rest} or null when the question is unknown.
 * total = how many other sources the question has; the card is expandable only when total > 0. rest = total - rows.length.
 */
export function othersFor(d,key,mid,max=MAX){
 const q=(d?.questions||[]).find(x=>x.mid===mid);if(!q)return null;
 const mats=(d.materials||[]).filter(m=>m.mid===mid);
 const count=k=>mats.filter(m=>m.article===k).length;
 const work=a=>a?.work_key===null?null:(a?.work_key||a?.key),current=work((d.articles||[]).find(a=>a.key===key))||key;
 const sourceRows=(d.articles||[]).filter(a=>work(a)&&work(a)!==current&&(a.mids||[]).includes(mid)).sort((x,y)=>count(y.key)-count(x.key)||String(x.title).localeCompare(String(y.title)));
 const seen=new Set(),others=sourceRows.filter(a=>{const w=work(a);if(seen.has(w))return false;seen.add(w);return true});
 const sentence=a=>{
  const own=mats.filter(m=>m.article===a.key&&m.role!=='反例');
  const m=own.slice().sort((x,y)=>(PREFERRED[x.kind]??2)-(PREFERRED[y.kind]??2))[0]||mats.find(m=>m.article===a.key);
  return m?{text:String(m.kind==='point'?(m.condition||m.text||''):(m.text||m.condition||'')),mkind:m.kind}:{text:'',mkind:''};
 };
 const rows=others.slice(0,max).map(a=>({key:a.key,title:a.title,kind:a.kind,publisher:a.publisher||'',...sentence(a)}));
 return {mid,name:q.name,question:q.question||'',total:others.length,rows,rest:others.length-rows.length};
}
