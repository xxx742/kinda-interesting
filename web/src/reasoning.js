// Derive a view only from explicit stored relations; never synthesize missing edges.
export function relationshipView(framework){
 const dimensions=framework?.dimensions||[],edges=framework?.relations||[];const names=dimensions.map(d=>d.name),known=new Set(names);
 if(!dimensions.length||!edges.length)return {type:'text',nodes:dimensions,edges:[],reason:'原分析未提供足够明确的维度关系，保留文字。'};
 if(known.size!==names.length||edges.some(e=>!known.has(e.from_dimension)||!known.has(e.to_dimension)||!e.mechanism))return {type:'text',nodes:dimensions,edges:[],reason:'关系或维度无法完整核对，未绘制箭头。'};
 const indegree=new Map(names.map(n=>[n,0])),out=new Map(names.map(n=>[n,[]]));for(const e of edges){indegree.set(e.to_dimension,indegree.get(e.to_dimension)+1);out.get(e.from_dimension).push(e)}
 if(framework.decision_rules!==undefined)return {type:'relations',nodes:dimensions,edges,reason:'变量关系的因果、条件与调节含义尚待语义审查；逐条展示，不串成单向因果链。'};
 const roots=names.filter(n=>indegree.get(n)===0);let order=[],seen=new Set(),node=roots[0];
 if(roots.length===1&&edges.length===names.length-1&&names.every(n=>indegree.get(n)<=1&&out.get(n).length<=1)){
  while(node&&!seen.has(node)){seen.add(node);order.push(dimensions.find(d=>d.name===node));node=out.get(node)[0]?.to_dimension}
  if(order.length===names.length)return {type:'chain',nodes:order,edges,reason:'关系来自原分析的明确机制字段，均为待验证推断。'};
 }
 return {type:'relations',nodes:dimensions,edges,reason:'保留逐条关系，不强行串成单向因果链。'};
}
export function groupSaved(rows){
 const groups=new Map();for(const row of rows){const key=row.item;const group=groups.get(key)||{key,title:row.source_snapshot.title,source:row.source_snapshot.source,rows:[]};group.rows.push(row);groups.set(key,group)}
 return [...groups.values()].map(g=>({...g,rows:g.rows.sort((a,b)=>Date.parse(b.saved_at)-Date.parse(a.saved_at)||a.analysis.analysis_id.localeCompare(b.analysis.analysis_id))})).sort((a,b)=>Date.parse(b.rows[0].saved_at)-Date.parse(a.rows[0].saved_at));
}
