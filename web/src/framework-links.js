// Reverse labels derive from one stored edge. Disposition is a separate review axis.
const labels={COMPONENT_OF:['所属主框架','组件'],DEEPENS:['所深化的框架','深化此框架'],OVERLAPS_WITH:['重叠','重叠'],RELATED_BY_ANALOGY:['跨域类比','跨域类比'],CONTRASTS_WITH:['对照','对照']};
const groups=['RECOMMENDED','EXPLORATORY','NOT_RECOMMENDED'];
const types=['COMPONENT_OF','DEEPENS','OVERLAPS_WITH','CONTRASTS_WITH','RELATED_BY_ANALOGY'];
// Plain-language direction for one stored edge, read from the open framework's side.
const sentences={COMPONENT_OF:[t=>`本框架是「${t}」的组成部分`,t=>`「${t}」是本框架的组成部分`],DEEPENS:[t=>`本框架深化「${t}」`,t=>`「${t}」深化本框架`],OVERLAPS_WITH:[t=>`「${t}」与本框架内容重叠`],CONTRASTS_WITH:[t=>`「${t}」与本框架形成对照`],RELATED_BY_ANALOGY:[t=>`「${t}」与本框架构成跨域类比`]};
export function relationSentence(r,targetName,selfName){const s=sentences[r.type],text=s?(s[r.forward?0:1]||s[0])(targetName):r.label;return selfName?text.replace('本框架','「'+selfName+'」'):text}
export function disposition(r){if(['REJECTED','AMBIGUOUS_EVIDENCE'].includes(r.semantic_status))return 'NOT_RECOMMENDED';return r.quality?.binding_valid?r.quality.disposition:'EXPLORATORY'}
export function neighbors(data,id){return (data?.relationships||[]).filter(r=>r.a.id===id||r.b.id===id).map(r=>{const forward=r.a.id===id;return {...r,forward,targetId:forward?r.b.id:r.a.id,label:labels[r.type]?.[forward?0:1]||r.type,disposition:disposition(r)}}).sort((a,b)=>groups.indexOf(a.disposition)-groups.indexOf(b.disposition)||types.indexOf(a.type)-types.indexOf(b.type)||a.id.localeCompare(b.id))}
export function relationshipGroups(data,id){const rows=neighbors(data,id);return {recommended:rows.filter(r=>r.binding_valid&&r.disposition==='RECOMMENDED'),exploratory:rows.filter(r=>r.binding_valid&&r.disposition==='EXPLORATORY'),notRecommended:rows.filter(r=>r.binding_valid&&r.disposition==='NOT_RECOMMENDED'),unavailable:rows.filter(r=>!r.binding_valid)}}
