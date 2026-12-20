// Only the net screen decorates its data. Daily, reader counts, and attach never consume these as live edges.
export function researchGraph(d){
 const proposals=d.research_candidates||[];if(!proposals.length)return d;
 const questions=[...d.questions],materials=[...d.materials],map=new Map(d.articles.map(a=>[a.key,{...a,regular:true,mids:[...a.mids]}]));
 for(const q of proposals){
  const n=q.members.length;
  questions.push({...q,name:q.short_name,status:'research',total:n,points:n,links:0,qualified:false});
  for(const m of q.members){
   if(!map.has(m.key))map.set(m.key,{key:m.key,kind:m.kind,title:m.title,publisher:m.publisher,work_key:m.work_key,mids:[],bridge:false,regular:false});
   const a=map.get(m.key);if(!a.mids.includes(q.mid))a.mids.push(q.mid);
   materials.push({uid:'research:'+q.mid+':'+m.pid,id:m.pid,kind:'point',research:true,mid:q.mid,article:m.key,title:m.title,source_kind:m.kind,
    text:m.condition,condition:m.condition,domain:m.domain,role:m.role,quote:m.quote,label:'研究候选',question:q.short_name});
  }
 }
 const articles=[...map.values()],works=new Map();for(const a of articles){const id=a.work_key===null?null:(a.work_key||a.key);if(!id)continue;
  if(!works.has(id))works.set(id,{mids:new Set(),kind:a.kind});for(const mid of a.mids)works.get(id).mids.add(mid);
 }
 for(const a of articles)a.bridge=(works.get(a.work_key||a.key)?.mids.size||a.mids.length)>=2;
 const byKind={};for(const w of works.values())byKind[w.kind]=(byKind[w.kind]||0)+1;
 return {...d,questions,materials,articles,counts:{...d.counts,questions:questions.length,articles:works.size,articles_by_kind:byKind,bridges:[...works.values()].filter(x=>x.mids.size>=2).length}};
}
